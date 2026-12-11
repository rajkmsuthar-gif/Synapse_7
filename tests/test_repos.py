import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from checks import ONE_MIB, review
from git_files import committed_env
from inventory import collect
from render import group, report_text


SCRIPT = Path(__file__).resolve().parents[1] / "repocheck.py"


class FolderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = (Path(self.temp.name) / "first review").resolve()
        self.root.mkdir()

    def put(self, relative, data=b"notes"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def results(self):
        return review(collect(self.root))

    def test_readme_variants(self):
        self.put("Readme.rst")
        self.assertEqual(self.results().root_checks.readme, Path("Readme.rst"))

    def test_nested_readme_does_not_count(self):
        self.put("docs/README.md")
        self.assertIsNone(self.results().root_checks.readme)

    def test_empty_file_is_listed(self):
        self.put("empty.txt", b"")
        self.assertEqual(self.results().size_checks.empty[0].relative, Path("empty.txt"))

    def test_strict_size_cutoff(self):
        self.put("docs/equal.bin", b"x" * ONE_MIB)
        self.put("docs/over.bin", b"x" * (ONE_MIB + 1))
        self.assertEqual(
            [item.relative for item in self.results().size_checks.over_limit],
            [Path("docs/over.bin")],
        )

    def test_env_in_archive(self):
        self.put("local/.env", b"REPORT_PORT=8184")
        findings = self.results()
        self.assertEqual(findings.env_checks.unverified, [Path("local/.env")])
        self.assertNotIn("REPORT_PORT", report_text(findings))

    def test_git_head_is_used_when_available(self):
        self.put(".env")
        if shutil.which("git") is None:
            self.assertFalse(committed_env(self.root).available)
            return
        for args in (
            ["init", "-q"],
            ["add", ".env"],
            ["-c", "user.name=Neel", "-c", "user.email=neel@example.invalid",
             "commit", "-qm", "start"],
        ):
            subprocess.run(["git", "-C", os.fspath(self.root), *args], check=True)
        self.assertEqual(committed_env(self.root).env_paths, (Path(".env"),))

    def test_list_modes(self):
        numbers = list(range(12))
        self.assertIn("and 2 more", group("Items", numbers, str, False)[-1])
        self.assertEqual(group("Items", numbers, str, True)[-1], "    11")

    def test_scan_from_another_folder(self):
        self.put("README.md")
        proc = subprocess.run(
            [sys.executable, os.fspath(SCRIPT), os.fspath(self.root)],
            cwd=self.root.parent,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Repo health for first review", proc.stdout)

    @unittest.skip("I need a machine where I can create the link first")
    def test_link_back_into_same_project(self):
        self.put("archive/record.txt")
        (self.root / "again").symlink_to("archive", target_is_directory=True)
        self.assertEqual(len(collect(self.root).files), 1)


if __name__ == "__main__":
    unittest.main()
