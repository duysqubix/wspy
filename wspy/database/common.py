"""Cross-platform helpers for discovering RED database connection settings.

Overview
--------

The :mod:`wspy.database.common` module abstracts WhereScape RED connection
discovery. It can read DSN entries from the Windows registry, parse Linux
``odbc.ini`` files, or fall back to libpq-style environment variables. PGPASS
management helpers round out the utilities.

Examples
--------

Checking platform helpers:

.. doctest::

    >>> from wspy.database.common import is_windows
    >>> isinstance(is_windows(), bool)
    True
"""

import os
import configparser
import re
from dataclasses import dataclass

from pathlib import Path

from wspy.utils.log import _internal_log

__all__ = [
    "is_windows",
    "is_linux",
    "get_windows_odbc_connstr",
    "get_linux_odbc_connstr",
    "get_odbc_connstr",
    "get_env_connstr",
    "PGFileEntry",
    "PGFileManager",
]

winreg = None


def is_windows() -> bool:
    """Return ``True`` when running on Windows."""
    return os.name == "nt"


def is_linux() -> bool:
    """Return ``True`` when running on Linux or other non-Windows OSes."""
    return not is_windows()


if is_windows():
    try:
        import winreg
    except ImportError:
        raise ImportError("winreg is not available")


def get_windows_odbc_connstr(dsn: str, **additional_args) -> dict[str, str]:
    """Retrieve ODBC connection parameters from the Windows registry.

    Parameters
    ----------
    dsn : str
        Data Source Name to look up in the registry.
    **additional_args
        Additional registry value names to retrieve (for example,
        ``{"sslrootcert": "sslrootcert"}``).

    Returns
    -------
    dict[str, str]
        Connection parameters keyed by ``host``, ``port``, ``dbname``, etc.

    Raises
    ------
    ValueError
        If called on a non-Windows system.
    FileNotFoundError
        If the DSN is not found in either HKCU or HKLM.
    Exception
        Propagated for other registry access errors.
    """
    if not is_windows():
        raise ValueError("get_windows_odbc_connstr is only available on Windows")

    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"SOFTWARE\ODBC\ODBC.INI\{dsn}", 0, winreg.KEY_READ)
    except FileNotFoundError:
        _internal_log("INFO", f"ODBC connection registry not found for Current User: {dsn}")
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\ODBC\ODBC.INI\{dsn}", 0, winreg.KEY_READ)
        except FileNotFoundError:
            _internal_log("INFO", "ODBC connection registry not found for Local Machine")
            raise FileNotFoundError(f"ODBC connection registry not found for {dsn}")
    except Exception as e:
        _internal_log("ERROR", f"Error opening registry key: {e}")
        raise e

    host = winreg.QueryValueEx(key, "servername")
    port = winreg.QueryValueEx(key, "port")
    dbname = winreg.QueryValueEx(key, "database")
    username = winreg.QueryValueEx(key, "uid")
    password = winreg.QueryValueEx(key, "password")
    sslmode = winreg.QueryValueEx(key, "sslmode")

    additional_args = {k: winreg.QueryValueEx(key, v) for k, v in additional_args.items()}

    all_args = {
        "host": host,
        "port": port,
        "dbname": dbname,
        "uid": username,
        "password": password,
        "sslmode": sslmode,
        **additional_args,
    }
    return {k: v[0] for k, v in all_args.items()}


def get_linux_odbc_connstr(dsn: str, odbc_path: str = "/etc/odbc.ini", **additional_args) -> dict[str, str]:
    """Retrieve ODBC connection parameters from a Linux ODBC ini file.

    Parameters
    ----------
    dsn : str
        Data Source Name to look up in the ini file.
    odbc_path : str, optional
        Path to the ODBC ini file. Defaults to ``/etc/odbc.ini``.
    **additional_args
        Additional ini keys to retrieve.

    Returns
    -------
    dict[str, str]
        Dictionary of connection parameters.

    Raises
    ------
    FileNotFoundError
        If the ini file does not exist.
    ValueError
        If the DSN is not found in the ini file.
    Exception
        Propagated for other config parsing errors.
    """
    odbc_path = Path(odbc_path)

    if not odbc_path.exists():
        raise FileNotFoundError(f"ODBC connection registry not found at {odbc_path}")

    config = configparser.ConfigParser()

    try:
        config.read(odbc_path)

        if dsn not in config:
            raise ValueError(f"DSN {dsn} not found in ODBC Registry: {odbc_path}")

        server = config[dsn]["Servername"]
        port = config[dsn]["Port"]
        database = config[dsn]["Database"]
        username = config[dsn]["UID"]
        password = config[dsn]["Password"]
        sslmode = config[dsn]["SSLMode"]

        additional_args = {k: config[dsn][v] for k, v in additional_args.items()}

        return {
            "host": server,
            "port": port,
            "dbname": database,
            "uid": username,
            "password": password,
            "sslmode": sslmode,
            **additional_args,
        }

    except Exception as e:
        _internal_log("ERROR", f"Error reading ODBC connection registry: {repr(e)}")
        raise e


def get_odbc_connstr(dsn: str, **additional_args) -> dict[str, str]:
    """Return DSN-driven connection arguments for the current platform.

    Parameters
    ----------
    dsn : str
        Name of the DSN entry.
    **additional_args
        Additional key/value pairs to hydrate from the underlying registry or
        config file.

    Returns
    -------
    dict[str, str]
        Connection dictionary compatible with :func:`psycopg.connect`.
    """
    if is_windows():
        return get_windows_odbc_connstr(dsn, **additional_args)
    else:
        return get_linux_odbc_connstr(dsn, **additional_args)


def get_env_connstr(**additional_args) -> dict[str, str]:
    """Retrieve database connection parameters from environment variables.

    Parameters
    ----------
    **additional_args
        Additional environment variable names to retrieve (keyed by desired
        return dictionary keys).

    Returns
    -------
    dict[str, str]
        Dictionary of connection parameters with keys such as ``host``,
        ``dbname``, and ``uid``.

    Raises
    ------
    ValueError
        If any required environment variable is not set.

    Examples
    --------

    .. doctest::
       :options: +NORMALIZE_WHITESPACE

        >>> import os
        >>> from wspy.database.common import get_env_connstr
        >>> saved = {k: os.environ.get(k) for k in ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD", "PGSSLMODE")}
        >>> os.environ.update({
        ...     "PGHOST": "localhost",
        ...     "PGPORT": "5432",
        ...     "PGDATABASE": "red",
        ...     "PGUSER": "admin",
        ...     "PGPASSWORD": "secret",
        ...     "PGSSLMODE": "prefer",
        ... })
        >>> conn = get_env_connstr()
        >>> conn["host"], conn["uid"]
        ('localhost', 'admin')
    """
    additional_args = {k: os.getenv(k) for k in additional_args}

    conn_args = {
        "PGHOST": os.getenv("PGHOST"),
        "PGPORT": os.getenv("PGPORT"),
        "PGDATABASE": os.getenv("PGDATABASE"),
        "PGUSER": os.getenv("PGUSER"),
        "PGPASSWORD": os.getenv("PGPASSWORD"),
        "PGSSLMODE": os.getenv("PGSSLMODE"),
    }

    if not all(conn_args.values()):
        err_msg = (
            "Unable to obtain connection arguments from environment variables. Following were found not to be set: "
        )
        null_args = [k for k, v in conn_args.items() if v is None]
        raise ValueError(f"{err_msg} {null_args}")

    conn_args = {
        "host": conn_args["PGHOST"],
        "port": conn_args["PGPORT"],
        "dbname": conn_args["PGDATABASE"],
        "uid": conn_args["PGUSER"],
        "password": conn_args["PGPASSWORD"],
        "sslmode": conn_args["PGSSLMODE"],
        **additional_args,
    }

    return conn_args


@dataclass
class PGFileEntry:
    """Representation of a `.pgpass` entry with automatic escaping.

    Parameters
    ----------
    hostname : str
        Hostname or ``*`` wildcard.
    port : str
        Port number (string form).
    database : str
        Database name filter.
    username : str
        Database username.
    password : str
        Password stored in the entry.

    Examples
    --------

    .. doctest::

        >>> from wspy.database.common import PGFileEntry
        >>> entry = PGFileEntry("host", "5432", "db", "user", "pa:ss")
        >>> entry.password  # colon is escaped
        'pa\\\\:ss'
    """

    hostname: str
    port: str
    database: str
    username: str
    password: str

    def _clean_str(self, s: str) -> str:
        """Escape reserved characters according to `.pgpass` rules."""
        s = str(s).replace("\\\\", "\\").replace("\\:", ":")
        return s.replace("\\", "\\\\").replace(":", "\\:")

    def __post_init__(self):
        """Normalize values after dataclass initialization."""
        self.hostname = self._clean_str(self.hostname)
        self.database = self._clean_str(self.database)
        self.username = self._clean_str(self.username)
        self.password = self._clean_str(self.password)

    def __eq__(self, other: object) -> bool:
        """Return ``True`` if host+port+database match another entry."""
        if not isinstance(other, PGFileEntry):
            raise ValueError(f"Cannot compare PGFileEntry with {type(other)}")

        return self.hostname == other.hostname and self.port == other.port and self.database == other.database


class PGFileManager:
    """Context manager that reads, updates, and writes `.pgpass` entries.

    Examples
    --------

    .. doctest::

        >>> import tempfile
        >>> from pathlib import Path
        >>> from wspy.database.common import PGFileEntry, PGFileManager
        >>> tmp = Path(tempfile.gettempdir()) / "pgpass_doctest"
        >>> tmp.unlink(missing_ok=True)
        >>> entry = PGFileEntry("localhost", "5432", "*", "user", "topsecret")
        >>> with PGFileManager(tmp) as mgr:
        ...     mgr.upsert(entry)
        ...     compiled = mgr.compile()
        >>> "localhost:5432:*:user:topsecret" in compiled
        True
        >>> tmp.unlink()
    """

    def __init__(self, pgfile_path: str | Path | None = None, encryptor=None):
        """Create a manager bound to ``pgpass`` or ``pgpass.conf``."""
        if not pgfile_path:
            if os.name == "nt":
                pgfile_path = Path(os.environ["APPDATA"]) / "postgresql" / "pgpass.conf"
            else:
                pgfile_path = Path.home() / ".pgpass"

            # if environment var is defined, that takes priority
            if os.environ.get("PGPASSFILE"):
                pgfile_path = os.environ["PGPASSFILE"]

        self.pgfile_path = Path(pgfile_path)
        self.entries: list[PGFileEntry] = []

    def __enter__(self):
        """Load entries when entering the context manager."""
        if not self.pgfile_path.exists():
            self.pgfile_path.parent.mkdir(parents=True, exist_ok=True)
            self.pgfile_path.touch()

        self.read()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Write any changes when exiting the context manager."""
        self.flush()

    def read(self) -> list[PGFileEntry]:
        """Parse the backing file into :class:`PGFileEntry` records."""
        with open(self.pgfile_path, "r") as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue

                parts = re.split(r"(?<!\\):", line.strip())
                if not len(parts) == 5:
                    raise ValueError(f"Invalid line in pgpass file: {line}")
                self.entries.append(PGFileEntry(*parts))

        return self.entries

    def compile(self) -> str:
        """Render entries in `.pgpass` format separated by newlines."""
        return "\n".join(
            [
                f"{entry.hostname}:{entry.port}:{entry.database}:{entry.username}:{entry.password}"
                for entry in self.entries
            ]
        )

    def upsert(self, entry: PGFileEntry):
        """Insert or replace an entry matching the same host/port/database."""
        if not self.entries:
            self.entries.append(entry)
            return

        for existing_entry in self.entries:
            if entry == existing_entry:
                self.entries.remove(existing_entry)
                break

        self.entries.append(entry)

    def remove(self, entry: PGFileEntry):
        """Remove an entry if it matches host/port/database of ``entry``."""
        for existing_entry in self.entries:
            if entry == existing_entry:
                self.entries.remove(existing_entry)

    def flush(self):
        """Write the current entry list to disk."""
        with open(self.pgfile_path, "w") as f:
            f.write(self.compile())
