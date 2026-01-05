"""Database utilities for parameter and metadata management.

Overview
--------

The :mod:`wspy.database.sync` module orchestrates connections to the RED Meta
Repository, handles parameter CRUD operations, and runs ad-hoc queries. It
searches for DSN definitions first (registry or ``odbc.ini``), then falls back
to libpq environment variables such as ``PGHOST`` and ``PGUSER``.

Highlights
----------

- Connection discovery prefers ODBC DSNs, with an automatic fallback to libpq
  environment variables when DSN pieces are missing.
- ``SyncMetaRepo`` exposes a cached ``Parameters`` helper so repeated reads and
  writes avoid redundant database round-trips.
- Result codes from RED stored procs are normalized through :class:`ProcResult`
  for consistent comparisons.

Examples
--------

Working with :class:`ProcResult`:

.. doctest::

    >>> from wspy.database.parameters import ProcResult
    >>> ProcResult.from_int(2) is ProcResult.CREATED
    True

Working with :class:`Parameter` objects independent of a database connection:

.. doctest::

    >>> from wspy.database.parameters import Parameter
    >>> Parameter("staging", name="SOURCE_SCHEMA").p_value
    'staging'
"""

import os
from functools import cached_property
from typing import Any, Optional

import psycopg

from wspy.database.common import (
    get_env_connstr,
    get_linux_odbc_connstr,
    get_windows_odbc_connstr,
    is_windows,
)
from wspy.database.parameters import Parameters
from wspy.utils.log import _internal_log

__all__ = [
    "SyncBaseDB",
    "SyncMetaRepo",
]


class SyncBaseDB:
    """Base class for database synchronization operations.

    This convenience layer centralizes connection creation and provides a
    minimal context manager API for safe resource cleanup.
    """

    def __init__(self, uid: str, host: str, dbname: str, password: str, **db_kwargs):
        """Initialize the psycopg connection string.

        Parameters
        ----------
        uid : str
            Database user ID.
        host : str
            Database host name.
        dbname : str
            Database name.
        password : str
            Password for ``uid``.
        **db_kwargs
            Additional keyword arguments appended to the libpq connection
            string (for example ``sslmode="require"``).
        """
        connstr = f"host={host} dbname={dbname} user={uid} password={password} "
        connstr += " ".join([f"{k}={v}" for k, v in db_kwargs.items()])
        self.conn = psycopg.connect(connstr)

    def __enter__(self):
        """Enable use as a context manager."""
        return self

    def __exit__(self, exc_type, exc_value, tb):
        """Clean up resources on exit."""
        self.cleanup()

    def cleanup(self):
        """Close the database connection."""
        self.conn.close()

    def raw_query(
        self,
        query: str,
        params: dict[str, Any] = {},
        row_factory: Optional[psycopg.rows.RowFactory] = None,
    ) -> Any:
        """Execute a raw SQL query and return ``cursor.fetchall()``.

        Parameters
        ----------
        query : str
            SQL statement to execute.
        params : dict[str, Any], optional
            Parameters interpolated by psycopg.
        row_factory : psycopg.rows.RowFactory | None, optional
            Row factory used to shape the result set (for example,
            :func:`psycopg.rows.dict_row`).

        Returns
        -------
        Any
            Whatever ``cursor.fetchall()`` produces under the selected row
            factory.
        """
        with self.conn.cursor(row_factory=row_factory) as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()


class SyncMetaRepo(SyncBaseDB):
    """Database repository for metadata synchronization.

    The constructor performs DSN discovery first, then consults standard libpq
    environment variables. This mirrors the behavior of RED clients while
    keeping Python callers configuration-light.
    """

    def __init__(self, odbc_dns: str | None = None, **extra_conn_args):
        """Initialize the metadata repository connection.

        Parameters
        ----------
        odbc_dns : str | None, optional
            Name of the DSN entry (registry or ``odbc.ini``) to inspect first.
        **extra_conn_args
            Additional connection options injected into either the DSN lookup
            or the libpq environment fallback.

        Notes
        -----
        The constructor attempts the following discovery order:

        #. ODBC registry/ini (platform-specific)
        #. Environment variables such as ``PGHOST`` and ``PGPASSWORD``
        """
        # try odbc configurations first
        conn_args = {}
        try:
            if is_windows():
                _internal_log("INFO", "Detected Windows environment")
                conn_args = get_windows_odbc_connstr(odbc_dns, **extra_conn_args)
            else:
                _internal_log("INFO", "Detected non-Windows environment")
                conn_args = get_linux_odbc_connstr(odbc_dns, **extra_conn_args)
            required_conn_args = ["host", "dbname", "uid", "password"]
            missing_args = [arg for arg in required_conn_args if arg not in conn_args or not (conn_args[arg])]
            if missing_args:
                _internal_log(
                    "INFO",
                    f"Required connection arguments `{missing_args}` not found in ODBC registry, falling back to environment variables",
                )
                if "host" in missing_args:
                    conn_args["host"] = os.environ.get("PGHOST")
                if "dbname" in missing_args:
                    conn_args["dbname"] = os.environ.get("PGDATABASE")
                if "uid" in missing_args:
                    conn_args["uid"] = os.environ.get("PGUSER")
                if "password" in missing_args:
                    conn_args["password"] = os.environ.get("PGPASSWORD", None)

        except Exception as e:
            _internal_log("WARNING", f"Unable to obtain connection arguments from a ODBC registry: {e}")
            _internal_log("INFO", "Falling back to connection arguments from environment variables")

        # try environment variables
        # additional connection arguments adhere to postgres environment variable structure
        # https://www.postgresql.org/docs/current/libpq-envars.html
        if not conn_args:
            conn_args = get_env_connstr(**extra_conn_args)
        _internal_log("TRACE", f"Connection Args: {conn_args}")
        return super().__init__(**conn_args)

    @cached_property
    def parameters(self) -> Parameters:
        """Return a :class:`Parameters` helper for interacting with RED.

        Returns
        -------
        Parameters
            Lazily constructed helper bound to the shared connection.
        """
        return Parameters(db_conn=self.conn)

    @property
    def params(self) -> Parameters:
        """alias for SyncBaseDB.parameters"""
        return self.parameters
