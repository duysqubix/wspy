"""Logging utilities for wspy framework.

This module provides a custom logging system that formats output for RED platform
integration while maintaining compatibility with standard Python logging.

The logger formats all output as JSON with specific fields:
- type: Categorizes the log message (result, audit, detail)
- message: The actual log message content
- statusCode: Standardized exit status (S=Success, E=Error, W=Warning, I=Info)

Key Features:
- JSON-formatted output for RED platform integration
- Dual stream handling (stdout for info/warning, stderr for errors)
- Warning redirection to logger
- Standardized exit codes and result types
- Compatible with standard Python logging levels
"""

import logging 
import warnings 
import json 
import sys

from enum import StrEnum


class ResultType(StrEnum):
    """Result type enumeration for log message categorization.
    
    Attributes:
        RESULT: Final result messages with exit codes
        AUDIT: Warning and error messages for auditing
        DETAIL: Informational and debug messages
    """
    RESULT = "result"
    AUDIT = "audit"
    DETAIL = "detail"


class ExitCode(StrEnum):
    """Exit code enumeration for standardized exit status.
    
    Attributes:
        SUCCESS: Successful execution (exit code 0)
        FAILURE: Error occurred (exit code 1)
        WARNING: Warning condition
        INFO: Informational message
    """
    SUCCESS = "S"
    FAILURE = "E"
    WARNING = "W"
    INFO = "I"


# Global constant for exit message formatting
EXIT_IDENTIFIER: str = "__result__{err_code}"


class RedFormatter(logging.Formatter):
    """Custom formatter for RED platform log output.
    
    Formats log records as JSON with type, message, and status code fields.
    Automatically categorizes messages based on log level and handles special
    exit code formatting.
    """
    
    # Mapping of log levels to result types
    level_to_type = {
        logging.DEBUG: ResultType.DETAIL.value,
        logging.INFO: ResultType.DETAIL.value,
        logging.WARNING: ResultType.AUDIT.value,
        logging.ERROR: ResultType.AUDIT.value,
        logging.CRITICAL: ResultType.AUDIT.value,
    }

    # Mapping of log levels to exit codes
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
            str: JSON-formatted log message with type, message, and statusCode fields.
            
        Note:
            Messages containing '__result__' are treated as exit messages and
            parsed to extract the exit code and original message.
        """
        msg = record.getMessage()

        data = {
            "type": self.level_to_type.get(record.levelno, ResultType.DETAIL.value),
            "message": record.getMessage(),
            "statusCode": self.level_to_code.get(record.levelno, ExitCode.INFO.value),
        }
        
        # Handle exit messages with embedded exit codes
        if '__result__' in msg:
            orig_msg = msg.split('__result__')[0]
            data["statusCode"] = msg.split('__result__')[1]
            data["message"] = orig_msg
            data["type"] = ResultType.RESULT.value

        return json.dumps(data)


class RedHandler(logging.StreamHandler):
    """Custom stream handler with RED formatter.
    
    Extends StreamHandler to automatically use RedFormatter for JSON output.
    """
    
    def __init__(self, stream):
        """Initialize handler with RED formatter.
        
        Args:
            stream: The stream to write logs to (e.g., sys.stdout, sys.stderr).
        """
        super().__init__(stream)
        self.setFormatter(RedFormatter())


class RedLogger:
    """Main logger class for RED platform integration.
    
    Provides a unified logging interface that formats output for RED platform
    while maintaining standard Python logging compatibility. Configures dual
    stream handling with appropriate log level filtering.
    
    Attributes:
        logger: The configured root logger instance
        _handlers: Dictionary containing stdout and stderr handlers
    """

    def __init__(self):
        """Initialize the RED logger with stdout/stderr handlers.
        
        Sets up dual stream handling:
        - stdout: Handles INFO and WARNING levels
        - stderr: Handles ERROR and CRITICAL levels
        
        Also configures warning redirection to the logger.
        """
        # Configure root logger to capture ALL logging
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.DEBUG)
        root_logger.propagate = True
        
        # Remove existing handlers to avoid duplicates
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
        
        # Add stdout handler for info/warning messages
        handler = RedHandler(stream=sys.stdout)
        handler.setLevel(logging.INFO)  # Default level
        handler.addFilter(lambda record: record.levelno <= logging.WARNING)

        # Add stderr handler for error messages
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

        # Expose standard logging methods for convenience
        self.debug = self.logger.debug 
        self.info = self.logger.info 
        self.warning = self.logger.warning 
        self.error = self.logger.error 
        self.critical = self.logger.critical 

        # Redirect warnings to logger
        warnings.showwarning = self._warn_redirect

    def get_log_levels(self) -> dict[str, int]:
        """Get the current log levels.
        
        Returns:
            dict: Dictionary containing log levels for stdout and stderr.
        """
        return logging.getLevelNamesMapping()

    def set_log_level(self, level: str | int) -> None:
        """Set the logging level for stdout handler.
        
        Args:
            level: Logging level as string ('DEBUG', 'INFO', etc.) or integer.
            
        Note:
            Only affects the stdout handler. Stderr handler remains at ERROR level.
            If root logger level is ERROR or higher, this method has no effect.
        """
        # Only update stdout handler
        if self.logger.getEffectiveLevel() >= logging.ERROR:
            # Don't do anything
            return 
        
        self._handlers["stdout"].setLevel(level)

    def rreturn(self, exit_msg: ExitCode, msg: str = "") -> None:
        """Return with exit code and formatted message.
        
        Logs the message with the specified exit code and terminates the program.
        
        Args:
            exit_msg: Exit code enumeration value (SUCCESS, FAILURE, etc.)
            msg: Optional message to include in log before exit.
            
        Note:
            - SUCCESS exit codes log as WARNING level
            - FAILURE exit codes log as ERROR level
            - Program terminates with appropriate exit code (0 for SUCCESS, 1 for others)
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
        
        This method is assigned to warnings.showwarning to capture all warnings
        and format them through the logger.
        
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


# Global logger instance for easy import
logger = RedLogger()
logger.set_log_level(logging.INFO)

# Convenience function for exit
RedExit = logger.rreturn


if __name__ == "__main__":
    """Test the logger functionality.
    
    Demonstrates various logging levels and exit functionality.
    """
    import requests
    logger.set_log_level(logging.DEBUG)
    logger.debug("debug")
    logger.info("info")
    logger.warning("warning")
    logger.error("error")
    resp = requests.get("https://www.google.com")
    # logger.rreturn(ExitCode.SUCCESS, "done")
    RedExit(ExitCode.SUCCESS, "done")

    
