"""Unified SQLite (local dev) and PostgreSQL / PlanetScale (`DATABASE_URL`) database layer.

When ``DATABASE_URL`` is unset, RITA STUDIO uses zero-config local SQLite files in ``DATA_DIR``.
When ``DATABASE_URL`` is set (e.g. PlanetScale Postgres on Cloudflare Containers), all stores
share one pooled PostgreSQL connection with full per-user / per-tenant isolation.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
except ImportError:  # local dev without psycopg installed yet
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]
    ConnectionPool = None  # type: ignore[assignment]

IntegrityError: tuple[type[BaseException], ...] = (
    (sqlite3.IntegrityError, psycopg.IntegrityError) if psycopg is not None else (sqlite3.IntegrityError,)
)

_POOL_LOCK = threading.Lock()
_POOL: Any = None


def database_url() -> str:
    return (os.environ.get("DATABASE_URL") or "").strip()


def is_postgres() -> bool:
    u = database_url().lower()
    return u.startswith("postgres://") or u.startswith("postgresql://")


def _get_pool():
    global _POOL
    if _POOL is not None:
        return _POOL
    with _POOL_LOCK:
        if _POOL is not None:
            return _POOL
        if psycopg is None or ConnectionPool is None:
            raise RuntimeError("DATABASE_URL is set, but psycopg[binary] / psycopg-pool is not installed.")
        url = database_url()
        if "sslmode=" not in url and "localhost" not in url and "127.0.0.1" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}sslmode=require"
        _POOL = ConnectionPool(
            conninfo=url,
            min_size=1,
            max_size=int(os.environ.get("DB_POOL_MAX", "12")),
            kwargs={"row_factory": dict_row},
            open=True,
        )
        return _POOL


class Row(dict):
    """Dict-like row that also supports positional indexing (row[0]) like sqlite3.Row."""

    def __init__(self, data: dict[str, Any]):
        super().__init__(data)
        self._values = tuple(data.values())

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class CursorResult:
    def __init__(self, rows: list[Row], rowcount: int, lastrowid: Any = None):
        self._rows = rows
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self) -> Row | None:
        return self._rows.pop(0) if self._rows else None

    def fetchall(self) -> list[Row]:
        rows, self._rows = self._rows, []
        return rows

    def __iter__(self):
        return iter(self.fetchall())


def _translate_qmarks(sql: str) -> str:
    """Convert SQLite `?` placeholders (outside single-quoted strings) to Postgres `%s`."""
    out: list[str] = []
    in_quote = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif not in_quote and ch == "?":
            out.append("%s")
        elif not in_quote and ch == "%":
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _translate_named(sql: str) -> str:
    """Convert SQLite `:name` placeholders (outside quotes, ignoring `::type` casts) to `%(name)s`."""
    return re.sub(r"(?<!:):([A-Za-z_][A-Za-z0-9_]*)", r"%(\1)s", sql)


def _split_sql(script: str) -> list[str]:
    stmts: list[str] = []
    buf: list[str] = []
    in_quote = False
    i = 0
    n = len(script)
    while i < n:
        ch = script[i]
        if ch == "'":
            buf.append(ch)
            if in_quote and i + 1 < n and script[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif not in_quote and ch == ";":
            s = "".join(buf).strip()
            if s:
                stmts.append(s)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


class PGConnection:
    """Drop-in wrapper around psycopg connection with SQLite-compatible helpers."""

    is_pg = True

    def __init__(self, conn: Any, *, raw_pg: bool = False):
        self._conn = conn
        self._raw_pg = raw_pg

    def execute(self, sql: str, params: Any = ()) -> CursorResult:
        q = sql
        if not self._raw_pg:
            q = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", "SERIAL PRIMARY KEY", q, flags=re.I)
            if isinstance(params, dict):
                q = _translate_named(q)
            else:
                q = _translate_qmarks(q)
        cur = self._conn.execute(q, params if params else None)
        rows = [Row(r) for r in cur.fetchall()] if cur.description else []
        rc = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else len(rows)
        last_id = rows[0]["id"] if rows and "id" in rows[0] else None
        return CursorResult(rows, rc, lastrowid=last_id)

    def executescript(self, script: str) -> None:
        for stmt in _split_sql(script):
            self.execute(stmt)

    def commit(self) -> None:
        self._conn.commit()


class SQLiteConnection:
    """Thin wrapper over sqlite3.Connection matching PGConnection's interface."""

    is_pg = False

    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def execute(self, sql: str, params: Any = ()) -> CursorResult:
        cur = self._conn.execute(sql, params)
        rows = [Row(dict(r)) for r in cur.fetchall()] if cur.description else []
        rc = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else len(rows)
        return CursorResult(rows, rc, lastrowid=cur.lastrowid)

    def executescript(self, script: str) -> None:
        self._conn.executescript(script)

    def commit(self) -> None:
        self._conn.commit()


def insert_id(conn: PGConnection | SQLiteConnection, sql: str, params: Any = ()) -> int:
    """Execute an INSERT into an auto-increment table and return its integer id."""
    if conn.is_pg:
        q = sql.rstrip().rstrip(";")
        if "returning " not in q.lower():
            q += " RETURNING id"
        row = conn.execute(q, params).fetchone()
        return int(row["id"]) if row else 0
    return int(conn.execute(sql, params).lastrowid or 0)


_SYNC_LOCKS_GUARD = threading.Lock()
_SYNC_LOCKS: dict[str, threading.Lock] = {}
_DATA_ROOT: Path | None = None


def _r2_sync_enabled() -> bool:
    return (not is_postgres()) and bool((os.environ.get("R2_BRIDGE_URL") or "").strip())


def _db_r2_key(sqlite_path: Path) -> str | None:
    root = _DATA_ROOT or Path(os.environ.get("DATA_DIR") or sqlite_path.parent).resolve()
    try:
        rel = sqlite_path.resolve().relative_to(root).as_posix()
    except ValueError:
        return None
    if not rel.endswith(".db") or ".." in rel:
        return None
    return f"_db/{rel}"


def _sync_lock_for(key: str) -> threading.Lock:
    with _SYNC_LOCKS_GUARD:
        lock = _SYNC_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _SYNC_LOCKS[key] = lock
        return lock


def hydrate_sqlite_from_r2(data_dir: Path) -> int:
    """On container cold-start (without DATABASE_URL), restore persisted SQLite DBs from R2."""
    global _DATA_ROOT
    _DATA_ROOT = data_dir.resolve()
    if not _r2_sync_enabled():
        return 0
    bridge = (os.environ.get("R2_BRIDGE_URL") or "").strip().rstrip("/")
    try:
        import httpx
        import storage

        r = httpx.get(f"{bridge}/_db_list", timeout=15.0)
        if r.status_code != 200:
            return 0
        keys = r.json().get("keys") or []
        restored = 0
        for key in keys:
            if not isinstance(key, str) or not key.startswith("_db/") or ".." in key:
                continue
            rel = key[len("_db/"):]
            dest = (_DATA_ROOT / rel).resolve()
            if _DATA_ROOT not in dest.parents:
                continue
            if dest.is_file() and dest.stat().st_size > 0:
                continue
            data = storage.get_bytes(key)
            if not data:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".hydrate")
            tmp.write_bytes(data)
            tmp.replace(dest)
            restored += 1
        return restored
    except Exception:
        return 0


def sync_sqlite_to_r2(sqlite_path: Path) -> bool:
    """Create a consistent SQLite backup snapshot and push it to Cloudflare R2."""
    if not _r2_sync_enabled():
        return False
    key = _db_r2_key(sqlite_path)
    if not key or not sqlite_path.is_file():
        return False
    lock = _sync_lock_for(key)
    with lock:
        tmp = sqlite_path.with_name(f".{sqlite_path.name}.snap")
        try:
            import storage

            src = sqlite3.connect(sqlite_path, timeout=15)
            dst = sqlite3.connect(tmp)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            data = tmp.read_bytes()
            if data:
                storage.put_bytes(key, data, "application/x-sqlite3")
                return True
        except Exception:
            return False
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    return False


@contextmanager
def connect(sqlite_path: Path, *, raw_pg: bool = False) -> Iterator[PGConnection | SQLiteConnection]:
    """Open a transactional connection to Postgres (if `DATABASE_URL` is set) or SQLite."""
    if is_postgres():
        pool = _get_pool()
        with pool.connection() as pg_conn:
            with pg_conn.transaction():
                yield PGConnection(pg_conn, raw_pg=raw_pg)
        return
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    sq_conn = sqlite3.connect(sqlite_path, timeout=15)
    sq_conn.row_factory = sqlite3.Row
    changed = False
    try:
        before = sq_conn.total_changes
        with sq_conn:
            yield SQLiteConnection(sq_conn)
        changed = sq_conn.total_changes > before
    finally:
        sq_conn.close()
    if changed:
        sync_sqlite_to_r2(sqlite_path)
