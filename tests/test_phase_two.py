import io
import sqlite3
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import accounts
import api
import scan_history
from zip_scan import ArchiveError, scan_archive


def archive(entries, compression=zipfile.ZIP_STORED):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=compression) as container:
        for name, data in entries:
            container.writestr(name, data)
    return buffer.getvalue()


class PhaseTwoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "history.sqlite3"
        db = patch.object(scan_history, "DB_PATH", self.db)
        db.start()
        self.addCleanup(db.stop)
        self.client = TestClient(api.app, base_url="http://127.0.0.1")
        self.client.headers.update({"X-RepoLens": "1"})
        self.client.post("/api/auth/guest").raise_for_status()
        token = accounts.owner.set(self.client.get("/api/auth/me").json()["id"])
        self.addCleanup(accounts.owner.reset, token)
        self.addCleanup(self.client.close)

    def upload(self, entries, name="demo.zip"):
        return self.client.post("/api/scan/zip", params={"filename": name},
                                content=archive(entries), headers={"Content-Type": "application/zip"})

    def compare(self, before, after):
        return self.client.get("/api/history/compare", params={"before": before, "after": after, "identity_confirmed": "true"})

    def test_zip_never_opens_members_and_has_unknown_git_status(self):
        data = archive([("project/README.md", b"setup"), ("project/.env", b"fixture")])
        with patch.object(zipfile.ZipFile, "open", side_effect=AssertionError("Member opened")):
            response = self.client.post("/api/scan/zip?filename=demo.zip", content=data,
                                        headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["source"], "zip")
        self.assertEqual(payload["report"]["documentation"]["readme"], "README.md")
        self.assertEqual(payload["report"]["environment"]["git_status_unknown"], [".env"])
        self.assertFalse(payload["report"]["environment"]["git_head_available"])

    def test_reopen_persist_paginate_and_delete(self):
        first = self.client.post("/api/scan/sample", json={"sample": "good"}).json()
        second = self.upload([]).json()
        with TestClient(api.app, base_url="http://127.0.0.1") as fresh:
            fresh.cookies.update(self.client.cookies)
            fresh.headers.update({"X-RepoLens": "1"})
            page = fresh.get("/api/history?limit=1").json()
            self.assertEqual(page["items"][0]["id"], second["id"])
            self.assertTrue(page["has_more"])
            self.assertEqual(fresh.get("/api/history?limit=1&offset=1").json()["items"][0]["id"], first["id"])
            reopened = fresh.get("/api/history/" + first["id"]).json()
            self.assertEqual(reopened, first)
            self.assertEqual(fresh.delete("/api/history/" + first["id"]).status_code, 204)
            self.assertEqual(fresh.get("/api/history/" + first["id"]).status_code, 404)
        self.assertEqual(second["report"]["statistics"]["total_files"], 0)

    def test_comparison_new_resolved_and_persistent(self):
        first = self.upload([("app.py", b"app")]).json()
        second = self.upload([("app.py", b"app"), ("README.md", b"setup"), ("empty.txt", b"")]).json()
        response = self.compare(first["id"], second["id"])
        self.assertEqual(response.status_code, 200)
        result = response.json()
        changes = {item["code"]: item["status"] for item in result["changes"]}
        self.assertEqual(changes["DOC001"], "resolved")
        self.assertEqual(changes["DOC002"], "persistent")
        self.assertEqual(changes["FILE001"], "new")
        self.assertEqual(result["score_delta"], 13)
        self.assertEqual(self.compare(second["id"], first["id"]).status_code, 422)
        different = self.upload([], name="another.zip").json()
        self.assertEqual(self.compare(first["id"], different["id"]).status_code, 422)

    def test_compare_repeated_file_findings_by_path(self):
        first = self.upload([("app.py", b"app"), ("preserved", b""), ("removed", b"")]).json()
        second = self.upload([("app.py", b"app"), ("preserved", b""), ("added", b"")]).json()
        result = self.compare(first["id"], second["id"]).json()
        self.assertEqual(
            {item["key"]: item["status"] for item in result["changes"] if item["code"] == "FILE001"},
            {"FILE001:preserved": "persistent", "FILE001:removed": "resolved", "FILE001:added": "new"},
        )
        self.assertEqual(result["score_delta"], 0)

    def test_coverage_loss_cannot_resolve_findings(self):
        first = self.upload([("app.py", b"app")]).json()
        second = self.upload([("README.md", b"setup"), ("node_modules/asset", b"ignored")]).json()
        result = self.compare(first["id"], second["id"]).json()
        self.assertFalse(result["comparable_coverage"])
        self.assertEqual(next(change for change in result["changes"] if change["code"] == "DOC001")["status"], "unverified")

        report = second["report"]
        report["coverage"]["status"] = "partial"
        report["coverage"]["source_truncated"] = True
        report["omitted_items"]["intelligence.findings"] = 1
        partial_id = scan_history.save_scan("zip", report)
        result = self.compare(first["id"], partial_id).json()
        self.assertEqual(next(change for change in result["changes"] if change["code"] == "DOC001")["status"], "unverified")

    def test_zip_comparison_requires_reviewer_confirmation(self):
        before = self.upload([("app.py", b"app")]).json()
        after = self.upload([("README.md", b"setup")]).json()
        response = self.client.get("/api/history/compare", params={"before": before["id"], "after": after["id"]})
        self.assertEqual(response.status_code, 422)
        self.assertIn("Confirm", response.json()["detail"])
        result = self.compare(before["id"], after["id"]).json()
        self.assertEqual(result["identity_basis"], "confirmed_by_reviewer")

    def test_github_identity_mismatch_and_scoring_version(self):
        report = self.upload([("app.py", b"app")]).json()["report"]
        report.update(repository="group/project", github_repository_id=11, github_branch="main")
        left = scan_history.save_scan("github", report)
        report["scoring_version"] = 1
        right = scan_history.save_scan("github", report)
        comparison = self.compare(left, right).json()
        self.assertEqual(comparison["identity_basis"], "github_repository_id")
        self.assertIsNone(comparison["score_delta"])
        report["github_repository_id"] = 12
        different_id = scan_history.save_scan("github", report)
        self.assertEqual(self.compare(left, different_id).status_code, 422)
        report.update(github_repository_id=11, github_branch="other")
        different_branch = scan_history.save_scan("github", report)
        self.assertEqual(self.compare(left, different_branch).status_code, 422)

    def test_local_host_boundary_and_history_offset(self):
        response = self.client.get("/api/history", headers={"Host": "untrusted.example"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get("/api/history?offset=99999999999999999999").status_code, 422)
        preflight = self.client.options("/api/scan/zip?filename=demo.zip", headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        })
        self.assertEqual(preflight.status_code, 400)
        self.assertNotIn("access-control-allow-origin", preflight.headers)

    def test_uncertainty_does_not_create_deductions_or_absence_findings(self):
        before = self.upload([(".env", b"fixture"), ("app.py", b"app")]).json()["report"]
        self.assertNotIn("SEC003", {item["code"] for item in before["intelligence"]["score"]["deductions"]})
        with patch.object(api, "MAX_ENTRIES", 1):
            report = self.client.post("/api/scan/sample", json={"sample": "good"}).json()["report"]
        findings = {item["code"] for item in report["intelligence"]["findings"]}
        deductions = {item["code"] for item in report["intelligence"]["score"]["deductions"]}
        self.assertIn("SCAN001", findings)
        self.assertFalse(findings & {"DOC001", "DOC002", "DOC003", "QA001", "REPO001"})
        self.assertNotIn("SCAN001", deductions)

    def test_rejects_unsafe_zip_entries(self):
        for name in ("../outside", "/absolute", "CON.txt", "C:/drive"):
            with self.subTest(name=name):
                response = self.upload([(name, b"text")])
                self.assertEqual(response.status_code, 422)
        data = archive([("folder/item", b"text")]).replace(b"folder/item", b"folder\\item")
        self.assertEqual(self.client.post("/api/scan/zip?filename=demo.zip", content=data,
                                         headers={"Content-Type": "application/zip"}).status_code, 422)
        link = zipfile.ZipInfo("linked")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.assertEqual(self.upload([(link, b"target")]).status_code, 422)
        self.assertEqual(self.upload([("File", b"one"), ("file", b"two")]).status_code, 422)
        self.assertEqual(self.upload([("file", b"one"), ("File/child", b"two")]).status_code, 422)
        self.assertEqual(self.upload([("Dir/one", b"one"), ("dir/two", b"two")]).status_code, 422)

    def test_rejects_bad_media_bomb_and_limits(self):
        url = "/api/scan/zip?filename=demo.zip"
        self.assertEqual(self.client.post(url, content=b"invalid").status_code, 415)
        headers = {"Content-Type": "application/zip"}
        self.assertEqual(self.client.post(url, content=b"invalid", headers=headers).status_code, 422)
        bomb = archive([("high-ratio.txt", b"0" * 90000)], compression=zipfile.ZIP_DEFLATED)
        self.assertEqual(self.client.post(url, content=bomb, headers=headers).status_code, 422)
        with patch.object(api, "MAX_ARCHIVE", 10):
            self.assertEqual(self.client.post(url, content=b"x" * 11, headers=headers).status_code, 413)
        with self.assertRaises(ArchiveError):
            scan_archive(archive([("first", b""), ("second", b"")]), "demo.zip", max_entries=1)
        with self.assertRaises(ArchiveError):
            scan_archive(archive([("root/deep/dir/item", b"")]), "demo.zip", max_entries=2)
        self.assertEqual(self.client.get("/api/history").json()["items"], [])

    def test_storage_error_keeps_scan_available(self):
        with patch.object(scan_history, "connection", side_effect=sqlite3.OperationalError("failed")):
            with self.assertLogs("api", level="ERROR"):
                payload = self.client.post("/api/scan/sample", json={"sample": "good"}).json()
            self.assertIsNone(payload["id"])
            self.assertEqual(payload["report"]["repository"], "good")
            self.assertEqual(self.client.get("/api/history").status_code, 503)
