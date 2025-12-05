import importlib.metadata
from contextlib import suppress
from pathlib import Path


from wspy.utils.profile import (
    ProfileManager,
    AuthConfig,
    AuthTokens,
    TokenName,
    AuthToken,
)

from wspy.utils.encrypt import DPAPIEncrypt, DefaultEncrypt

from wspy.database import (
    SyncMetaRepo,
    Parameter,
    ProcResult,
)

from wspy.utils.context import (
    ExecutionContext,
    CURRENT_EXECUTION_CONTEXT,
)


from wspy.utils.log import RedLogger, get_logger


def extract_version() -> str:
    """Extract the version of the package."""
    with suppress(FileNotFoundError, StopIteration):
        root_dir = Path(__file__).parent.parent
        with open(root_dir / "pyproject.toml", "r", encoding="utf-8") as f:
            for line in f.readlines():
                if line.startswith("version"):
                    version = line.split("=")[1].strip().strip('"')
                    return f"{version}-dev (at {root_dir})"
    return importlib.metadata.version(__package__ or __name__.split(".", maxsplit=1)[0])


__version__ = extract_version()


__all__ = [
    "RedLogger",
    "get_logger",
    "ProfileManager",
    "AuthConfig",
    "AuthTokens",
    "TokenName",
    "AuthToken",
    "DPAPIEncrypt",
    "DefaultEncrypt",
    "SyncMetaRepo",
    "Parameter",
    "ProcResult",
    "ExecutionContext",
    "CURRENT_EXECUTION_CONTEXT",
]
