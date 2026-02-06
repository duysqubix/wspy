# Unofficial Python SDK for WhereScape RED

Pythonic SDK for WhereScape RED that streamlines profile management, logging, encryption, subprocess orchestration, and
Meta Repository access inside RED development environments.

## Table of Contents

- [Features](#features)
- [Getting Started / Quick Start](#getting-started--quick-start)
- [Configuration](#configuration)
- [Usage / Examples](#usage--examples)
- [Project Structure](#project-structure)
- [Development](#development)
- [Deployment / Release](#deployment--release)
- [Roadmap (optional)](#roadmap-optional)
- [Contributing](#contributing)
- [FAQ / Troubleshooting (optional)](#faq--troubleshooting-optional)
- [License](#license)
- [Acknowledgements / Credits](#acknowledgements--credits)

## Features

- **Logging** RED-formatted JSON with stdout/stderr interception and exit-code tagging.
- **Profile management** Safe read/write helpers for RED profile JSON (tokens, connections, auth config).
- **Encryption** Cross-platform utilities: DPAPI wrapper on Windows, Fernet-based default elsewhere.
- **Context detection** Identify scheduler, desktop, or local runs automatically.
- **Subprocess helpers** Synchronous and async runners with consistent results and error handling.
- **Meta Repository access** Cached parameter reads/writes with normalized result codes.
- **Azure Entra OAuth** Compressed MSAL cache with optional encryption.
- **Entry-point decorator** Mark script entry functions with `@wspy.main` for clearer tooling hints and
  capture the first run's return value on `__wspy_result__` for tests while auto-running sync **and**
  async entry points.

## Getting Started / Quick Start

### Prerequisites

- **Python** (version ≥ 3.10 and < 3.14 recommended)
- **[uv](https://github.com/astral-sh/uv)** (optional, for fast dependency management and builds)

### Installation

```bash
uv sync
# or
pip install -e .
```

### Basic Usage

Illustrative end-to-end script using asyncio + httpx, Meta Repo parameters, logging, and encryption.
More example are below.

```python
import asyncio
import os

import httpx

from wspy import SyncMetaRepo, Parameter, ProcResult, DefaultEncrypt, get_logger


async def main():
    logger = get_logger()
    logger.level("INFO")
    logger.info("Starting RED job")

    # Encrypt an API key using an env-derived token
    os.environ.setdefault("WS_ENCRYPT_SECRET", "env-secret")
    encryptor = DefaultEncrypt(signing_token="WS_ENCRYPT_SECRET", token_type="env")
    encrypted_data = encryptor.encrypt(b"my-data-to-be-encrypted")

    # Fetch data from an external API
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get("https://example.com/api/status")
        resp.raise_for_status()
        status = resp.json().get("status", "unknown")

    # Store and read parameters in RED
    dsn = os.environ.get("WSL_META_DSN", "MY_REPO_DSN")
    with SyncMetaRepo(odbc_dns=dsn) as repo:
        result = repo.parameters.set(Parameter(name="API_STATUS", p_value=status))
        if result == ProcResult.CREATED:
            logger.info("API_STATUS created")
        elif result == ProcResult.UPDATED:
            logger.info("API_STATUS updated")

        schema = repo.parameters.get("SOURCE_SCHEMA")
        logger.info(f"Using schema: {schema.p_value}")

    logger.info(f"Decrypted key: {encryptor.decrypt(encrypted_key).decode()}")
    logger.info("Job completed")

    # redirect ALL stdout/stderr traffic through universal logger
    with logger.redirected():
        logger.level("TRACE")
        logger.info("Started calling an api")
        async with httpx.AsyncClient() as client:
            # any httpx logging calls will be redirected to our logger
            _ = await client.get("https://icanhazip.com")


if __name__ == "__main__":
    asyncio.run(main())
```

## Usage / Examples

### Logging

Redirecting `print` into structured logs:

```python
>>> from wspy.utils.log import get_logger
>>> logger = get_logger()
>>> logger.level("INFO")
>>> with logger.redirected():
...     print("Hello from print")
```

### Profile Management

Mutating a profile inside a context manager:

```python
>>> from pathlib import Path
>>> from tempfile import TemporaryDirectory
>>> from wspy.utils.profile import ProfileManager, TokenName
>>> with TemporaryDirectory() as tmp_dir:
...     profile_path = Path(tmp_dir) / "profile.json"
...     ProfileManager.empty(profile_path, format_json=True)
...     with ProfileManager(profile_path, dry_run=True, format_json=True) as manager:
...         _ = manager.root.auth_tokens.update_token(TokenName.TOKEN_1, "token", "Primary token")
...         _ = manager.root.auth_config.auth_script_command = "echo authenticated"
>>> manager.root.auth_tokens.to_dict()["token_1"]["displayName"]
'Primary token'
```

### Meta Repository Parameters

Working with `Parameter`:

```python
>>> from wspy.database.sync import Parameter
>>> Parameter("staging", name="SOURCE_SCHEMA").p_value
'staging'
```

### Encryption Helpers

Environment-based key derivation:

```python
>>> import os
>>> from wspy import DefaultEncrypt
>>> os.environ['WS_ENCRYPT_SECRET'] = 'env-secret'
>>> env_enc = DefaultEncrypt(signing_token='WS_ENCRYPT_SECRET', token_type='env')
>>> env_enc.decrypt(env_enc.encrypt(b'payload'))
b'payload'
```

### Subprocess Utilities

Synchronous command execution:

```python
>>> from wspy.utils.proc import run
>>> res = run("echo", "Hello World")
>>> res.ok()
True
>>> res.stdout.strip()
'Hello World'
```

### Execution Context Detection

Enumerating available contexts

```python
>>> from wspy.utils.context import ExecutionContext
>>> [ctx.name for ctx in ExecutionContext]
['RED_INTERACTIVE', 'RED_SCHEDULER', 'LOCAL']
```

### Entry-Point Decorator

Tag your script's main function; the decorator auto-detects the execution context and routes stdout/stderr through
the wspy logger so RED receives JSON-formatted output.

- **Auto-awaits async functions** when no event loop is running; inside an active loop it returns the coroutine so
  you can `await` it yourself and avoid `coroutine was never awaited` warnings.
- **Captures stdout/stderr** during autorun via `get_logger().redirect_stdout_stderr()`; disable by calling
  `wspy.main(fn, redirect_output=False)` if you manage streams elsewhere. Because autorun already redirects, do not
  wrap the main function in an additional `logger.redirected()` context.

```python
import wspy
from wspy import get_logger

logger = get_logger()
logger.level("INFO")

@wspy.main
async def my_main():
    print("running")
    return "done"
# No explicit if __name__ == "__main__" needed; running `python main.py` will
# auto-execute the decorated function and stash my_main.__wspy_result__.
```

### Azure Entra OAuth Cache

Round-tripping compressed cache payloads :

```python
>>> from wspy.database.auth import PersistedTokenCache
>>> cache = PersistedTokenCache()
>>> encoded = cache._compress_and_encode('{"token": "abc"}')
>>> cache._decode_and_decompress(encoded)
'{"token": "abc"}'
```

## Project Structure

- `wspy/utils/` – logging, profile management, encryption, subprocess helpers, context detection.
- `wspy/database/` – Meta Repository access, auth helpers, common platform utilities.
- `tests/` – pytest suite mirroring module layout.

## Development

Highly recommended to use [uv](https://docs.astral.sh/uv/guides/install-python/) as your python package manager

```bash
# assuming uv is installed
uv sync
uv run ruff check .
uv run pytest .
```

## Deployment / Release

Deployment details are not documented in this repository.

## Roadmap

Planned work not published yet.

## Contributing

We welcome any and all contributions—bug fixes, docs, tests, examples, and ideas. A typical workflow looks like this:

1. **Branch off `main`**

   ```bash
   git checkout main
   git pull origin main
   git checkout -b feature/my-improvement
   ```

2. **Follow style + docs guidelines**

   - Write Google Python Style code (PEP 8, 4 spaces, 120-char lines).
   - Add Sphinx-style docstrings when touching functions/classes:

     ```python
     def encrypt_secret(secret: str) -> str:
         """Encrypt a secret string.

         Parameters
         ----------
         secret : str
             Sensitive data to encrypt.
         """
     ```

3. **Update documentation alongside code**

   - Keep module docstrings current.
   - Reflect user-facing changes in `README.md` or sibling docs.

4. **Add tests mirroring `wspy/` structure**

   - Place tests under `tests/` using the same path (`tests/utils/test_encrypt.py` for `wspy/utils/encrypt.py`).
   - Prefer pytest fixtures/mocks over external services.

5. **Run the test suite**

   ```bash
   uv run pytest .
   ```

   Ensure it passes before committing.

6. **Commit and push**

   ```bash
   git add .
   git commit -m "Add DPAPI doctest"
   git push origin feature/my-improvement
   ```

7. **Open a Bitbucket PR**

   - Target `main` and request review to start the code-review process.

## FAQ / Troubleshooting (optional)

## License

Nothing Official, but this is proprietary code.

## Acknowledgements / Credits

- Built on Loguru, psycopg, msal, azure-identity, and WhereScape RED conventions.
- Special thanks to WhereScape for providing a great data warehouse automation solution.
