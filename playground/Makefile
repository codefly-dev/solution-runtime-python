.PHONY: prepare build-backend build-shortlist build-web build
prepare:
	@set -eu; \
	mkdir -p modules/preview/packages; \
	tmp=$$(mktemp -d modules/preview/packages/.runtime.XXXXXX); \
	trap 'rm -rf "$$tmp"' EXIT; \
	uv build --sdist --out-dir "$$PWD/$$tmp" ..; \
	mkdir "$$tmp/runtime"; \
	tar -xzf "$$tmp"/*.tar.gz -C "$$tmp/runtime" --strip-components=1; \
	test -f "$$tmp/runtime/src/solution_runtime/fastapi.py"; \
	rm -rf modules/preview/packages/solution-runtime; \
	mv "$$tmp/runtime" modules/preview/packages/solution-runtime

build-backend: prepare
	codefly build service preview/backend --env local --stand-alone --push=false

build-shortlist:
	codefly build service preview/shortlist --env local --stand-alone --push=false

build-web:
	codefly build service preview/web --env local --stand-alone --push=false

build: build-backend build-shortlist build-web
