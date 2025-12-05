# Repository Guidelines

## Project Structure & Module Organization

Code lives under `wspy/`, grouped by concern: utilities in `wspy/utils/` (logging, profiles, Windows DPAPI encryption) and database integrations in `wspy/database/` with `sync.py` orchestrating WhereScape RED Meta Repository access. Keep feature-specific examples beside their modules (e.g., `wspy/sync_example.py`). Place new tests in `tests/` mirroring the package layout, such as `tests/utils/test_logger.py`.

## Build, Test, and Development Commands

Install dependencies with `uv sync`; fall back to `pip install -e .` if `uv` is unavailable. Use `uv run python -m wspy.utils.logger` (or any module path) for quick smoke checks. Run `uv run ruff check .` to lint, `uv run ruff format .` to auto-format, and `uv run pytest` from the repo root to execute the growing test suite.

## Coding Style & Naming Conventions

Follow PEP 8 with 4-space indentation and a 120-character limit enforced by Ruff. Import explicitly from the public API (e.g., `from wspy import SyncMetaRepo`) to keep exposure deliberate. Use `PascalCase` for classes, `snake_case` for functions and variables, and reserve `UPPER_SNAKE_CASE` for constants. Document platform-specific behavior inline, especially when touching DPAPI, ODBC, or RED-specific flows.

## Documentation Style

Ensure all files contain descriptive and valuable documentation depending on the kind of file. For python files, ensure the coding style and documentation guide follows that of Google python standards and that all documentation follows sphinx style, ensure to add doc-tests where applicable for python files. When reviewing files to add documentation the following tags `<FOR AI> </FOR AI>` will encapsulate context that can be used to influence the documentation at that particular place.

## Testing Guidelines

Write pytest-based tests under `tests/`, mirroring the module path and naming files `test_<module>.py`. Mock RED services, DSNs, and token providers so tests stay deterministic. Cover failure paths like profile parsing errors or token refresh retries. Before submitting, run `uv run pytest` and include any notable output in your PR description.

## Commit & Pull Request Guidelines

Craft commits in imperative sentence case (“Add MSAL dependency”) and keep each scoped to a single concern. Pull requests should summarize the change, reference relevant RED job or issue IDs, and paste shell output for `ruff check` and `pytest`. Attach snippets or screenshots when modifying auth, encryption, or database behavior to help reviewers verify the impact.

## Security & Configuration Tips

Never commit secrets or ODBC DSNs; rely on environment variables like `WSL_META_DSN` for local runs. Guard Windows-only DPAPI helpers with platform checks. When logging profiles or OAuth flows, redact tokens and passwords, and ensure examples avoid real hostnames or credentials.
