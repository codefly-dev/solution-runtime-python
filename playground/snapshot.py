"""Materialize the reviewed Shortlist sources in a fresh, trusted Git template."""
import argparse
import os
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "solution.codefly.yaml", "module.codefly.yaml", "module.contract.codefly.yaml",
    "services/backend/code/src/plugins/shortlist.py",
    "services/shortlist/code/src/service.py",
    "services/web/code/src/app/page.tsx", "services/web/code/src/app/globals.css",
}


def pull(edge, revision):
    """Use the Playground's local fixture client. No browser cookie or source file is needed."""
    if not re.fullmatch("[a-f0-9]{64}", revision):
        raise ValueError("Expected the exact editor revision")
    raw = subprocess.check_output(["solution-source", "-edge", edge, "-pull", "preview",
                                   "-revision", revision], timeout=75)
    bundle = json.loads(raw)
    reviewed(bundle, revision)
    return bundle


def reviewed(bundle, revision):
    pins = bundle["Pins"]
    files = bundle["Files"]
    if (bundle["Module"] != "preview" or set(files) != FILES or set(pins) != FILES
            or bundle["Revision"] != revision):
        raise ValueError("Wrong module, file selection or revision")
    # Match solution-source's Go JSON encoding of the ordered revision input.
    ordered = {}
    for path in sorted(FILES):
        pin = pins[path]
        data = files[path].encode()
        if len(data) > 120000 or b"\0" in data or list(hashlib.sha256(data).digest()) != pin["Content"]:
            raise ValueError(f"Invalid source content for {path}")
        ordered[path] = {key: pin[key] for key in ("Entry", "Version", "Content")}
    payload = json.dumps([bundle["Tenant"], "preview", ordered], separators=(",", ":"), ensure_ascii=False)
    if hashlib.sha256(payload.encode()).hexdigest() != revision:
        raise ValueError("Document versions changed")
    return files


def export_tree(repository, revision, destination):
    """Read raw objects so Git attributes and checkout settings cannot rewrite reviewed bytes."""
    git = ["git", "--no-replace-objects"]
    entries = subprocess.check_output([*git, "ls-tree", "-rz", "--full-tree", revision], cwd=repository)
    destination.mkdir()
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        info, name = entry.split(b"\t", 1)
        mode, kind, oid = info.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError("Template must contain only regular files and directories")
        if any(part in (b"", b".", b"..", b".git") for part in name.lower().split(b"/")):
            raise ValueError("Invalid template path")
        path = destination / os.fsdecode(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            subprocess.run([*git, "cat-file", "blob", oid], cwd=repository, stdout=output, check=True)
        path.chmod(int(mode, 8) & 0o777)


def materialize(bundle, revision, tree, destination):
    files = reviewed(bundle, revision)
    if not re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", tree):
        raise ValueError("Provide a full trusted Git tree ID")
    if subprocess.check_output(["git", "--no-replace-objects", "cat-file", "-t", tree], cwd=ROOT).strip() != b"tree":
        raise ValueError("Expected a Git tree")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        source = Path(tmp) / "source"
        export_tree(ROOT, tree, source)
        module = source / "playground/modules/preview"
        for name, text in files.items():
            target = module / name
            # Configuration and policy are reviewed in Git, never changed via the editor.
            if not target.is_file() or (not name.startswith("services/") and target.read_bytes() != text.encode()):
                raise ValueError(f"Template mismatch for {name}")
            target.write_bytes(text.encode())
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        source.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--documents", type=Path)
    source.add_argument("--edge", help="Local Robin edge for a direct reviewed Documents pull")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--tree", required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    bundle = pull(args.edge, args.revision) if args.edge else json.loads(args.documents.read_bytes())
    materialize(bundle, args.revision, args.tree, args.destination)
    print(json.dumps({"tree": args.tree, "documents": args.revision, "project": str(args.destination)}))
