"""RED-style JSON logging utilities built on Loguru.

Overview
--------

:mod:`wspy.utils.log` centralizes structured logging for WhereScape RED jobs.
It wires Loguru into stdout/stderr, Python's :mod:`logging`, :mod:`warnings`,
and even bare ``print`` calls so every message respects RED's JSON schema and
exit-code conventions.

Highlights
----------

* Singleton :class:`RedLogger` facade with scheduler-safe defaults.
* JSON sink that tags each record with a ``type`` and ``statusCode`` field.
* Automatic interception of :mod:`logging`, :func:`print`, and warnings.
* Convenience enums (:class:`ResultType`, :class:`ExitCode`) for downstream
  automation.

Examples
--------

Basic JSON output:

.. doctest::

    >>> from wspy.utils.log import get_logger
    >>> logger = get_logger()
    >>> logger.level("INFO")
    >>> logger.info("Job started")

Redirecting ``print`` output:

.. doctest::

    >>> from wspy.utils.log import get_logger
    >>> logger = get_logger()
    >>> logger.level("INFO")
    >>> with logger.redirected():
    ...     print("Hello from print")

Forwarding :mod:`logging` records:

.. doctest::

    >>> from wspy.utils.log import get_logger
    >>> import logging
    >>> logger = get_logger()
    >>> logger.level("INFO")
    >>> with logger.redirected():
    ...     logging.warning("Heads up!")
"""

import contextlib
import io
import json
import logging
import os
import sys
import tempfile
import warnings
from enum import StrEnum
from pathlib import Path

import stackprinter
from loguru import logger as _loguru_logger

try:
    from wspy.utils.context import in_repl_like
except ImportError:
    from context import in_repl_like

__all__ = [
    "ResultType",
    "ExitCode",
    "RedLogger",
    "get_logger",
]


_TMP_DIR = tempfile.gettempdir()
_DEFAULT_LOG_FILE = os.path.join(_TMP_DIR, "wspy_log.txt")

_DEFAULT_LOG_LEVEL = "WARNING"
_CURRENT_LOG_LEVEL = _loguru_logger.level(_DEFAULT_LOG_LEVEL).no

_ORIG_STDOUT = sys.stdout
_ORIG_STDERR = sys.stderr


class ResultType(StrEnum):
    """Categorize log messages for RED consumers.

    ``RESULT`` entries mark final outcomes, ``AUDIT`` covers warnings and
    errors, and ``DETAIL`` holds informational chatter.

    Examples
    --------

    .. doctest::

        >>> from wspy.utils.log import ResultType
        >>> ResultType.DETAIL.value
        'detail'
    """

    RESULT = "result"
    AUDIT = "audit"
    DETAIL = "detail"


class ExitCode(StrEnum):
    """Enumerate standardized exit status codes.

    ``SUCCESS`` corresponds to ``0``, ``FAILURE`` to ``1``, and the remaining
    options communicate warning or informational states to RED schedulers.

    Examples
    --------

    .. doctest::

        >>> from wspy.utils.log import ExitCode
        >>> ExitCode.WARNING.value
        'W'
    """

    SUCCESS = "S"
    FAILURE = "E"
    WARNING = "W"
    INFO = "I"


# Global constant for exit message formatting
#: Template used to format result messages with explicit exit codes.
EXIT_IDENTIFIER: str = "__result__{err_code}"


# Mapping of log levels to result types
level_to_type = {
    "DEBUG": ResultType.DETAIL.value,
    "INFO": ResultType.DETAIL.value,
    "WARNING": ResultType.AUDIT.value,
    "ERROR": ResultType.AUDIT.value,
    "CRITICAL": ResultType.AUDIT.value,
}
#: Map standard logging levels to RED result categories.

# Mapping of log levels to exit codes
level_to_code = {
    "DEBUG": ExitCode.INFO.value,
    "INFO": ExitCode.INFO.value,
    "WARNING": ExitCode.WARNING.value,
    "ERROR": ExitCode.FAILURE.value,
    "CRITICAL": ExitCode.FAILURE.value,
}
#: Map standard logging levels to RED exit codes.


def _serialize(record):
    """Serialize a Loguru record into RED's JSON envelope.

    Parameters
    ----------
    record : dict[str, object]
        Loguru metadata describing the message, level, exception, and extra
        context.

    Returns
    -------
    str
        JSON document containing ``type``, ``message``, and ``statusCode``.

    Notes
    -----
    Message content that embeds ``__result__`` markers is rewritten so the
    exit code becomes the ``statusCode`` field and the ``type`` is forced to
    :data:`ResultType.RESULT`.
    """

    if record["extra"].get("disable_format", False):
        # return a normal serialized record that loguru defaults with
        return f"{record['time']}| {record['level'].name}| {record['module']}.{record['name']}.{record['function']}[{record['line']}]: {record['message']}"

    msg = record["message"]

    if record.get("name"):
        msg = f"{record['name']}: {msg}"

    if record.get("exception"):
        excep_msg = stackprinter.format(record["exception"])
        msg = f"{excep_msg}\n{msg}"

    data = {
        "type": level_to_type.get(record["level"].name, ResultType.DETAIL.value),
        "message": msg,
        "statusCode": level_to_code.get(record["level"].name, ExitCode.INFO.value),
    }

    if "__result__" in record:
        orig_msg = record.split("__result__")[0]
        data["statusCode"] = record.split("__result__")[1]
        data["message"] = orig_msg
        data["type"] = ResultType.RESULT.value

    return json.dumps(data)


def _main_red_sink(message):
    """Emit serialized Loguru messages to stdout.

    Parameters
    ----------
    message : loguru.Message
        Wrapper provided by Loguru that exposes the underlying ``record`` via
        ``message.record``.
    """
    serialized = _serialize(message.record)
    print(serialized, file=_ORIG_STDOUT, flush=True)


class _InterceptHandler(logging.Handler):
    """Bridge standard logging events into Loguru.

    Captures Python ``logging`` records and forwards them to Loguru so that
    the RED sink formats them consistently.
    """

    def emit(self, record):
        """Forward a logging record to Loguru.

        :param record: Record to forward.
        :type record: logging.LogRecord
        """
        try:
            level = _loguru_logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1
        _loguru_logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


class _StreamToLoguru(io.TextIOBase):
    """Redirect stream writes to Loguru.

    Wraps stdout or stderr to capture print statements and route them through
    Loguru with a fixed severity.

    :ivar level: Log level used for captured text.
    :vartype level: str
    """

    def __init__(self, level: str):
        """Configure the target log level.

        :param level: Log level (for example ``"INFO"`` or ``"ERROR"``).
        :type level: str
        """
        self.level = level

    def write(self, text):
        """Send text to Loguru.

        :param text: Content to emit. Empty strings are ignored.
        :type text: str
        """
        if not text:
            return
        for line in text.rstrip().splitlines():
            _loguru_logger.opt(depth=2, ansi=False).log(self.level, line.rstrip())

    def flush(self):
        """Flush the stream (no-op)."""
        ...


def _main_sink_filter(record):
    """Determine whether a record meets the active minimum level.

    Parameters
    ----------
    record : dict[str, object]
        Loguru record metadata.

    Returns
    -------
    bool
        ``True`` when the record level is at or above the configured threshold
        and not marked as an internal message.
    """
    global _CURRENT_LOG_LEVEL

    level_check = record["level"].no >= _CURRENT_LOG_LEVEL
    internal_check = record["extra"].get("channel") == "internal"
    return level_check and (not internal_check)


class RedLogger:
    """Provide a RED-compatible logging facade.

    The logger configures Loguru with a JSON sink, intercepts the standard
    logging module, captures warnings, and reroutes stdout/stderr so that
    any output conforms to RED expectations.

    - ``trace`` emits TRACE-level messages.
    - ``debug`` emits DEBUG-level messages.
    - ``info`` emits INFO-level messages.
    - ``warning`` emits WARNING-level messages.
    - ``error`` emits ERROR-level messages.
    - ``critical`` emits CRITICAL-level messages.
    """

    def __init__(
        self,
        redirect_all_output: bool = False,
        include_exceptions: bool = True,
        disable_format: bool = False,
    ):
        """Initialize the Loguru pipeline.

        Parameters
        ----------
        redirect_all_output : bool, optional
            When ``True``, immediately intercept stdout/stderr (useful for RED
            schedulers). Defaults to ``False`` so local REPL sessions stay
            untouched.
        include_exceptions : bool, optional
            When ``True``, Loguru stores exception information for later
            rendering. Leave enabled unless you need ultra-light logging.
        disable_format : bool, optional
            Set to ``True`` to emit plain text instead of JSON (used primarily
            by developer tooling).
        """
        self._handlers = {}

        self._logger = _loguru_logger
        self._logger.configure(extra={"disable_format": disable_format})

        self._logger.remove()
        self._handlers["main"] = self._logger.add(_main_red_sink, level="TRACE", filter=_main_sink_filter)

        self.trace = self._logger.trace
        self.debug = self._logger.debug
        self.info = self._logger.info
        self.warning = self._logger.warning
        self.warn = self.warning
        self.error = self._logger.error
        self.critical = self._logger.critical
        self.exception = self._logger.exception

        warnings.showwarning = self._warn_redirect

        if redirect_all_output:
            self.redirect_stdout_stderr()

        if include_exceptions:
            self._logger.opt(exception=True)

        self._is_redirected = redirect_all_output

    def log_to_a_file(self, log_file: str | Path, *args, **kwargs) -> None:
        """Mirror log output to an additional file sink.

        Parameters
        ----------
        log_file : str | Path
            Path of the destination file. Any extra ``*args``/``**kwargs`` are
            passed directly to :func:`loguru.logger.add`.

        Examples
        --------

        .. doctest::

            >>> from pathlib import Path
            >>> import tempfile
            >>> from wspy.utils.log import get_logger
            >>> logger = get_logger()
            >>> tmp = Path(tempfile.gettempdir()) / "wspy_log_test.txt"
            >>> logger.log_to_a_file(tmp, level="INFO")
            >>> logger.info("File mirror")
            >>> with open(tmp, "r") as f:
            ...     lines = f.readlines()
            >>> len(lines) > 0
            True
            >>> tmp.unlink(missing_ok=True)
        """
        if not isinstance(log_file, Path):
            log_file = Path(log_file)

        if str(log_file) in self._handlers:
            self._logger.remove(self._handlers[str(log_file)])
            del self._handlers[str(log_file)]

        handler_id = self._logger.add(log_file, *args, **kwargs)

        self._handlers[str(log_file)] = handler_id

    def disable_format(self):
        """Force plain-text output for debugging purposes."""
        self._logger.configure(extra={"disable_format": True})

    def enable_format(self):
        """Re-enable JSON formatting after :meth:`disable_format`."""
        self._logger.configure(extra={"disable_format": False})

    @property
    def is_redirected(self) -> bool:
        """bool: ``True`` when stdout/stderr have been redirected."""
        return self._is_redirected

    @contextlib.contextmanager
    def redirected(self):
        """Temporarily route stdout/stderr through the logger.

        This context manager is a convenient wrapper around
        :meth:`redirect_stdout_stderr` and :meth:`redirect_restore`.

        Examples
        --------

        .. doctest::

            >>> from wspy.utils.log import get_logger
            >>> import requests
            >>> logger = get_logger()
            >>> logger.level("INFO")
            >>> with logger.redirected():
            ...     resp = requests.get("https://icanhazip.com", timeout=1)
            ...     print(resp.text)
            ...     print("redirected message")
        """
        self.redirect_stdout_stderr()
        try:
            yield self
        finally:
            self.redirect_restore()

    def redirect_stdout_stderr(self):
        """Hijack stdout/stderr so prints and warnings become JSON logs."""

        if self._is_redirected is True:
            # can't nest these calls
            raise RuntimeError("std outputs are already redirected...")

        if not in_repl_like():
            logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
            logging.captureWarnings(True)
            sys.stdout = _StreamToLoguru("INFO")
            sys.stderr = _StreamToLoguru("ERROR")
            self._is_redirected = True
        else:
            self._logger.info("Running in REPL-like environment, skipping stdout/stderr redirection")

    def redirect_restore(self):
        """Restore the original stdout/stderr streams."""
        sys.stdout = _ORIG_STDOUT
        sys.stderr = _ORIG_STDERR
        self._is_redirected = False

    def level(self, level: str) -> None:
        """Raise or lower the minimum severity.

        Parameters
        ----------
        level : str
            Desired log level. Must be one of ``TRACE``, ``DEBUG``, ``INFO``,
            ``WARNING``, ``ERROR``, or ``CRITICAL``.

        Raises
        ------
        ValueError
            If the provided level is not recognized by Loguru.

        Examples
        --------

        .. doctest::

            >>> from wspy.utils.log import get_logger
            >>> logger = get_logger()
            >>> logger.level("DEBUG")
            >>> logger.debug("debug visible")
        """
        if level not in ("TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ValueError(f"Invalid log level: {level}")

        global _CURRENT_LOG_LEVEL
        _CURRENT_LOG_LEVEL = _loguru_logger.level(level).no

    def set_log_level(self, level: str) -> None:
        """Alias for ``level`` to maintain compatibility.

        Parameters
        ----------
        level : str
            Desired log level. Must be one of ``TRACE``, ``DEBUG``, ``INFO``,
            ``WARNING``, ``ERROR``, or ``CRITICAL``.

        Raises
        ------
        ValueError
            The provided level is not recognized by Loguru.
        """
        self.level(level)

    def _warn_redirect(self, message, category, filename, lineno, file=None, line=None):
        """Forward Python warnings to the logger.

        Parameters
        ----------
        message : str
            Warning message text.
        category : type[Warning]
            Warning category class.
        filename : str
            Path to the module that raised the warning.
        lineno : int
            Line number where the warning originated.
        file : IO[str] | None
            Optional file object (unused).
        line : str | None
            Optional source line (unused).
        """
        msg = warnings.formatwarning(message, category, filename, lineno, line)
        self._logger.warning(msg)

    def write(self, buf):
        """Implement a file-like ``write`` for stdout redirection.

        Parameters
        ----------
        buf : str
            Buffered content to log. Empty strings are ignored.
        """
        for line in buf.rstrip().splitlines():
            self._logger.log("INFO", line.rstrip())

    def flush(self):
        """Flush buffered output (no-op)."""
        ...


_logger: RedLogger | None = None


def get_logger(level="WARNING", disable_format: bool = False) -> RedLogger:
    """Return the process-wide :class:`RedLogger` instance.

    <FOR AI>
    add note that arguments to this function will only be applicable
    on the first time this function is called, because this function caches
    the logger instance, and lazily loads it. Any future changes to formatting and levels must be done
    with their separate methods.

    RedLogger.disable/enable_format()
    RedLogger.set_log_level(...)
    </FOR AI>

    Examples
    --------

    .. doctest::

        >>> from wspy.utils.log import get_logger
        >>> get_logger() is get_logger()
        True
    """
    global _logger
    if _logger is None:
        _logger = RedLogger()
        _logger.set_log_level(level)

        if disable_format:
            _logger.disable_format()

    return _logger


def _internal_log(level: str, message: str, *args, **kwargs) -> None:
    """Emit a message using the singleton logger without importing callers.

    Parameters
    ----------
    level : str
        Loguru level name (for example ``"INFO"``).
    message : str
        Text to log.
    *args, **kwargs
        Passed straight to :func:`loguru.logger.log`.
    """
    logger = get_logger()._logger
    level = level.upper()

    if level == "exception":
        logger.exception(message, *args, **kwargs)
    else:
        logger.log(level, message, *args, **kwargs)


if __name__ == "__main__":
    # Test the logger functionality.
    #
    # Demonstrates various logging levels, stream redirection, and warning
    # capture. Used for manual testing and validation of logger behavior.
    import requests

    logger = get_logger()

    logger.level("TRACE")
    logger.trace("trace")
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")

    logger.redirect_stdout_stderr()
    resp = requests.get("https://www.google.com", timeout=1)
    logger.redirect_restore()

    warnings.warn("warning", Warning)

    with logger.redirected() as logger:
        logger.info("context manager test")

    try:
        x = 1 / 0
    except Exception:
        logger.exception("what?")

    tmp_file = Path(tempfile.gettempdir()) / "wspy_log.txt"
    logger.log_to_a_file(tmp_file, level="DEBUG")
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    logger.critical("critical")

    # with open(tmp_file, "r") as f:
    #     print(f.read())
    tmp_file.unlink()

    ## now try logging and disabling formatting
    logger.disable_format()
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    logger.critical("critical")
    logger.enable_format()
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    logger.critical("critical")
