# Python SDK for WhereScape RED

`wspy` provides a library to aid developers using WhereScape RED. The toolkit focuses on scheduler-friendly logging, secure profile management, streamlined access to the RED Meta Repository, and process helpers so developers can have an enjoyable expierence when developing in WhereScape RED.

## Features

- **Scheduler-friendly logging** – Loguru-based JSON output with structured result codes, stdout/stderr interception, and seamless hand-off from the standard `logging` package.
- **Profile management** – Read, edit, and persist RED PostgreSQL profile files, including authentication tokens and script configuration.
- **Meta Repository access** – Connect to the RED Meta Repository via psycopg, cache parameters, and push updates with standardized result codes.
- **Execution context detection** – Identify whether code is running inside the RED client, scheduler, or a local environment and react accordingly.
- **Windows DPAPI encryption** – Wrap RED’s DPAPI helpers so secrets can be encrypted/decrypted on Windows installations.
- **Command execution helpers** – Run subprocesses with consistent logging, error handling, and async support using `wspy.utils.proc`.

## Installation

```bash
# Using uv (recommended)
uv sync

# Or using pip
pip install -e .
```

## Quick Start

```python
import os
from pathlib import Path

from wspy import (
    AuthTokens,
    Parameter,
    ProcResult,
    ProfileManager,
    SyncMetaRepo,
    TokenName,
    get_logger,
)

logger = get_logger()
logger.level("INFO")
logger.info("Starting RED job")

dsn = os.environ["WSL_META_DSN"]

with SyncMetaRepo(odbc_dns=dsn) as repo:
    profile_path = Path(repo.parameters["PROFILE_PATH"].p_value)

    with ProfileManager(profile_path, format_json=True, sort_keys=True) as manager:
        # Update the root-level tokens
        manager.root.auth_tokens.update_token(TokenName.TOKEN_1, "token-value", "Service Principal")

        # Adjust a specific connection in-place
        connection = manager.root.connections.get("my_connection")
        connection.auth_config.auth_script_command = "python auth_script.py"
        connection.auth_config.auth_expires_after_mins = 60
        connection.auth_tokens.update_token(TokenName.TOKEN_2, "fallback-token", "Secondary Principal")

    result = repo.parameters.set(Parameter(name="JOB_STATUS", p_value="Job succeeded"))
    if result == ProcResult.UPDATED:
        logger.info("Job status updated in RED")

logger.info("Job completed")
```

## Core Components

### Logging (`wspy.utils.log`)

Call `get_logger()` once to obtain the shared `RedLogger` instance. It serializes Loguru records to RED’s expected JSON schema, honors standard log levels, and can redirect `print`, warnings, and standard `logging` calls into structured JSON.

```python
from wspy import get_logger

logger = get_logger()
logger.level("DEBUG")
logger.info("Processing data...")
logger.warning("Missing configuration")
logger.error("Connection failed")

with logger.redirected():
    print("Captured output")
```

Use `RedLogger.redirect_stdout_stderr()` to capture `print` and warnings when running inside the scheduler.

### Profile Management (`wspy.utils.profile`)

Profile files are JSON documents shipped with RED. `ProfileManager` deserializes them
into a tree of dataclasses (``Config``, ``Connection``, ``AuthTokens``) that you
can mutate directly via :pyattr:`ProfileManager.root`. Each class ships with
comprehensive Sphinx docstrings and doctests—open `wspy/utils/profile.py` for
concrete usage that mirrors the snippet below.

```python
from wspy.utils.profile import AuthConfig, AuthToken, AuthTokens, Connection, ProfileManager, TokenName

with ProfileManager("connection.profile", format_json=True) as manager:
    manager.root.auth_tokens.update_token(TokenName.TOKEN_1, "token", "Azure Token")

    try:
        connection = manager.root.connections.get("analytics")
    except KeyError:
        connection = Connection(
            connection_name="analytics",
            connection_string="DSN=meta",
            password="secret",
            user_id="etl",
            auth_config=AuthConfig.skeleton(),
            auth_tokens=AuthTokens(
                token_1=AuthToken(value="token", displayName="Azure Token"),
            ),
        )
        manager.root.connections.append(connection)

    connection.auth_config.auth_script_command = "python auth_script.py"
    connection.auth_config.auth_expires_after_mins = 60
    connection.auth_tokens.update_token(TokenName.TOKEN_2, "refresh-token", "Fallback Token")
```

### Meta Repository Utilities (`wspy.database.sync`)

`SyncMetaRepo` resolves a connection using an ODBC DSN (`odbc_dns`) or PostgreSQL environment variables and exposes a cached parameter interface.

```python
from wspy import SyncMetaRepo, Parameter, ProcResult

with SyncMetaRepo(odbc_dns="MY_REPO_DSN") as repo:
    parameter = repo.parameters.get("SOURCE_SCHEMA")
    print(parameter.p_value)

    result = repo.parameters.set(Parameter(name="SOURCE_SCHEMA", p_value="staging"))
    if result == ProcResult.UPDATED:
        print("Parameter updated!")
```

### Windows Encryption (`wspy.utils.encrypt`)

Wraps RED’s DPAPI routines. Requires running on Windows with a local RED installation.

```python
from wspy import DPAPIEncrypt

encryptor = DPAPIEncrypt(red_install_dir=r"C:\Program Files\WhereScape\RED")
encrypted = encryptor.encrypt(b"my_secret")
decrypted = encryptor.decrypt(encrypted)
```

### Subprocess Utilities (`wspy.utils.proc`)

Wraps `subprocess` execution with structured logging and asyncio support.

```python
from wspy.utils.proc import run, aoutput

result = run("echo", "Hello RED", raise_exception=False)
if result.ok():
    print(result.stdout.strip())

import asyncio


async def fetch_message():
    return await aoutput("python", "-c", "print('scheduled')")


message = asyncio.run(fetch_message())
print(message)
```

### Execution Context Detection (`wspy.utils.context`)

`ExecutionContext` flags which environment the code is running in so you can branch between scheduler, interactive RED, or local execution.

```python
from wspy import ExecutionContext, CURRENT_EXECUTION_CONTEXT, get_logger

logger = get_logger()

if CURRENT_EXECUTION_CONTEXT == ExecutionContext.RED_INTERACTIVE:
    logger.info("Running inside RED Desktop")
elif CURRENT_EXECUTION_CONTEXT == ExecutionContext.RED_SCHEDULER:
    logger.info("Running inside RED Scheduler")
else:
    logger.info("Running outside RED")
```

## Public API

`wspy` exposes the following names at the package root:

- `get_logger`, `RedLogger`
- `ProfileManager`, `AuthConfig`, `AuthTokens`, `AuthToken`, `TokenName`
- `DPAPIEncrypt`
- `SyncMetaRepo`, `Parameter`, `ProcResult`
- `ExecutionContext`, `CURRENT_EXECUTION_CONTEXT`

## Development

```bash
uv sync
uv run ruff check .
uv run ruff format .
```

Run `uv run pytest` once tests are added to validate changes before submitting patches.
