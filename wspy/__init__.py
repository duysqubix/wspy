import os
from enum import IntEnum


__version__ = "0.1.1"

from wspy.utils.logger import (
    logger,
    RedExit,
    ExitCode,
)

from wspy.utils.profile import (
    ProfileManager,
    AuthConfig,
    AuthTokens,
    TokenName,
    AuthToken,
)

from wspy.utils.encrypt import (
    DPAPIEncrypt,
)

from wspy.database import (
    SyncMetaRepo,
    Parameter,
    ProcResult,
)

__all__ = [
    "logger",
    "RedExit",
    "ExitCode",
    "ProfileManager",
    "AuthConfig",
    "AuthTokens",
    "TokenName",
    "AuthToken",
    "DPAPIEncrypt",
    "SyncMetaRepo",
    "Parameter",
    "ProcResult",
]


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


CURRENT_EXECUTION_CONTEXT = _current_execution_context()
