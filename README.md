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

### Azure Entra OAuth Cache

```python
from wspy.database.auth import PersistedTokenCache

cache = PersistedTokenCache()
encoded = cache._compress_and_encode('{"token": "abc"}')
assert cache._decode_and_decompress(encoded) == '{"token": "abc"}'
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

## Deployment / Release

Releases are published to [PyPI](https://pypi.org/project/wspy/) automatically via GitHub Actions when a version tag is pushed:

```bash
git tag v0.2.3
git push origin v0.2.3
```

The workflow (`.github/workflows/publish.yml`) builds and publishes using OIDC trusted publishing — no API token required.

## Contributing

Contributions are welcome — bug fixes, docs, tests, and ideas.

1. Fork the repo and branch off `main`
2. Follow the coding style: PEP 8, 4-space indent, 120-char line limit (enforced by Ruff)
3. Add tests under `tests/` mirroring the module path (`test_<module>.py`)
4. Run `just test-all` and ensure everything passes
5. Open a pull request on [GitHub](https://github.com/duysqubix/wspy/pulls)

Please paste `ruff check` and `pytest` output in your PR description.

## FAQ / Troubleshooting

**`WSL_META_DSN` not set** — Set the environment variable to your ODBC DSN name for the RED Meta Repository before running any `SyncMetaRepo` code.

**`DPAPIEncrypt` fails on Linux** — This class is Windows-only (uses the Windows DPAPI). Use `DefaultEncrypt` for cross-platform encryption.

**`get_logger()` settings ignored after first call** — `get_logger()` returns a singleton. Configure it once at startup. Use `.set_log_level()`, `.enable_format()`, or `.disable_format()` to adjust it afterwards.

## License

MIT — see [LICENSE](LICENSE) for details.

> **Disclaimer:** This is an independent community project. WhereScape® and WhereScape RED® are registered trademarks of WhereScape Software Ltd. This project is not affiliated with, endorsed by, or supported by WhereScape Software.

## Acknowledgements

Built on [Loguru](https://github.com/Delgan/loguru), [psycopg](https://www.psycopg.org/), [msal](https://github.com/AzureAD/microsoft-authentication-library-for-python), [azure-identity](https://pypi.org/project/azure-identity/), and WhereScape RED conventions.
