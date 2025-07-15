#!/usr/bin/env python3
"""Azure Entra ID token refresh script for PostgreSQL connections.

This script refreshes Azure Entra ID (formerly Azure AD) access tokens for
PostgreSQL database connections stored in a profile file. It uses environment
credentials to authenticate with Azure and updates the profile with fresh tokens.

Dependencies:
    azure-identity: For Azure authentication
    azure.core: For credential management

Example:
    python main.py

The script will:
    1. Load a PostgreSQL profile file
    2. Authenticate with Azure Entra ID using client credentials
    3. Refresh the access token for the specified connection
    4. Update the profile file with the new token
"""

#
# Dependencies:
#   - azure-identity
#

from typing import Any, Self
from dataclasses import dataclass, field
from enum import StrEnum

import json

from wspy.utils.logger import logger


class TokenName(StrEnum):
    TOKEN_1 = "token_1"
    TOKEN_2 = "token_2"
    TOKEN_3 = "token_3"


@dataclass
class AuthToken:
    """Represents an authentication token with its display name.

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

    Attributes:
        profile_path: Path to the profile JSON file.
        profile: The loaded profile data as a dictionary.
        auto_flush: Whether to automatically save changes to file.
        format_json: Whether to format JSON output with indentation.
    """

    def __init__(self, profile_path: str, dry_run=False, format_json=False):
        """Initialize the profile manager.

        Args:
            profile_path: Path to the profile JSON file to load.
            auto_flush: If True, automatically flush the profile to file after changes.
            format_json: If True, format JSON output with indentation.
        """
        self.profile_path = profile_path
        logger.debug(f"Loading profile from {self.profile_path}")

        self.profile: dict[str, Any] = json.load(open(self.profile_path))
        self.dry_run = dry_run
        self.format_json = format_json

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.flush(dry_run=self.dry_run)

    def flush(self, dry_run=False, indent=4):
        """Write the profile to the file or display it.

        Args:
            dry_run: If True, only display the profile without writing to file.
            indent: JSON indentation level for pretty printing.
        """
        if dry_run:
            logger.debug(json.dumps(self.profile, indent=indent))
            return
        logger.debug(
            f"Flushing profile to {self.profile_path}, format_json={self.format_json}"
        )
        with open(self.profile_path, "w") as f:
            json.dump(self.profile, f, indent=indent if self.format_json else None)

    def get_connection(self, connection_name: str) -> dict[str, Any]:
        """Get a specific connection from the profile.

        Args:
            connection_name: Name of the connection to retrieve.

        Returns:
            Connection metadata dictionary.

        Raises:
            ValueError: If the connection is not found in the profile.
        """
        logger.debug(f"Getting connection {connection_name} from profile")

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
        logger.debug(
            f"Setting auth config for {connection_name} to {auth_config.to_json()}"
        )

    def get_auth_config(self, connection_name: str) -> AuthConfig:
        """Get authentication configuration for a connection.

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
        logger.debug(
            f"Setting auth tokens for {connection_name} to {auth_tokens.to_json()}"
        )

    def get_auth_tokens(self, connection_name: str) -> AuthTokens:
        """Get authentication tokens for a connection.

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
