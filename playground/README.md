# Shortlist — local Python playground

Next.js lists candidates over Connect JSON. Codefly runs the proto-first
`python-connect` service behind Authority and its hop alongside Postgres and
the FastAPI solution runtime. The REST example remains available for parity
checks and capabilities. Both services use the same read permission.
This example uses six shared, synthetic candidates. Both fixture roles can read
them. Never put CVs or private data here. This is native execution of trusted
checkout code, unsuitable for arbitrary uploads.

## Run from this directory

Use a Codefly CLI that preserves fixture enforcement profiles and honors
explicit gRPC transport readiness (the workspace patch on `291c2af8`),
native agents, Docker, Node/npm, uv and access
to the pinned authority and its dependencies. Keep the parent repository in
place. Run `make prepare` once and again after changing the runtime library.
It builds the runtime source distribution from this checkout and extracts it
under the preview module. Codefly can then package it without including the
service inside its own dependency. The generated copy is disposable. Edit the
original library in the parent repository. Changes to the shortlist plugin
itself still reload directly.

```sh
make prepare
codefly run service authority/edge authority/hop authority/local preview/backend preview/shortlist preview/web --env local --naming-scope pythonpreview --headless
```

In a second terminal in this directory, get the browser URL and run the local
access and filtering checks.

```sh
codefly endpoint authority/edge --naming-scope pythonpreview --require-up
python3 smoke.py --before-install
```

## Install in the local organization

Open `/auth/setup` on the edge as Alice. Review the **preview** offer.
The machine role is empty. The user and admin roles can read sample candidates.
After reviewing the version and permission ceiling, accept and install it.
This exercises the local Authority installation workflow with an already
running checkout. It does not deploy images or publish a frontend package.

The fixture assigns Carol and Dana to the installed solution. Run
`python3 smoke.py` to verify both can read, Bob remains denied, anonymous
requests require sign-in and the combined filter returns only Drew.
The default authority keeps installations in memory. Repeat the installation
after restarting it. Use `/auth/sign-in` to switch to Carol. Select Engineering and four stars to
see Drew Rivera. Bob has no role. If another localhost playground uses the
same session cookie, use separate browser profiles.

## Change the example

Edit `modules/preview/services/shortlist/code/src/service.py` and change a
filter to make the browser fetch again after Python reloads. The independent
FastAPI fixture in `services/backend/code/src/plugins/shortlist.py` is the REST
reference. The smoke test checks both against each other. For RPC changes
edit `services/shortlist/proto/api.proto` and the endpoint inventory
`services/shortlist/surfaces.json` under the module. Run
`codefly sync service` in the shortlist service, then regenerate contracts
from the playground directory. Keep the generated files with the contract. The page is in
modules/preview/services/web/code/src/app/page.tsx. For a route or policy
change regenerate the advertised API before restarting the composition.

```sh
(cd modules/preview/services/backend/code && uv run --locked python -m src.openapi)
codefly generate contracts preview
```

The optional solution_runtime.fastapi router exposes the Solution capability
response under /v1/preview/capabilities. The router depends on the agent's
hop admission wrapper for enforcement. The legacy registrar and bearer gateway
are unused. The web client calls the solution through the same origin. No
Document Store or Record Store binding is installed.

## Check image builds locally

Run `make build` here to prepare the runtime and build all three service images
with Codefly and Docker Buildx. All targets explicitly disable pushing.
`make build-backend`, `make build-shortlist` and `make build-web` check each service independently.
These builds require access to the pinned sources, base images and package
registries. They have no dependency on a deployment repository, infra-base
checkout, cluster credentials or ECR push permissions.

A release job needs the runtime source revision as well as the solution files
until the runtime is published as a versioned dependency. Shipping only the
playground directory will omit the runtime source. Exclude local configuration
secrets, virtual environments and generated builder contexts from exports.

## Build a reviewed GitHub revision on Kubernetes

Use a trusted publishing worker with read access to the GitHub repository,
Docker Buildx, Codefly, uv, make and a configured Kubernetes BuildKit builder.
The worker needs access to the source dependencies and push permission on
the selected registry prefix. The solution containers need none of these
credentials. Use a dedicated builder namespace and restrict access to it.

Run `docker buildx inspect "$BUILDER"` and verify its Kubernetes context,
namespace and worker platforms. The builder must support both linux/amd64
and linux/arm64. The registry must be reachable from the builders.
A cluster-only registry is suitable for a local demonstration. Production
requires the target environment's registry, credentials and trust settings.

After reviewing and publishing a branch, run this from the clean checkout's
playground directory. Set REPOSITORY to owner/repo, BRANCH to the reviewed
branch name, REGISTRY to a host and repository prefix, and RECEIPT to a new
file outside the checkout.

```sh
python3 publish.py --repository "$REPOSITORY" --branch "$BRANCH" \
  --builder "$BUILDER" --registry "$REGISTRY" --receipt "$RECEIPT"
```

The command compares the remote branch with HEAD, rejects uncommitted work
and builds from the raw Git blobs of that exact commit. Codefly runs the FastAPI, Python Connect and
Next.js agents with the selected Kubernetes builder, pushes each multi-platform
image and reports its digest. Use a Codefly CLI with support for
`build service --push --metadata-file`. The publisher checks each image name and
digest against this file and ignores build logs. Older CLIs fail closed. Only after all three succeed does the command write
the Git revision and digest-pinned image references. A failure can leave the
first image in the registry. Use a distinct registry prefix per release if
overwriting the declared service version tag would be unsafe.

This example runs behind the local Authority edge. The backend uses a private
REST endpoint and the web app runs as a standalone Next.js service.
`codefly doctor solution preview` rejects this layout for Host installation.
A successful image receipt does not verify a Host entry point or a federated UI.

By default GitHub access is read-only. Add `--push-source` only after reviewing
the entire repository and its history for publication. It creates a new branch
at HEAD before building. An existing branch is rejected. If a build fails,
the branch remains and you can retry without the flag. Neither mode deploys. Pass the digests
to the environment's release process. The local Authority installation above
uses the checkout. It cannot verify a deployment of these images.

## Restore and rehearse a reviewed revision

For direct local sync, put the trusted Robin Playground `solution-source`
binary on PATH and resolve `EDGE` from its running Codefly scope. In
**Review revision**, inspect each saved file and copy the full digest into
`REVISION`. In either command below replace `--documents "$EXPORT"` with
`--edge "$EDGE"`. The local Dana fixture reads all saved versions again.
An added, removed or changed file invalidates the review. No JSON download
is needed. The browser login is separate from the local fixture.

Use the Robin playground's **Export a reviewed source set** steps with the
seven paths in `snapshot.FILES`. Supply a separately reviewed Documents
digest and a trusted Git tree ID from this repository. The tree must include
the runtime library and playground. Keep both IDs with the release record.
Use a fresh private destination outside the checkout. Run these commands
from the trusted playground with Python 3.12 or newer.

```sh
TREE=$(git rev-parse 'HEAD^{tree}')
python3 snapshot.py --documents "$EXPORT" --revision "$REVISION" --tree "$TREE" --destination "$DEST"
(cd "$DEST/playground" && make prepare && codefly run service authority/edge authority/hop authority/local preview/backend preview/shortlist preview/web --env local --naming-scope reviewedpreview --headless)
```

The script verifies the selection and hashes, checks the three manifests
against the template, and stages the four editable files together before
renaming the project into place. It never updates a running checkout.
The digest binds bytes and versions. It does not authenticate the reviewer
or authorize native execution. Review all code first. Changes in Documents
after export require another review and export to be included.

From the restored playground run `python3 smoke.py --scope reviewedpreview --before-install`,
install through its own Authority as above, then run `python3 smoke.py --scope reviewedpreview`.
Use the same scope for `codefly endpoint`.

For a local registry rehearsal, select an isolated builder and registry
prefix as above. This pushes images. It makes no GitHub branch changes.

```sh
python3 publish.py --documents "$EXPORT" --revision "$REVISION" --tree "$TREE" \
  --builder "$BUILDER" --registry "$REGISTRY" --receipt "$RECEIPT"
python3 -m unittest test_publish test_snapshot test_branch_plan
```

After pulling the receipt's three trusted images by digest, run
`python3 smoke_images.py "$RECEIPT"`. If you pulled via a loopback registry
port forward, add `--mirror "$LOOPBACK_HOST_PORT"`. These offline checks
call the packaged Python handlers and check compiled JS assets. They skip
the host and admission wrappers. Deployment still needs a configured
Codefly environment, registry access from the nodes and Authority.

To bind a GitHub publication to this review, add `--documents "$EXPORT" --revision "$REVISION"`
to the GitHub command, omitting `--tree`. The publisher compares every selected
file against the commit before it contacts the branch and records the Documents
digest in the receipt. Review the whole commit separately. The Documents
selection cannot attest to the rest of the repository.

## Validate a Kubernetes render

Use a disposable restore. Configure the local environment's `namespace`,
`cluster.kind`, `cluster.context` and `registry.url` for the isolated cluster.
Use a fresh registry prefix. Codefly may build and push a new cluster-specific
image even with `--render-only`. Check the digests in the rendered manifests.
The rehearsal receipt covers a separate multi-platform build.

For a local development build of the Connect agent, use a dedicated
`CODEFLY_HOME` for both `codefly agent build --native-only --dir "$CONNECT_AGENT"`
and the shortlist render with `--local-agents`. The published 0.0.2 agent
rejects the additional gRPC listener probe. A cached Authority checkout
must match its exported contracts. A clean workspace checkout of the same
pin can be selected via the local Codefly resolution overlay.

With a Kubernetes Buildx builder and isolated kubeconfig already selected,
run from the restored playground. The destination namespace must already
exist for a server-side dry run.

```sh
export BUILDX_BUILDER="$BUILDER"
CODEFLY_HOME="$AGENT_HOME" codefly deploy service preview/shortlist --env local --stand-alone --render-only --local-agents
for service in backend web; do
  codefly deploy service "preview/$service" --env local --stand-alone --render-only || exit 1
done
for service in backend shortlist web; do
  kubectl apply --dry-run=server -k ".codefly/renders/local/services/preview/$service/modules/preview/services/$service/overlays/local" || exit 1
done
```

Codefly can rebuild during rendering. After pulling the pinned images, run
`../.venv/bin/python smoke_images.py --render-root .codefly/renders/local/services/preview`
with the SDK extra installed. This checks the images selected by the final
Kustomize overlays offline. Add `"$RECEIPT"` to require an exact match with
the reviewed build before running any container. Use `--mirror` as above for
a local registry forward.

Before installation, add `--check-transport` to the render check. It runs
each Python image's Authority client offline against its rendered ConfigMap
using cluster transport rules. The local rehearsal's plaintext service address
with mesh protection disabled fails this check. Configure a trusted HTTPS
Authority endpoint or use a verified protected mesh. Only declare mesh
protection when the target actually enforces it. The check cannot establish
reachability, certificate trust or mesh enforcement.

These checks leave workloads undeployed. The target must
also provide a reachable trusted registry, Authority, hop, network policy
and workload identity before a real installation.

### Prepare a reviewed GitHub branch locally

Choose a trusted base commit containing the complete Playground template.
Use its full commit ID for BASE and the editor's confirmed digest for REVISION.
REPOSITORY is an owner/repository pair. BRANCH names a new branch. PLAN must
be a new file outside the checkout.

```sh
python3 branch_plan.py --edge "$EDGE" --revision "$REVISION" \
  --repository "$REPOSITORY" --branch "$BRANCH" --base "$BASE" --output "$PLAN"
```

Use `--documents "$EXPORT"` in place of `--edge "$EDGE"` for offline review.
The plan contains source text. Keep it private. Check the target, base, changed
paths and tree before approval. Planning uses temporary Git objects and a private
index. It rejects missing files, changed manifests and empty changes. It makes
no GitHub requests and grants no write access.

Add `--request` to write the Platform Host request body containing the
revision and plan. Only the authenticated Host session can request approval
and publish the branch. Keep the request private and unchanged during review.
Use the returned `commit` value as PUBLISHED_COMMIT in a clean, trusted
worker checkout containing BASE. The worker needs read access to the branch.

```sh
python3 publish.py --repository "$REPOSITORY" --branch "$BRANCH" \
  --review-base "$BASE" --published-commit "$PUBLISHED_COMMIT" \
  --documents "$EXPORT" --revision "$REVISION" \
  --builder "$BUILDER" --registry "$REGISTRY" --receipt "$RECEIPT"
```

The worker checks the GitHub branch tip before fetching that commit and
again after comparing the complete tree and sole parent with the plan.
It reads raw Git blobs without switching branches or applying checkout filters. The receipt records
the base, tree, branch, commit, Documents digest and all three image digests.
The Git checks do not authenticate an approval. The hosted session and
the installation still need separate verification.
