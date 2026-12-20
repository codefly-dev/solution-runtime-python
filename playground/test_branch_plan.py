import subprocess
import unittest

import branch_plan
import snapshot
import test_snapshot


class BranchTests(unittest.TestCase):
    def setUp(self):
        fixture = test_snapshot.SnapshotTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.bundle, self.revision = fixture.bundle, fixture.revision
        self.base = self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                             "commit-tree", fixture.tree, "-m", "base")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=snapshot.ROOT, text=True).strip()

    def plan(self, **kwargs):
        return branch_plan.prepare(self.bundle, self.revision, "org/repo",
                                   kwargs.get("branch", "review/demo"), kwargs.get("base", self.base))

    def test_tree_matches_independent_checkout(self):
        before = self.git("write-tree")
        plan = self.plan()
        self.assertEqual(self.git("write-tree"), before)
        self.assertEqual(len(plan["files"]), 4)
        for path, text in plan["files"].items():
            file = snapshot.ROOT / path
            self.assertEqual(file.read_text(), "base")
            file.write_text(text)
        self.git("add", "playground")
        self.assertEqual(plan["tree"], self.git("write-tree"))

    def test_bad_targets_and_content(self):
        for options in [dict(branch="../main"), dict(base="HEAD"), dict(base=self.git("write-tree"))]:
            with self.assertRaises(ValueError):
                self.plan(**options)
        self.bundle["Files"]["solution.codefly.yaml"] = "changed"
        with self.assertRaises(ValueError):
            self.plan()

    def test_nested_object_directory(self):
        import os
        import tempfile
        from unittest.mock import patch
        expected = self.plan()
        original = self.git("rev-parse", "--path-format=absolute", "--git-path", "objects")
        with tempfile.TemporaryDirectory() as objects, patch.dict(os.environ, {
                "GIT_OBJECT_DIRECTORY": objects, "GIT_ALTERNATE_OBJECT_DIRECTORIES": original}):
            self.assertEqual(self.plan(), expected)

    def test_publish_checks_entire_tree_and_single_parent(self):
        from unittest.mock import patch
        import publish

        plan = self.plan()
        for path, text in plan["files"].items():
            (snapshot.ROOT / path).write_text(text)
        (snapshot.ROOT / ".env").unlink()
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "root")
        head = self.git("rev-parse", "HEAD")
        with patch.object(publish, "ROOT", snapshot.ROOT):
            def check():
                return publish.verify_source("org/repo", "review/demo",
                                             review=(self.bundle, self.revision), plan=plan)

            with self.assertRaisesRegex(ValueError, "parent"):
                check()
            self.git("update-ref", "HEAD", self.base, head)
            self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                     "commit", "-qm", "review")
            revision = self.git("rev-parse", "HEAD")
            real = publish.output

            def remote(*cmd):
                if cmd[1] == "ls-remote":
                    return revision + "\trefs/heads/review/demo"
                return real(*cmd)

            with patch.object(publish, "output", side_effect=remote):
                self.assertEqual(check(), revision)
                (snapshot.ROOT / "unreviewed").write_text("extra")
                self.git("add", ".")
                self.git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                         "commit", "--amend", "-qm", "extra")
                with self.assertRaisesRegex(ValueError, "tree"):
                    check()

    def test_host_commit_builds_from_remote_without_switching_branches(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import publish

        plan = self.plan()
        (snapshot.ROOT / ".env").unlink()
        self.git("update-ref", "HEAD", self.base)
        with tempfile.TemporaryDirectory() as directory:
            remote = Path(directory) / "review.git"
            self.git("init", "-q", "--bare", str(remote))
            self.git("push", str(remote), "HEAD:refs/heads/main")

            def git(*args, data=None):
                return subprocess.check_output(["git", "-c", "user.name=Reviewer", "-c",
                    "user.email=test@example.invalid", *args], cwd=remote, input=data, text=True).strip()

            git("read-tree", self.base)
            for path, text in plan["files"].items():
                blob = git("hash-object", "-w", "--stdin", data=text)
                git("update-index", "--cacheinfo", "100644", blob, path)
            commit = git("commit-tree", git("write-tree"), "-p", self.base, "-m", "approved")
            ref = "refs/heads/review/demo"
            git("update-ref", ref, commit)
            settings = {"GIT_ALLOW_PROTOCOL": "file", "GIT_CONFIG_COUNT": "1",
                        "GIT_CONFIG_KEY_0": f"url.{remote.as_uri()}.insteadOf",
                        "GIT_CONFIG_VALUE_0": "https://github.com/org/repo.git"}
            with patch.dict(os.environ, settings), patch.object(publish, "ROOT", snapshot.ROOT):
                def verify(commit_id):
                    return publish.verify_source("org/repo", "review/demo",
                        review=(self.bundle, self.revision), plan=plan, published_commit=commit_id)

                self.assertEqual(verify(commit), commit)
                self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
                self.assertEqual(self.git("status", "--porcelain"), "")
                git("update-ref", ref, self.base)
                with self.assertRaisesRegex(ValueError, "branch"):
                    verify(commit)
                with self.assertRaises(ValueError):
                    verify("HEAD")

    def test_private_host_request_contains_exact_review(self):
        import json
        import runpy
        from unittest.mock import patch

        source = snapshot.ROOT.parent / "documents.json"
        target = snapshot.ROOT.parent / "request.json"
        source.write_text(json.dumps(self.bundle))
        with patch("sys.argv", ["branch_plan.py", "--documents", str(source), "--revision", self.revision,
                               "--repository", "org/repo", "--branch", "review/demo", "--base", self.base,
                               "--request", "--output", str(target)]):
            runpy.run_module("branch_plan", run_name="__main__")
        self.assertEqual(json.loads(target.read_bytes()), {"revision": self.revision, "plan": self.plan()})
        self.assertEqual(target.stat().st_mode & 0o077, 0)
