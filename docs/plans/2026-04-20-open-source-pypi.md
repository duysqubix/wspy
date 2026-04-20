# Open Source + PyPI Release Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Convert wspy from an internal proprietary SDK to a publicly published open source Python package on PyPI under the MIT license.

**Architecture:** Four file changes (LICENSE, pyproject.toml, README.md, GitHub Actions workflow) plus a one-time manual PyPI trusted publisher setup. No code changes required — the SDK is already production quality.

**Tech Stack:** Python 3.10+, uv, PyPI (pypa/gh-action-pypi-publish), GitHub Actions OIDC trusted publishing, MIT license.

---

## Prerequisites (manual — user does these once)

1. Create account at https://pypi.org
2. After Task 3 is committed and pushed, go to https://pypi.org/manage/account/publishing/
3. Add a new trusted publisher:
   - PyPI project name: `wspy`
   - Owner: `duysqubix`
   - Repository: `wspy`
   - Workflow: `publish.yml`
   - Environment: `pypi`
4. Create a GitHub Environment named `pypi` in repo Settings → Environments

---

## Task 1: Create LICENSE file

**Files:**
- Create: `LICENSE`

**Step 1: Write the LICENSE file**

```
MIT License

Copyright (c) 2024-2026 duysqubix

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

**Step 2: Verify file exists**

Run: `ls -la LICENSE`
Expected: file present, ~1KB

---

## Task 2: Update pyproject.toml with PyPI metadata

**Files:**
- Modify: `pyproject.toml`

**Step 1: Add required PyPI metadata to [project] section**

Add the following fields (keep all existing fields):

```toml
[project]
name = "wspy"
version = "0.2.3"
description = "Unofficial community Python SDK for WhereScape RED — logging, profile management, encryption, subprocess orchestration, and Meta Repository access."
readme = "README.md"
license = "MIT"
requires-python = "<3.14,>=3.10"
authors = [
    { name = "duysqubix", email = "duysqubix@users.noreply.github.com" },
]
keywords = [
    "wherescape",
    "wherescape-red",
    "data-warehouse",
    "etl",
    "sdk",
    "automation",
    "meta-repository",
    "odbc",
    "msal",
    "azure",
]
classifiers = [
    "Development Status :: 4 - Beta",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Operating System :: OS Independent",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Programming Language :: Python :: 3.13",
    "Topic :: Database",
    "Topic :: Software Development :: Libraries :: Python Modules",
    "Topic :: System :: Systems Administration",
]

[project.urls]
Homepage = "https://github.com/duysqubix/wspy"
Repository = "https://github.com/duysqubix/wspy"
"Bug Tracker" = "https://github.com/duysqubix/wspy/issues"
Documentation = "https://github.com/duysqubix/wspy#readme"
Changelog = "https://github.com/duysqubix/wspy/releases"
```

**Step 2: Validate the TOML parses cleanly**

Run: `uv run python -c "import tomllib; tomllib.load(open('pyproject.toml','rb'))"`
Expected: no output (no errors)

**Step 3: Verify build metadata**

Run: `uv build --no-sources 2>&1 | tail -5` (or `uv run python -m build --no-isolation`)
Expected: wheel + sdist created under `dist/`

---

## Task 3: Create GitHub Actions publish workflow

**Files:**
- Create: `.github/workflows/publish.yml`

**Step 1: Create the workflow directory**

Run: `mkdir -p .github/workflows`

**Step 2: Write the workflow file**

```yaml
name: Publish to PyPI

on:
  push:
    tags:
      - "v*.*.*"

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v4

      - name: Set up Python
        run: uv python install

      - name: Build package
        run: uv build

      - name: Upload distribution artifacts
        uses: actions/upload-artifact@v4
        with:
          name: dist
          path: dist/

  publish:
    needs: build
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write  # required for OIDC trusted publishing

    steps:
      - name: Download distribution artifacts
        uses: actions/download-artifact@v4
        with:
          name: dist
          path: dist/

      - name: Publish to PyPI
        uses: pypa/gh-action-pypi-publish@release/v1
```

**Step 3: Verify YAML syntax**

Run: `python -c "import yaml; yaml.safe_load(open('.github/workflows/publish.yml'))"`
Expected: no output (no errors)

---

## Task 4: Rewrite README.md

**Files:**
- Modify: `README.md` (full rewrite)

**Step 1: Write the new README.md**

Full content — replace entire file:

```markdown
# wspy · WhereScape RED Python SDK

> **Unofficial community-maintained SDK. Not affiliated with or endorsed by WhereScape Software.**

Pythonic SDK for [WhereScape RED](https://www.wherescape.com/solutions/automation-software/wherescape-red/) that streamlines profile management, logging, encryption, subprocess orchestration, and Meta Repository access inside RED development environments.

![PyPI - Version](https://img.shields.io/pypi/v/wspy)
![PyPI - Python Version](https://img.shields.io/pypi/pyversions/wspy)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![GitHub Issues](https://img.shields.io/github/issues/duysqubix/wspy)

![WhereScape RED](https://www.wherescape.com/wp-content/uploads/2025/01/RED-graphic-hero.png)

## Table of Contents

- [Features](#features)
- [Getting Started / Quick Start](#getting-started--quick-start)
- [Usage / Examples](#usage--examples)
- [Project Structure](#project-structure)
- [Development](#development)
- [Contributing](#contributing)
- [License](#license)
- [Acknowledgements](#acknowledgements)

## Features

- **Logging** RED-formatted JSON with stdout/stderr interception and exit-code tagging.
- **Profile management** Safe read/write helpers for RED profile JSON (tokens, connections, auth config).
- **Encryption** Cross-platform utilities: DPAPI wrapper on Windows, Fernet-based default elsewhere.
- **Context detection** Identify scheduler, desktop, or local runs automatically.
- **Subprocess helpers** Synchronous and async runners with consistent results and error handling.
- **Meta Repository access** Cached parameter reads/writes with normalized result codes.
- **Azure Entra OAuth** Compressed MSAL cache with optional encryption.

## Getting Started / Quick Start

### Prerequisites

- **Python** ≥ 3.10
- A working **WhereScape RED** installation and Meta Repository DSN (for database features)

### Installation

```bash
pip install wspy
```

Or install the latest development version directly from GitHub:

```bash
pip install git+https://github.com/duysqubix/wspy.git
```

### Basic Usage

```python
from wspy import SyncMetaRepo, Parameter, DefaultEncrypt, get_logger
import os

logger = get_logger()

# Read a parameter from the RED Meta Repository
with SyncMetaRepo(odbc_dns=os.environ["WSL_META_DSN"]) as repo:
    schema = repo.parameters.get("SOURCE_SCHEMA")
    logger.info(f"Using schema: {schema.p_value}")
```

## Usage / Examples

### Logging

```python
from wspy import get_logger

logger = get_logger()
with logger.redirected():
    print("This goes through the structured logger")
```

### Profile Management

```python
from pathlib import Path
from wspy import ProfileManager, TokenName

with ProfileManager(Path("my.profile"), dry_run=True) as mgr:
    mgr.root.auth_tokens.update_token(TokenName.TOKEN_1, "tok", "Primary token")
```

### Encryption

```python
import os
from wspy import DefaultEncrypt

os.environ["MY_SECRET"] = "passphrase"
enc = DefaultEncrypt(signing_token="MY_SECRET", token_type="env")
ciphertext = enc.encrypt(b"sensitive-payload")
assert enc.decrypt(ciphertext) == b"sensitive-payload"
```

### Meta Repository Parameters

```python
from wspy import SyncMetaRepo, Parameter, ProcResult
import os

with SyncMetaRepo(odbc_dns=os.environ["WSL_META_DSN"]) as repo:
    result = repo.parameters.set(Parameter(name="LAST_RUN_DATE", p_value="2026-01-01"))
    if result == ProcResult.CREATED:
        print("Parameter created")
```

### Subprocess Utilities

```python
from wspy.utils.proc import run

result = run("echo", "Hello, RED!")
assert result.ok()
print(result.stdout)
```

### Execution Context Detection

```python
from wspy import ExecutionContext, CURRENT_EXECUTION_CONTEXT

if CURRENT_EXECUTION_CONTEXT == ExecutionContext.RED_SCHEDULER:
    print("Running inside RED Scheduler")
```

## Project Structure

```
wspy/
├── utils/     # logging, profile management, encryption, subprocess, context detection
├── database/  # Meta Repository access, auth helpers, DSN discovery
└── __init__.py
tests/         # pytest suite mirroring wspy/ layout
docs/          # Sphinx documentation
```

## Development

```bash
# Clone and install
git clone https://github.com/duysqubix/wspy.git
cd wspy
uv sync

# Lint and format
uv run ruff check .
uv run ruff format .

# Run tests
uv run pytest

# Full pre-commit check (Sphinx doctests + pytest)
just test-all
```

Requires [`just`](https://github.com/casey/just) and [`uv`](https://docs.astral.sh/uv/).

## Contributing

Contributions are welcome — bug fixes, docs, tests, and ideas.

1. Fork the repo and branch off `main`
2. Follow the coding style: PEP 8, 4-space indent, 120-char line limit (Ruff enforced)
3. Add tests under `tests/` mirroring the module path (`test_<module>.py`)
4. Run `just test-all` and ensure everything passes
5. Open a pull request on [GitHub](https://github.com/duysqubix/wspy/pulls)

Please paste `ruff check` and `pytest` output in your PR description.

## License

MIT — see [LICENSE](LICENSE) for details.

> **Disclaimer:** This is an independent community project. WhereScape® and WhereScape RED® are registered trademarks of WhereScape Software Ltd. This project is not affiliated with, endorsed by, or supported by WhereScape Software.

## Acknowledgements

Built on [Loguru](https://github.com/Delgan/loguru), [psycopg](https://www.psycopg.org/), [msal](https://github.com/AzureAD/microsoft-authentication-library-for-python), [azure-identity](https://pypi.org/project/azure-identity/), and WhereScape RED conventions.
```

**Step 2: Verify the README renders properly**

Check: links are valid, image URL is reachable, no leftover Bitbucket references:
```bash
grep -i "bitbucket" README.md  # should return nothing
grep -i "proprietary" README.md  # should return nothing
```

---

## Task 5: Commit and push

**Step 1: Stage all changes**

```bash
git add LICENSE pyproject.toml .github/workflows/publish.yml README.md docs/plans/
```

**Step 2: Verify staged diff looks correct**

```bash
git diff --staged --stat
```
Expected: 5 files changed (LICENSE new, pyproject.toml modified, publish.yml new, README.md modified, plan file new)

**Step 3: Commit**

```bash
git commit -m "Open source release: MIT license, PyPI metadata, GitHub Actions publish workflow"
```

**Step 4: Push to main**

```bash
git push origin main
```

**Step 5: Verify push succeeded**

```bash
git log --oneline -3
```

---

## Task 6: First PyPI Publish (after prerequisites are complete)

Once the PyPI trusted publisher is configured (see Prerequisites above):

**Option A — Manual first publish (recommended):**

```bash
uv build
uv run twine upload dist/*
# or: uvx twine upload dist/*
```

**Option B — Tag-triggered via GitHub Actions:**

```bash
git tag v0.2.3
git push origin v0.2.3
```

This triggers `.github/workflows/publish.yml` automatically. Monitor at:
`https://github.com/duysqubix/wspy/actions`

Then verify the package is live:
`https://pypi.org/project/wspy/`
