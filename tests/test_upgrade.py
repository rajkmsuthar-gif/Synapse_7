import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
import scan_history


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = patch.object(scan_history, "DB_PATH", Path(temp.name) / "history.sqlite3")
        db.start()
        self.addCleanup(db.stop)
        self.client = TestClient(api.app, base_url="http://127.0.0.1")
        self.client.headers.update({"X-RepoLens": "1"})
        self.addCleanup(self.client.close)

    def test_auth_isolation_and_profile(self):
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)
        self.assertEqual(self.client.post("/api/scan/sample", json={"sample": "good"}).status_code, 401)

        reg = self.client.post("/api/auth/register", json={
            "name": "Alice Reviewer",
            "email": "alice@example.com",
            "password": "correct-horse-battery-staple",
        })
        self.assertEqual(reg.status_code, 200)
        me = self.client.get("/api/auth/me").json()
        self.assertEqual(me["name"], "Alice Reviewer")
        self.assertEqual(me["provider"], "email")

        scan = self.client.post("/api/scan/sample", json={"sample": "good"}).json()
        self.assertIsNotNone(scan["id"])
        self.assertEqual(self.client.get("/api/dashboard").json()["total"], 1)

        updated = self.client.post("/api/auth/profile", json={"name": "Alice Lead"}).json()
        self.assertEqual(updated["name"], "Alice Lead")

        # Separate user must not see Alice's scans
        with TestClient(api.app, base_url="http://127.0.0.1") as other:
            other.headers.update({"X-RepoLens": "1"})
            other.post("/api/auth/guest").raise_for_status()
            self.assertEqual(other.get("/api/history").json()["items"], [])
            self.assertEqual(other.get("/api/history/" + scan["id"]).status_code, 404)
            self.assertEqual(other.delete("/api/history/" + scan["id"]).status_code, 404)

        self.client.post("/api/auth/logout").raise_for_status()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "email": "alice@example.com",
            "password": "wrong-password",
        }).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "email": "alice@example.com",
            "password": "correct-horse-battery-staple",
        }).status_code, 200)
        self.assertEqual(self.client.get("/api/dashboard").json()["total"], 1)

    def test_oauth_unconfigured_returns_503(self):
        providers = self.client.get("/api/auth/providers").json()
        self.assertIn("google", providers)
        self.assertIn("github", providers)
        if not providers["google"]:
            self.assertEqual(self.client.get("/api/auth/oauth/google").status_code, 503)

    def test_controlled_folder_repository_isolation_and_ecosystems(self):
        self.client.post("/api/auth/guest").raise_for_status()

        def live(payload):
            with self.client.stream("POST", "/api/live/folder", json=payload) as stream:
                self.assertEqual(stream.status_code, 200)
                events = [
                    json.loads(line[6:])
                    for line in stream.iter_lines()
                    if line.startswith("data: ")
                ]
            return next(ev["result"] for ev in events if "result" in ev)

        organized = live({
            "name": "organized-repo",
            "files": [
                {"path": "README.md", "size": 200},
                {"path": "LICENSE", "size": 100},
                {"path": ".gitignore", "size": 50},
                {"path": "src/main.py", "size": 300},
                {"path": "tests/test_main.py", "size": 120},
            ],
        })
        organized_report = organized["report"]
        organized_checks = {c["name"]: c for c in organized_report["inspection"]}
        self.assertEqual(organized["source"], "folder")
        self.assertEqual(organized_report["repository"], "organized-repo")
        self.assertEqual(organized_report["statistics"]["total_files"], 5)
        self.assertEqual(organized_checks["README"]["status"], "passed")
        self.assertEqual(organized_checks["Test candidates"]["status"], "passed")
        self.assertEqual(organized_checks["Ecosystem"]["evidence"], "Python")
        self.assertNotIn("DOC001", {fix["finding_code"] for fix in organized_report["fix_suggestions"]})
        organized_fix_codes = {fix["finding_code"] for fix in organized_report["fix_suggestions"]}
        self.assertIn("CFG001", organized_fix_codes)
        self.assertIn("CI001", organized_fix_codes)
        python_manifest_fix = next(
            fix for fix in organized_report["fix_suggestions"]
            if fix["finding_code"] == "CFG001"
        )
        self.assertEqual(python_manifest_fix["suggested_path"], "pyproject.toml")
        self.assertEqual(python_manifest_fix["evidence"], ["Python"])

        missing = live({
            "name": "missing-readme-repo",
            "files": [
                {"path": "src/main.cpp", "size": 300},
                {"path": "include/main.hpp", "size": 100},
                {"path": "empty.txt", "size": 0},
            ],
        })
        missing_report = missing["report"]
        missing_checks = {c["name"]: c for c in missing_report["inspection"]}
        self.assertEqual(missing_report["repository"], "missing-readme-repo")
        self.assertEqual(missing_report["statistics"]["total_files"], 3)
        self.assertEqual(missing_checks["README"]["status"], "failed")
        self.assertEqual(missing_checks["Ecosystem"]["evidence"], "C/C++")
        self.assertEqual(missing_report["empty_files"][0]["path"], "empty.txt")
        self.assertNotIn("package.json", missing_report["statistics"].keys())
        missing_fixes = missing_report["fix_suggestions"]
        missing_codes = {fix["finding_code"] for fix in missing_fixes}
        finding_codes = {fix["code"] for fix in missing_report["intelligence"]["findings"]}
        self.assertTrue(missing_codes.issubset(finding_codes))
        cpp_ignore = next(fix for fix in missing_fixes if fix["finding_code"] == "DOC003")
        self.assertIn("cmake-build-*", cpp_ignore["content"])
        self.assertNotIn("node_modules", cpp_ignore["content"])
        self.assertIn("CFG001", missing_codes)
        self.assertIn("CI001", missing_codes)
        config_fix = next(fix for fix in missing_fixes if fix["finding_code"] == "CFG001")
        self.assertEqual(config_fix["suggested_path"], "CMakeLists.txt")
        self.assertEqual(config_fix["evidence"], ["C++"])
        license_fix = next(fix for fix in missing_fixes if fix["finding_code"] == "DOC002")
        self.assertTrue(license_fix["requires_confirmation"])
        empty_fix = next(fix for fix in missing_fixes if fix["finding_code"] == "FILE001")
        self.assertEqual(empty_fix["evidence"], ["empty.txt"])
        self.assertIsNone(empty_fix["content"])

        python_only = live({
            "name": "python-only",
            "files": [
                {"path": "main.py", "size": 200},
                {"path": "requirements.txt", "size": 80},
            ],
        })
        python_checks = {c["name"]: c for c in python_only["report"]["inspection"]}
        self.assertEqual(python_checks["Ecosystem"]["evidence"], "Python")
        self.assertIn(python_checks["Dependency manifests"]["status"], {"passed", "unknown"})

        cpp_only = live({
            "name": "cpp-only",
            "files": [
                {"path": "CMakeLists.txt", "size": 100},
                {"path": "src/main.cpp", "size": 300},
            ],
        })
        cpp_checks = {c["name"]: c for c in cpp_only["report"]["inspection"]}
        self.assertEqual(cpp_checks["Ecosystem"]["evidence"], "C/C++")
        self.assertEqual(cpp_checks["Dependency manifests"]["status"], "passed")
        python_fixes = python_only["report"]["fix_suggestions"]
        self.assertTrue(all(fix["finding_code"] in {
            finding["code"] for finding in python_only["report"]["intelligence"]["findings"]
        } for fix in python_fixes))

        empty_response = self.client.post(
            "/api/live/folder",
            json={"name": "empty-folder", "files": []},
        )
        self.assertEqual(empty_response.status_code, 422)
        self.assertIn("no readable regular files", empty_response.json()["detail"])

        history = self.client.get("/api/history").json()["items"]
        ids = [item["id"] for item in history]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(history), 4)

    def test_live_folder_inspection_and_dashboard_timeline(self):
        self.client.post("/api/auth/guest").raise_for_status()

        first_payload = {
            "name": "my-service",
            "files": [
                {"path": "src/app.py", "size": 240},
                {"path": ".env", "size": 120},
            ],
        }
        with self.client.stream("POST", "/api/live/folder", json=first_payload) as stream:
            self.assertEqual(stream.status_code, 200)
            events = [
                json.loads(line[6:])
                for line in stream.iter_lines()
                if line.startswith("data: ")
            ]
        self.assertTrue(any("checks" in ev for ev in events))
        final = next(ev for ev in events if "result" in ev)["result"]
        self.assertEqual(final["source"], "folder")
        report = final["report"]
        self.assertEqual(report["repository"], "my-service")
        self.assertEqual(report["environment"]["git_status_unknown"], [".env"])
        checks = {c["name"]: c for c in report["inspection"]}
        self.assertEqual(checks["README"]["status"], "failed")
        self.assertEqual(checks["Ecosystem"]["evidence"], "Python")

        second_payload = {
            "name": "my-service",
            "files": [
                {"path": "README.md", "size": 512},
                {"path": "LICENSE", "size": 1024},
                {"path": ".gitignore", "size": 64},
                {"path": "requirements.txt", "size": 45},
                {"path": "tests/test_app.py", "size": 180},
                {"path": ".github/workflows/ci.yml", "size": 310},
            ],
        }
        with self.client.stream("POST", "/api/live/folder", json=second_payload) as stream:
            self.assertEqual(stream.status_code, 200)
            events2 = [
                json.loads(line[6:])
                for line in stream.iter_lines()
                if line.startswith("data: ")
            ]
        final2 = next(ev for ev in events2 if "result" in ev)["result"]
        checks2 = {c["name"]: c for c in final2["report"]["inspection"]}
        self.assertEqual(checks2["README"]["status"], "passed")
        self.assertEqual(checks2["Ecosystem"]["evidence"], "Python")
        self.assertEqual(checks2["CI workflows"]["status"], "passed")
        self.assertNotIn("CI001", {item["code"] for item in final2["report"]["intelligence"]["findings"]})

        dash = self.client.get("/api/dashboard").json()
        self.assertEqual(dash["total"], 2)
        self.assertEqual(len(dash["projects"]), 1)
        project = dash["projects"][0]
        self.assertEqual(project["score"], 100)
        self.assertEqual(project["previous_score"], final["report"]["intelligence"]["score"]["value"])
        self.assertEqual(len(project["history"]), 2)

    def test_folder_validation_rejects_traversal(self):
        self.client.post("/api/auth/guest").raise_for_status()
        bad = self.client.post("/api/live/folder", json={
            "name": "bad",
            "files": [{"path": "../secret.txt", "size": 10}],
        })
        self.assertEqual(bad.status_code, 422)
