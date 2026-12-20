"""Exercise real Git tree exports, including fail-closed revision checks."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import snapshot


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.dest = root / "result"
        self.module = Path("playground/modules/preview")
        repo = root / "trusted"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        self.enterContext(patch.object(snapshot, "ROOT", repo))
        files = {}
        pins = {}
        for path in sorted(snapshot.FILES):
            target = repo / self.module / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("base")
            files[path] = "reviewed" if path.startswith("services/") else "base"
            pins[path] = {"Entry": path, "Version": "1",
                          "Content": list(hashlib.sha256(files[path].encode()).digest())}
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        self.tree = subprocess.check_output(["git", "write-tree"], cwd=repo, text=True).strip()
        (repo / ".env").write_text("excluded")
        self.bundle = {"Tenant": "t", "Module": "preview", "Pins": pins, "Files": files}
        self.pin()

    def pin(self):
        raw = json.dumps(["t", "preview", self.bundle["Pins"]], separators=(",", ":"))
        self.revision = self.bundle["Revision"] = hashlib.sha256(raw.encode()).hexdigest()

    def export(self):
        snapshot.materialize(self.bundle, self.revision, self.tree, self.dest)

    def test_clean_restore_and_no_overwrite(self):
        self.export()
        for path, content in self.bundle["Files"].items():
            self.assertEqual((self.dest / self.module / path).read_text(), content)
        self.assertFalse((self.dest / ".env").exists())
        with self.assertRaises(FileExistsError):
            self.export()

    def test_pull_rechecks_editor_digest_before_any_build(self):
        import publish
        with patch("subprocess.check_output", return_value=json.dumps(self.bundle).encode()) as command:
            self.assertEqual(snapshot.pull("local", self.revision), self.bundle)
            command.assert_called_once_with(["solution-source", "-edge", "local", "-pull",
                                             "preview", "-revision", self.revision], timeout=75)
            with patch("sys.argv", ["publish.py", "--edge", "local", "--revision", "0"*64,
                       "--tree", self.tree, "--builder", "test", "--registry", "example.test/org",
                       "--receipt", str(self.dest)]), patch.object(publish, "check_builder") as builder:
                with self.assertRaises(ValueError):
                    publish.main()
                builder.assert_not_called()

    def test_changed_version_and_tampered_content(self):
        path = "services/shortlist/code/src/service.py"
        self.bundle["Pins"][path]["Version"] = "2"
        with self.assertRaisesRegex(ValueError, "versions"):
            self.export()
        self.pin()
        self.bundle["Files"][path] += "!"
        with self.assertRaisesRegex(ValueError, "content"):
            self.export()
        self.assertFalse(self.dest.exists())

    def test_unselected_path(self):
        self.bundle["Files"]["../outside"] = "untrusted"
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.dest.exists())

    def test_manifest_drift_fails_even_if_pinned(self):
        path = "solution.codefly.yaml"
        self.bundle["Files"][path] = "changed"
        self.bundle["Pins"][path]["Content"] = list(hashlib.sha256(b"changed").digest())
        self.pin()
        with self.assertRaisesRegex(ValueError, "Template mismatch"):
            self.export()
        self.assertFalse(self.dest.exists())

    def test_github_gate_refuses_changed_source_before_push(self):
        import publish
        with patch.object(publish, "ROOT", snapshot.ROOT):
            publish.output("git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                           "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
            (snapshot.ROOT / ".env").unlink()
            with patch.dict("os.environ", {"GIT_ALLOW_PROTOCOL": "file"}):
                with self.assertRaisesRegex(ValueError, "Committed file differs"):
                    publish.verify_source("example/repo", "demo", True, (self.bundle, self.revision))

    def test_template_preserves_raw_blobs_and_rejects_symlinks(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=snapshot.ROOT, text=True).strip()

        script = snapshot.ROOT / "build.sh"
        script.write_bytes(b"#!/bin/sh\necho hello\n")
        script.chmod(0o755)
        git("add", "build.sh")
        self.tree = git("write-tree")
        git("config", "core.autocrlf", "true")
        self.export()
        restored = self.dest / "build.sh"
        self.assertEqual(restored.read_bytes(), script.read_bytes())
        self.assertTrue(restored.stat().st_mode & 0o100)
        (snapshot.ROOT / "link").symlink_to("build.sh")
        git("add", "link")
        self.tree = git("write-tree")
        self.dest = self.dest.parent / "unsafe"
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.dest.exists())
