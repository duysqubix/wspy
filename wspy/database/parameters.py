"""Utilities for reading/writing RED Meta Repository parameters.

Examples
--------

Working with :class:`ProcResult`:

.. doctest::

    >>> from wspy.database.parameters import ProcResult
    >>> ProcResult.from_int(1) is ProcResult.UPDATED
    True
"""

from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Optional

import psycopg

from wspy.utils.log import _internal_log

__all__ = [
    "ProcResult",
    "Parameter",
]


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


@dataclass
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

        >>> from wspy.database.parameters import Parameter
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

    def setv(self, name: str, value: Any) -> ProcResult:
        name, value = str(name), str(value)
        return self.set(Parameter(name=name, p_value=value))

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
