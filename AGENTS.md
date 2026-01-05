# Repository Guidelines

## Project Structure & Module Organization

Code lives under `wspy/`, grouped by concern: utilities in `wspy/utils/` (logging, profiles, Windows DPAPI encryption) and database integrations in `wspy/database/` with `sync.py` orchestrating WhereScape RED Meta Repository access. Keep feature-specific examples beside their modules (e.g., `wspy/sync_example.py`). Place new tests in `tests/` mirroring the package layout, such as `tests/utils/test_logger.py`.

## Build, Test, and Development Commands

Install dependencies with `uv sync`; fall back to `pip install -e .` if `uv` is unavailable. Use `uv run python -m wspy.utils.logger` (or any module path) for quick smoke checks. Run `uv run ruff check .` to lint, `uv run ruff format .` to auto-format, and `uv run pytest` from the repo root to execute the growing test suite. To run any python code ad-hocly, instead of using `python [ARGS]` use `uv run python [ARGS]` instead.

## Coding Style & Naming Conventions

Follow PEP 8 with 4-space indentation and a 120-character limit enforced by Ruff. Import explicitly from the public API (e.g., `from wspy import SyncMetaRepo`) to keep exposure deliberate. Use `PascalCase` for classes, `snake_case` for functions and variables, and reserve `UPPER_SNAKE_CASE` for constants. Document platform-specific behavior inline, especially when touching DPAPI, ODBC, or RED-specific flows.

## Documentation Style

Ensure all files contain descriptive and valuable documentation depending on the kind of file. For python files, ensure the coding style and documentation guide follows that of Google python standards and that all documentation follows sphinx style, ensure to add doc-tests where applicable for python files. When reviewing files to add documentation the following tags `<FOR AI> </FOR AI>` will encapsulate context that can be used to influence the documentation at that particular place. After every documentation modification, make sure as a final step to update the projects README.md appropriately as defined by the instructions in the README.md section below.

## README.md

## README.md

Use the following layout for your `README.md`:

1. **Project Title & One-Line Description**

   - Name of the project
   - 1–2 sentence summary of what it does and for whom

2. **Badges (optional)**

   - Build status, test coverage, latest version, license, etc.

3. **Table of Contents (optional for short READMEs)**

   - Links to major sections below

4. **Features**

   - Bullet list of key capabilities
   - What makes it useful or different
   - Emphasize key words for each bullet to highlight value of bullet item.

5. **Screenshots / Demo**

   - Screenshots, GIFs, or a link to a live demo
   - Quick visual showing the value

6. **Getting Started / Quick Start**

   - **Prerequisites** (languages, runtimes, tools, services)
   - **Installation** (how to install dependencies, set up environment)
   - **Basic Usage** (minimal example or command to run the project)

7. **Usage / Examples**

   - Common workflows and commands
   - Code snippets or API usage examples

8. **Project Structure**

   - Short description of key directories and files
   - Helps newcomers navigate the codebase

9. **Development**

- How to run tests
- Linting / formatting commands
- Local development workflow (e.g., `npm run dev`, `docker-compose up`)

11. **Deployment / Release**

- How it’s deployed (if relevant)
- Any CI/CD or build steps that matter to users or contributors

12. **Roadmap (optional)**

- Planned features / future work

13. **Contributing**

- Link to `CONTRIBUTING.md` (if present)
- Guidelines for issues, pull requests, and coding style

14. **FAQ / Troubleshooting (optional)**

- Common issues and quick fixes

15. **License**

- License name and link to `LICENSE` file

16. **Acknowledgements / Credits**

- Libraries, inspirations, contributors, sponsors, etc.

## Testing Guidelines

Write pytest-based tests under `tests/`, mirroring the module path and naming files `test_<module>.py`. Mock RED services, DSNs, and token providers so tests stay deterministic. Cover failure paths like profile parsing errors or token refresh retries. Before submitting, run `just test-all` and include any notable output in your PR description.

## Commit & Pull Request Guidelines

Craft commits in imperative sentence case (“Add MSAL dependency”) and keep each scoped to a single concern. Pull requests should summarize the change, reference relevant RED job or issue IDs, and paste shell output for `ruff check` and `pytest`. Attach snippets or screenshots when modifying auth, encryption, or database behavior to help reviewers verify the impact.

## Security & Configuration Tips

Never commit secrets or ODBC DSNs; rely on environment variables like `WSL_META_DSN` for local runs. Guard Windows-only DPAPI helpers with platform checks. When logging profiles or OAuth flows, redact tokens and passwords, and ensure examples avoid real hostnames or credentials.
