"""Exercise source cleanup on disposable directories and Git repositories."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/windows/cleanup_project.py"
spec = importlib.util.spec_from_file_location("reviewed_cleanup", SCRIPT)
cleanup_script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cleanup_script)


class ProjectCleanupTests(TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "project"
        self.root.mkdir()
        for relative in ("manage.py", "config/settings.py", "core/templates/core/base_app.html", "records/views/requests.py"):
            self.write(relative, "active source\n")
        hashes = {}
        for relative in cleanup_script.ALLOWED_FILES:
            contents = f"legacy source {relative}\n"
            self.write(relative, contents)
            hashes[relative] = hashlib.sha256(contents.encode()).hexdigest()
        self.write("scripts/windows/cleanup_manifest.json", json.dumps({"version": 1, "files": hashes}))
        self.write(".gitignore", "venv/\n")
        (self.root / "System-Inventory-").mkdir()

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def run_cleanup(self, **options):
        return cleanup_script.cleanup(self.root, skip_static=True, **options)

    def test_preview_does_not_modify_any_files(self):
        result = self.run_cleanup()
        self.assertEqual(len(result["would_remove"]), 14)
        self.assertFalse((self.root / "cleanup_backups").exists())
        self.assertEqual((self.root / ".gitignore").read_text(), "venv/\n")
        self.assertTrue(all((self.root / p).exists() for p in cleanup_script.ALLOWED_FILES))

    def test_matching_obsolete_files_are_backed_up_and_removed(self):
        old = {p: (self.root / p).read_bytes() for p in cleanup_script.ALLOWED_FILES}
        result = self.run_cleanup(apply=True)
        self.assertEqual(len(result["removed"]), 14)
        for relative, data in old.items():
            self.assertFalse((self.root / relative).exists())
            self.assertEqual((Path(result["backup"]) / relative).read_bytes(), data)
        self.assertTrue((self.root / "core/templates/core/base_app.html").exists())
        self.assertFalse((self.root / "static").exists())

    def test_locally_changed_candidates_are_kept(self):
        relative = cleanup_script.ALLOWED_FILES[0]
        self.write(relative, "new local customization")
        result = self.run_cleanup(apply=True)
        self.assertEqual(result["modified"], [relative])
        self.assertEqual((self.root / relative).read_text(), "new local customization")
        self.assertEqual(len(result["removed"]), 13)

    def test_windows_newlines_do_not_look_like_a_customization(self):
        relative = cleanup_script.ALLOWED_FILES[0]
        path = self.root / relative
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        result = self.run_cleanup(apply=True)
        self.assertIn(relative, result["removed"])

    def test_media_environment_and_migration_sources_are_preserved(self):
        protected = ["media/upload.pdf", "venv/__pycache__/runtime.pyc", ".venv/__pycache__/runtime.pyc", ".env", "db.sqlite3", "records/migrations/0001_initial.py", "backups/old.txt"]
        for path in protected:
            self.write(path, "keep this")
        self.write("records/__pycache__/old.pyc", "cache")
        self.write("records/migrations/__pycache__/old.pyc", "cache")
        result = self.run_cleanup(apply=True)
        self.assertEqual(result["cache_directories"], 2)
        self.assertTrue(all((self.root / p).read_text() == "keep this" for p in protected))
        self.assertFalse((self.root / "records/__pycache__").exists())

    def test_linked_candidate_does_not_touch_an_external_file(self):
        relative = cleanup_script.ALLOWED_FILES[0]
        candidate = self.root / relative
        external = Path(self.directory.name) / "outside.txt"
        external.write_bytes(candidate.read_bytes())
        candidate.unlink()
        try:
            candidate.symlink_to(external)
        except OSError:
            self.skipTest("File symlinks are unavailable")
        original = external.read_bytes()
        result = self.run_cleanup(apply=True)
        self.assertIn(relative, result["unsafe"])
        self.assertEqual(external.read_bytes(), original)
        self.assertTrue(candidate.is_symlink())

    def test_linked_cache_contents_are_not_deleted(self):
        external = Path(self.directory.name) / "outside.txt"
        external.write_text("keep")
        cache = self.root / "records/__pycache__"
        cache.mkdir()
        try:
            (cache / "link.pyc").symlink_to(external)
        except OSError:
            self.skipTest("File symlinks are unavailable")
        self.run_cleanup(apply=True)
        self.assertEqual(external.read_text(), "keep")
        self.assertTrue(cache.exists())

    def test_missing_canonical_shell_stops_before_deleting_the_bridge(self):
        (self.root / "core/templates/core/base_app.html").unlink()
        with self.assertRaisesRegex(RuntimeError, "Missing or linked project file"):
            self.run_cleanup(apply=True)
        self.assertTrue((self.root / "templates/core/base_app.html").exists())

    def test_a_manifest_cannot_expand_the_deletion_list(self):
        path = self.root / "scripts/windows/cleanup_manifest.json"
        contents = json.loads(path.read_text())
        contents["files"][".env"] = "unreviewed"
        path.write_text(json.dumps(contents))
        with self.assertRaisesRegex(RuntimeError, "reviewed file list"):
            self.run_cleanup(apply=True)
        self.assertTrue((self.root / cleanup_script.ALLOWED_FILES[0]).exists())

    def test_cleanup_can_be_run_again(self):
        self.run_cleanup(apply=True)
        result = self.run_cleanup(apply=True)
        self.assertEqual(result["removed"], [])
        self.assertEqual(result["modified"], [])
        self.assertEqual((self.root / ".gitignore").read_text().count("/staticfiles/"), 1)

    def test_nonempty_reviewed_folders_are_retained(self):
        self.write("System-Inventory-/keep.txt", "keep")
        self.write("static/other-asset.css", "keep")
        self.run_cleanup(apply=True)
        self.assertTrue((self.root / "System-Inventory-/keep.txt").exists())
        self.assertTrue((self.root / "static/other-asset.css").exists())

    def test_git_cleanup_keeps_generated_files_and_unrelated_edits_on_disk(self):
        if not shutil.which("git"):
            self.skipTest("Git is unavailable")
        def command(*args):
            return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout
        self.write("staticfiles/core/app.css", "old generated CSS")
        self.write("unrelated.txt", "original")
        command("init", "-q")
        command("-c", "user.name=Cleanup Test", "-c", "user.email=test@example.invalid", "add", "-A")
        command("-c", "user.name=Cleanup Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "Fixture")
        self.write("staticfiles/core/app.css", "new generated CSS")
        command("add", "staticfiles/")
        self.write("unrelated.txt", "unrelated local change")
        result = self.run_cleanup(apply=True)
        self.assertEqual(result["untracked_static"], 1)
        self.assertEqual(command("ls-files", "--", "staticfiles/"), "")
        self.assertEqual((self.root / "staticfiles/core/app.css").read_text(), "new generated CSS")
        self.assertEqual((self.root / "unrelated.txt").read_text(), "unrelated local change")
        staged = set(command("diff", "--cached", "--name-only").splitlines())
        self.assertNotIn("unrelated.txt", staged)
        self.assertIn("records/templates/records/activation_list.html", staged)
        self.assertIn("staticfiles/core/app.css", staged)
