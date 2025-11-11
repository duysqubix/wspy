import os
from enum import IntEnum
import sys


class ExecutionContext(IntEnum):
    """Execution context enumeration for different runtime environments."""

    RED_INTERACTIVE = 0
    RED_SCHEDULER = 1
    LOCAL = 2


def _current_execution_context() -> ExecutionContext:
    """Determine the current execution context based on environment variables.

    Returns:
        ExecutionContext: The detected execution context.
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
