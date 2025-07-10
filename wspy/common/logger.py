"""Logging utilities for wspy framework.

This module provides a custom logging system that formats output for RED platform
integration while maintaining compatibility with standard Python logging.
"""

import logging 
import warnings 
import os
import json 
import sys

from enum import IntEnum, StrEnum


class ExecutionContext(IntEnum):
    """Execution context enumeration for different runtime environments."""
    RED_INTERACTIVE = 0
    RED_SCHEDULER = 1
    LOCAL = 2


class ResultType(StrEnum):
    """Result type enumeration for log message categorization."""
    RESULT = "result"
    AUDIT = "audit"
    DETAIL = "detail"


class ExitCode(StrEnum):
    """Exit code enumeration for standardized exit status."""
    SUCCESS = "S"
    FAILURE = "E"
    WARNING = "W"
    INFO = "I"


def _current_execution_context() -> ExecutionContext:
    """Determine the current execution context based on environment variables.
    
    Returns:
        ExecutionContext: The detected execution context.
    """
    job_key = os.environ.get("WSL_JOB_KEY")
    job_name = os.environ.get("WSL_JOB_NAME")

    if not job_key or not job_name:
        return ExecutionContext.LOCAL

    if job_key == '0' and job_name == 'Develop':
        return ExecutionContext.RED_INTERACTIVE 
    
    return ExecutionContext.RED_SCHEDULER


CURRENT_EXECUTION_CONTEXT = _current_execution_context()

EXIT_IDENTIFIER: str = "__result__{err_code}"


class RedFormatter(logging.Formatter):
    """Custom formatter for RED platform log output.
    
    Formats log records as JSON with type, message, and status code fields.
    """
    
    level_to_type = {
        logging.DEBUG: ResultType.DETAIL.value,
        logging.INFO: ResultType.DETAIL.value,
        logging.WARNING: ResultType.AUDIT.value,
        logging.ERROR: ResultType.AUDIT.value,
        logging.CRITICAL: ResultType.AUDIT.value,
    }

    level_to_code = {
        logging.DEBUG: ExitCode.INFO.value,
        logging.INFO: ExitCode.INFO.value,
        logging.WARNING: ExitCode.WARNING.value,
        logging.ERROR: ExitCode.FAILURE.value,
        logging.CRITICAL: ExitCode.FAILURE.value,
    }

    def format(self, record: logging.LogRecord) -> str:
        """Format a log record as JSON.
        
        Args:
            record: The log record to format.
            
        Returns:
            str: JSON-formatted log message.
        """
        msg = record.getMessage()

        data = {
            "type": self.level_to_type.get(record.levelno, ResultType.DETAIL.value),
            "message": record.getMessage(),
            "statusCode": self.level_to_code.get(record.levelno, ExitCode.INFO.value),
        }
        
        if '__result__' in msg:
            orig_msg = msg.split('__result__')[0]
            data["statusCode"] = msg.split('__result__')[1]
            data["message"] = orig_msg
            data["type"] = ResultType.RESULT.value

        return json.dumps(data)


class RedHandler(logging.StreamHandler):
    """Custom stream handler with RED formatter."""
    
    def __init__(self, stream):
        """Initialize handler with RED formatter.
        
        Args:
            stream: The stream to write logs to.
        """
        super().__init__(stream)
        self.setFormatter(RedFormatter())


class RedLogger:
    """Main logger class for RED platform integration.
    
    Provides a unified logging interface that formats output for RED platform
    while maintaining standard Python logging compatibility.
    """

    def __init__(self):
        """Initialize the RED logger with stdout/stderr handlers."""
        # Configure root logger to capture ALL logging
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.DEBUG)
        root_logger.propagate = True
        
        # Remove existing handlers to avoid duplicates
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
        
        # Add our handler to root logger
        handler = RedHandler(stream=sys.stdout)
        handler.setLevel(logging.INFO)  # Default level
        handler.addFilter(lambda record: record.levelno <= logging.WARNING)

        handler2 = RedHandler(stream=sys.stderr)
        handler2.setLevel(logging.ERROR)
        handler2.addFilter(lambda record: record.levelno >= logging.ERROR)

        
        root_logger.addHandler(handler)
        root_logger.addHandler(handler2)

        self.logger = root_logger
        self._handlers = {
            "stdout": handler,
            "stderr": handler2,
        }

        # Expose standard logging methods
        self.debug = self.logger.debug 
        self.info = self.logger.info 
        self.warning = self.logger.warning 
        self.error = self.logger.error 
        self.critical = self.logger.critical 

    def set_log_level(self, level: str | int) -> None:
        """Set the logging level for stdout handler.
        
        Args:
            level: Logging level (string or integer).
        """
        # Only update stdout handler
        if self.logger.getEffectiveLevel() >= logging.ERROR:
            # Don't do anything
            return 
        
        self._handlers["stdout"].setLevel(level)

    def rreturn(self, exit_msg: ExitCode, msg: str = "") -> None:
        """Return with exit code and formatted message.
        
        Args:
            exit_msg: Exit code enumeration value.
            msg: Optional message to include in log.
        """
        exit_code = 0 if exit_msg == ExitCode.SUCCESS else 1
        formatted_exit_msg = EXIT_IDENTIFIER.format(err_code=exit_msg.value)

        if exit_code == 0:  # success
            self.logger.warning(msg + formatted_exit_msg)
        else:
            self.logger.error(msg + formatted_exit_msg)

        sys.exit(exit_code)

    def _warn_redirect(self, message, category, filename, lineno, file=None, line=None):
        """Redirect warnings to logger.
        
        Args:
            message: Warning message.
            category: Warning category.
            filename: Source filename.
            lineno: Line number.
            file: File object (unused).
            line: Line content (unused).
        """
        msg = warnings.formatwarning(message, category, filename, lineno, line)
        self.logger.warning(msg)


# Global logger instance
logger = RedLogger()
logger.set_log_level(logging.INFO)

# Convenience function for exit
RedExit = logger.rreturn


if __name__ == "__main__":
    """Test the logger functionality."""
    import requests
    logger.set_log_level(logging.DEBUG)
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    resp = requests.get("https://www.google.com")
    # logger.rreturn(ExitCode.SUCCESS, "done")
    RedExit(ExitCode.SUCCESS, "done")

    
