"""Build a reviewed GitHub commit with Codefly on a Kubernetes BuildKit builder."""
import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def output(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def verify_source(repository, branch, push_source=False, review=None, plan=None, published_commit=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", repository) or repository.split("/")[1] in (".", ".."):
        raise ValueError("Expected GitHub owner/repository")
    output("git", "check-ref-format", "refs/heads/" + branch)
    revision = output("git", "rev-parse", "HEAD")
    if output("git", "status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("Review and commit local edits first")
    url = "https://github.com/" + repository + ".git"
    ref = "refs/heads/" + branch
    if plan is not None and (push_source or review is None
                             or repository != plan["owner"] + "/" + plan["repository"]
                             or branch != plan["branch"]):
        raise ValueError("Expected a matching, already published branch")
    if published_commit is not None:
        if not plan or not re.fullmatch("[a-f0-9]{40}", published_commit):
            raise ValueError("Expected a reviewed Platform Host commit and matching branch plan")
        if output("git", "ls-remote", "--exit-code", url, ref) != published_commit + "\t" + ref:
            raise ValueError("GitHub branch differs from the Platform Host commit")
        # Fetch the exact commit without switching branches or writing a tracking ref.
        output("git", "fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules",
               url, published_commit)
        revision = published_commit
    if review is not None:
        from snapshot import reviewed
        bundle, digest = review
        for name, text in reviewed(bundle, digest).items():
            path = "playground/modules/preview/" + name
            committed = subprocess.check_output(["git", "--no-replace-objects", "show", revision + ":" + path], cwd=ROOT)
            if committed != text.encode():
                raise ValueError(f"Committed file differs from Documents: {name}")
    if plan is not None:
        lineage = output("git", "--no-replace-objects", "show", "-s", "--format=%T%n%P", revision)
        if lineage.splitlines() != [plan["tree"], plan["base"]]:
            raise ValueError("Git tree or parent differs from the reviewed branch plan")
    if push_source:
        if output("git", "ls-remote", "--heads", url, ref):
            raise ValueError("Choose a new branch or omit --push-source")
        # Empty expected value also prevents racing a concurrent branch creation.
        output("git", "push", "--no-follow-tags", "--force-with-lease=" + ref + ":",
               url, revision + ":" + ref)
    remote = output("git", "ls-remote", "--exit-code", url, ref)
    if remote != revision + "\t" + ref:
        raise ValueError("GitHub branch does not match the selected commit")
    return revision


def check_builder(builder, registry):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", builder):
        raise ValueError("Expected a named builder")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*[.][a-z0-9-]+(:[0-9]+)?(/[a-z0-9][a-z0-9._-]*)+", registry):
        raise ValueError("Expected a registry host and repository prefix")
    description = output("docker", "buildx", "inspect", builder)
    if not re.search(r"^Driver:\s+kubernetes\s*$", description, re.M):
        raise ValueError("Select a Kubernetes Buildx builder")


def build(workspace, service, builder, registry):
    command = ["codefly", "build", "service", "preview/" + service, "--env", "local",
               "--stand-alone", "--builder", builder, "--org", registry, "--push", "--rebuild"]
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Ambiguous build metadata")
        return fields

    with tempfile.TemporaryDirectory() as directory:
        metadata = Path(directory) / "image.json"
        subprocess.run([*command, "--metadata-file", str(metadata)], cwd=workspace, check=True)
        if not metadata.is_file() or metadata.is_symlink():
            raise ValueError(f"Missing build metadata for {service}")
        result = json.loads(metadata.read_bytes(), object_pairs_hook=unique_fields)
    expected = f"{registry}/preview/{service}"
    if not isinstance(result, dict) or set(result) != {"image", "digest"}:
        raise ValueError("Invalid build metadata")
    image, digest = result["image"], result["digest"]
    if not isinstance(image, str) or not re.fullmatch(re.escape(expected) + r":[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}", image):
        raise ValueError(f"Unexpected image for {service}")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError(f"Invalid digest for {service}")
    return f"{expected}@{digest}"


def publish(workspace, builder, registry):
    subprocess.run(["make", "prepare"], cwd=workspace, check=True)
    return {name: build(workspace, name, builder, registry) for name in ("backend", "shortlist", "web")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository")
    parser.add_argument("--branch")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--documents", type=Path, help="Reviewed Documents export")
    inputs.add_argument("--edge", help="Read the reviewed revision directly from the local Robin edge")
    parser.add_argument("--published-commit", help="Build the exact commit returned by Platform Host")
    parser.add_argument("--review-base", help="Require the exact reviewed tree and sole parent on GitHub")
    parser.add_argument("--tree", help="Trusted template Git tree for a local rehearsal")
    parser.add_argument("--revision", help="Reviewed Documents digest")
    for key in ("builder", "registry", "receipt"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--push-source", action="store_true",
                        help="Publish the entire committed repository history to a new GitHub branch")
    args = parser.parse_args()
    if Path(args.receipt).exists():
        parser.error("Choose a new receipt path")
    if (args.documents is not None or args.edge is not None) != bool(args.revision):
        parser.error("Supply --documents or --edge together with --revision")
    local = bool(args.tree)
    if local:
        if not args.revision or args.repository or args.branch or args.push_source:
            parser.error("Local rehearsal requires a reviewed revision and --tree alone with build flags")
    elif not args.repository or not args.branch:
        parser.error("GitHub publication requires --repository and --branch")
    review = None
    if args.revision:
        from snapshot import pull
        bundle = pull(args.edge, args.revision) if args.edge is not None else json.loads(args.documents.read_bytes())
        review = (bundle, args.revision)
    plan = None
    if args.review_base is not None:
        if local or args.push_source or not review:
            parser.error("--review-base requires reviewed Documents and a published branch")
        from branch_plan import prepare
        plan = prepare(bundle, args.revision, args.repository, args.branch, args.review_base)
    if args.published_commit is not None and not plan:
        parser.error("--published-commit requires --review-base")
    check_builder(args.builder, args.registry)
    with tempfile.TemporaryDirectory() as directory:
        if local:
            from snapshot import materialize
            root = Path(directory) / "source"
            materialize(bundle, args.revision, args.tree, root)
            source = {"mode": "rehearsal", "tree": args.tree, "documents": args.revision}
        else:
            revision = verify_source(args.repository, args.branch, args.push_source, review, plan, args.published_commit)
            from snapshot import export_tree
            root = Path(directory) / "source"
            export_tree(ROOT, revision, root)
            source = {"repository": args.repository, "revision": revision}
            if plan:
                source.update(base=plan["base"], tree=plan["tree"], branch=plan["branch"])
            if review:
                source["documents"] = args.revision
        images = publish(root / "playground", args.builder, args.registry)
    with open(args.receipt, "x", encoding="utf-8") as receipt:
        json.dump({**source, "images": images},
                  receipt, indent=2)
        receipt.write("\n")


if __name__ == "__main__":
    main()
