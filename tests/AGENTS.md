# tests — KNOWLEDGE BASE

## OVERVIEW
pytest suite mirroring `wspy/` module layout. Currently only `utils/test_profile.py` (14 tests). Mock all external services (ODBC, MSAL, Azure Identity).

## STRUCTURE
```
tests/
├── conftest.py        # shared fixtures
└── utils/
    └── test_profile.py  # 14 tests for wspy/utils/profile.py
```
**Expected (not yet created):**
```
tests/
├── database/
│   ├── test_sync.py, test_auth.py, test_parameters.py, test_common.py
└── utils/
    ├── test_log.py, test_encrypt.py, test_proc.py, test_context.py
```

## FIXTURES (`conftest.py`)
- `pm` → `ProfileManager` backed by UUID-named temp file; cleaned up post-test (currently unused—tests use `tmp_path` instead)
- `tmp_path` → pytest built-in; preferred for file I/O tests

## CONVENTIONS
- Module docstring: `"""Tests for :mod:\`wspy.utils.profile\`."""`
- All functions: full type hints (`-> None`)
- Assertions: `assert x == y`; exceptions: `with pytest.raises(SomeError):`
- No shared state; every test is fully independent

## MOCKING STRATEGY
Use `unittest.mock` (no `pytest-mock` installed):
```python
from unittest.mock import patch, MagicMock

def test_repo_connects() -> None:
    with patch("wspy.database.sync.psycopg.connect") as mock_conn:
        mock_conn.return_value.__enter__ = MagicMock(return_value=mock_conn)
        ...
```
Mock targets: `pyodbc`, `psycopg`, `msal`, `azure.identity`, `winreg`

## COMMANDS
```bash
uv run pytest                    # all tests
uv run pytest tests/utils/       # specific directory
uv run pytest -k test_auth_token # by name
just pytest-test                 # with coverage HTML report
just test-all                    # sphinx-doctest + pytest (pre-PR)
```

## ANTI-PATTERNS
- Tests hitting real ODBC/Azure/MSAL endpoints → always mock
- Tests leaving temp files → use `tmp_path` or explicit cleanup
- Importing classes from `wspy.utils` directly → import from submodule
