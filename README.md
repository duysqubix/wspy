# wspy - Python SDK for WhereScape RED

A Python SDK for interacting with WhereScape RED platform, providing utilities for logging, authentication, and profile management.

## Features

- **RED Platform Integration**: JSON-formatted logging compatible with WhereScape RED
- **Authentication Management**: Azure Entra ID token refresh and management
- **Profile Management**: PostgreSQL connection profile handling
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
from wspy import logger, ProfileManager, AuthConfig, AuthTokens

# Initialize logging
logger.info("Starting RED job")

# Load a connection profile
profile = ProfileManager("path/to/profile.json")

# Get connection details
connection = profile.get_connection("my_connection")

# Set authentication tokens
tokens = AuthTokens()
tokens.update_token("token_1", "your_token_value", "Display Name")
profile.set_auth_tokens("my_connection", tokens)

# Log results
logger.rreturn(logger.ExitCode.SUCCESS, "Job completed successfully")
```

## Core Components

### Logger (`wspy.utils.logger`)

Provides RED-compatible JSON logging with standardized exit codes:

```python
from wspy import logger, ExitCode

# Standard logging
logger.info("Processing data...")
logger.warning("Missing configuration")
logger.error("Connection failed")

# RED-specific result logging
logger.rreturn(ExitCode.SUCCESS, "Job completed")
logger.rreturn(ExitCode.FAILURE, "Job failed")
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

## Development

```bash
# Install dependencies
uv sync

# Run tests
python -m pytest

# Format code
just format

# Commit with AI-generated messages
just commit-and-push
```

## Dependencies

- `azure-identity>=1.23.0` - Azure authentication
- `pyodbc>=5.2.0` - Database connectivity
- `requests>=2.32.4` - HTTP requests

## License

[Add your license information here]