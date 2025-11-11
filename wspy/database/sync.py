"""
Database utilities for parameter and metadata management.

This module defines interaction with a Red Meta Repository database for
reading, writing, and synchronizing parameters and metadata. It wraps the
complexity of connection management, parameter caching, and raw SQL execution
in a set of clean, Pythonic abstractions.

Authentication Order (How We Find Your Database):
    1. DSN Entry (We Look for a Shortcut):
        - On Windows: We first check for a DSN (Data Source Name) in your ODBC registry—if you've set up a named connection, we'll use it.
        - On Linux: We search your ODBC configuration files for a matching DSN entry.
    2. Environment Variables (We Fall Back to the Classics):
        - If no DSN is found or it fails, we fall back to PostgreSQL environment variables.
        - The following environment variables are required to establish a connection:
            - PGHOST: Database host (where your database lives)
            - PGDATABASE: Database name (what you want to talk to)
            - PGUSER: Database user (who you are)
            - PGPASSWORD: Database password (your secret handshake)
        - Any other PostgreSQL libpq environment variables are also supported for advanced configuration.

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
    """Enumeration for procedure results.

    Attributes:
        UPDATED (int): Indicates an update occurred.
        CREATED (int): Indicates a creation occurred.
        ERROR (int): Indicates an error occurred.
    """

    UPDATED = 1
    CREATED = 2
    ERROR = -3

    @classmethod
    def from_int(cls, value: int) -> "ProcResult":
        """Converts an integer to a ProcResult enum value.

        Args:
            value (int): Integer value to convert.

        Returns:
            ProcResult: Corresponding enum value.
        """
        if value == cls.UPDATED:
            return cls.UPDATED
        if value == cls.CREATED:
            return cls.CREATED
        if value == cls.ERROR:
            return cls.ERROR


@dataclasses.dataclass
class Parameter:
    """Represents a parameter with value, comment, and name.

    Attributes:
        p_value (str): The value of the parameter.
        p_comment (Optional[str]): Optional comment for the parameter.
        name (Optional[str]): Name of the parameter.
    """

    p_value: str
    p_comment: Optional[str] = None
    name: Optional[str] = None


class Parameters:
    """Handles reading and writing parameters from/to the database."""

    __base_read_query__ = "select p_value, p_comment from red.wsparameterread('{var_name}');"
    __base_write_query__ = (
        "select red.wsparameterwrite(p_parameter=>'{var_name}', p_value=>'{var_value}', p_comment=>'{var_comment}');"
    )

    def __init__(self, db_conn: psycopg.Connection):
        """Initializes Parameters with a database connection.

        Args:
            db_conn (psycopg.Connection): The database connection.
        """
        self.db_conn = db_conn
        self._cache: dict[str, Parameter] = {}

    def __getitem__(self, var_name: str | Parameter) -> Parameter:
        """Retrieves a parameter from the database or cache."""
        return self.get(var_name)

    def __setitem__(self, var_name: str, value: str | Parameter):
        """Sets a parameter value in the database."""
        if isinstance(value, Parameter):
            self.set(value)
        else:
            self.set(Parameter(name=var_name, p_value=value))

    def __delitem__(self, var_name: str):
        """Only deletes from cache. Deleting from the database is not supported."""
        del self._cache[var_name]

    def get(self, var_name: str | Parameter, refresh: bool = False) -> Parameter:
        """Retrieves a parameter from the database or cache.

        Args:
            var_name (str | Parameter): The name of the parameter or a Parameter object.
            refresh (bool): If True, forces refresh from the database.

        Returns:
            Parameter: The requested parameter.

        Raises:
            ValueError: If the parameter is not found.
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
        """Sets a parameter value in the database.

        Args:
            parameter (Parameter): The parameter to set.

        Returns:
            ProcResult: The result of the operation.

        Raises:
            ValueError: If the parameter name is missing or the operation fails.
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
    """Base class for database synchronization operations."""

    def __init__(self, uid: str, host: str, dbname: str, password: str, **db_kwargs):
        """Initializes the database connection.

        Args:
            uid (str): Database user ID.
            host (str): Database host.
            dbname (str): Database name.
            password (str): Database password.
            **db_kwargs: Additional connection arguments.
        """
        connstr = f"host={host} dbname={dbname} user={uid} password={password} "
        connstr += " ".join([f"{k}={v}" for k, v in db_kwargs.items()])
        self.conn = psycopg.connect(connstr)

    def __enter__(self):
        """Enables use as a context manager."""
        return self

    def __exit__(self, exc_type, exc_value, tb):
        """Cleans up resources on exit."""
        self.cleanup()

    def cleanup(self):
        """Closes the database connection."""
        self.conn.close()

    def raw_query(
        self,
        query: str,
        params: dict[str, Any] = {},
        row_factory: Optional[psycopg.rows.RowFactory] = None,
    ) -> Any:
        """Executes a raw SQL query.

        Args:
            query (str): The SQL query to execute.
            params (dict[str, Any]): Query parameters.
            row_factory (Optional[psycopg.rows.RowFactory]): Row factory for result formatting.

        Returns:
            Any: Query results.
        """
        with self.conn.cursor(row_factory=row_factory) as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()


class SyncMetaRepo(SyncBaseDB):
    """Database repository for metadata synchronization."""

    def __init__(self, odbc_dns: str | None = None, **extra_conn_args):
        """Initializes the metadata repository connection.

        Args:
            odbc_dns (str | None): ODBC DNS name.
            **extra_conn_args: Additional connection arguments.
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
                    conn_args["password"] = os.environ.get("PGPASSWORD")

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
        """Returns a Parameters instance for parameter operations.

        Returns:
            Parameters: The Parameters handler.
        """
        return Parameters(db_conn=self.conn)
