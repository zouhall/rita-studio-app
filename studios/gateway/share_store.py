"""Global SQLite store for RITA STUDIO Client Review / Shareable Campaign Links.

Stored at `library.DATA / "shares.db"` (shared across tenants) so an unauthenticated
external client visiting `/share/{token}` can always inspect, comment on, and approve
or request changes on a shared deliverable even when `OH_HOSTED=1`.
"""

from __future__ import annotations

import secrets
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

import db
import library

_lock = threading.RLock()
_initialized = False
VALID_STATUSES = ("pending", "approved", "changes_requested")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _db_path() -> Path:
    library.DATA.mkdir(parents=True, exist_ok=True)
    return library.DATA / "shares.db"


@contextmanager
def _db() -> Iterator[db.PGConnection | db.SQLiteConnection]:
    if db.is_postgres():
        with db.connect(_db_path()) as conn:
            yield conn
        return
    with _lock:
        with db.connect(_db_path()) as conn:
            yield conn


def init_db() -> None:
    global _initialized
    if _initialized:
        return
    with _lock:
        if _initialized:
            return
        with _db() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS shares (
                    token TEXT PRIMARY KEY,
                    tenant TEXT NOT NULL DEFAULT '',
                    org_id TEXT NOT NULL DEFAULT 'default',
                    title TEXT NOT NULL DEFAULT 'Campaign Deliverable',
                    client_name TEXT NOT NULL DEFAULT '',
                    note TEXT NOT NULL DEFAULT '',
                    media_url TEXT NOT NULL,
                    media_type TEXT NOT NULL DEFAULT 'image',
                    prompt TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL DEFAULT '',
                    brand_name TEXT NOT NULL DEFAULT 'RITA STUDIO',
                    watermark INTEGER NOT NULL DEFAULT 1,
                    allow_download INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS shares_owner ON shares (tenant, org_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS share_comments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    token TEXT NOT NULL,
                    author TEXT NOT NULL,
                    body TEXT NOT NULL,
                    decision TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (token) REFERENCES shares(token) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS share_comments_token ON share_comments (token, id ASC);
                """
            )
        _initialized = True


def _row_to_share(row, comments: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "token": row["token"],
        "title": row["title"],
        "client_name": row["client_name"],
        "note": row["note"],
        "media_url": row["media_url"],
        "media_type": row["media_type"],
        "prompt": row["prompt"],
        "model": row["model"],
        "brand_name": row["brand_name"],
        "watermark": bool(row["watermark"]),
        "allow_download": bool(row["allow_download"]),
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "share_url": f"/share/{row['token']}",
        "media_src": f"/api/public/shares/{row['token']}/media",
    }
    if comments is not None:
        out["comments"] = comments
    return out


def create_share(
    *,
    tenant: str,
    org_id: str,
    media_url: str,
    media_type: str = "image",
    title: str = "",
    client_name: str = "",
    note: str = "",
    prompt: str = "",
    model: str = "",
    brand_name: str = "",
    watermark: bool = True,
    allow_download: bool = True,
) -> dict[str, Any]:
    init_db()
    token = secrets.token_urlsafe(12).replace("-", "r").replace("_", "s")[:16]
    ts = _now()
    clean_title = (title or "").strip()[:120] or "Campaign Deliverable"
    clean_type = "video" if str(media_type).lower() == "video" else "image"
    with _db() as conn:
        conn.execute(
            """
            INSERT INTO shares (
                token, tenant, org_id, title, client_name, note, media_url, media_type,
                prompt, model, brand_name, watermark, allow_download, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                token,
                tenant or "",
                org_id or "default",
                clean_title,
                (client_name or "").strip()[:80],
                (note or "").strip()[:1000],
                media_url.strip(),
                clean_type,
                (prompt or "").strip()[:2000],
                (model or "").strip()[:120],
                (brand_name or "").strip()[:80] or "RITA STUDIO",
                1 if watermark else 0,
                1 if allow_download else 0,
                ts,
                ts,
            ),
        )
        row = conn.execute("SELECT * FROM shares WHERE token = ?", (token,)).fetchone()
    return _row_to_share(row, comments=[])


def list_shares(tenant: str, org_id: str, limit: int = 50) -> list[dict[str, Any]]:
    init_db()
    with _db() as conn:
        rows = conn.execute(
            "SELECT * FROM shares WHERE tenant = ? AND org_id = ? ORDER BY created_at DESC LIMIT ?",
            (tenant or "", org_id or "default", max(1, min(limit, 200))),
        ).fetchall()
        counts = {
            r["token"]: r["n"]
            for r in conn.execute("SELECT token, COUNT(*) AS n FROM share_comments GROUP BY token").fetchall()
        }
    out = []
    for row in rows:
        item = _row_to_share(row)
        item["comment_count"] = counts.get(row["token"], 0)
        out.append(item)
    return out


def get_share(token: str) -> Optional[dict[str, Any]]:
    init_db()
    with _db() as conn:
        row = conn.execute("SELECT * FROM shares WHERE token = ?", (token,)).fetchone()
        if not row:
            return None
        crows = conn.execute(
            "SELECT id, author, body, decision, created_at FROM share_comments WHERE token = ? ORDER BY id ASC",
            (token,),
        ).fetchall()
    comments = [dict(r) for r in crows]
    return _row_to_share(row, comments=comments)


def get_share_raw(token: str) -> Optional[dict[str, Any]]:
    init_db()
    with _db() as conn:
        row = conn.execute("SELECT * FROM shares WHERE token = ?", (token,)).fetchone()
    return dict(row) if row else None


def update_share(token: str, tenant: str, org_id: str, **fields: Any) -> Optional[dict[str, Any]]:
    init_db()
    allowed = {"title", "client_name", "note", "brand_name", "watermark", "allow_download", "status"}
    sets: list[str] = []
    vals: list[Any] = []
    for k, v in fields.items():
        if k not in allowed or v is None:
            continue
        if k in ("watermark", "allow_download"):
            vals.append(1 if bool(v) else 0)
        elif k == "status":
            if v not in VALID_STATUSES:
                continue
            vals.append(v)
        else:
            vals.append(str(v).strip()[:1000])
        sets.append(f"{k} = ?")
    if not sets:
        return get_share(token)
    sets.append("updated_at = ?")
    vals.append(_now())
    vals.extend([token, tenant or "", org_id or "default"])
    with _db() as conn:
        cur = conn.execute(
            f"UPDATE shares SET {', '.join(sets)} WHERE token = ? AND tenant = ? AND org_id = ?",
            vals,
        )
        if cur.rowcount == 0:
            return None
    return get_share(token)


def delete_share(token: str, tenant: str, org_id: str) -> bool:
    init_db()
    with _db() as conn:
        conn.execute("DELETE FROM share_comments WHERE token = ?", (token,))
        cur = conn.execute(
            "DELETE FROM shares WHERE token = ? AND tenant = ? AND org_id = ?",
            (token, tenant or "", org_id or "default"),
        )
        return cur.rowcount > 0


def add_comment(
    token: str,
    *,
    author: str,
    body: str,
    decision: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    init_db()
    clean_author = (author or "").strip()[:80] or "Client"
    clean_body = (body or "").strip()[:2000]
    clean_decision = decision if decision in VALID_STATUSES else None
    ts = _now()
    with _db() as conn:
        exists = conn.execute("SELECT token FROM shares WHERE token = ?", (token,)).fetchone()
        if not exists:
            return None
        if clean_body or clean_decision:
            msg = clean_body or ("Approved deliverable" if clean_decision == "approved" else "Requested changes")
            conn.execute(
                "INSERT INTO share_comments (token, author, body, decision, created_at) VALUES (?, ?, ?, ?, ?)",
                (token, clean_author, msg, clean_decision, ts),
            )
        if clean_decision:
            conn.execute(
                "UPDATE shares SET status = ?, updated_at = ? WHERE token = ?",
                (clean_decision, ts, token),
            )
    return get_share(token)
