
branch := `git rev-parse --abbrev-ref HEAD`
commit-and-push: make-commitmsg push


make-commitmsg:
  git diff --staged | sgpt --role gitcommit | tee /tmp/.commitmsg 
  git commit -F /tmp/.commitmsg

push: 
  git push origin {{branch}} --tags


sphinx-docs:
  uv run sphinx-apidoc -f -o docs/source wspy/


sphinx-live: sphinx-docs
  uv run sphinx-autobuild  docs/source docs/build/html --watch wspy --open-browser

sphinx-doc-test: sphinx-docs
  uv run sphinx-build -b doctest docs/source docs/build/html

dev-shell:
  #!/usr/bin/env bash
  docker build -t wspy-dev -f Dockerfile.dev.shell . && \
  docker run --rm -it wspy-dev

pytest-test:
  uv run coverage run -m pytest -vv . && \
    uv run coverage html

test-all: sphinx-doc-test pytest-test 

build: test-all
  uv build
