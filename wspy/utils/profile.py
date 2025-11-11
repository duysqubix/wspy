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
from typing import Any, Self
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

    def to_json(self) -> dict[str, Any]:
        """Convert the AuthToken to a JSON-serializable dictionary.

        Returns:
            Dictionary containing the token value and display name.
        """
        return {"value": self.value, "displayName": self.displayName}


@dataclass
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

    token_1: AuthToken = field(default_factory=AuthToken)
    token_2: AuthToken = field(default_factory=AuthToken)
    token_3: AuthToken = field(default_factory=AuthToken)

    def update_token(self, token_name: TokenName, value: str, displayName: str) -> Self:
        """Update a specific token with new values.

        Args:
            token_name: Name of the token attribute to update (e.g., 'token_1').
            value: New token value.
            displayName: New display name for the token.

        Returns:
            Self for method chaining.
        """
        setattr(self, token_name.value, AuthToken(value=value, displayName=displayName))
        return self

    def to_json(self) -> dict[str, Any]:
        """Convert all tokens to a JSON-serializable dictionary.

        Returns:
            Dictionary containing all token data.
        """
        return {
            "token_1": self.token_1.to_json(),
            "token_2": self.token_2.to_json(),
            "token_3": self.token_3.to_json(),
        }

    @classmethod
    def from_json(cls, config: dict[str, Any]) -> Self:
        """Create AuthTokens instance from JSON configuration.

        Args:
            config: Dictionary containing token configuration data.

        Returns:
            New AuthTokens instance populated from the configuration.
        """
        return cls(
            token_1=AuthToken(
                value=config.get("token_1", ""),
                displayName=config.get("token_1_displayName", ""),
            ),
            token_2=AuthToken(
                value=config.get("token_2", ""),
                displayName=config.get("token_2_displayName", ""),
            ),
            token_3=AuthToken(
                value=config.get("token_3", ""),
                displayName=config.get("token_3_displayName", ""),
            ),
        )


@dataclass
class AuthConfig:
    """Configuration for authentication settings.

    This data class holds authentication-related configuration including
    script commands and token expiration settings.

    Attributes:
        authScriptCommand: Command to execute for authentication.
        authExpiresAfterMins: Token expiration time in minutes.
    """

    authScriptCommand: str = ""
    authExpiresAfterMins: int = 0

    def to_json(self) -> dict[str, Any]:
        """Convert the AuthConfig to a JSON-serializable dictionary.

        Returns:
            Dictionary containing authentication configuration.
        """
        return {
            "authScriptCommand": self.authScriptCommand,
            "authExpiresAfterMins": self.authExpiresAfterMins,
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
            authScriptCommand=config.get("authScriptCommand", ""),
            authExpiresAfterMins=config.get("authExpiresAfterMins", 0),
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

    @classmethod
    def empty(self, profile_path: str):
        """Create an empty profile file.

        Args:
            profile_path: Path to the profile JSON file to create.
        """
        skeleton = {
            "redConnectionMethod": "Advanced Connect",
            "redServerPort": "",
            "redUserId": "",
            "redUserPwd": "",
            "redConnectionString": "",
            "redServer": "",
            "redDsn": "",
            "redDatabase": "",
            "redDsnArchitecture": "",
            "connections": [],
        }
        with open(profile_path, "w") as f:
            json.dump(skeleton, f)

    def __init__(self, profile_path: str, dry_run=False, format_json=False):
        """Initialize the profile manager.

        Args:
            profile_path: Path to the profile JSON file to load.
            dry_run: If True, operations will not write to the file.
            format_json: If True, JSON output will be formatted with indentation.
        """
        self.profile_path = profile_path
        _internal_log("DEBUG", f"Loading profile from {self.profile_path}")
        with open(self.profile_path, "r") as f:
            self.profile: dict[str, Any] = json.load(f)

        self.profile_original = copy.deepcopy(self.profile)
        self.dry_run = dry_run
        self.format_json = format_json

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
        self.flush(dry_run=self.dry_run)

    def flush(self, dry_run=False, indent=4):
        """Write the profile to the file or display it.

        Args:
            dry_run: If True, only display the profile without writing to file.
            indent: JSON indentation level for pretty printing.
        """
        if dry_run:
            _internal_log("DEBUG", json.dumps(self.profile, indent=indent))
            return
        _internal_log("DEBUG", f"Flushing profile to {self.profile_path}, format_json={self.format_json}")

        try:
            with open(self.profile_path, "w") as f:
                json.dump(self.profile, f, indent=indent if self.format_json else None)
        except Exception as e:
            _internal_log("ERROR", f"Failed to flush profile to {self.profile_path}: {e}")
            with open(self.profile_path, "w") as f:
                _internal_log("INFO", "Rolling back to original profile")
                json.dump(self.profile_original, f, indent=indent if self.format_json else None)
            raise e

    def get_connection(self, connection_name: str) -> dict[str, Any]:
        """Get a specific connection from the profile.

        Args:
            connection_name: Name of the connection to retrieve. Use "root" for
                the root-level profile configuration.

        Returns:
            Connection metadata dictionary.

        Raises:
            ValueError: If the connection is not found in the profile.
        """
        _internal_log("DEBUG", f"Getting connection {connection_name} from profile")

        if connection_name.lower() == "root":
            return self.profile

        for c in self.profile["connections"]:
            if c["connectionName"] == connection_name:
                return c

        raise ValueError(f"Connection {connection_name} not found in profile")

    def set_auth_config(self, connection_name: str, auth_config: AuthConfig):
        """Set authentication configuration for a connection.

        Args:
            connection_name: Name of the connection to update.
            auth_config: Authentication configuration to set.
        """
        conn = self.get_connection(connection_name)
        conn["authConfig"] = auth_config.to_json()
        _internal_log("DEBUG", f"Setting auth config for {connection_name}")

    def get_auth_config(self, connection_name: str) -> AuthConfig:
        """Get authentication configuration for a connection.

        If no authentication configuration exists for the connection, a new
        empty configuration will be created and saved.

        Args:
            connection_name: Name of the connection to retrieve config for.

        Returns:
            Authentication configuration for the connection.
        """
        conn = self.get_connection(connection_name)
        if not conn.get("authConfig", {}):
            auth = AuthConfig()
            self.set_auth_config(connection_name, auth)
            return auth

        return AuthConfig.from_json(conn["authConfig"])

    def set_auth_tokens(self, connection_name: str, auth_tokens: AuthTokens):
        """Set authentication tokens for a connection.

        Args:
            connection_name: Name of the connection to update.
            auth_tokens: Authentication tokens to set.
        """
        conn = self.get_connection(connection_name)
        conn["authTokens"] = auth_tokens.to_json()
        _internal_log("DEBUG", f"Setting auth tokens for {connection_name}")

    def get_auth_tokens(self, connection_name: str) -> AuthTokens:
        """Get authentication tokens for a connection.

        If no authentication tokens exist for the connection, an empty
        AuthTokens instance will be returned.

        Args:
            connection_name: Name of the connection to retrieve tokens for.

        Returns:
            Authentication tokens for the connection.
        """
        conn = self.get_connection(connection_name)
        if not conn.get("authTokens", {}):
            return AuthTokens()
        return AuthTokens.from_json(conn["authTokens"])


if __name__ == "__main__":
    """Example usage of the ProfileManager class.
    
    This section demonstrates how to use the ProfileManager to update
    authentication configurations and tokens in a profile file.
    """
    PROFILE_PATH = "./LOCAL_PSQL_REPO.profile"
    CONNECTION_NAME = "Database Source System"

    # jdata = json.load(open(PROFILE_PATH))
    with ProfileManager(PROFILE_PATH, dry_run=True, format_json=True) as pm:
        auth_config = pm.get_auth_config(CONNECTION_NAME)

        auth_tokens = pm.get_auth_tokens(CONNECTION_NAME)
        auth_tokens.update_token(TokenName.TOKEN_1, "1234556", "my_new_token")
        pm.set_auth_tokens(CONNECTION_NAME, auth_tokens)

        # update root
        auth_tokens = pm.get_auth_tokens("root")
        auth_tokens.update_token(TokenName.TOKEN_1, "1234556", "my_new_token")
        pm.set_auth_tokens("root", auth_tokens)
        auth_config = pm.get_auth_config("root")
        auth_config.authScriptCommand = "echo 'hello'"
        pm.set_auth_config("root", auth_config)
