# Repository Guidelines

## Project Structure & Module Organization
The Python package lives under `wspy/`. The `wspy/utils/` modules handle logging (`logger.py`), profile management (`profile.py`), and Windows-only encryption (`encrypt.py`). Database-facing code is in `wspy/database/`, with `sync.py` orchestrating WhereScape RED Meta Repository access. Repository metadata (`pyproject.toml`, `README.md`) sits at the root. Add integration examples or sample scripts inside `wspy/` alongside the feature they exercise.

## Build, Test, and Development Commands
Install dependencies with `uv sync` (or `pip install -e .` if `uv` is unavailable). Use `uv run python -m wspy.utils.logger` or similar module-focused invocations to sanity-check changes. Ruff is configured; run `uv run ruff check .` to lint and `uv run ruff format .` before submitting patches. When a test suite exists, execute `uv run pytest` from the repo root to verify everything passes.

## Coding Style & Naming Conventions
Follow standard PEP 8 conventions with 4-space indentation and a maximum line length of 120 (enforced by Ruff). Classes use `PascalCase`, funcs and vars use `snake_case`, and constants are `UPPER_SNAKE_CASE`. Prefer explicit imports from `wspy`’s public API (`from wspy import SyncMetaRepo`) to keep exposure deliberate. Document platform-specific behavior (e.g., DPAPI, ODBC) inline where it aids maintainers.

## Testing Guidelines
We do not yet ship automated tests; new contributions should add `pytest`-based coverage under a `tests/` directory that mirrors the package layout (`tests/utils/test_logger.py`, etc.). Mock external RED services and database connections to keep tests deterministic. Aim to cover error paths such as token refresh failures and profile parsing to prevent regressions in scheduler deployments.

## Commit & Pull Request Guidelines
Commit messages follow the existing Git history: imperative, sentence case, and focused (“Add MSAL dependency…”, “Update README…”). Keep each commit scoped to a single concern. Pull requests should provide a concise summary, reference any related RED job or issue IDs, and include shell output for key commands (`ruff check`, `pytest`). Attach configuration snippets or screenshots if you touch auth, encryption, or database behavior.

## Security & Configuration Tips
Never store secrets or connection strings in the repository. Instead, rely on environment variables such as `WSL_META_DSN` when running examples. DPAPI features only work on Windows with a local RED install—guard such code paths with platform checks. When handling OAuth tokens or profiles, redact sensitive fields in logs and PR discussions.
