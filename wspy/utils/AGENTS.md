# wspy/utils — KNOWLEDGE BASE

## OVERVIEW
Five independent utility modules: logging, profile management, encryption, subprocess, and context detection. No cross-module dependencies within this package.

## WHERE TO LOOK
| Task | File |
|------|------|
| JSON-structured logging, stdout/stderr capture | `log.py` |
| RED profile JSON read/write, auth token mgmt | `profile.py` |
| Encrypt/decrypt secrets | `encrypt.py` |
| Run shell commands, capture output | `proc.py` |
| Detect scheduler vs. interactive vs. local | `context.py` |

## MODULE CONTRACTS
- **log.py**: `get_logger()` is a singleton. All kwargs apply only on the **first** call. Use `.set_log_level()`, `.enable_format()`, `.disable_format()` for subsequent changes. `with logger.redirected():` captures `print()` / `sys.stdout` into loguru.
- **profile.py**: `ProfileManager` is a context manager. `dry_run=True` disables all disk writes. `ProfileManager.empty()` creates a blank profile. Writes use `format_json=True` + `sort_keys=True` for deterministic output.
- **encrypt.py**: `DPAPIEncrypt` is **Windows-only**—always guard with `is_windows()` from `wspy.database.common`. `DefaultEncrypt` output is always URL-safe base64 Fernet tokens.
- **proc.py**: `run()` / `arun()` return `CommandResult` with `.ok()`, `.stdout`, `.stderr`. `output()` / `aoutput()` always set `capture=True` and strip whitespace. Raises `CommandError` on non-zero exit if not captured.
- **context.py**: `CURRENT_EXECUTION_CONTEXT` is a module-level constant evaluated at import time—no runtime re-detection.

## `__init__.py` DESIGN NOTE
Intentionally exports only submodule names (`log`, `profile`, etc.), **not** classes. This prevents Sphinx autodoc double-registration. Import from the defining module: `from wspy.utils.proc import run`.

## ANTI-PATTERNS
- `get_logger(level="DEBUG")` after first call → kwargs silently ignored; use setter methods
- `DPAPIEncrypt` on Linux without `is_windows()` check → `ImportError` or crash
- Importing classes from `wspy.utils` directly → breaks Sphinx autodoc (intentional design)
