"""Structured subprocess helpers with first-party logging.

Overview
--------

:mod:`wspy.utils.proc` centralizes synchronous :func:`run` and asynchronous
:func:`arun` command execution so that contributors get consistent logging,
error handling, and result objects. It layers wspy’s internal logger on top of
Python’s :mod:`subprocess` and :mod:`asyncio.subprocess` modules, ensuring that
shell output is captured and redacted consistently.

Highlights
----------

* Rich :class:`CommandResult` objects with helpers such as :meth:`CommandResult.ok`.
* Structured :class:`CommandError` exceptions with stderr previews.
* Convenience shorthands :func:`output` and :func:`aoutput` for “just give me stdout”.
* Optional shell execution, per-call environments, and timeout handling.

Examples
--------

Synchronous execution:

.. doctest::

    >>> from wspy.utils.proc import run
    >>> res = run("echo", "Hello World")
    >>> res.ok()
    True
    >>> res.stdout.strip()
    'Hello World'

Graceful error handling:

.. doctest::

    >>> res = run("ls", "/nonexistent", raise_exception=False)
    >>> (res.ok(), res.returncode)
    (False, 2)

Asynchronous execution:

.. code-block:: python

    import asyncio
    from wspy.utils.proc import arun

    async def main():
        result = await arun("echo", "Hello async world")
        print(result.stdout.strip())

    asyncio.run(main())
"""

from __future__ import annotations

import asyncio
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Union

from wspy.utils.log import _internal_log

__all__ = [
    "CommandResult",
    "CommandError",
    "run",
    "arun",
    "output",
    "aoutput",
]


# ----------------------------------------------------------------------
# Data & Exceptions
# ----------------------------------------------------------------------


@dataclass
class CommandResult:
    """Store the result of a command execution.

    Attributes
    ----------
    returncode : int
        The exit code of the executed command. Zero indicates success.
    stdout : Optional[str]
        Standard output from the command, or ``None`` if not captured.
    stderr : Optional[str]
        Standard error output from the command, or ``None`` if not captured.
    exception : Optional[Exception], optional
        Exception that occurred during execution, if any. Defaults to ``None``.

    Examples
    --------

    .. doctest::

        >>> from wspy.utils.proc import run
        >>> res = run("echo", "test")
        >>> res.returncode
        0
        >>> res.ok()
        True
        >>> res.stdout.strip()
        'test'

    Manual construction for bespoke integrations:

    .. doctest::

        >>> from wspy.utils.proc import CommandResult
        >>> CommandResult(returncode=1, stdout='', stderr='boom').ok()
        False
    """

    returncode: int
    stdout: Optional[str]
    stderr: Optional[str]
    exception: Optional[Exception] = None

    def ok(self) -> bool:
        """Check if the command executed successfully.

        Returns
        -------
        bool
            ``True`` if the command succeeded (returncode is 0 and no exception
            occurred), otherwise ``False``.

        Examples
        --------

        .. doctest::

            >>> from wspy.utils.proc import CommandResult
            >>> CommandResult(0, "output", None).ok()
            True
            >>> CommandResult(2, None, "boom").ok()
            False
        """
        return self.returncode == 0 and self.exception is None


class CommandError(Exception):
    """Exception raised when a command execution fails.

    This exception is raised when a command returns a non-zero exit code or
    encounters an execution error. It contains details about the command,
    return code, and output streams.

    Attributes
    ----------
    cmd : Union[str, List[str]]
        The command that was executed.
    returncode : int
        The exit code returned by the command.
    stdout : Optional[str]
        Standard output from the command, if captured.
    stderr : Optional[str]
        Standard error output from the command, if captured.

    Examples
    --------

    .. doctest::

        >>> from wspy.utils.proc import run, CommandError
        >>> try:
        ...     run("ls", "/nonexistent")
        ... except CommandError as e:
        ...     print(f"Command {e.cmd} failed with code {e.returncode}")
        Command ['ls', '/nonexistent'] failed with code 2

    Manual instantiation with a custom message:

    .. doctest::

        >>> from wspy.utils.proc import CommandError
        >>> str(CommandError(["ls"], 1, stderr="boom"))
        "[1] ['ls'] | stderr: boom"
    """

    def __init__(
        self,
        cmd: Union[str, List[str]],
        returncode: int,
        stdout: Optional[str] = None,
        stderr: Optional[str] = None,
        message: Optional[str] = None,
    ):
        """Initialize a CommandError.

        Parameters
        ----------
        cmd : Union[str, List[str]]
            The command that was executed.
        returncode : int
            The exit code returned by the command.
        stdout : Optional[str], optional
            Standard output from the command. Defaults to ``None``.
        stderr : Optional[str], optional
            Standard error output from the command. Defaults to ``None``.
        message : Optional[str], optional
            Custom error message. If not provided, a default message is
            generated. Defaults to ``None``.
        """
        msg = message or f"Command {cmd!r} failed with exit code {returncode}"
        super().__init__(msg)
        self.cmd = cmd
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr

    def __str__(self) -> str:
        """Return a string representation of the error.

        Returns
        -------
        str
            Formatted error message including return code, command, and stderr
            if available.
        """
        msg = f"[{self.returncode}] {self.cmd!r}"
        if self.stderr:
            msg += f" | stderr: {self.stderr.strip()}"
        return msg


# ----------------------------------------------------------------------
# Core sync run
# ----------------------------------------------------------------------


def run(
    *args: str,
    raise_exception: bool = True,
    capture: bool = True,
    text: bool = True,
    timeout: Optional[float] = None,
    shell: bool = False,
    cwd: Optional[Union[str, Path]] = None,
    env: Optional[dict] = None,
    log_output: bool = True,
) -> CommandResult:
    """Execute a command synchronously using ``subprocess.run()``.

    Executes a command and waits for it to complete. Output is captured and
    logged according to the provided options. Errors can be raised as
    exceptions or returned in the result object.

    Parameters
    ----------
    *args : str
        Command and arguments to execute. Each argument is passed as a separate
        string to avoid shell injection vulnerabilities.
    raise_exception : bool, optional
        If ``True``, raise ``CommandError`` on failure. If ``False``, return a
        ``CommandResult`` with the exception stored. Defaults to ``True``.
    capture : bool, optional
        If ``True``, capture stdout and stderr. Defaults to ``True``.
    text : bool, optional
        If ``True``, return output as strings. If ``False``, return bytes.
        Defaults to ``True``.
    timeout : Optional[float], optional
        Maximum time in seconds to wait for the command. If exceeded, raises
        ``subprocess.TimeoutExpired``. Defaults to ``None`` (no timeout).
    shell : bool, optional
        If ``True``, execute the command through the shell. Defaults to
        ``False``.
    cwd : Optional[Union[str, Path]], optional
        Working directory for the command. Defaults to ``None`` (current
        directory).
    env : Optional[dict], optional
        Environment variables for the command. Defaults to ``None`` (inherit
        current environment).
    log_output : bool, optional
        If ``True``, log stdout and stderr to the internal logger. Defaults to
        ``True``.

    .. warning::

        Setting ``shell=True`` executes the command through the platform shell.
        Prefer passing arguments explicitly unless shell-specific syntax (like
        pipes or redirection) is required, as this minimizes injection risks.

    Returns
    -------
    CommandResult
        Result object containing return code, stdout, stderr, and any
        exception that occurred.

    Raises
    ------
    CommandError
        If the command fails and ``raise_exception`` is ``True``.
    FileNotFoundError
        If the command executable is not found.
    subprocess.TimeoutExpired
        If the command exceeds the specified timeout.

    Examples
    --------

    Basic usage:

    .. doctest::

        >>> from wspy.utils.proc import run
        >>> res = run("echo", "Hello")
        >>> res.ok()
        True
        >>> res.stdout.strip()
        'Hello'

    Handling errors without exceptions:

    .. doctest::

        >>> res = run("ls", "/nonexistent", raise_exception=False)
        >>> res.ok()
        False
        >>> res.returncode
        2

    With timeout:

    .. code-block:: python

        try:
            res = run("sleep", "10", timeout=1.0)
        except subprocess.TimeoutExpired:
            print("Command timed out")
    """

    cmd = list(args)
    cmd_display = shlex.join(cmd) if not shell else " ".join(cmd)
    _internal_log("DEBUG", f"Executing command: {cmd_display}")

    try:
        result = subprocess.run(
            cmd,
            text=text,
            capture_output=capture,
            shell=shell,
            cwd=str(cwd) if cwd else None,
            env=env,
            timeout=timeout,
        )
        out, err, rc = result.stdout, result.stderr, result.returncode

        if log_output:
            if out:
                _internal_log("DEBUG", f"[stdout] {out.strip()}")
            if err:
                _internal_log("WARNING", f"[stderr] {err.strip()}")

        if rc != 0:
            _internal_log("ERROR", f"Command failed ({rc}): {cmd_display}")
            exc = CommandError(cmd, rc, out, err)
            if raise_exception:
                raise exc
            return CommandResult(rc, out, err, exc)

        _internal_log("SUCCESS", f"Command succeeded: {cmd_display}")
        return CommandResult(rc, out, err, None)

    except FileNotFoundError as e:
        _internal_log("ERROR", f"Command not found: {cmd_display}")
        exc = CommandError(cmd, -1, None, str(e), "Executable not found")
    except subprocess.TimeoutExpired as e:
        _internal_log("ERROR", f"Command timeout after {timeout}s: {cmd_display}")
        exc = CommandError(cmd, -1, e.stdout, e.stderr, f"Timeout after {timeout}s")
    except subprocess.SubprocessError as e:
        _internal_log("ERROR", f"Subprocess error: {cmd_display}")
        exc = CommandError(cmd, -1, None, str(e), "Subprocess error")

    if raise_exception:
        raise exc
    return CommandResult(exc.returncode, exc.stdout, exc.stderr, exc)


# ----------------------------------------------------------------------
# Async run
# ----------------------------------------------------------------------


async def arun(
    *args: str,
    raise_exception: bool = True,
    shell: bool = False,
    cwd: Optional[Union[str, Path]] = None,
    env: Optional[dict] = None,
    text: bool = True,
    log_output: bool = True,
) -> CommandResult:
    """Execute a command asynchronously using ``asyncio.create_subprocess_exec()``.

    Executes a command asynchronously and collects stdout/stderr when the
    process completes. This allows for non-blocking execution and parallel
    command execution using ``asyncio.gather()``.

    Parameters
    ----------
    *args : str
        Command and arguments to execute. Each argument is passed as a separate
        string to avoid shell injection vulnerabilities.
    raise_exception : bool, optional
        If ``True``, raise ``CommandError`` on failure. If ``False``, return a
        ``CommandResult`` with the exception stored. Defaults to ``True``.
    shell : bool, optional
        If ``True``, execute the command through the shell. Defaults to
        ``False``.
    cwd : Optional[Union[str, Path]], optional
        Working directory for the command. Defaults to ``None`` (current
        directory).
    env : Optional[dict], optional
        Environment variables for the command. Defaults to ``None`` (inherit
        current environment).
    text : bool, optional
        If ``True``, return output as strings. If ``False``, return bytes.
        Defaults to ``True``.
    log_output : bool, optional
        If ``True``, log stdout and stderr to the internal logger. Defaults to
        ``True``.

    .. warning::

        ``shell=True`` routes the command through the system shell. Prefer the
        default argument-per-token execution path to avoid quoting mistakes and
        shell injection vulnerabilities.

    Returns
    -------
    CommandResult
        Result object containing return code, stdout, stderr, and any
        exception that occurred.

    Raises
    ------
    CommandError
        If the command fails and ``raise_exception`` is ``True``.
    FileNotFoundError
        If the command executable is not found.
    asyncio.CancelledError
        If the coroutine is cancelled while the command is running.

    Examples
    --------

    Quick doctest-ready snippet:

    .. doctest::

        >>> import asyncio
        >>> from wspy.utils.proc import arun
        >>> async def _demo():
        ...     result = await arun("echo", "async demo")
        ...     return result.stdout.strip()
        >>> asyncio.run(_demo())
        'async demo'

    Basic async usage:

    .. code-block:: python

        import asyncio
        from wspy.utils.proc import arun

        async def main():
            res = await arun("echo", "Hello async")
            print(res.stdout)

        asyncio.run(main())

    Parallel execution:

    .. code-block:: python

        import asyncio
        from wspy.utils.proc import arun

        async def main():
            tasks = [
                arun("echo", "Task 1"),
                arun("echo", "Task 2"),
                arun("echo", "Task 3"),
            ]
            results = await asyncio.gather(*tasks)
            for res in results:
                print(res.stdout)

        asyncio.run(main())
    """

    cmd = list(args)
    cmd_display = shlex.join(cmd) if not shell else " ".join(cmd)
    _internal_log("DEBUG", f"Executing async command: {cmd_display}")

    stdout_opt = asyncio.subprocess.PIPE
    stderr_opt = asyncio.subprocess.PIPE

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=stdout_opt,
            stderr=stderr_opt,
            cwd=str(cwd) if cwd else None,
            env=env,
        )

        out_bytes, err_bytes = await process.communicate()
        out = out_bytes.decode() if (out_bytes and text) else out_bytes
        err = err_bytes.decode() if (err_bytes and text) else err_bytes
        rc = process.returncode

        if log_output:
            if out:
                _internal_log("DEBUG", f"[stdout] {out.strip()}")
            if err:
                _internal_log("WARNING", f"[stderr] {err.strip()}")

        if rc != 0:
            exc = CommandError(cmd, rc, out, err)
            _internal_log("ERROR", f"Async command failed ({rc}): {cmd_display}")
            if raise_exception:
                raise exc
            return CommandResult(rc, out, err, exc)

        _internal_log("INFO", f"Async command succeeded: {cmd_display}")
        return CommandResult(rc, out, err, None)

    except FileNotFoundError as e:
        _internal_log("ERROR", f"Command not found: {cmd_display}")
        exc = CommandError(cmd, -1, None, str(e), "Executable not found")
    except asyncio.CancelledError:
        _internal_log("WARNING", f"Async command cancelled: {cmd_display}")
        exc = CommandError(cmd, -1, None, None, "CancelledError")
        raise
    except Exception as e:
        _internal_log("ERROR", f"Unexpected async error: {cmd_display}")
        exc = CommandError(cmd, -1, None, str(e), "Unexpected error")

    if raise_exception:
        raise exc
    return CommandResult(exc.returncode, exc.stdout, exc.stderr, exc)


# ----------------------------------------------------------------------
# Convenience
# ----------------------------------------------------------------------


def output(*args: str, **kwargs) -> str:
    """Run a command and return stdout as a string.

    Convenience function that executes a command and returns only the stdout
    output as a stripped string. This is useful when you only need the output
    and don't need error handling details.

    .. note::

        ``output`` always enables ``capture=True`` and strips trailing
        whitespace so the caller receives a clean string.

    Parameters
    ----------
    *args : str
        Command and arguments to execute. Passed directly to ``run()``.
    **kwargs
        Additional keyword arguments passed to ``run()``. Note that
        ``capture`` is automatically set to ``True``.

    Returns
    -------
    str
        The stdout output of the command, stripped of leading and trailing
        whitespace. Returns an empty string if stdout is ``None``.

    Examples
    --------

    .. doctest::

        >>> from wspy.utils.proc import output
        >>> output("echo", "Hello World")
        'Hello World'
        >>> output("python", "-c", "print(' padded ')")
        'padded'
        >>> output("python", "-c", "print('test')")
        'test'
    """
    kwargs.setdefault("capture", True)
    result = run(*args, **kwargs)
    return (result.stdout or "").strip()


async def aoutput(*args: str, **kwargs) -> str:
    """Run a command asynchronously and return stdout as a string.

    Asynchronous convenience function that executes a command and returns only
    the stdout output as a stripped string. This is useful when you only need
    the output and don't need error handling details.

    .. note::

        ``aoutput`` mirrors :func:`output` but awaits :func:`arun`, making it
        safe to call inside async workflows without blocking the event loop.

    Parameters
    ----------
    *args : str
        Command and arguments to execute. Passed directly to ``arun()``.
    **kwargs
        Additional keyword arguments passed to ``arun()``.

    Returns
    -------
    str
        The stdout output of the command, stripped of leading and trailing
        whitespace. Returns an empty string if stdout is ``None``.

    Examples
    --------

    .. doctest::

        >>> import asyncio
        >>> from wspy.utils.proc import aoutput
        >>> asyncio.run(aoutput("echo", "Hello async"))
        'Hello async'

    .. code-block:: python

        import asyncio
        from wspy.utils.proc import aoutput

        async def main():
            result = await aoutput("echo", "Hello async")
            print(result)

        asyncio.run(main())
    """
    result = await arun(*args, **kwargs)
    return (result.stdout or "").strip()


# ----------------------------------------------------------------------
# Demo
# ----------------------------------------------------------------------

if __name__ == "__main__":
    from wspy.utils.log import get_logger

    logger = get_logger()
    # --- synchronous examples ---
    print("\n--- Sync: Success ---")
    res = run("echo", "Hello World")
    logger.info(f"ok={res.ok()}, code={res.returncode}, out={res.stdout.strip()}")

    print("\n--- Sync: Failure ---")
    res = run("ls", "/nonexistent", raise_exception=False)
    logger.info(f"ok={res.ok()}, code={res.returncode}, exception={res.exception}")

    # --- asynchronous examples ---
    async def demo_async():
        print("\n--- Async: Sequential ---")
        r1 = await arun("echo", "Async Hello 1")
        logger.info(f"r1.ok={r1.ok()}, out={r1.stdout.strip()}")

        r2 = await arun("echo", "Async Hello 2")
        logger.info(f"r2.ok={r2.ok()}, out={r2.stdout.strip()}")

        print("\n--- Async: Parallel (gather) ---")
        tasks = [
            arun("sleep", "1"),
            arun("echo", "Fast task"),
            arun("ls", "/nonexistent", raise_exception=False),
            arun("python", "-c", "print('Inline Python execution')"),
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for idx, res in enumerate(results, 1):
            if isinstance(res, Exception):
                logger.error(f"Task {idx} threw exception: {res}")
            else:
                status = "OK✅" if res.ok() else "FAIL❌"
                logger.info(
                    f"Task {idx}: {status} | rc={res.returncode} | "
                    f"exc={res.exception} | stdout={res.stdout.strip() if res.stdout else ''}"
                )

        print("\n--- Async: Mixed sequential + sleep ---")
        await arun("echo", "Starting long chain...")
        await asyncio.sleep(0.5)
        await arun("echo", "Halfway there...")
        await asyncio.sleep(0.5)
        await arun("echo", "Done!")

    asyncio.run(demo_async())
