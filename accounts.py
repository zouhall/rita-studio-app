"""User management, authentication, sessions, personal API keys (`rita_sk_...`), and invite codes.

Backed by PlanetScale Postgres when `DATABASE_URL` is configured, or `DATA_DIR/auth.db` locally.
"""

from __future__ import annotations

import contextvars
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

import db
import library

AUTH_COOKIE = "rita_auth"
SESSION_TTL_SECONDS = 30 * 24 * 3600
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
KEY_PREFIX = "rita_sk_"

current_user_var: contextvars.ContextVar[Optional[dict[str, Any]]] = contextvars.ContextVar("rita_user", default=None)

_LOCK = threading.RLock()
_INIT_DONE = False


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _db_path() -> Path:
    library.DATA.mkdir(parents=True, exist_ok=True)
    return library.DATA / "auth.db"


@contextmanager
def _db() -> Iterator[db.PGConnection | db.SQLiteConnection]:
    if db.is_postgres():
        with db.connect(_db_path()) as conn:
            yield conn
        return
    with _LOCK:
        with db.connect(_db_path()) as conn:
            yield conn


def require_auth() -> bool:
    raw = (os.environ.get("RITA_REQUIRE_AUTH") or "").strip().lower()
    if raw in ("1", "true", "yes"):
        return True
    if raw in ("0", "false", "no"):
        return False
    return db.is_postgres()


def signup_mode() -> str:
    mode = (os.environ.get("RITA_SIGNUP_MODE") or "open").strip().lower()
    return mode if mode in ("open", "invite", "closed") else "open"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, dk_hex = stored.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def _sha256(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _public_user(row: dict[str, Any] | None) -> Optional[dict[str, Any]]:
    if not row:
        return None
    return {
        "id": int(row["id"]),
        "email": row["email"],
        "name": row["name"] or row["email"].split("@")[0],
        "role": row["role"],
        "status": row["status"],
        "daily_limit_usd": float(row["daily_limit_usd"]) if row["daily_limit_usd"] is not None else None,
        "rpm_limit": int(row["rpm_limit"]) if row["rpm_limit"] is not None else None,
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"],
    }


def init_db() -> None:
    global _INIT_DONE
    if _INIT_DONE:
        return
    with _LOCK:
        if _INIT_DONE:
            return
        with _db() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    status TEXT NOT NULL DEFAULT 'active',
                    daily_limit_usd REAL,
                    rpm_limit INTEGER,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT
                );
                CREATE TABLE IF NOT EXISTS user_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    user_agent TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user ON user_sessions (user_id);
                CREATE TABLE IF NOT EXISTS api_keys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    prefix TEXT NOT NULL,
                    key_hash TEXT NOT NULL UNIQUE,
                    scopes TEXT NOT NULL DEFAULT 'all',
                    created_at TEXT NOT NULL,
                    last_used_at TEXT,
                    revoked_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_api_keys_user ON api_keys (user_id);
                CREATE TABLE IF NOT EXISTS invite_codes (
                    code TEXT PRIMARY KEY,
                    note TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL DEFAULT 'user',
                    max_uses INTEGER NOT NULL DEFAULT 1,
                    uses INTEGER NOT NULL DEFAULT 0,
                    created_by INTEGER,
                    created_at TEXT NOT NULL,
                    expires_at INTEGER
                );
                """
            )
            if db.is_postgres():
                conn.execute("ALTER TABLE invite_codes ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'user'")
            else:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(invite_codes)").fetchall()}
                if "role" not in cols:
                    conn.execute("ALTER TABLE invite_codes ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
        _INIT_DONE = True
    _bootstrap_env_admin()


def bootstrap_admin_invite_code() -> str:
    return (os.environ.get("RITA_ADMIN_INVITE_CODE") or "").strip()


def _bootstrap_env_admin() -> None:
    email = (os.environ.get("RITA_ADMIN_EMAIL") or "").strip().lower()
    password = (os.environ.get("RITA_ADMIN_PASSWORD") or "").strip()
    if not email or not password or not EMAIL_RE.match(email) or len(password) < 8:
        return
    with _db() as conn:
        existing = conn.execute("SELECT id, role FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            if existing["role"] != "admin":
                conn.execute("UPDATE users SET role = 'admin', status = 'active' WHERE id = ?", (existing["id"],))
            return
        db.insert_id(
            conn,
            "INSERT INTO users (email, name, password_hash, role, status, created_at) VALUES (?, ?, ?, 'admin', 'active', ?)",
            (email, email.split("@")[0], hash_password(password), _now_iso()),
        )


def user_count() -> int:
    init_db()
    with _db() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def get_user(user_id: int) -> Optional[dict[str, Any]]:
    init_db()
    with _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _public_user(row)


def get_user_by_email(email: str) -> Optional[dict[str, Any]]:
    init_db()
    with _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    return _public_user(row)


def _consume_invite(conn, code: str) -> tuple[bool, Optional[str]]:
    code = (code or "").strip()
    if not code:
        return False, None
    # Env RITA_ACCESS_CODES also work as multi-use invite codes
    env_codes = {c.strip() for c in (os.environ.get("RITA_ACCESS_CODES") or "").split(",") if c.strip()}
    if code in env_codes:
        return True, "user"
    row = conn.execute("SELECT * FROM invite_codes WHERE code = ?", (code,)).fetchone()
    if not row:
        return False, None
    now_ts = int(time.time())
    if row["expires_at"] and int(row["expires_at"]) < now_ts:
        return False, None
    if int(row["max_uses"]) > 0 and int(row["uses"]) >= int(row["max_uses"]):
        return False, None
    conn.execute("UPDATE invite_codes SET uses = uses + 1 WHERE code = ?", (code,))
    inv_role = str(dict(row).get("role") or "user")
    return True, ("admin" if inv_role == "admin" else "user")


def register_user(
    *,
    email: str,
    password: str,
    name: str = "",
    invite_code: str = "",
    role: Optional[str] = None,
    bypass_policy: bool = False,
) -> dict[str, Any]:
    init_db()
    clean_email = (email or "").strip().lower()
    if not EMAIL_RE.match(clean_email):
        raise ValueError("Enter a valid email address.")
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        raise ValueError("Password must be between 8 and 128 characters.")
    clean_name = (name or "").strip()[:80] or clean_email.split("@")[0]

    with _db() as conn:
        total = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        is_first = total == 0
        invite_role: Optional[str] = None
        if not bypass_policy:
            if is_first:
                boot_code = bootstrap_admin_invite_code()
                if boot_code and not hmac.compare_digest((invite_code or "").strip(), boot_code):
                    raise PermissionError("A valid admin invite link is required to claim the admin account.")
            else:
                mode = signup_mode()
                if mode == "closed":
                    raise PermissionError("Registrations are closed. Ask an administrator for an account.")
                if mode == "invite":
                    ok, invite_role = _consume_invite(conn, invite_code)
                    if not ok:
                        raise PermissionError("A valid invite code is required to register.")
        assigned_role = role if role in ("admin", "user") else ("admin" if is_first else (invite_role or "user"))
        try:
            uid = db.insert_id(
                conn,
                "INSERT INTO users (email, name, password_hash, role, status, created_at) VALUES (?, ?, ?, ?, 'active', ?)",
                (clean_email, clean_name, hash_password(password), assigned_role, _now_iso()),
            )
        except db.IntegrityError as exc:
            raise ValueError("An account with that email already exists.") from exc
        row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return _public_user(row)  # type: ignore[return-value]


def authenticate_password(email: str, password: str) -> dict[str, Any]:
    init_db()
    clean_email = (email or "").strip().lower()
    with _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
        if not row or not verify_password(password or "", row["password_hash"]):
            raise ValueError("Invalid email or password.")
        if row["status"] != "active":
            raise PermissionError("This account is suspended. Contact an administrator.")
        ts = _now_iso()
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (ts, row["id"]))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
    return _public_user(row)  # type: ignore[return-value]


def change_password(user_id: int, current_password: str, new_password: str) -> None:
    init_db()
    if not isinstance(new_password, str) or len(new_password) < 8 or len(new_password) > 128:
        raise ValueError("New password must be between 8 and 128 characters.")
    with _db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row or not verify_password(current_password or "", row["password_hash"]):
            raise ValueError("Current password is incorrect.")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_password), user_id))


def create_session(user_id: int, user_agent: str = "") -> str:
    init_db()
    token = secrets.token_urlsafe(32)
    exp = int(time.time()) + SESSION_TTL_SECONDS
    with _db() as conn:
        conn.execute(
            "INSERT INTO user_sessions (token_hash, user_id, user_agent, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            (_sha256(token), user_id, (user_agent or "")[:180], _now_iso(), exp),
        )
    return token


def revoke_session(token: str) -> None:
    if not token:
        return
    init_db()
    with _db() as conn:
        conn.execute("DELETE FROM user_sessions WHERE token_hash = ?", (_sha256(token),))


def user_from_session(token: str) -> Optional[dict[str, Any]]:
    if not token or len(token) < 20:
        return None
    init_db()
    now_ts = int(time.time())
    with _db() as conn:
        row = conn.execute(
            """
            SELECT u.* FROM user_sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ? AND u.status = 'active'
            """,
            (_sha256(token), now_ts),
        ).fetchone()
    return _public_user(row)


# ── Personal API keys (`rita_sk_...`) for REST API, CLI & Remote MCP ────────────────────
def create_api_key(user_id: int, name: str = "Default Key", scopes: str = "all") -> dict[str, Any]:
    init_db()
    clean_name = (name or "").strip()[:60] or "API Key"
    clean_scopes = scopes if scopes in ("all", "mcp", "generate") else "all"
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    prefix = raw[:16]
    ts = _now_iso()
    with _db() as conn:
        count = int(conn.execute(
            "SELECT COUNT(*) FROM api_keys WHERE user_id = ? AND revoked_at IS NULL", (user_id,)
        ).fetchone()[0])
        if count >= 25:
            raise ValueError("Maximum 25 active API keys per account. Revoke an unused key first.")
        kid = db.insert_id(
            conn,
            "INSERT INTO api_keys (user_id, name, prefix, key_hash, scopes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, clean_name, prefix, _sha256(raw), clean_scopes, ts),
        )
    return {"id": kid, "name": clean_name, "prefix": prefix, "scopes": clean_scopes, "key": raw, "created_at": ts}


def list_api_keys(user_id: int) -> list[dict[str, Any]]:
    init_db()
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, name, prefix, scopes, created_at, last_used_at, revoked_at "
            "FROM api_keys WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def revoke_api_key(user_id: int, key_id: int, *, is_admin: bool = False) -> bool:
    init_db()
    with _db() as conn:
        if is_admin:
            res = conn.execute("UPDATE api_keys SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL", (_now_iso(), key_id))
        else:
            res = conn.execute(
                "UPDATE api_keys SET revoked_at = ? WHERE id = ? AND user_id = ? AND revoked_at IS NULL",
                (_now_iso(), key_id, user_id),
            )
    return res.rowcount > 0


def user_from_api_key(raw_key: str) -> Optional[dict[str, Any]]:
    if not raw_key or not raw_key.startswith(KEY_PREFIX):
        return None
    init_db()
    h = _sha256(raw_key.strip())
    with _db() as conn:
        row = conn.execute(
            """
            SELECT u.*, k.id AS _key_id FROM api_keys k
            JOIN users u ON u.id = k.user_id
            WHERE k.key_hash = ? AND k.revoked_at IS NULL AND u.status = 'active'
            """,
            (h,),
        ).fetchone()
        if not row:
            return None
        conn.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (_now_iso(), row["_key_id"]))
    return _public_user(row)


def extract_bearer(request) -> str:
    if request is None or not hasattr(request, "headers"):
        return ""
    auth_hdr = (request.headers.get("authorization") or "").strip()
    if auth_hdr.lower().startswith("bearer "):
        return auth_hdr[7:].strip()
    x_key = (request.headers.get("x-api-key") or "").strip()
    if x_key.startswith(KEY_PREFIX):
        return x_key
    return ""


def authenticate_request(request) -> Optional[dict[str, Any]]:
    """Resolve authenticated user from Bearer `rita_sk_...` API key or `rita_auth` cookie."""
    bearer = extract_bearer(request)
    if bearer.startswith(KEY_PREFIX):
        u = user_from_api_key(bearer)
        if u:
            return u
    if request is not None and hasattr(request, "cookies"):
        tok = (request.cookies.get(AUTH_COOKIE) or "").strip()
        if tok:
            return user_from_session(tok)
    return None


def current_user() -> Optional[dict[str, Any]]:
    return current_user_var.get()


def tenant_for_user(user: dict[str, Any]) -> str:
    return f"u_{user['id']}"


def org_id_for_context(user: Optional[dict[str, Any]] = None, tenant: str = "") -> int:
    u = user or current_user()
    if u and u.get("id"):
        return int(u["id"])
    t = tenant or library.tenant.get() or ""
    if t and db.is_postgres():
        # Deterministic 32-bit int in [1_073_741_824, 2_147_483_647] so guest tenants never collide with real user IDs
        return (int.from_bytes(hashlib.sha256(t.encode()).digest()[:4], "big") & 0x3FFFFFFF) | 0x40000000
    return 1


# ── Admin management ────────────────────────────────────────────────────────────────────
def list_users(limit: int = 200) -> list[dict[str, Any]]:
    init_db()
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, email, name, role, status, daily_limit_usd, rpm_limit, created_at, last_login_at "
            "FROM users ORDER BY id ASC LIMIT ?",
            (max(1, min(limit, 500)),),
        ).fetchall()
    return [_public_user(r) for r in rows if r]  # type: ignore[misc]


def update_user_admin(user_id: int, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
    init_db()
    sets: list[str] = []
    vals: list[Any] = []
    if "name" in changes and changes["name"] is not None:
        sets.append("name = ?")
        vals.append(str(changes["name"]).strip()[:80])
    if "role" in changes and changes["role"] in ("admin", "user"):
        sets.append("role = ?")
        vals.append(changes["role"])
    if "status" in changes and changes["status"] in ("active", "suspended"):
        sets.append("status = ?")
        vals.append(changes["status"])
    if "daily_limit_usd" in changes:
        v = changes["daily_limit_usd"]
        sets.append("daily_limit_usd = ?")
        vals.append(None if v in (None, "") else max(0.0, float(v)))
    if "rpm_limit" in changes:
        v = changes["rpm_limit"]
        sets.append("rpm_limit = ?")
        vals.append(None if v in (None, "") else max(0, int(v)))
    if "password" in changes and changes["password"]:
        pw = str(changes["password"])
        if len(pw) < 8:
            raise ValueError("Password must be at least 8 characters.")
        sets.append("password_hash = ?")
        vals.append(hash_password(pw))
    if not sets:
        return get_user(user_id)
    vals.append(user_id)
    with _db() as conn:
        conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = ?", vals)
        if changes.get("status") == "suspended":
            conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (user_id,))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _public_user(row)


def delete_user_admin(user_id: int) -> bool:
    init_db()
    with _db() as conn:
        res = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return res.rowcount > 0


def create_invite(*, created_by: int, note: str = "", max_uses: int = 1, expires_days: Optional[int] = None,
                  custom_code: str = "", role: str = "user") -> dict[str, Any]:
    init_db()
    clean_role = "admin" if str(role or "").strip().lower() == "admin" else "user"
    code = (custom_code or "").strip() or (("RITA-ADM-" if clean_role == "admin" else "RITA-") + secrets.token_hex(4).upper())
    if len(code) < 4 or len(code) > 48:
        raise ValueError("Invite code must be 4-48 characters.")
    exp = int(time.time()) + int(expires_days) * 86400 if expires_days and int(expires_days) > 0 else None
    ts = _now_iso()
    with _db() as conn:
        try:
            conn.execute(
                "INSERT INTO invite_codes (code, note, role, max_uses, uses, created_by, created_at, expires_at) "
                "VALUES (?, ?, ?, ?, 0, ?, ?, ?)",
                (code, (note or "").strip()[:120], clean_role, max(0, int(max_uses)), created_by, ts, exp),
            )
        except db.IntegrityError as exc:
            raise ValueError("That invite code already exists.") from exc
    return {"code": code, "note": note, "role": clean_role, "max_uses": max(0, int(max_uses)), "uses": 0, "created_at": ts, "expires_at": exp}


def list_invites() -> list[dict[str, Any]]:
    init_db()
    with _db() as conn:
        rows = conn.execute("SELECT * FROM invite_codes ORDER BY created_at DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


def delete_invite(code: str) -> bool:
    init_db()
    with _db() as conn:
        res = conn.execute("DELETE FROM invite_codes WHERE code = ?", (code.strip(),))
    return res.rowcount > 0
