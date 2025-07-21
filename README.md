# wspy - Python SDK for WhereScape RED

A Python SDK for interacting with WhereScape RED platform, providing utilities for logging, authentication, and profile management.

## Features

- **RED Platform Integration**: JSON-formatted logging compatible with WhereScape RED
- **Authentication Management**: Azure Entra ID token refresh and management
- **Profile Management**: PostgreSQL connection profile handling
- **Database Utilities**: Sync and manage RED Meta Repository parameters and metadata
- **Encryption Utility**: Windows DPAPI-based encryption for secure secrets
- **Execution Context Detection**: Automatic detection of RED interactive vs scheduler environments
- **Dual Stream Logging**: Separate stdout/stderr handling for different log levels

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
from wspy import (  logger,
                    ProfileManager,
                    AuthConfig,
                    AuthTokens,
                    RedExit,
                    SyncMetaRepo
                    Parameter,)

META_DB_DSN = os.environ['WSL_META_DSN']

# Initialize logging
logger.info("Starting RED job")

with SyncMetaRepo(odbc_dsn=META_DB_DSN) as repo:
    # Load a connection profile
    profile = ProfileManager(repo.parameters["PROFILE_PATH"].p_value)

    # Get connection details
    connection = profile.get_connection("root")

    # Set authentication tokens
    tokens = AuthTokens()
    tokens.update_token("token_1", "your_token_value", "Display Name")
    profile.set_auth_tokens("my_connection", tokens)


    # create or update parameters in Repo
    repo.parameters["JOB_SUCCES"] = Parameter(p_value="Job Succeeded" p_comment="", p_name="JOB SUCCESS")

    # Log results
    RedExit(ExitCode.SUCCESS, "Job completed successfully")
```

## Core Components

### Logger (`wspy.utils.logger`)

Provides RED-compatible JSON logging with standardized exit codes:

```python
from wspy import logger, ExitCode, RedExit

# Standard logging
logger.info("Processing data...")
logger.warning("Missing configuration")
logger.error("Connection failed")

# RED-specific result logging
RedExit(ExitCode.SUCCESS, "Job completed")
RedExit(ExitCode.FAILURE, "Job failed")
```

### Profile Manager (`wspy.utils.profile`)

Manages PostgreSQL connection profiles with authentication:

```python
from wspy import ProfileManager, AuthConfig, AuthTokens

# Load profile
profile = ProfileManager("connection.profile")

# Get connection metadata
connection = profile.get_connection("my_db")

# Set authentication
auth_config = AuthConfig(
    authScriptCommand="python auth_script.py",
    authExpiresAfterMins=60
)
profile.set_auth_config("my_db", auth_config)

# Update tokens
tokens = AuthTokens()
tokens.update_token("token_1", "new_token", "Azure Token")
profile.set_auth_tokens("my_db", tokens)
```

### Database Utilities (`wspy.database.sync`)

Provides classes for interacting with a RED Meta Repository database, including parameter management and raw SQL execution.

```python
from wspy import SyncMetaRepo, Parameter, ProcResult

# Connect to the RED Meta Repository (using DSN or environment variables)
with SyncMetaRepo(odbc_dns="MY_DSN") as repo:
    # Read a parameter
    param = repo.parameters["my_param"]
    print(param.p_value)

    # Write a parameter
    repo.parameters["my_param"] = "new_value"

    # Use ProcResult for standardized results
    result = repo.parameters.set(Parameter("my_param", "value"))
    if result == ProcResult.UPDATED:
        print("Parameter updated!")
```

### Encryption Utility (`wspy.utils.encrypt`)

Provides DPAPI-based encryption for Windows systems (requires RED installation):

```python
from wspy import DPAPIEncrypt

encryptor = DPAPIEncrypt(red_install_dir=r"C:\\Program Files\\Wherescape\\RED")
encrypted = encryptor.encrypt(b"my_secret")
decrypted = encryptor.decrypt(encrypted)
```

### Execution Context

Automatically detects RED environment:

```python
from wspy import ExecutionContext, CURRENT_EXECUTION_CONTEXT

if CURRENT_EXECUTION_CONTEXT == ExecutionContext.RED_INTERACTIVE:
    logger.info("Running in RED interactive mode")
elif CURRENT_EXECUTION_CONTEXT == ExecutionContext.RED_SCHEDULER:
    logger.info("Running in RED scheduler mode")
else:
    logger.info("Running locally")
```

## Public API

The following are available for import from `wspy`:

- `logger`, `RedExit`, `ExitCode`
- `ProfileManager`, `AuthConfig`, `AuthTokens`, `TokenName`, `AuthToken`
- `DPAPIEncrypt`
- `SyncMetaRepo`, `Parameter`, `ProcResult`
- `ExecutionContext`, `CURRENT_EXECUTION_CONTEXT`

## Development

```bash
# Install dependencies
uv sync
```
