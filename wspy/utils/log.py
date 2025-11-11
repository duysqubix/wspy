"""Provide RED-friendly logging helpers for the wspy framework.

This module exposes a Loguru-backed logging pipeline that emits
JSON-formatted messages for WhereScape RED while remaining compatible
with the standard `logging` package.

Features:
    * JSON-formatted output that includes message type and status code.
    * Dual-stream handling so stdout carries details and stderr carries errors.
    * Warning and print interception for consistent formatting.
    * Standardized enumerations for exit codes and result categories.

Example:
    Basic usage::

        from wspy.utils.logger import logger

        logger.info("Processing started")
        logger.warning("Low memory detected")
        logger.error("Connection failed")

    Adjusting the log level::

        logger.set_log_level("DEBUG")
        logger.debug("Detailed debug information")
"""

import logging
import warnings
import json
import sys
import tempfile
import os
import io
import contextlib
import stackprinter
from pathlib import Path
from loguru import logger as _loguru_logger
from enum import StrEnum

try:
    from wspy.utils.context import in_repl_like
except ImportError:
    from context import in_repl_like


_TMP_DIR = tempfile.gettempdir()
_DEFAULT_LOG_FILE = os.path.join(_TMP_DIR, "wspy_log.txt")

_DEFAULT_LOG_LEVEL = "WARNING"
_CURRENT_LOG_LEVEL = _loguru_logger.level(_DEFAULT_LOG_LEVEL).no

_ORIG_STDOUT = sys.stdout
_ORIG_STDERR = sys.stderr


class ResultType(StrEnum):
    """Categorize log messages for RED consumers.

    Attributes:
        RESULT: Final result messages that embed exit codes.
        AUDIT: Warning and error messages needed for auditing.
        DETAIL: Informational and debug messages.
    """

    RESULT = "result"
    AUDIT = "audit"
    DETAIL = "detail"


class ExitCode(StrEnum):
    """Enumerate standardized exit status codes.

    Attributes:
        SUCCESS: Successful execution (exit code 0).
        FAILURE: Execution aborted with an error (exit code 1).
        WARNING: Non-fatal warning condition.
        INFO: Informational message with no status impact.
    """

    SUCCESS = "S"
    FAILURE = "E"
    WARNING = "W"
    INFO = "I"


# Global constant for exit message formatting
EXIT_IDENTIFIER: str = "__result__{err_code}"
"""str: Template used to format result messages with explicit exit codes."""


# Mapping of log levels to result types
level_to_type = {
    logging.DEBUG: ResultType.DETAIL.value,
    logging.INFO: ResultType.DETAIL.value,
    logging.WARNING: ResultType.AUDIT.value,
    logging.ERROR: ResultType.AUDIT.value,
    logging.CRITICAL: ResultType.AUDIT.value,
}
"""dict[int, str]: Map standard logging levels to RED result categories."""

# Mapping of log levels to exit codes
level_to_code = {
    logging.DEBUG: ExitCode.INFO.value,
    logging.INFO: ExitCode.INFO.value,
    logging.WARNING: ExitCode.WARNING.value,
    logging.ERROR: ExitCode.FAILURE.value,
    logging.CRITICAL: ExitCode.FAILURE.value,
}
"""dict[int, str]: Map standard logging levels to RED exit codes."""


def _serialize(record):
    """Serialize a Loguru record into RED's JSON shape.

    Args:
        record (dict[str, object]): Loguru record metadata containing the message.

    Returns:
        str: JSON string containing `type`, `message`, and `statusCode`.

    Note:
        Result messages embed ``__result__`` followed by an exit code. When
        present the marker is removed, the exit code is extracted, and the
        `type` field is forced to ``ResultType.RESULT``.
    """
    message = record

    msg = message["message"]

    if message.get("name"):
        msg = f"{message['name']}: {msg}"

    if message.get("exception"):
        excep_msg = stackprinter.format(message["exception"])
        msg = f"{excep_msg}\n{msg}"

    data = {
        "type": level_to_type.get(message["level"].no, ResultType.DETAIL.value),
        "message": msg,
        "statusCode": level_to_code.get(message["level"].no, ExitCode.INFO.value),
    }

    if "__result__" in message:
        orig_msg = message.split("__result__")[0]
        data["statusCode"] = message.split("__result__")[1]
        data["message"] = orig_msg
        data["type"] = ResultType.RESULT.value

    return json.dumps(data)


def _main_red_sink(message):
    """Emit serialized Loguru messages to stdout."""
    serialized = _serialize(message.record)
    print(serialized, file=_ORIG_STDOUT, flush=True)


class _InterceptHandler(logging.Handler):
    """Bridge standard logging events into Loguru.

    Captures Python `logging` records and forwards them to Loguru so that
    the RED sink formats them consistently.
    """

    def emit(self, record):
        """Forward a logging record to Loguru.

        Args:
            record (logging.LogRecord): Record to forward.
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

    Attributes:
        level (str): Log level used for captured text.
    """

    def __init__(self, level: str):
        """Configure the target log level.

        Args:
            level (str): Log level (for example ``"INFO"`` or ``"ERROR"``).
        """
        self.level = level

    def write(self, text):
        """Send text to Loguru.

        Args:
            text (str): Content to emit. Empty strings are ignored.
        """
        if not text:
            return
        for line in text.rstrip().splitlines():
            _loguru_logger.opt(depth=2, ansi=False).log(self.level, line.rstrip())

    def flush(self):
        """Flush the stream (no-op)."""
        ...


def _main_sink_filter(record):
    """Return True when a record meets the active minimum level.

    Args:
        record (dict[str, object]): Loguru record dictionary.

    Returns:
        bool: True if the record level is at least the current threshold; otherwise False.
    """
    global _CURRENT_LOG_LEVEL

    level_check = record["level"].no >= _CURRENT_LOG_LEVEL
    internal_check = record["extra"].get("channel") == "internal"
    return level_check and (not internal_check)


def _internal_sink_filter(record):
    global _CURRENT_LOG_LEVEL
    level_check = record["level"].no >= _CURRENT_LOG_LEVEL
    internal_check = record["extra"].get("channel") == "internal"
    return level_check and internal_check


class RedLogger:
    """Provide a RED-compatible logging facade.

    The logger configures Loguru with a JSON sink, intercepts the standard
    logging module, captures warnings, and reroutes stdout/stderr so that
    any output conforms to RED expectations.

    Attributes:
        trace: Emit TRACE-level messages.
        debug: Emit DEBUG-level messages.
        info: Emit INFO-level messages.
        warning: Emit WARNING-level messages.
        error: Emit ERROR-level messages.
        critical: Emit CRITICAL-level messages.
    """

    def __init__(
        self,
        redirect_all_output: bool = False,
        include_exceptions: bool = True,
    ):
        """Initialize the Loguru pipeline."""
        self._handlers = {}

        self._logger = _loguru_logger
        self._logger.remove()
        main_handler_id = self._logger.add(_main_red_sink, level="TRACE", filter=_main_sink_filter)
        self._handlers["main"] = main_handler_id

        internal_handler_id = self._logger.add(_ORIG_STDOUT, level="TRACE", filter=_internal_sink_filter)
        self._handlers["internal"] = internal_handler_id

        self.trace = self._logger.trace
        self.debug = self._logger.debug
        self.info = self._logger.info
        self.warning = self._logger.warning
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
        if not isinstance(log_file, Path):
            log_file = Path(log_file)

        if str(log_file) in self._handlers:
            self._logger.remove(self._handlers[str(log_file)])
            del self._handlers[str(log_file)]

        handler_id = self._logger.add(log_file, *args, **kwargs)

        self._handlers[str(log_file)] = handler_id

    @property
    def is_redirected(self) -> bool:
        return self._is_redirected

    @contextlib.contextmanager
    def redirected(self):
        self.redirect_stdout_stderr()
        try:
            yield self
        finally:
            self.redirect_restore()

    def redirect_stdout_stderr(self):
        if not in_repl_like():
            logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
            logging.captureWarnings(True)
            sys.stdout = _StreamToLoguru("INFO")
            sys.stderr = _StreamToLoguru("ERROR")
            self._is_redirected = True
        else:
            self._logger.info("Running in REPL-like environment, skipping stdout/stderr redirection")

    def redirect_restore(self):
        sys.stdout = _ORIG_STDOUT
        sys.stderr = _ORIG_STDERR
        self._is_redirected = False

    def level(self, level: str) -> None:
        """Raise or lower the minimum severity.

        Args:
            level (str): Desired log level. Must be one of ``TRACE``, ``DEBUG``,
                ``INFO``, ``WARNING``, ``ERROR``, or ``CRITICAL``.

        Raises:
            ValueError: The provided level is not recognized by Loguru.
        """
        if level not in ("TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ValueError(f"Invalid log level: {level}")

        global _CURRENT_LOG_LEVEL
        _CURRENT_LOG_LEVEL = _loguru_logger.level(level).no

    def set_log_level(self, level: str) -> None:
        """Alias for ``level`` to maintain compatibility.

        Args:
            level (str): Desired log level. Must be one of ``TRACE``, ``DEBUG``,
                ``INFO``, ``WARNING``, ``ERROR``, or ``CRITICAL``.

        Raises:
            ValueError: The provided level is not recognized by Loguru.
        """
        self.level(level)

    def _warn_redirect(self, message, category, filename, lineno, file=None, line=None):
        """Forward Python warnings to the logger.

        Args:
            message (str): Warning message text.
            category: Warning category class.
            filename (str): Path to the module that raised the warning.
            lineno (int): Line number where the warning originated.
            file: Optional file object (unused).
            line: Optional source line (unused).
        """
        msg = warnings.formatwarning(message, category, filename, lineno, line)
        self._logger.warning(msg)

    def write(self, buf):
        """Implement a file-like ``write`` for stdout redirection.

        Args:
            buf (str): Buffered content to log. Empty strings are ignored.
        """
        for line in buf.rstrip().splitlines():
            self._logger.log("INFO", line.rstrip())

    def flush(self):
        """Flush buffered output (no-op)."""
        ...


_logger: RedLogger | None = None


def _internal_log(level: str, message: str, *args, **kwargs) -> None:
    global _logger

    if "message" in kwargs:
        del kwargs["message"]
    level = _loguru_logger.level(level).no
    _logger._logger.bind(channel="internal").log(level, message, *args, **kwargs)


def get_logger() -> RedLogger:
    global _logger
    if _logger is None:
        _logger = RedLogger()
    return _logger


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
    except Exception as e:
        logger.exception("what?")

    tmp_file = Path(tempfile.gettempdir()) / "wspy_log.txt"
    logger.log_to_a_file(tmp_file, level="DEBUG")
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    logger.critical("critical")

    with open(tmp_file, "r") as f:
        print(f.read())
    tmp_file.unlink()

    # test internal logging stuff

    _internal_log("TRACE", "internal trace message")
    _internal_log("DEBUG", "internal debug message")
    _internal_log("INFO", "internal info message")
    _internal_log("WARNING", "internal warning message")
    _internal_log("ERROR", "internal error message")
    _internal_log("CRITICAL", "internal critical message")

    # logger.rreturn(ExitCode.SUCCESS, "done")
    # RedExit(ExitCode.SUCCESS, "done")
