"""Check trusted, locally pulled release images without network or credentials."""
import argparse
import json
from pathlib import Path
import re
import subprocess

CHECKS = {
    "shortlist": ["python", "-c", """
import asyncio
from src.service import Shortlist, ListCandidatesRequest
response = asyncio.run(Shortlist().list_candidates(ListCandidatesRequest(role='Engineering', minimum=4), None))
assert response.total == 6 and [c.name for c in response.items] == ['Drew Rivera']
"""],
    "backend": ["python", "-c", """
from src.plugins.shortlist import candidates
response = candidates(role='Engineering', minimum=4)
assert response['total'] == 6 and [c['name'] for c in response['items']] == ['Drew Rivera']
"""],
    "web": ["node", "-e", """
const fs = require('node:fs');
const root = '.next/static';
const assets = fs.readdirSync(root, {recursive:true}).filter(p=>p.endsWith('.js'))
  .map(p=>fs.readFileSync(root+'/'+p,'utf8'));
for (const text of ['Candidate shortlist','/preview.v1.ShortlistService/ListCandidates'])
  if (!assets.some(js=>js.includes(text))) throw Error('Missing '+text);
"""],
}


def authority_transport(container, docs):
    """Resolve the two transport settings from the rendered service ConfigMap."""
    prefix = "CODEFLY__WORKSPACE_CONFIGURATION__"
    endpoint = prefix + "AUTHORITY__ENDPOINT"
    mesh = prefix + "INTERNAL_TRANSPORT__MESH_PROTECTED"
    sources = container.get("envFrom", [])
    if len(sources) != 1 or sources[0].get("prefix") or any(
        entry["name"] in (endpoint, mesh) for entry in container.get("env", [])
    ):
        raise ValueError("Expected one service ConfigMap without transport overrides")
    name = sources[0].get("configMapRef", {}).get("name")
    configs = [d["data"] for d in docs if d.get("kind") == "ConfigMap" and d["metadata"]["name"] == name]
    if len(configs) != 1 or not configs[0].get(endpoint):
        raise ValueError("Missing rendered Authority endpoint")
    return configs[0][endpoint], configs[0].get(mesh)


def release_images(receipt, render_root, transports=None):
    expected = json.loads(receipt.read_bytes())["images"] if receipt else None
    if render_root is None:
        if expected is None:
            raise ValueError("Supply a receipt or --render-root")
        return expected

    import yaml

    images = {}
    for service in CHECKS:
        overlay = render_root / service / "modules/preview/services" / service / "overlays/local"
        output = subprocess.check_output(["kubectl", "kustomize", str(overlay)], timeout=30)
        docs = [doc for doc in yaml.safe_load_all(output) if doc]
        deployments = [doc for doc in docs if doc.get("kind") == "Deployment"]
        if len(deployments) != 1 or deployments[0]["metadata"]["name"] != service:
            raise ValueError(f"Expected one Deployment named {service}")
        containers = deployments[0]["spec"]["template"]["spec"]["containers"]
        if len(containers) != 1:
            raise ValueError(f"Expected one container for {service}")
        images[service] = containers[0]["image"]
        if transports is not None and service in ("backend", "shortlist"):
            transports[service] = authority_transport(containers[0], docs)
    if receipt and expected != images:
        raise ValueError("Rendered images differ from the release receipt")
    return images


def check(images, mirror, transports=None):
    if set(images) != set(CHECKS):
        raise ValueError("Incomplete release")
    if mirror and not re.fullmatch(r"127\.0\.0\.1:[0-9]+", mirror):
        raise ValueError("Expected a local registry port forward")
    refused = []
    for service, command in CHECKS.items():
        ref = images[service]
        if not re.fullmatch(r"[a-z0-9.:-]+/[a-z0-9._/-]+/preview/" + service + "@sha256:[a-f0-9]{64}", ref):
            raise ValueError("Expected a digest-pinned service image")
        if mirror:
            ref = mirror + "/" + ref.split("/", 1)[1]
        subprocess.run(["docker", "run", "--pull=never", "--rm", "--network=none",
                        "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                        "--entrypoint", command[0], ref, *command[1:]], check=True, timeout=60)
        print("Verified", ref)
        if transports and service in transports:
            probe = """
import sys, json
from authority_client.host import endpoint, Refused
address, mesh = json.loads(sys.stdin.read())
try:
    endpoint(address, local=False, mesh=mesh)
except Refused as error:
    sys.exit(str(error))
"""
            result = subprocess.run(["docker", "run", "--pull=never", "--rm", "-i",
                                     "--network=none", "--read-only", "--cap-drop=ALL",
                                     "--security-opt=no-new-privileges", "--entrypoint", "python",
                                     ref, "-c", probe], input=json.dumps(transports[service]),
                                    text=True, timeout=60)
            if result.returncode:
                refused.append(service)
    if refused:
        raise ValueError("Authority transport check failed for " + ", ".join(refused))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, nargs="?")
    parser.add_argument("--render-root", type=Path, help="Local Codefly services/preview render directory")
    parser.add_argument("--mirror", help="Loopback host:port used when pulling the images")
    parser.add_argument("--check-transport", action="store_true",
                        help="Validate rendered Authority settings with each Python image's client")
    args = parser.parse_args()
    if args.check_transport and not args.render_root:
        parser.error("--check-transport requires --render-root")
    try:
        transports = {} if args.check_transport else None
        images = release_images(args.receipt, args.render_root, transports)
        check(images, args.mirror, transports)
    except ValueError as error:
        parser.error(str(error))
