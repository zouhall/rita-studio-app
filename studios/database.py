"""The studios' database: runs natively on PlanetScale Postgres (`DATABASE_URL`) or SQLite locally."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

import db
import library

_lock = threading.RLock()


class _Result:
    def __init__(self, rows: list, rowcount: int):
        self._rows, self.rowcount = rows, rowcount

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows


class _SQLiteConnection:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def execute(self, sql: str, params=()) -> _Result:
        params = list(params)
        if "= ANY(%s)" in sql:   # one list parameter -> a JSON array
            at = sql[:sql.index("= ANY(%s)")].count("%s")
            params[at] = json.dumps(list(params[at]))
            sql = sql.replace("= ANY(%s)", "IN (SELECT value FROM json_each(%s))")
        sql = re.sub(r"\b(BIG)?SERIAL PRIMARY KEY\b", "INTEGER PRIMARY KEY AUTOINCREMENT", sql)
        sql = re.sub(r"%%|%s", lambda m: "%" if m.group() == "%%" else "?", sql)
        added = "ADD COLUMN IF NOT EXISTS" in sql
        if added:
            sql = sql.replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN")
        try:
            cursor = self._conn.execute(sql, params)
        except sqlite3.OperationalError as exc:
            if added and "duplicate column" in str(exc):
                return _Result([], 0)
            raise
        rows = [dict(r) for r in cursor.fetchall()] if cursor.description else []
        return _Result(rows, cursor.rowcount if cursor.rowcount >= 0 else len(rows))


class _PostgresConnection:
    """Studio queries are already written in native Postgres syntax (%s, SERIAL, ANY(%s), RETURNING)."""

    def __init__(self, conn: db.PGConnection):
        self._conn = conn

    def execute(self, sql: str, params=()) -> _Result:
        res = self._conn.execute(sql, list(params) if params else ())
        rows = [dict(r) for r in res.fetchall()]
        return _Result(rows, res.rowcount)


@contextmanager
def connection() -> Iterator[_SQLiteConnection | _PostgresConnection]:
    """One transaction per block."""
    if db.is_postgres():
        with db.connect(library.DATA / "studios.db", raw_pg=True) as pg:
            yield _PostgresConnection(pg)  # type: ignore[arg-type]
        return
    with _lock:
        path = library.data_dir() / "studios.db"
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        changed = False
        try:
            before = conn.total_changes
            with conn:
                yield _SQLiteConnection(conn)
            changed = conn.total_changes > before
        finally:
            conn.close()
        if changed:
            db.sync_sqlite_to_r2(path)
