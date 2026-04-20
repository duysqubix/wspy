# PROJECT KNOWLEDGE BASE

**Generated:** 2026-04-20  **Commit:** f239d37  **Branch:** main

## OVERVIEW

Python SDK (v0.2.3, ≥3.10) for WhereScape RED: logging, profile management, encryption, subprocess orchestration, and Meta Repository access. Library-only—no CLI entry points. Task runner: `just`.

## STRUCTURE

```
wspy/
├── utils/        # log, profile, encrypt, proc, context (5 modules)
├── database/     # sync, auth, parameters, common (4 modules)
└── __init__.py   # public API aggregator (14 exported symbols)
tests/            # pytest suite; mirrors wspy/ layout
docs/             # Sphinx (auto-generated; do not edit build/)
justfile          # task runner (requires `just` CLI)
Dockerfile.dev.shell  # optional Docker dev shell (ipython, Python 3.12)
```

## WHERE TO LOOK

| Task | Location |
|------|----------|
| Logging, stdout/stderr redirection | `wspy/utils/log.py` |
| Profile JSON (tokens, auth config) | `wspy/utils/profile.py` |
| Encryption (DPAPI / Fernet) | `wspy/utils/encrypt.py` |
| Subprocess helpers (sync + async) | `wspy/utils/proc.py` |
| Execution context detection | `wspy/utils/context.py` |
| Meta Repository context manager | `wspy/database/sync.py` |
| Azure Entra OAuth / MSAL cache | `wspy/database/auth.py` |
| Parameter CRUD + result codes | `wspy/database/parameters.py` |
| DSN / connection discovery | `wspy/database/common.py` |
| Public API surface + `__all__` | `wspy/__init__.py` |

## CODE MAP

| Symbol | Type | Location | Notes |
|--------|------|----------|-------|
| `RedLogger` / `get_logger` | class/fn | `utils/log.py` | Singleton—kwargs only apply on **first** call |
| `ProfileManager` | class | `utils/profile.py` | Context mgr; `dry_run=True` never writes to disk |
| `AuthConfig`, `AuthTokens`, `AuthToken`, `TokenName` | classes | `utils/profile.py` | Auth metadata containers |
| `DPAPIEncrypt` | class | `utils/encrypt.py` | **Windows-only**—always guard with `is_windows()` |
| `DefaultEncrypt` | class | `utils/encrypt.py` | Cross-platform Fernet; output always URL-safe base64 |
| `run` / `arun` | fn | `utils/proc.py` | Sync/async subprocess; returns `CommandResult` |
| `output` / `aoutput` | fn | `utils/proc.py` | Always captures + strips trailing whitespace |
| `ExecutionContext` | enum | `utils/context.py` | `RED_INTERACTIVE`, `RED_SCHEDULER`, `LOCAL` |
| `CURRENT_EXECUTION_CONTEXT` | const | `utils/context.py` | Auto-detected at import time |
| `SyncMetaRepo` | class | `database/sync.py` | Context mgr; cached `.parameters` helper |
| `Parameter` | dataclass | `database/parameters.py` | RED parameter record |
| `ProcResult` | IntEnum | `database/parameters.py` | `UPDATED=1`, `CREATED=2`, `ERROR=-3` |
| `PersistedTokenCache` | class | `database/auth.py` | MSAL cache with lzma compression |

## ANTI-PATTERNS (THIS PROJECT)

- `DPAPIEncrypt` without `is_windows()` guard → crashes on Linux
- `get_logger()` kwargs after first call → silent no-op; use `.set_log_level()` / `.enable_format()` / `.disable_format()`
- Committing `WSL_META_DSN`, DSNs, or any secrets → env vars only
- Re-exporting classes from `wspy/utils/__init__.py` → exports submodule names only (intentional Sphinx dedup)
- Tests calling real ODBC, MSAL, or Azure Identity endpoints → always mock

## COMMANDS

```bash
uv sync                  # install deps
uv run ruff check .      # lint (120-char limit)
uv run ruff format .     # format
uv run pytest            # unit tests only
just test-all            # sphinx-doctest + pytest (pre-PR required)
just build               # test-all + uv build (distribution)
just sphinx-live         # live-reload docs with browser
just commit-and-push     # AI commit msg via sgpt + push
just dev-shell           # Docker dev shell
```

## NOTES

- `ProcResult` listed in `wspy/__all__` but not imported there (bug)—import from `wspy.database.parameters`
- `<FOR AI>` / `</FOR AI>` tags in source docstrings inject context for AI-driven doc generation at that location
- After every documentation change, update `README.md` per layout spec in the section below
- No CI/CD pipeline—all checks are local via `just`
- Commit style: imperative sentence case ("Add MSAL dependency"), single concern per commit
- Env var: `WSL_META_DSN` → ODBC DSN for Meta Repository connections

---

# Repository Guidelines

## Project Structure & Module Organization

Code lives under `wspy/`, grouped by concern: utilities in `wspy/utils/` (logging, profiles, Windows DPAPI encryption) and database integrations in `wspy/database/` with `sync.py` orchestrating WhereScape RED Meta Repository access. Keep feature-specific examples beside their modules (e.g., `wspy/sync_example.py`). Place new tests in `tests/` mirroring the package layout, such as `tests/utils/test_logger.py`.

## Build, Test, and Development Commands

Install dependencies with `uv sync`; fall back to `pip install -e .` if `uv` is unavailable. Use `uv run python -m wspy.utils.logger` (or any module path) for quick smoke checks. Run `uv run ruff check .` to lint, `uv run ruff format .` to auto-format, and `uv run pytest` from the repo root to execute the growing test suite.

## Coding Style & Naming Conventions

Follow PEP 8 with 4-space indentation and a 120-character limit enforced by Ruff. Import explicitly from the public API (e.g., `from wspy import SyncMetaRepo`) to keep exposure deliberate. Use `PascalCase` for classes, `snake_case` for functions and variables, and reserve `UPPER_SNAKE_CASE` for constants. Document platform-specific behavior inline, especially when touching DPAPI, ODBC, or RED-specific flows.

## Documentation Style

Ensure all files contain descriptive and valuable documentation depending on the kind of file. For python files, ensure the coding style and documentation guide follows that of Google python standards and that all documentation follows sphinx style, ensure to add doc-tests where applicable for python files. When reviewing files to add documentation the following tags `<FOR AI> </FOR AI>` will encapsulate context that can be used to influence the documentation at that particular place. After every documentation modification, make sure as a final step to update the projects README.md appropriately as defined by the instructions in the README.md section below.

## README.md Layout

Sections (in order): Project Title & Description → Badges → Table of Contents → Features → Screenshots/Demo → Getting Started (Prerequisites / Installation / Basic Usage) → Usage/Examples → Project Structure → Development → Deployment/Release → Roadmap → Contributing → FAQ/Troubleshooting → License → Acknowledgements.

## Testing Guidelines

Write pytest-based tests under `tests/`, mirroring the module path and naming files `test_<module>.py`. Mock RED services, DSNs, and token providers so tests stay deterministic. Cover failure paths like profile parsing errors or token refresh retries. Before submitting, run `just test-all` and include any notable output in your PR description.

## Commit & Pull Request Guidelines

Craft commits in imperative sentence case (“Add MSAL dependency”) and keep each scoped to a single concern. Pull requests should summarize the change, reference relevant RED job or issue IDs, and paste shell output for `ruff check` and `pytest`. Attach snippets or screenshots when modifying auth, encryption, or database behavior to help reviewers verify the impact.

## Security & Configuration Tips

Never commit secrets or ODBC DSNs; rely on environment variables like `WSL_META_DSN` for local runs. Guard Windows-only DPAPI helpers with platform checks. When logging profiles or OAuth flows, redact tokens and passwords, and ensure examples avoid real hostnames or credentials.
