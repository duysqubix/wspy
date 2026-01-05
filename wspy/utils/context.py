"""Utilities for understanding WhereScape runtime context.

Overview
--------

The :mod:`wspy.utils.context` module exposes helpers that detect whether wspy
is running inside a WhereScape RED scheduler, interactive RED session, or a
plain local shell. These signals control logging defaults and stdout
redirection elsewhere in the codebase.

Examples
--------

Enumerating the available execution contexts:

.. doctest::

    >>> from wspy.utils.context import ExecutionContext
    >>> [ctx.name for ctx in ExecutionContext]
    ['RED_INTERACTIVE', 'RED_SCHEDULER', 'LOCAL']
"""

import os
import sys
from enum import IntEnum
from typing import TypeVar

__all__ = [
    "ExecutionContext",
    "CURRENT_EXECUTION_CONTEXT",
    "in_repl_like",
]


T = TypeVar("T")


class ExecutionContext(IntEnum):
    """Represent the current runtime environment.

    Examples
    --------

    .. doctest::

        >>> from wspy.utils.context import ExecutionContext
        >>> ExecutionContext.LOCAL.value
        2
    """

    RED_INTERACTIVE = 0
    RED_SCHEDULER = 1
    LOCAL = 2


def _current_execution_context() -> ExecutionContext:
    """Determine the current execution context based on environment variables.

    The detection logic examines the ``WSL_JOB_KEY`` and ``WSL_JOB_NAME``
    environment variables that RED sets for every job invocation.

    Returns
    -------
    ExecutionContext
        Detected runtime context.

    Examples
    --------

    Force RED scheduler detection inside a doctest by patching the relevant
    environment variables and reloading the module:

    .. doctest::
       :options: +NORMALIZE_WHITESPACE

        >>> import os, importlib
        >>> from wspy.utils import context
        >>> saved = (os.environ.get("WSL_JOB_KEY"), os.environ.get("WSL_JOB_NAME"))
        >>> os.environ["WSL_JOB_KEY"], os.environ["WSL_JOB_NAME"] = "123", "Prod"
        >>> ctx_mod = importlib.reload(context)
        >>> ctx_mod._current_execution_context() is ctx_mod.ExecutionContext.RED_SCHEDULER
        True
        >>> # restore environment
        >>> if saved[0] is None:
        ...     os.environ.pop("WSL_JOB_KEY", None)
        ... else:
        ...     os.environ["WSL_JOB_KEY"] = saved[0]
        >>> if saved[1] is None:
        ...     os.environ.pop("WSL_JOB_NAME", None)
        ... else:
        ...     os.environ["WSL_JOB_NAME"] = saved[1]
    """
    job_key = os.environ.get("WSL_JOB_KEY")
    job_name = os.environ.get("WSL_JOB_NAME")

    if not job_key or not job_name:
        return ExecutionContext.LOCAL

    if job_key == "0" and job_name == "Develop":
        return ExecutionContext.RED_INTERACTIVE

    return ExecutionContext.RED_SCHEDULER


CURRENT_EXECUTION_CONTEXT: ExecutionContext = _current_execution_context()


def in_repl_like():
    """Return ``True`` when wspy is running inside an interactive shell.

    Checks for Python's interactive prompt, ``-i`` flag, IPython, Jupyter,
    bpython, or other common REPL indicators.

    Returns
    -------
    bool
        ``True`` if an interactive shell is detected; otherwise ``False``.
    """
    # Standard CPython interactive prompt
    if hasattr(sys, "ps1"):
        return True

    # `python -i script.py` or similar
    if sys.flags.interactive:
        return True

    # IPython / Jupyter
    try:
        from IPython import get_ipython
    except ImportError:
        pass
    else:
        if get_ipython():
            return True

    # bpython
    if "bpython" in sys.modules:
        return True

    # Maybe other embedded shells could add markers to sys.modules
    # You can extend this list as you encounter other REPLs.

    return False
