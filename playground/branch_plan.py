"""Prepare a local branch review without changing the checkout or contacting GitHub."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import snapshot


def prepare(bundle, revision, repository, branch, base):
    files = snapshot.reviewed(bundle, revision)
    segment = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
    if not re.fullmatch(segment + "/" + segment, repository):
        raise ValueError("Expected owner/repository")
    if any(not re.fullmatch(segment, s) or ".." in s or s.endswith((".", ".lock"))
           for s in branch.split("/")):
        raise ValueError("Invalid branch")
    if not re.fullmatch("[a-f0-9]{40}", base):
        raise ValueError("Expected a full GitHub commit ID")
    env = dict(os.environ, GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")

    def git(*args, data=None):
        return subprocess.check_output(["git", *args], cwd=snapshot.ROOT, env=env, input=data).strip()

    if git("cat-file", "-t", base) != b"commit":
        raise ValueError("Expected a trusted base commit")
    with tempfile.TemporaryDirectory() as tmp:
        objects = Path(tmp) / "objects"
        objects.mkdir()
        original = git("rev-parse", "--path-format=absolute", "--git-path", "objects")
        alternates = [os.fsdecode(original)]
        if env.get("GIT_ALTERNATE_OBJECT_DIRECTORIES"):
            alternates.append(env["GIT_ALTERNATE_OBJECT_DIRECTORIES"])
        env.update(GIT_INDEX_FILE=str(Path(tmp) / "index"), GIT_OBJECT_DIRECTORY=str(objects),
                   GIT_ALTERNATE_OBJECT_DIRECTORIES=os.pathsep.join(alternates))
        git("read-tree", base)
        changes = {}
        for name, text in sorted(files.items()):
            path = "playground/modules/preview/" + name
            entry = git("ls-tree", base, "--", path).split()
            if entry[:2] != [b"100644", b"blob"]:
                raise ValueError(f"Missing or non-regular source at {path}")
            blob = git("hash-object", "-w", "--stdin", data=text.encode())
            if entry[2] == blob:
                continue
            if not name.startswith("services/"):
                raise ValueError(f"Template mismatch for {name}")
            changes[path] = text
            git("update-index", "--cacheinfo", "100644", blob.decode(), path)
        if not changes:
            raise ValueError("No changes against this base")
        tree = git("write-tree").decode()
    owner, repo = repository.split("/")
    return dict(owner=owner, repository=repo, branch=branch, base=base, tree=tree, files=changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--documents", type=Path)
    source.add_argument("--edge")
    for key in ("revision", "repository", "branch", "base"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--request", action="store_true",
                        help="Wrap the plan and revision for Platform Host branches:request")
    args = parser.parse_args()
    bundle = (json.loads(args.documents.read_bytes()) if args.documents
              else snapshot.pull(args.edge, args.revision))
    plan = prepare(bundle, args.revision, args.repository, args.branch, args.base)
    with open(args.output, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
        json.dump({"revision": args.revision, "plan": plan} if args.request else plan, out, indent=2)
    print(json.dumps({"revision": args.revision, **plan, "files": sorted(plan["files"])}))
