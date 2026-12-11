import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import api
import scan_history
from checks import review
from github_scan import github_inventory
from intelligence import analyze
from inventory import collect


class ApiTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = patch.object(scan_history, "DB_PATH", Path(temp.name) / "history.sqlite3")
        db.start()
        self.addCleanup(db.stop)
        self.client = TestClient(api.app, base_url="http://127.0.0.1")
        self.client.headers.update({"X-RepoLens": "1"})
        self.client.post("/api/auth/guest").raise_for_status()
        self.addCleanup(self.client.close)

    def test_bundled_samples_and_score(self):
        samples = self.client.get("/api/samples").json()["samples"]
        self.assertEqual(samples, ["bad", "good", "messy"])
        for sample, documents in {"bad": 0, "good": 3, "messy": 1}.items():
            with self.subTest(sample=sample):
                response = self.client.post("/api/scan/sample", json={"sample": sample})
                self.assertEqual(response.status_code, 200)
                report = response.json()["report"]
                self.assertEqual(report["documentation"]["available"], documents)
                self.assertEqual(report["coverage"]["status"], "within_scope")
                score = report["intelligence"]["score"]
                self.assertEqual(score["value"], max(0, 100 - sum(d["points"] for d in score["deductions"])))
                if sample == "bad":
                    self.assertEqual(report["environment"]["git_status_unknown"], ["local/.env"])
                    self.assertEqual(report["environment"]["local_only"], [])

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "empty").mkdir()
            with patch.object(api, "SAMPLES_DIR", root):
                response = self.client.post("/api/scan/sample", json={"sample": "empty"})
        self.assertEqual(response.status_code, 200)
        report = response.json()["report"]
        self.assertEqual(report["statistics"]["total_files"], 0)
        self.assertEqual(report["intelligence"]["findings"][0]["code"], "REPO001")

    def test_invalid_missing_and_scan_failure(self):
        for payload in ({}, {"sample": "../bad"}, {"sample": ""}):
            self.assertEqual(self.client.post("/api/scan/sample", json=payload).status_code, 422)
        self.assertEqual(self.client.post("/api/scan/sample", json={"sample": "unknown"}).status_code, 404)
        with patch.object(api, "collect", side_effect=PermissionError("private path")):
            response = self.client.post("/api/scan/sample", json={"sample": "bad"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Repository could not be scanned"})

    def test_scan_and_report_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            sample = root / "limited"
            sample.mkdir()
            for index in range(6):
                (sample / f"{index}.txt").touch()
            with patch.multiple(api, SAMPLES_DIR=root, MAX_ENTRIES=4, LIST_LIMIT=2):
                report = self.client.post("/api/scan/sample", json={"sample": "limited"}).json()["report"]
        self.assertEqual(report["statistics"]["total_files"], 4)
        self.assertEqual(report["coverage"]["status"], "partial")
        self.assertTrue(report["coverage"]["entry_limit_reached"])
        self.assertEqual(report["intelligence"]["findings"][0]["code"], "SCAN001")
        self.assertEqual(len(report["empty_files"]), 2)
        self.assertEqual(report["omitted_items"]["empty_files"], 2)

    def test_cors_and_openapi(self):
        response = self.client.options("/api/scan/sample", headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:3000")
        responses = self.client.get("/openapi.json").json()["paths"]["/api/scan/sample"]["post"]["responses"]
        self.assertEqual(responses["200"]["content"]["application/json"]["schema"]["$ref"], "#/components/schemas/ScanResponse")

    def test_github_api_metadata_only(self):
        requests = []

        def upstream(request):
            requests.append(str(request.url))
            if request.url.path == "/repos/demo/project":
                return httpx.Response(200, json={"private": False, "default_branch": "main"})
            return httpx.Response(200, json={"truncated": True, "tree": [
                {"path": ".env.production", "mode": "100644", "type": "blob", "size": 13},
                {"path": "test_engine.py", "mode": "100644", "type": "blob", "size": 50},
            ]})

        client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(upstream))
        with patch("github_scan.httpx.Client", return_value=client):
            response = self.client.post("/api/scan/github", json={"owner": "demo", "repo": "project"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(requests, [
            "https://api.github.com/repos/demo/project",
            "https://api.github.com/repos/demo/project/git/trees/main?recursive=1",
        ])
        report = response.json()["report"]
        self.assertEqual(report["environment"]["committed_only"], [".env.production"])
        self.assertEqual(report["environment"]["committed_and_local"], [])
        self.assertTrue(report["coverage"]["source_truncated"])
        self.assertEqual(report["intelligence"]["findings"][0]["code"], "SEC001")

    def test_github_validation_and_upstream_failure(self):
        for payload in ({"owner": "https://other.com", "repo": "project"}, {"owner": "demo", "repo": ".."}):
            self.assertEqual(self.client.post("/api/scan/github", json=payload).status_code, 422)
        client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(lambda _: httpx.Response(429)))
        with patch("github_scan.httpx.Client", return_value=client):
            response = self.client.post("/api/scan/github", json={"owner": "demo", "repo": "project"})
        self.assertEqual(response.status_code, 503)

    def test_github_link_and_submodule_metadata(self):
        inventory, _ = github_inventory("project", {"truncated": False, "tree": [
            {"path": "link", "type": "blob", "mode": "120000", "size": 4},
            {"path": "submodule", "type": "commit", "mode": "160000"},
        ]}, 100)
        self.assertEqual(inventory.skipped_links, [PurePosixPath("link")])
        self.assertEqual(inventory.skipped_special, [PurePosixPath("submodule")])

    def test_test_candidates_exclude_readme_and_fixtures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "tests").mkdir()
            for name in ("README.md", "fixtures.py", "contest.py", "engine.test.jsx", "engine_test.go"):
                (root / "tests" / name).touch()
            result = analyze(review(collect(root), inspect_git=False))
        self.assertEqual(result["test_detection"]["paths"], ["tests/engine.test.jsx", "tests/engine_test.go"])
