import asyncio
import importlib.metadata
import inspect
from contextlib import suppress
from functools import wraps
from pathlib import Path
from typing import Callable, TypeVar

from wspy.database import Parameter, SyncMetaRepo
from wspy.utils.context import (
    CURRENT_EXECUTION_CONTEXT,
    ExecutionContext,
)
from wspy.utils.encrypt import DefaultEncrypt, DPAPIEncrypt
from wspy.utils.log import _ORIG_STDOUT, RedLogger, _internal_log, get_logger
from wspy.utils.profile import (
    AuthConfig,
    AuthToken,
    AuthTokens,
    ProfileManager,
    TokenName,
)

T = TypeVar("T")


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


def main(func: Callable[..., T], redirect_output: bool = True) -> Callable[..., T]:
    """Decorate a function as the wspy entry point.

    The decorator auto-executes synchronous and asynchronous callables when the
    defining module is invoked directly (``__name__ == "__main__"`` and
    ``__spec__ is None``). It also stashes the return value on the wrapped
    function as ``__wspy_result__`` to make programmatic inspection easier in
    tests or embedding scenarios.

    When autorun is triggered, stdout and stderr are temporarily redirected
    through :func:`wspy.get_logger` so all output respects RED's JSON format.
    Async functions are awaited automatically when no event loop is running;
    inside an active loop the coroutine is returned so the caller can
    explicitly ``await`` it to avoid ``RuntimeWarning: coroutine was never
    awaited``.

    Parameters
    ----------
    func : Callable[..., T]
        Function to register as the module's entry point.
    redirect_output : bool, default True
        Redirect stdout/stderr through the wspy logger during autorun. Disable
        if the caller manages redirection externally.

    Returns
    -------
    Callable[..., T]
        Wrapper that preserves the original signature while optionally
        auto-running the function at import time for directly executed modules.

    Examples
    --------
    Decorating a synchronous entry point triggers one-time execution when the
    module is started directly:

    .. code-block:: python

        import wspy

        counter = []

        @wspy.main
        def cli():
            counter.append(\"ran\")
            return \"ran\"

        # When the module is run directly, cli executes once and the result is
        # stored on cli.__wspy_result__.
        assert counter == [\"ran\"]
        assert cli.__wspy_result__ == \"ran\"

    The decorator handles async functions by running them via
    :func:`asyncio.run` when auto-execution is triggered:

    .. code-block:: python

        import wspy

        events = []

        @wspy.main
        async def async_cli():
            events.append(\"async\")
            return \"async-result\"

        # async_cli is awaited via asyncio.run when the module is executed as
        # __main__, so side effects have already fired.
        assert events == [\"async\"]
    """

    def _should_autorun(_f: Callable[..., T]) -> bool:
        """Return True when the decorated function should auto-execute."""
        globals_ = _f.__globals__
        return globals_.get("__name__") == "__main__" and globals_.get("__spec__") is None

    def _maybe_await(result: T) -> T:
        """Await coroutine-like results when no loop is running.

        When invoked inside an active event loop, the caller is expected to
        handle awaiting the returned awaitable to avoid RuntimeWarnings.
        """

        if inspect.isawaitable(result):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return asyncio.run(result)  # type: ignore[arg-type]
            return result  # type: ignore[return-value]
        return result

    @wraps(func)
    def wrapper(*args, **kwargs):
        return _maybe_await(func(*args, **kwargs))

    if _should_autorun(func):
        logger = get_logger()
        if redirect_output:
            logger.redirect_stdout_stderr()
        try:
            autorun_result = wrapper()
            if inspect.isawaitable(autorun_result):
                autorun_result = asyncio.run(autorun_result)
            wrapper.__wspy_result__ = autorun_result  # type: ignore[attr-defined]
        except Exception as e:
            logger.exception(f"Error executing main function: {e}")
        finally:
            if redirect_output:
                logger.redirect_restore()
    return wrapper


# alias
entrypoint = main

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
    "main",
    "entrypoint",
]
