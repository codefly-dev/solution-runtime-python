"""Check the publication boundary without cloud credentials or a cluster."""
import importlib.util
import io
import json
import os
import tempfile
from pathlib import Path
import subprocess
import unittest
from unittest.mock import MagicMock, patch

import publish
import smoke_images


class PublishTests(unittest.TestCase):
    def test_transport_uses_referenced_config_and_rejects_overrides(self):
        key = "CODEFLY__WORKSPACE_CONFIGURATION__AUTHORITY__ENDPOINT"
        container = {"envFrom": [{"configMapRef": {"name": "backend"}}]}
        configs = [{"kind": "ConfigMap", "metadata": {"name": name},
                    "data": {key: "https://" + name}} for name in ("other", "backend")]
        self.assertEqual(smoke_images.authority_transport(container, configs), ("https://backend", None))
        with self.assertRaises(ValueError):
            smoke_images.authority_transport(container, configs[:1])
        container["env"] = [{"name": key, "value": "other"}]
        with self.assertRaises(ValueError):
            smoke_images.authority_transport(container, configs)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "requires SDK extra")
    def test_rendered_images_must_match_receipt(self):
        images = {name: f"registry/org/preview/{name}@sha256:{'a' * 64}"
                  for name in smoke_images.CHECKS}

        def render(command, **kwargs):
            name = Path(command[-1]).parents[1].name
            containers = [{"image": images[name]}]
            return json.dumps({"kind": "Deployment", "metadata": {"name": name},
                               "spec": {"template": {"spec": {"containers": containers}}}})

        with tempfile.TemporaryDirectory() as directory, patch("subprocess.check_output", side_effect=render):
            root = Path(directory)
            receipt = root / "receipt.json"
            receipt.write_text(json.dumps({"images": images}))
            self.assertEqual(smoke_images.release_images(receipt, root), images)
            images["web"] = images["web"].replace("a" * 64, "b" * 64)
            with self.assertRaisesRegex(ValueError, "differ"):
                smoke_images.release_images(receipt, root)

    def test_source_must_be_clean_and_published_at_exact_revision(self):
        sha = "a" * 40
        remote = sha + "\trefs/heads/topic"
        with patch("publish.output", side_effect=["", sha, "", remote]):
            self.assertEqual(publish.verify_source("example/repo", "topic"), sha)
        for wrong, state in [("other", ""), (remote, " M playground/page.tsx")]:
            with patch("publish.output", side_effect=["", sha, state, wrong]):
                with self.assertRaises(ValueError):
                    publish.verify_source("example/repo", "topic")

    def test_explicit_push_only_creates_new_ref_and_checks_result(self):
        sha = "a" * 40
        ref = "refs/heads/topic"
        for state, existing, result in [(" M page.tsx", "", ""), ("", "existing", ""), ("", "", "wrong")]:
            with patch("publish.output", side_effect=["", sha, state, existing, "", result]) as run:
                with self.assertRaises(ValueError):
                    publish.verify_source("example/repo", "topic", True)
                self.assertEqual(any(c.args[1] == "push" for c in run.call_args_list), bool(result))
        with patch("publish.output", side_effect=["", sha, "", "", "", sha + "\t" + ref]) as run:
            self.assertEqual(publish.verify_source("example/repo", "topic", True), sha)
            run.assert_any_call("git", "push", "--no-follow-tags", "--force-with-lease=" + ref + ":",
                                "https://github.com/example/repo.git", sha + ":" + ref)

    def test_git_round_trip_to_an_isolated_local_remote(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkout, remote = root / "checkout", root / "remote.git"
            settings = {
                "GIT_ALLOW_PROTOCOL": "file",
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": f"url.{remote.as_uri()}.insteadOf",
                "GIT_CONFIG_VALUE_0": "https://github.com/example/repo.git",
            }
            with patch.dict(os.environ, settings), patch.object(publish, "ROOT", checkout):
                subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
                subprocess.run(["git", "init", "-q", checkout], check=True)
                source = checkout / "service.py"
                source.write_text("sample = True")
                publish.output("git", "add", "service.py")
                publish.output("git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                               "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
                sha = publish.verify_source("example/repo", "demo", True)
                self.assertEqual(publish.verify_source("example/repo", "demo"), sha)
                with self.assertRaisesRegex(ValueError, "new branch"):
                    publish.verify_source("example/repo", "demo", True)
                source.write_text("sample = False")
                with self.assertRaisesRegex(ValueError, "commit local"):
                    publish.verify_source("example/repo", "other", True)
                self.assertEqual(publish.output("git", "ls-remote", "--heads", remote),
                                 sha + "\trefs/heads/demo")

    def test_requires_named_kubernetes_builder_and_registry(self):
        with patch("publish.output", return_value="Driver: kubernetes\n"):
            publish.check_builder("fixture", "registry.test:5000/project")
            for invalid in ("", "org", "https://registry.test/project", "registry.test/../project"):
                with self.assertRaises(ValueError):
                    publish.check_builder("fixture", invalid)
        with patch("publish.output", return_value="Driver: docker-container"):
            with self.assertRaises(ValueError):
                publish.check_builder("fixture", "registry.test/project")

    def test_requires_success_and_digest(self):
        digest = "sha256:" + "1" * 64
        line = "Image digest " + digest
        for code, result in [(1, line), (0, "no digest"), (0, line)]:
            proc = MagicMock(stdout=io.StringIO(result))
            proc.wait.return_value = code
            with patch("subprocess.Popen") as popen:
                popen.return_value.__enter__.return_value = proc
                args = (".", "web", "fixture", "registry.test/project")
                if code or result != line:
                    with self.assertRaises((subprocess.CalledProcessError, ValueError)):
                        publish.build(*args)
                else:
                    self.assertEqual(publish.build(*args), "registry.test/project/preview/web@" + digest)

    def test_all_three_images_are_required(self):
        with patch("subprocess.run"), patch("publish.build", side_effect=["a", "b", "c"]) as build:
            self.assertEqual(publish.publish(".", "fixture", "registry.test/project"),
                             {"backend": "a", "shortlist": "b", "web": "c"})
            self.assertEqual([c.args[1] for c in build.call_args_list], ["backend", "shortlist", "web"])

    def test_a_failed_backend_stops_the_release(self):
        with patch("subprocess.run"), patch("publish.build", side_effect=ValueError) as build:
            with self.assertRaises(ValueError):
                publish.publish(".", "fixture", "registry.test/project")
            build.assert_called_once_with(".", "backend", "fixture", "registry.test/project")
