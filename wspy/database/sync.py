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

    >>> from wspy.database.sync import ProcResult
    >>> ProcResult.from_int(2) is ProcResult.CREATED
    True

Working with :class:`Parameter` objects independent of a database connection:

.. doctest::

    >>> from wspy.database.sync import Parameter
    >>> Parameter("staging", name="SOURCE_SCHEMA").p_value
    'staging'
"""

import psycopg
import dataclasses
import os

from typing import Optional, Any
from functools import cached_property
from enum import IntEnum

from wspy.database.common import (
    is_windows,
    get_windows_odbc_connstr,
    get_linux_odbc_connstr,
    get_env_connstr,
)

from wspy.utils.log import _internal_log


class ProcResult(IntEnum):
    """Enumeration for procedure results returned by RED stored procs."""

    UPDATED = 1
    CREATED = 2
    ERROR = -3

    @classmethod
    def from_int(cls, value: int) -> "ProcResult":
        """Convert an integer to a ``ProcResult`` enum value.

        Parameters
        ----------
        value : int
            Integer value returned from RED procedures.

        Returns
        -------
        ProcResult
            Corresponding enum value.

        Raises
        ------
        ValueError
            If ``value`` is not a recognized status code.
        """
        if value == cls.UPDATED:
            return cls.UPDATED
        if value == cls.CREATED:
            return cls.CREATED
        if value == cls.ERROR:
            return cls.ERROR
        raise ValueError(f"Unknown ProcResult value: {value}")


@dataclasses.dataclass
class Parameter:
    """Represent a RED parameter record.

    Parameters
    ----------
    p_value : str
        Stored parameter value.
    p_comment : str | None, optional
        Optional human-friendly note that accompanies the parameter.
    name : str | None, optional
        Name of the parameter when known (required for writes).

    Examples
    --------

    .. doctest::

        >>> from wspy.database.sync import Parameter
        >>> Parameter("123", p_comment="batch id", name="BATCH_ID").name
        'BATCH_ID'
    """

    p_value: str
    p_comment: Optional[str] = None
    name: Optional[str] = None


class Parameters:
    """Handles reading and writing parameters from/to the database.

    Notes
    -----
    Instances keep a lightweight in-memory cache keyed by parameter name. Use
    ``refresh=True`` on :meth:`get` when you need to bypass that cache and
    force a database read.
    """

    __base_read_query__ = "select p_value, p_comment from red.wsparameterread('{var_name}');"
    __base_write_query__ = (
        "select red.wsparameterwrite(p_parameter=>'{var_name}', p_value=>'{var_value}', p_comment=>'{var_comment}');"
    )

    def __init__(self, db_conn: psycopg.Connection):
        """Initialize with a database connection."""
        self.db_conn = db_conn
        self._cache: dict[str, Parameter] = {}

    def __getitem__(self, var_name: str | Parameter) -> Parameter:
        """Retrieve a parameter from the database or cache."""
        return self.get(var_name)

    def __setitem__(self, var_name: str, value: str | Parameter):
        """Set a parameter value in the database."""
        if isinstance(value, Parameter):
            self.set(value)
        else:
            self.set(Parameter(name=var_name, p_value=value))

    def __delitem__(self, var_name: str):
        """Delete a cached entry (database records remain untouched)."""
        del self._cache[var_name]

    def get(self, var_name: str | Parameter, refresh: bool = False) -> Parameter:
        """Retrieve a parameter from the database or cache.

        Parameters
        ----------
        var_name : str | Parameter
            Parameter name or object (the ``name`` attribute is inspected).
        refresh : bool, optional
            Force a round-trip to the database even if cached.

        Returns
        -------
        Parameter
            Result populated with ``p_value`` and ``p_comment``.

        Raises
        ------
        ValueError
            If the parameter is missing or not found in RED.
        """
        if isinstance(var_name, Parameter):
            var_name = var_name.name

        if var_name in self._cache and not refresh:
            return self._cache[var_name]

        with self.db_conn.cursor(row_factory=psycopg.rows.class_row(Parameter)) as cursor:
            result = cursor.execute(self.__base_read_query__.format(var_name=var_name)).fetchone()

            if result is None:
                raise ValueError(f"Parameter {var_name} not found")

            result.name = var_name
            self._cache[var_name] = result

        return result

    def set(self, parameter: Parameter) -> ProcResult:
        """Persist a parameter value in the database.

        Parameters
        ----------
        parameter : Parameter
            Record to write via ``red.wsparameterwrite``.

        Returns
        -------
        ProcResult
            Outcome reported by the stored procedure.

        Raises
        ------
        ValueError
            If the parameter name is missing or RED signals an error.
        """
        name = parameter.name
        if name is None:
            raise ValueError("Parameter name is required")

        with self.db_conn.cursor() as cursor:
            cursor.execute(
                self.__base_write_query__.format(
                    var_name=name, var_value=parameter.p_value, var_comment=parameter.p_comment
                )
            )
            self.db_conn.commit()
            self._cache[name] = parameter
            result = ProcResult.from_int(cursor.fetchone()[0])

            if result == ProcResult.ERROR:
                raise ValueError(f"Failed to set parameter {name}")

            if result == ProcResult.CREATED:
                _internal_log("TRACE", f"Parameter {name} created")
            if result == ProcResult.UPDATED:
                _internal_log("TRACE", f"Parameter {name} updated")

            self._cache[name] = parameter

        return result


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
                    "Required connection arguments not found in ODBC registry, falling back to environment variables",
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
