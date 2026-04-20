# wspy/database — KNOWLEDGE BASE

## OVERVIEW
Four modules for WhereScape RED Meta Repository access: connection discovery, OAuth/MSAL auth, parameter CRUD, and the main sync orchestrator.

## WHERE TO LOOK
| Task | File |
|------|------|
| Open Meta Repository connection | `sync.py` → `SyncMetaRepo` |
| Read/write RED parameters | `sync.py` → `SyncMetaRepo.parameters` |
| Azure Entra interactive/device auth | `auth.py` → `PersistedTokenCache` |
| Parameter result codes | `parameters.py` → `ProcResult` |
| DSN discovery, platform detection | `common.py` → `is_windows()` |

## MODULE CONTRACTS
- **sync.py**: `SyncMetaRepo` is a context manager (`with SyncMetaRepo(odbc_dns=...) as repo:`). Connection discovery: prefers ODBC DSN → falls back to libpq env vars (`PGHOST`, `PGUSER`, etc.). `.parameters` is a cached `Parameters` helper—repeated reads/writes avoid redundant round-trips.
- **parameters.py**: `ProcResult` IntEnum values: `UPDATED=1`, `CREATED=2`, `ERROR=-3`. Use `ProcResult.from_int(n)` to normalize raw stored-proc return codes. `Parameter` dataclass fields: `name`, `p_value`, `description`.
- **auth.py**: `PersistedTokenCache` serializes MSAL token cache with `lzma` compression + base64 encoding. `_compress_and_encode` / `_decode_and_decompress` are the compression round-trip helpers.
- **common.py**: `is_windows()` → bool. DSN lookup reads Windows registry on Windows, `odbc.ini` on Linux. Falls back to libpq env vars when DSN is incomplete.

## `__init__.py` BUG
`ProcResult` is in `__all__` but not imported. Import directly:
```python
from wspy.database.parameters import ProcResult
```

## CONNECTION SETUP
Set env var `WSL_META_DSN` for ODBC DSN. Alternatively use libpq env vars (`PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE`). Never hardcode DSNs.

## ANTI-PATTERNS
- Using `DPAPIEncrypt` without `is_windows()` guard → Linux crash
- Hardcoding DSN strings → use `WSL_META_DSN` env var
- Comparing stored-proc return codes as raw ints → always use `ProcResult.from_int()`
- Testing with real ODBC/MSAL/psycopg connections → mock all external services
