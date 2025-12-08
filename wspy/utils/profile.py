#!/usr/bin/env python3
"""Module for managing WhereScape RED profiles.

The module encapsulates serialization helpers and a high-level profile manager
for the JSON structures produced by WhereScape RED.  It ensures that profile
files can be loaded, mutated, and written back with a consistent schema so that
authentication tokens, connection-level overrides, and DSN information stay in
sync.

The main building blocks are:

* :class:`TokenName` – canonical token identifiers.
* :class:`AuthToken` / :class:`AuthTokens` – token payload containers.
* :class:`AuthConfig` – execution metadata for authentication scripts.
* :class:`ProfileManager` – context manager that performs safe file IO.

Typical usage keeps mutations scoped to the context manager:

.. doctest::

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
    >>> manager.root.auth_config.auth_script_command
    'echo authenticated'
"""

import copy
from typing import Any, Generator, Self
from dataclasses import dataclass, field, fields
from enum import StrEnum

import json

from wspy.utils.log import _internal_log

__all__ = [
    "TokenName",
    "AuthToken",
    "AuthTokens",
    "AuthConfig",
    "Connection",
    "ConnectionList",
    "Config",
    "ProfileManager",
]


class TokenName(StrEnum):
    """Canonical authentication token identifiers.

    The enum exposes stable keys used throughout WhereScape profile files, so
    downstream code does not need to hard-code string literals.

    :cvar str TOKEN_1: First token slot identifier.
    :cvar str TOKEN_2: Second token slot identifier.
    :cvar str TOKEN_3: Third token slot identifier.

    .. doctest::

        >>> from wspy.utils.profile import TokenName
        >>> TokenName.TOKEN_1.value
        'token_1'
    """

    TOKEN_1 = "token_1"
    TOKEN_2 = "token_2"
    TOKEN_3 = "token_3"


MAX_AUTH_TOKEN_COUNT = len(TokenName)


@dataclass
class AuthToken:
    """Encapsulates a single authentication token.

    :ivar str value: Opaque token string stored in the profile.
    :ivar str displayName: Friendly label that helps operators identify tokens.

    .. doctest::

        >>> from wspy.utils.profile import AuthToken
        >>> token = AuthToken(value="secret", displayName="Primary client secret")
        >>> token.to_dict()["value"]
        'secret'
    """

    value: str = ""
    displayName: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation.

        :return: Mapping with ``value`` and ``displayName`` keys.
        :rtype: dict[str, Any]
        """
        return {"value": self.value, "displayName": self.displayName}

    @classmethod
    def skeleton(cls) -> Self:
        """Return an empty token ready for incremental population."""
        return cls(value="", displayName="")

    @classmethod
    def from_json(cls, d: dict) -> Self:
        """Hydrate a token from a dictionary produced by :meth:`to_dict`."""
        return cls(
            value=d.get("value", ""),
            displayName=d.get("displayName", ""),
        )

    def __eq__(self, other: Self) -> bool:
        return self.to_dict() == other.to_dict()

    def __ne__(self, other: Self) -> bool:
        return self.to_dict() != other.to_dict()

    def __hash__(self) -> int:
        val = str(self.to_dict())
        return hash(val)


class AuthTokens:
    """Manage the set of optional authentication tokens.

    The container normalizes token names to :class:`TokenName` instances and
    guarantees that all slots always exist, even if they are empty.

    .. doctest::

        >>> from wspy.utils.profile import AuthTokens, TokenName
        >>> tokens = AuthTokens()
        >>> _ = tokens.update_token(TokenName.TOKEN_1, "abc", "Primary token")
        >>> tokens.to_dict()["token_1"]["displayName"]
        'Primary token'
    """

    def __init__(self, **tokens: dict[str, AuthToken]):
        """
        :param tokens: Keyword arguments mapping token slot names to
            :class:`AuthToken` instances, e.g. ``token_1=AuthToken(...)``.
        """
        self._token_map = {}

        # seed map with defaults
        for token_name in TokenName:
            self._token_map[token_name] = AuthToken.skeleton()

        for token_name, auth_token_obj in tokens.items():
            if token_name not in TokenName:
                raise ValueError(f"Invalid token name: {token_name}")

            if not isinstance(auth_token_obj, AuthToken):
                raise TypeError(f"Invalid auth token object: {auth_token_obj}")

            token_name = TokenName(token_name)
            self._token_map[token_name] = auth_token_obj

    def items(self) -> Generator[tuple[str, AuthToken], None, None]:
        """Yield ``(TokenName, AuthToken)`` pairs for all slots."""
        for token_name, auth_token_obj in self._token_map.items():
            yield (token_name, auth_token_obj)

    def update_token(self, token_name: TokenName, value: str, displayName: str) -> Self:
        """Replace a specific token.

        :param TokenName token_name: Slot identifier to update.
        :param str value: New token payload.
        :param str displayName: Friendly label for the UI.
        :return: Self to support fluent chaining.
        :rtype: AuthTokens
        """
        self._token_map[token_name] = AuthToken(value=value, displayName=displayName)
        return self

    def to_dict(self) -> dict[str, Any]:
        """Serialize all tokens using profile field names."""
        return {k.value: v.to_dict() for k, v in self._token_map.items()}

    @classmethod
    def from_json(cls, config: dict[str, Any]) -> Self:
        """Create tokens from a profile fragment.

        :param dict[str, Any] config: Mapping produced by :meth:`to_dict`.
        :return: Container with hydrated :class:`AuthToken` instances.
        :rtype: AuthTokens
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
        """Return a container with three empty token slots."""
        return cls()


@dataclass
class AuthConfig:
    """Execution metadata for WhereScape authentication scripts.

    :ivar str auth_script_command: Command or script invoked to refresh tokens.
    :ivar int auth_expires_after_mins: Cache duration before the script must run again.

    .. doctest::

        >>> from wspy.utils.profile import AuthConfig
        >>> config = AuthConfig(auth_script_command="python auth.py", auth_expires_after_mins=15)
        >>> config.to_dict()["authExpiresAfterMins"]
        15
    """

    auth_script_command: str = ""
    auth_expires_after_mins: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize the configuration using profile field names."""
        return {
            "authScriptCommand": self.auth_script_command,
            "authExpiresAfterMins": self.auth_expires_after_mins,
        }

    @classmethod
    def from_json(cls, config: dict[str, Any]) -> Self:
        """Hydrate configuration from a profile fragment."""
        return cls(
            auth_script_command=config.get("authScriptCommand", ""),
            auth_expires_after_mins=config.get("authExpiresAfterMins", 0),
        )

    @classmethod
    def skeleton(cls) -> "AuthConfig":
        """Return a config object with empty defaults."""
        return cls(auth_script_command="", auth_expires_after_mins=0)

    def __eq__(self, other: Self) -> bool:
        return self.to_dict() == other.to_dict()

    def __ne__(self, other: Self) -> bool:
        return self.to_dict() != other.to_dict()

    def __hash__(self) -> int:
        return hash(str(self.to_dict()))


@dataclass
class Connection:
    """Representation of a WhereScape connection entry.

    :ivar str connection_name: Label displayed inside WhereScape.
    :ivar str connection_string: ODBC/ADO connection string.
    :ivar str password: Credential persisted in the profile.
    :ivar str user_id: Login identifier.
    :ivar AuthTokens auth_tokens: Token overrides scoped to this connection.
    :ivar AuthConfig auth_config: Execution metadata scoped to this connection.

    .. doctest::

        >>> from wspy.utils.profile import Connection, AuthConfig, AuthTokens
        >>> connection = Connection(
        ...     connection_name="analytics",
        ...     connection_string="DSN=meta",
        ...     password="secret",
        ...     user_id="etl",
        ...     auth_tokens=AuthTokens.skeleton(),
        ...     auth_config=AuthConfig.skeleton(),
        ... )
        >>> connection.to_dict()["connectionName"]
        'analytics'
    """

    connection_name: str = field(default_factory=str)
    connection_string: str = field(default_factory=str)
    password: str = field(default_factory=str)
    user_id: str = field(default_factory=str)
    auth_tokens: AuthTokens = field(default_factory=AuthTokens.skeleton())
    auth_config: AuthConfig = field(default_factory=AuthConfig.skeleton)

    def __post_init__(self):
        for name in self.__annotations__.keys():
            match name:
                case "connection_name" | "connection_string" | "password" | "user_id":
                    if not isinstance(getattr(self, name), str):
                        current_type = type(getattr(self, name))
                        _internal_log("EXCEPTION", f"The field `{name}` is not of type str ({current_type})")
                        raise TypeError
                case "auth_tokens":
                    if not isinstance(getattr(self, name), AuthTokens):
                        current_type = type(getattr(self, name))
                        _internal_log("EXCEPTION", f"The field `{name}` is not of type str ({current_type})")
                        raise TypeError
                case _:
                    _internal_log("WARNING", "Unknown memeber")

    @classmethod
    def from_json(cls, d: dict) -> Self:
        """Create a :class:`Connection` from a JSON fragment."""
        auth_config = AuthConfig.from_json(d.get("authConfig", AuthConfig.skeleton().to_dict()))
        auth_tokens = AuthTokens.from_json(d.get("authTokens", AuthTokens.skeleton().to_dict()))

        required_fields = {
            "connectionName",
            "connectionString",
            "password",
            "userId",
        }

        provided_fields = tuple(d.keys())

        valid = True
        for r in required_fields:
            if r not in provided_fields:
                _internal_log("ERROR", f"Missing field `{r}`")
                valid = False

        if not valid:
            raise ValueError("Connection object missing required fields")

        return cls(
            connection_name=d["connectionName"],
            connection_string=d["connectionString"],
            password=d["password"],
            user_id=d["userId"],
            auth_config=auth_config,
            auth_tokens=auth_tokens,
        )

    def to_dict(self) -> dict:
        """Serialize the connection in the exact layout expected by RED."""

        return {
            "authConfig": self.auth_config.to_dict(),
            "authTokens": self.auth_tokens.to_dict(),
            "connectionName": self.connection_name,
            "connectionString": self.connection_string,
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
    """List-like container that also permits O(1) name lookups.

    .. doctest::

        >>> from wspy.utils.profile import ConnectionList, Connection, AuthConfig, AuthTokens
        >>> connections = ConnectionList()
        >>> key = connections.append(
        ...     Connection(
        ...         connection_name="warehouse",
        ...         connection_string="DSN=meta",
        ...         password="secret",
        ...         user_id="etl",
        ...         auth_tokens=AuthTokens.skeleton(),
        ...         auth_config=AuthConfig.skeleton(),
        ...     )
        ... )
        >>> key
        'warehouse'
        >>> connections.get("warehouse").user_id
        'etl'
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._connection_map = {}

    def append(self, connection: Connection) -> ConnectionKey:
        """
        Append and index a :class:`Connection` by name.

        :param Connection connection: Connection to store.
        :return: The string key used for the lookup map.
        :rtype: ConnectionKey
        """
        super().append(connection)
        self._connection_map[connection.connection_name] = connection
        return ConnectionKey(connection.connection_name)

    def get(self, connection_name: ConnectionKey) -> Connection:
        """
        Return a connection by its name.

        :param ConnectionKey connection_name: Friendly name used in the profile.
        :raises KeyError: When the connection does not exist.
        """
        return self._connection_map[connection_name]


@dataclass
class Config:
    """Top-level profile payload parsed from disk.

    :ivar AuthConfig auth_config: Default authentication configuration
        applied when a connection does not override it.
    :ivar AuthTokens auth_tokens: Default authentication tokens.
    :ivar ConnectionList connections: Child connections contained in the profile.
    :ivar str red_connection_method: How RED connects to the meta repository.
    :ivar str red_connection_string: Connection string used by the scheduler.
    :ivar str red_database: Database name.
    :ivar str red_dsn: DSN leveraged by RED.
    :ivar str red_dsn_architecture: CPU architecture for the DSN.
    :ivar str red_server: Server host name.
    :ivar str red_server_port: Port number for ``red_server``.
    :ivar str red_user_id: Username for the RED repository.
    :ivar str red_user_pwd: Password for :attr:`red_user_id`.

    .. doctest::

        >>> from wspy.utils.profile import Config
        >>> config = Config.skeleton()
        >>> isinstance(config.connections, list)
        True
    """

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
        """Create a :class:`Config` from a JSON document."""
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
        """Serialize the configuration tree back to primitive types."""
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
        """Return a configuration pre-populated with empty defaults."""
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
    """Context manager for safely editing WhereScape profile files.

    The manager deserializes :class:`Config`, exposes it through :attr:`root`,
    and flushes modifications back to disk on exit unless ``dry_run`` is set.
    It also tracks the original payload so failures revert the file contents.

    .. doctest::

        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> from wspy.utils.profile import ProfileManager, TokenName
        >>> with TemporaryDirectory() as tmp_dir:
        ...     profile_path = Path(tmp_dir) / "profile.json"
        ...     ProfileManager.empty(profile_path)
        ...     with ProfileManager(profile_path, dry_run=True, format_json=True) as manager:
        ...         _ = manager.root.auth_tokens.update_token(TokenName.TOKEN_3, "xyz", "Automation token")
        >>> manager.root.auth_tokens.to_dict()["token_3"]["displayName"]
        'Automation token'
    """

    def __init__(self, profile_path: str, dry_run=False, format_json=False, sort_keys=False):
        """Initialize the manager and load the profile.

        :param str profile_path: Path to the JSON profile.
        :param bool dry_run: When ``True`` never writes to disk and instead logs the payload.
        :param bool format_json: When ``True`` pretty prints JSON output.
        :param bool sort_keys: When ``True`` sorts JSON keys for deterministic diffs.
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
        """Reload the profile from disk, discarding in-memory changes."""
        with open(self.profile_path, "r") as f:
            self.profile: Config = Config.from_json(json.load(f))
        self.profile_original = copy.deepcopy(self.profile)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.flush()

    @classmethod
    def empty(self, profile_path: str, format_json=False):
        """
        Create a blank profile file on disk.

        :param str profile_path: Destination path for the new profile.
        :param bool format_json: Whether to pretty print the JSON skeleton.
        """
        skeleton = Config.skeleton().to_dict()
        with open(profile_path, "w") as f:
            json.dump(skeleton, f, indent=4 if format_json else None)
        _internal_log("DEBUG", f"Created empty profile at {profile_path}")

    @property
    def root(self) -> Config:
        """Expose the mutable :class:`Config` tree."""
        return self.profile

    def flush(self):
        """
        Write the profile to disk or log it when ``dry_run`` is set.

        :raises OSError: When writing to disk fails even after rollback.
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
