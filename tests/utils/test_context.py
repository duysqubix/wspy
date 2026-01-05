"""Tests for the context utilities."""

import asyncio
import inspect
import runpy
import textwrap
import warnings
from pathlib import Path

from wspy import main


def test_main_autoruns_async_without_runtime_warning(tmp_path: Path):
    """Ensure @main autoruns async functions without leaving awaitables pending."""

    module = tmp_path / "autorun_async.py"
    module.write_text(
        textwrap.dedent(
            """
            import warnings
            import wspy

            events = []

            @wspy.main
            async def task():
                events.append("ran")
                return "ok"

            # runtime warnings are captured by the test harness
            """
        ),
        encoding="utf-8",
    )

    with warnings.catch_warnings(record=True) as caught:
        result = runpy.run_path(str(module), run_name="__main__")

    assert not any("was never awaited" in str(w.message) for w in caught)
    assert result["events"] == ["ran"]
    assert result["task"].__wspy_result__ == "ok"


def test_main_runs_async_function_when_called_manually():
    """Calling a decorated async function without a running loop executes it."""

    @main
    async def task():
        return "value"

    assert task() == "value"


def test_main_returns_coroutine_inside_running_loop():
    """Inside an active loop, the wrapper returns an awaitable so callers can decide."""

    @main
    async def task():
        return "value"

    async def runner():
        result = task()
        assert inspect.iscoroutine(result)
        return await result

    assert asyncio.run(runner()) == "value"
