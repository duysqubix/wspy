#!/usr/bin/env python3
"""Profile management utilities for PostgreSQL connection configurations.

This module provides classes and utilities for managing PostgreSQL connection
profiles that contain connection metadata, authentication configurations, and
access tokens. It supports loading, modifying, and saving profile files in JSON
format with proper authentication token management.

The module includes:
    - TokenName: Enumeration for token identifiers
    - AuthToken: Data class for individual authentication tokens
    - AuthTokens: Container for multiple authentication tokens
    - AuthConfig: Configuration for authentication settings
    - ProfileManager: Main class for profile file operations

Example:

```python
    from wspy.utils.profile import ProfileManager, TokenName, AuthConfig, AuthTokens

    with ProfileManager("profile.json") as pm:
        # Update authentication tokens
        tokens = pm.get_auth_tokens("connection_name")
        tokens.update_token(TokenName.TOKEN_1, "new_token_value", "Token Display Name")
        pm.set_auth_tokens("connection_name", tokens)

        # Update authentication configuration
        config = pm.get_auth_config("connection_name")
        config.authScriptCommand = "echo 'authentication script'"
        config.authExpiresAfterMins = 60
        pm.set_auth_config("connection_name", config)
```
"""

import copy
from functools import cached_property
from typing import Any, Generator, Self
from dataclasses import dataclass, field
from enum import StrEnum

import json

from wspy.utils.log import _internal_log


class TokenName(StrEnum):
    """Enumeration for authentication token identifiers.

    Provides standardized names for accessing different token slots
    in the authentication configuration.

    Attributes:
        TOKEN_1: First token slot identifier.
        TOKEN_2: Second token slot identifier.
        TOKEN_3: Third token slot identifier.
    """

    TOKEN_1 = "token_1"
    TOKEN_2 = "token_2"
    TOKEN_3 = "token_3"


MAX_AUTH_TOKEN_COUNT = len(TokenName)


@dataclass
class AuthToken:
    """Represents an authentication token with its display name.

    This data class encapsulates a single authentication token along with
    a human-readable display name for identification purposes.

    Attributes:
        value: The token value string.
        displayName: Human-readable name for the token.
    """

    value: str = ""
    displayName: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert the AuthToken to a JSON-serializable dictionary.

        Returns:
            Dictionary containing the token value and display name.
        """
        return {"value": self.value, "displayName": self.displayName}

    @classmethod
    def skeleton(cls) -> Self:
        return cls(value="", displayName="")

    @classmethod
    def from_json(cls, d: dict) -> Self:
        return cls(
            value=d.get("value", ""),
            displayName=d.get("displayName", ""),
        )

    def __eq__(self, other: Self) -> bool:
        return self.to_dict() == other.to_dict()

    def __ne__(self, other: Self) -> bool:
        return self.to_dict() != other.to_dict()

    def __hash__(self) -> int:
        return hash(self.to_dict())


class AuthTokens:
    """Container for multiple authentication tokens.

    This data class manages up to three authentication tokens, providing
    methods to update individual tokens and convert the entire container
    to/from JSON format.

    Attributes:
        token_1: First authentication token.
        token_2: Second authentication token.
        token_3: Third authentication token.
    """

    def __init__(self, **tokens: dict[str, AuthToken]):
        """
        Initialize AuthTokens with optional named AuthToken arguments.
        Each kwarg name should be a TokenName: 'token_1', 'token_2', or 'token_3'.
        """
        self._token_map = {}

        # seed map with defaults
        for token_name in TokenName:
            self._token_map[token_name] = AuthToken.skeleton()

        for token_name, auth_token_obj in tokens.items():
            if token_name not in TokenName:
                raise ValueError(f"Invalid token name: {token_name}")

            if not isinstance(auth_token_obj, AuthToken):
                raise ValueError(f"Invalid auth token object: {auth_token_obj}")

            token_name = TokenName(token_name)
            self._token_map[token_name] = auth_token_obj

    def items(self) -> Generator[tuple[str, AuthToken], None, None]:
        """Yield (TokenName, AuthToken) pairs for all tokens."""
        for token_name, auth_token_obj in self._token_map.items():
            yield (token_name, auth_token_obj)

    def update_token(self, token_name: TokenName, value: str, displayName: str) -> Self:
        """Update a specific token with new values.

        Args:
            token_name: Name of the token attribute to update (e.g., 'token_1').
            value: New token value.
            displayName: New display name for the token.

        Returns:
            Self for method chaining.
        """
        self._token_map[token_name] = AuthToken(value=value, displayName=displayName)
        return self

    def to_dict(self) -> dict[str, Any]:
        """Convert all tokens to a JSON-serializable dictionary.

        Returns:
            Dictionary containing all token data.
        """
        return {k.value: v.to_dict() for k, v in self._token_map.items()}

    @classmethod
    def from_json(cls, config: dict[str, Any]) -> Self:
        """Create AuthTokens instance from JSON configuration.

        Args:
            config: Dictionary containing token configuration data.

        Returns:
            New AuthTokens instance populated from the configuration.
        """

        auth_tokens = cls()
        for token_name, token_dict in config.items():
            auth_tokens.update_token(
                token_name=TokenName(token_name),
                value=token_dict["value"],
                displayName=token_dict["displayName"],
            )

        return auth_tokens

    @classmethod
    def skeleton(cls) -> "AuthTokens":
        return cls()


@dataclass
class AuthConfig:
    """Configuration for authentication settings.

    This data class holds authentication-related configuration including
    script commands and token expiration settings.

    Attributes:
        authScriptCommand: Command to execute for authentication.
        authExpiresAfterMins: Token expiration time in minutes.
    """

    auth_script_command: str = ""
    auth_expires_after_mins: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert the AuthConfig to a JSON-serializable dictionary.

        Returns:
            Dictionary containing authentication configuration.
        """
        return {
            "authScriptCommand": self.auth_script_command,
            "authExpiresAfterMins": self.auth_expires_after_mins,
        }

    @classmethod
    def from_json(cls, config: dict[str, Any]) -> Self:
        """Create AuthConfig instance from JSON configuration.

        Args:
            config: Dictionary containing authentication configuration data.

        Returns:
            New AuthConfig instance populated from the configuration.
        """
        return cls(
            auth_script_command=config.get("authScriptCommand", ""),
            auth_expires_after_mins=config.get("authExpiresAfterMins", 0),
        )

    @classmethod
    def skeleton(cls) -> "AuthConfig":
        return cls(auth_script_command="", auth_expires_after_mins=0)

    def __eq__(self, other: Self) -> bool:
        return self.to_dict() == other.to_dict()

    def __ne__(self, other: Self) -> bool:
        return self.to_dict() != other.to_dict()

    def __hash__(self) -> int:
        return hash(self.to_dict())


@dataclass
class Connection:
    connection_name: str
    connection_string: str
    database_type: str
    dsn: str
    password: str
    user_id: str
    auth_tokens: dict[TokenName, AuthToken] = field(default_factory=dict)
    auth_config: AuthConfig = field(default_factory=AuthConfig.skeleton)

    @classmethod
    def from_json(cls, d: dict) -> Self:
        auth_config = AuthConfig.from_json(d["authConfig"])
        auth_tokens = AuthTokens.from_json(d["authTokens"])

        return cls(
            connection_name=d["connectionName"],
            connection_string=d["connectionString"],
            database_type=d["databaseType"],
            dsn=d["dsn"],
            password=d["password"],
            user_id=d["userId"],
            auth_config=auth_config,
            auth_tokens=auth_tokens,
        )

    def to_dict(self) -> dict:
        return {
            "authConfig": self.auth_config.to_dict(),
            "authTokens": self.auth_tokens.to_dict(),
            "connectionName": self.connection_name,
            "connectionString": self.connection_string,
            "databaseType": self.database_type,
            "dsn": self.dsn,
            "password": self.password,
            "userId": self.user_id,
        }

    def __eq__(self, other: Self) -> bool:
        return self.to_dict() == other.to_dict()

    def __ne__(self, other: Self) -> bool:
        return self.to_dict() != other.to_dict()

    def __hash__(self) -> int:
        return hash(self.to_dict())


ConnectionKey = str


class ConnectionList(list):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._connection_map = {}

    def append(self, connection: Connection) -> ConnectionKey:
        super().append(connection)
        self._connection_map[connection.connection_name] = connection
        return ConnectionKey(connection.connection_name)

    def get(self, connection_name: ConnectionKey) -> Connection:
        return self._connection_map[connection_name]


@dataclass
class Config:
    auth_config: AuthConfig = field(default_factory=AuthConfig.skeleton)
    auth_tokens: AuthTokens = field(default_factory=AuthTokens.skeleton)
    connections: ConnectionList = field(default_factory=ConnectionList)
    red_connection_method: str = ""
    red_connection_string: str = ""
    red_database: str = ""
    red_dsn: str = ""
    red_dsn_architecture: str = ""
    red_server: str = ""
    red_server_port: str = ""
    red_user_id: str = ""
    red_user_pwd: str = ""

    @classmethod
    def from_json(cls, d: dict) -> Self:
        connection_list = ConnectionList()
        for c in d.get("connections", []):
            connection_list.append(Connection.from_json(c))

        return cls(
            auth_config=AuthConfig.from_json(d.get("authConfig", {})),
            auth_tokens=AuthTokens.from_json(d.get("authTokens", {})),
            connections=connection_list,
            red_connection_method=d.get("redConnectionMethod", ""),
            red_connection_string=d.get("redConnectionString", ""),
            red_database=d.get("redDatabase", ""),
            red_dsn=d.get("redDsn", ""),
            red_dsn_architecture=d.get("redDsnArchitecture", ""),
            red_server=d.get("redServer", ""),
            red_server_port=d.get("redServerPort", ""),
            red_user_id=d.get("redUserId", ""),
            red_user_pwd=d.get("redUserPwd", ""),
        )

    def to_dict(self) -> dict:
        return {
            "authConfig": self.auth_config.to_dict(),
            "authTokens": self.auth_tokens.to_dict(),
            "connections": [c.to_dict() for c in self.connections],
            "redConnectionMethod": self.red_connection_method,
            "redConnectionString": self.red_connection_string,
            "redDatabase": self.red_database,
            "redDsn": self.red_dsn,
            "redDsnArchitecture": self.red_dsn_architecture,
            "redServer": self.red_server,
            "redServerPort": self.red_server_port,
            "redUserId": self.red_user_id,
            "redUserPwd": self.red_user_pwd,
        }

    @classmethod
    def skeleton(cls) -> Self:
        return cls(
            auth_config=AuthConfig.skeleton(),
            auth_tokens=AuthTokens.skeleton(),
            connections=list(),
            red_connection_method="",
            red_connection_string="",
            red_database="",
            red_dsn="",
            red_dsn_architecture="",
            red_server="",
            red_server_port="",
            red_user_id="",
            red_user_pwd="",
        )


class ProfileManager:
    """Manages PostgreSQL connection profile files.

    This class handles loading, modifying, and saving PostgreSQL connection
    profiles that contain connection metadata and authentication information.
    It provides a context manager interface for safe file operations and
    supports both dry-run and formatted JSON output modes.

    The ProfileManager can work with both root-level profiles and nested
    connection configurations, automatically handling the different structures.

    Attributes:
        profile_path: Path to the profile JSON file.
        profile: The loaded profile data as a dictionary.
        dry_run: Whether to perform operations without saving to file.
        format_json: Whether to format JSON output with indentation.
    """

    def __init__(self, profile_path: str, dry_run=False, format_json=False, sort_keys=False):
        """Initialize the profile manager.

        Args:
            profile_path: Path to the profile JSON file to load.
            dry_run: If True, operations will not write to the file.
            format_json: If True, JSON output will be formatted with indentation.
        """
        self.profile_path = profile_path

        _internal_log("DEBUG", f"Loading profile from {self.profile_path}")

        with open(self.profile_path, "r") as f:
            self.profile: Config = Config.from_json(json.load(f))

        self.profile_original = copy.deepcopy(self.profile)

        self.dry_run = dry_run
        self.format_json = format_json
        self._sort_keys = sort_keys

    def refresh(self):
        with open(self.profile_path, "r") as f:
            self.profile: Config = Config.from_json(json.load(f))
        self.profile_original = copy.deepcopy(self.profile)

    def __enter__(self):
        """Enter the context manager.

        Returns:
            Self for use in context manager.
        """
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Exit the context manager and flush changes.

        Args:
            exc_type: Exception type if an exception occurred.
            exc_value: Exception value if an exception occurred.
            traceback: Traceback if an exception occurred.
        """
        self.flush()

    @classmethod
    def empty(self, profile_path: str, format_json=False):
        """Create an empty profile file.

        Args:
            profile_path: Path to the profile JSON file to create.
        """
        skeleton = Config.skeleton().to_dict()
        with open(profile_path, "w") as f:
            json.dump(skeleton, f, indent=4 if format_json else None)
        _internal_log("DEBUG", f"Created empty profile at {profile_path}")

    @property
    def root(self) -> Config:
        return self.profile

    def flush(self):
        """Write the profile to the file or display it.

        Args:
            dry_run: If True, only display the profile without writing to file.
            indent: JSON indentation level for pretty printing.
        """
        indent = 4 if self.format_json else None
        if self.dry_run:
            _internal_log("DEBUG", json.dumps(self.profile.to_dict(), indent=indent, sort_keys=self._sort_keys))
            return
        _internal_log("DEBUG", f"Flushing profile to {self.profile_path}, format_json={self.format_json}")

        try:
            with open(self.profile_path, "w") as f:
                json.dump(
                    self.profile.to_dict(),
                    f,
                    indent=indent if self.format_json else None,
                    sort_keys=self._sort_keys,
                )
        except Exception as e:
            _internal_log("ERROR", f"Failed to flush profile to {self.profile_path}: {e}")
            with open(self.profile_path, "w") as f:
                _internal_log("INFO", "Rolling back to original profile")
                json.dump(
                    self.profile_original.to_dict(),
                    f,
                    indent=indent if self.format_json else None,
                    sort_keys=self._sort_keys,
                )
            raise e


if __name__ == "__main__":
    """Example usage of the ProfileManager class.
    
    This section demonstrates how to use the ProfileManager to update
    authentication configurations and tokens in a profile file.
    """
    from pathlib import Path
    import tempfile

    tmp_dir = tempfile.gettempdir()

    PROFILE_PATH = Path(tmp_dir) / "LOCAL_PSQL_REPO.profile"

    if PROFILE_PATH.exists():
        PROFILE_PATH.unlink()
    PROFILE_PATH.write_text("{}")
    print(f"Creating empty profile at {PROFILE_PATH}")
    ProfileManager.empty(PROFILE_PATH, format_json=True)

    with ProfileManager(PROFILE_PATH, dry_run=False, format_json=True, sort_keys=True) as pm:
        auth_config = pm.root.auth_config

        pm.root.auth_tokens.update_token(TokenName.TOKEN_1, "1234567", "my_new_token")

        # create a new connection

        pm.root.connections.append(
            Connection(
                connection_name="my_new_connection",
                connection_string="my_new_connection_string",
                database_type="my_new_database_type",
                dsn="my_new_dsn",
                password="my_new_password",
                user_id="my_new_user_id",
                auth_config=AuthConfig(
                    auth_script_command="echo 'hello'",
                    auth_expires_after_mins=60,
                ),
                auth_tokens=AuthTokens(
                    token_1=AuthToken(value="1234567", displayName="my_new_token"),
                ),
            )
        )

        # update root authConfig
        pm.root.auth_config.auth_script_command = 'python "/path/to/auth_script.py"'
        pm.root.auth_config.auth_expires_after_mins = 60

    valid_json = json.loads(PROFILE_PATH.read_text())
    print(f"Valid JSON: {valid_json == pm.root.to_dict()}")
