"""Utilities for reading/writing RED Meta Repository parameters.

Examples
--------

Working with :class:`ProcResult`:

.. doctest::

    >>> from wspy.database.parameters import ProcResult
    >>> ProcResult.from_int(1) is ProcResult.UPDATED
    True
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

import psycopg

from wspy.utils.log import _internal_log


class ProcResult(IntEnum):
    """Enumeration capturing the return codes from RED procedures."""

    UPDATED = 1
    CREATED = 2
    ERROR = -3

    @classmethod
    def from_int(cls, value: int) -> "ProcResult":
        """Convert a raw integer into a ``ProcResult`` enum value.

        Parameters
        ----------
        value : int
            Integer returned by RED procedures.

        Returns
        -------
        ProcResult
            Matching enumeration member.

        Raises
        ------
        ValueError
            If the integer is not a recognized status code.
        """
        try:
            return cls(value)
        except ValueError as exc:  # pragma: no cover - defensive guard
            raise ValueError(f"Unknown ProcResult value: {value}") from exc


@dataclass
class Parameter:
    """Representation of a RED parameter record.

    Parameters
    ----------
    p_value : str
        Stored parameter value.
    p_comment : str | None, optional
        Optional human-readable comment.
    name : str | None, optional
        Name of the parameter when known.

    Examples
    --------

    .. doctest::

        >>> from wspy.database.parameters import Parameter
        >>> Parameter("42", name="my_param").p_value
        '42'
    """

    p_value: str
    p_comment: Optional[str] = None
    name: Optional[str] = None


class Parameters:
    """Handles reading and writing parameters from/to the database.

    Parameters
    ----------
    db_conn : psycopg.Connection
        Live psycopg connection to the RED Meta Repository database.
    """

    __base_read_query__ = "select p_value, p_comment from red.wsparameterread('{var_name}');"
    __base_write_query__ = (
        "select red.wsparameterwrite(p_parameter=>'{var_name}', p_value=>'{var_value}', p_comment=>'{var_comment}');"
    )

    def __init__(self, db_conn: psycopg.Connection):
        """Initialize the parameter helper with a live database connection.

        Parameters
        ----------
        db_conn : psycopg.Connection
            Active psycopg connection used for all parameter operations.
        """
        self.db_conn = db_conn
        self._cache: dict[str, Parameter] = {}

    def __getitem__(self, var_name: str | Parameter) -> Parameter:
        """Retrieve a parameter from the backing store (``self[var_name]``)."""
        return self.get(var_name)

    def __setitem__(self, var_name: str, value: str | Parameter) -> None:
        """Set a parameter value directly via ``dict`` style syntax."""
        if isinstance(value, Parameter):
            self.set(value)
        else:
            self.set(Parameter(name=var_name, p_value=value))

    def __delitem__(self, var_name: str) -> None:
        """Remove a parameter from the in-memory cache only."""
        del self._cache[var_name]

    def get(self, var_name: str | Parameter, refresh: bool = False) -> Parameter:
        """Retrieve a parameter, optionally refreshing the cache.

        Parameters
        ----------
        var_name : str | Parameter
            Name of the parameter or an existing :class:`Parameter` instance.
        refresh : bool, optional
            When ``True``, bypass the in-memory cache and hit the database.

        Returns
        -------
        Parameter
            Parameter record containing ``p_value`` and ``p_comment``.

        Raises
        ------
        ValueError
            If ``var_name`` is missing or the record does not exist.
        """
        if isinstance(var_name, Parameter):
            var_name = var_name.name

        if not var_name:
            raise ValueError("Parameter name is required")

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
        """Write a parameter value and cache the updated record.

        Parameters
        ----------
        parameter : Parameter
            Parameter instance whose ``name`` identifies the record to write.

        Returns
        -------
        ProcResult
            Result code returned by the `red.wsparameterwrite` procedure.

        Raises
        ------
        ValueError
            If the parameter name is absent or RED reports an error.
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
            result = ProcResult.from_int(cursor.fetchone()[0])

            if result == ProcResult.ERROR:
                raise ValueError(f"Failed to set parameter {name}")

            if result == ProcResult.CREATED:
                _internal_log("TRACE", f"Parameter {name} created")
            if result == ProcResult.UPDATED:
                _internal_log("TRACE", f"Parameter {name} updated")

            self._cache[name] = parameter

        return result
