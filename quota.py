"""Platform spend protection, per-user/tenant daily quotas, RPM rate limiting & optional access codes.

All state lives in PlanetScale Postgres when `DATABASE_URL` is configured, or `DATA_DIR/quota.db`
locally, enforcing both per-user caps and a global daily circuit breaker to protect the platform key.
"""

from __future__ import annotations

import collections
import hashlib
import hmac
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import accounts as auth
import db
import hosted
import library
from providers import Provider, ProviderError

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).parent / "data"))
ACCESS_COOKIE = "rita_access"

_LOCK = threading.RLock()
_RPM_WINDOWS: dict[str, collections.deque[float]] = {}
_INIT_DONE = False


def _env_float(name: str, hosted_default: float, local_default: float = 0.0) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return hosted_default if hosted.HOSTED else local_default
    try:
        return max(0.0, float(raw.strip()))
    except ValueError:
        return hosted_default if hosted.HOSTED else local_default


def _env_int(name: str, hosted_default: int, local_default: int = 0) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return hosted_default if hosted.HOSTED else local_default
    try:
        return max(0, int(raw.strip()))
    except ValueError:
        return hosted_default if hosted.HOSTED else local_default


def daily_limit_usd() -> float:
    return _env_float("RITA_DAILY_LIMIT_USD", 5.0, 0.0)


def global_daily_limit_usd() -> float:
    return _env_float("RITA_GLOBAL_DAILY_LIMIT_USD", 50.0, 0.0)


def rpm_limit() -> int:
    return _env_int("RITA_RPM_LIMIT", 20, 0)


def access_codes() -> set[str]:
    raw = os.environ.get("RITA_ACCESS_CODES", "")
    return {c.strip() for c in raw.split(",") if c.strip()}


def admin_token() -> str:
    return os.environ.get("RITA_ADMIN_TOKEN", "").strip()


def _signing_key() -> bytes:
    secret = hosted.SECRET or os.environ.get("RITA_ADMIN_TOKEN", "") or "rita-local-quota-signing-key"
    return secret.encode("utf-8")


def sign_access_code(code: str) -> str:
    digest = hmac.new(_signing_key(), f"access:{code}".encode("utf-8"), hashlib.sha256).hexdigest()[:32]
    return f"v1.{digest}"


def access_granted(request) -> bool:
    # Authenticated users already passed registration/invite checks
    if auth.current_user() is not None:
        return True
    codes = access_codes()
    if not codes:
        return True
    if request is None or not hasattr(request, "cookies"):
        return True
    hdr = (request.headers.get("x-rita-access-code") or "").strip() if hasattr(request, "headers") else ""
    if hdr and hdr in codes:
        return True
    cookie = (request.cookies.get(ACCESS_COOKIE) or "").strip()
    if not cookie:
        return False
    return any(hmac.compare_digest(cookie, sign_access_code(c)) for c in codes)


def _db_path() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / "quota.db"


@contextmanager
def _conn() -> Iterator[db.PGConnection | db.SQLiteConnection]:
    global _INIT_DONE
    with db.connect(_db_path()) as c:
        if not _INIT_DONE:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS spend_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    day TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    model TEXT NOT NULL,
                    cost_usd REAL NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_spend_day_tenant ON spend_events(day, tenant_id);
                CREATE TABLE IF NOT EXISTS tenant_limits (
                    tenant_id TEXT PRIMARY KEY,
                    daily_limit_usd REAL NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                """
            )
            _INIT_DONE = True
        yield c


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _tenant_id(request=None) -> str:
    u = auth.current_user()
    if u and u.get("id"):
        return auth.tenant_for_user(u)
    t = library.tenant.get()
    if t and t != hosted.NO_KEY:
        return t
    if request is not None:
        ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if not ip and request.client:
            ip = request.client.host or "local"
        return f"ip:{ip}"
    return "local"


def _effective_tenant_limit(c, tenant_id: str) -> float:
    u = auth.current_user()
    if u and auth.tenant_for_user(u) == tenant_id and u.get("daily_limit_usd") is not None:
        return max(0.0, float(u["daily_limit_usd"]))
    row = c.execute("SELECT daily_limit_usd FROM tenant_limits WHERE tenant_id = ?", (tenant_id,)).fetchone()
    if row is not None:
        return max(0.0, float(row["daily_limit_usd"]))
    return daily_limit_usd()


def _effective_rpm() -> int:
    u = auth.current_user()
    if u and u.get("rpm_limit") is not None:
        return max(0, int(u["rpm_limit"]))
    return rpm_limit()


def estimate_cost(provider: Provider | None, model: str, kind: str = "image", body: dict | None = None) -> float:
    """Best-effort USD estimate from the live catalog before running a generation."""
    if not provider or not model:
        return 0.01
    try:
        q = {"kind": kind, "model": model}
        if body:
            if body.get("n"):
                q["n"] = str(body["n"])
            if body.get("duration"):
                q["duration"] = str(body["duration"])
            if body.get("resolution"):
                q["resolution"] = str(body["resolution"])
        est = provider.estimate_now("", q)
        if isinstance(est, dict) and est.get("available") and est.get("total") is not None:
            return max(0.0, float(est["total"]))
    except Exception:
        pass
    return {"video": 0.10, "3d": 0.25, "music": 0.05, "chat": 0.005}.get(kind, 0.02)


def status_for(request) -> dict:
    """Return current user/visitor's daily allowance & access state."""
    tid = _tenant_id(request)
    day = _today()
    rpm = _effective_rpm()
    with _LOCK:
        with _conn() as c:
            row = c.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) AS used, COUNT(*) AS n FROM spend_events WHERE day = ? AND tenant_id = ?",
                (day, tid),
            ).fetchone()
            used = round(float(row["used"] or 0.0), 4)
            reqs = int(row["n"] or 0)
            limit = _effective_tenant_limit(c, tid)
    enabled = limit > 0 or global_daily_limit_usd() > 0 or rpm > 0
    remaining = round(max(0.0, limit - used), 4) if limit > 0 else None
    return {
        "enabled": enabled,
        "hosted": hosted.HOSTED,
        "day": day,
        "used_today_usd": used,
        "daily_limit_usd": limit if limit > 0 else None,
        "remaining_usd": remaining,
        "requests_today": reqs,
        "rpm_limit": rpm or None,
        "access_required": bool(access_codes()) and auth.current_user() is None,
        "access_granted": access_granted(request),
    }


def check_and_record(
    request,
    *,
    provider: Provider | None = None,
    model: str = "",
    kind: str = "image",
    body: dict | None = None,
    cost_usd: float | None = None,
) -> float:
    """Enforce access code, RPM limit, per-user/tenant daily cap, and global daily circuit breaker."""
    if not access_granted(request):
        raise ProviderError("An invite access code is required to generate. Enter your code in Settings.", 403)

    tid = _tenant_id(request)
    now = time.monotonic()
    est = float(cost_usd) if cost_usd is not None else estimate_cost(provider, model, kind=kind, body=body)
    day = _today()
    rpm = _effective_rpm()
    g_limit = global_daily_limit_usd()

    with _LOCK:
        if rpm > 0:
            win = _RPM_WINDOWS.setdefault(tid, collections.deque())
            cutoff = now - 60.0
            while win and win[0] < cutoff:
                win.popleft()
            if len(win) >= rpm:
                raise ProviderError(f"Rate limit reached ({rpm} generations/min). Wait a moment and try again.", 429)

        with _conn() as c:
            t_limit = _effective_tenant_limit(c, tid)
            if t_limit > 0:
                used = float(
                    c.execute(
                        "SELECT COALESCE(SUM(cost_usd), 0) FROM spend_events WHERE day = ? AND tenant_id = ?",
                        (day, tid),
                    ).fetchone()[0]
                    or 0.0
                )
                if used + est > t_limit + 1e-9:
                    raise ProviderError(
                        f"Daily workspace allowance reached (${used:.2f} / ${t_limit:.2f}). Resets at 00:00 UTC.",
                        429,
                    )
            if g_limit > 0:
                g_used = float(
                    c.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM spend_events WHERE day = ?", (day,)).fetchone()[0]
                    or 0.0
                )
                if g_used + est > g_limit + 1e-9:
                    raise ProviderError(
                        "Platform daily generation capacity has been reached for today. Please try again tomorrow.",
                        429,
                    )

            c.execute(
                "INSERT INTO spend_events (day, tenant_id, kind, model, cost_usd, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (day, tid, kind, model or "unknown", round(est, 6), int(time.time())),
            )
        if rpm > 0:
            _RPM_WINDOWS.setdefault(tid, collections.deque()).append(now)
    return est


def set_tenant_limit(tenant_id: str, limit_usd: float) -> None:
    with _LOCK:
        with _conn() as c:
            c.execute(
                "INSERT INTO tenant_limits (tenant_id, daily_limit_usd, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(tenant_id) DO UPDATE SET daily_limit_usd = excluded.daily_limit_usd, updated_at = excluded.updated_at",
                (tenant_id, max(0.0, float(limit_usd)), int(time.time())),
            )


def reset_tenant_today(tenant_id: str) -> None:
    day = _today()
    with _LOCK:
        with _conn() as c:
            c.execute("DELETE FROM spend_events WHERE day = ? AND tenant_id = ?", (day, tenant_id))


def usage_by_tenant_today() -> dict[str, dict]:
    day = _today()
    with _LOCK:
        with _conn() as c:
            rows = c.execute(
                "SELECT tenant_id, ROUND(CAST(SUM(cost_usd) AS NUMERIC), 4) AS used_usd, COUNT(*) AS requests "
                "FROM spend_events WHERE day = ? GROUP BY tenant_id"
                if db.is_postgres()
                else "SELECT tenant_id, ROUND(SUM(cost_usd), 4) AS used_usd, COUNT(*) AS requests "
                     "FROM spend_events WHERE day = ? GROUP BY tenant_id",
                (day,),
            ).fetchall()
    return {r["tenant_id"]: {"used_usd": float(r["used_usd"] or 0.0), "requests": int(r["requests"] or 0)} for r in rows}


def admin_summary() -> dict:
    day = _today()
    with _LOCK:
        with _conn() as c:
            g_row = c.execute(
                "SELECT COALESCE(SUM(cost_usd), 0) AS total, COUNT(*) AS reqs FROM spend_events WHERE day = ?",
                (day,),
            ).fetchone()
            round_expr = "ROUND(CAST(SUM(e.cost_usd) AS NUMERIC), 4)" if db.is_postgres() else "ROUND(SUM(e.cost_usd), 4)"
            tenants = [
                dict(r)
                for r in c.execute(
                    f"""
                    SELECT e.tenant_id,
                           {round_expr} AS used_usd,
                           COUNT(*) AS requests,
                           COALESCE(l.daily_limit_usd, ?) AS limit_usd
                    FROM spend_events e
                    LEFT JOIN tenant_limits l ON l.tenant_id = e.tenant_id
                    WHERE e.day = ?
                    GROUP BY e.tenant_id, l.daily_limit_usd
                    ORDER BY used_usd DESC
                    LIMIT 50
                    """,
                    (daily_limit_usd(), day),
                ).fetchall()
            ]
            top_models = [
                dict(r)
                for r in c.execute(
                    f"""
                    SELECT model, kind, COUNT(*) AS requests, {round_expr.replace('e.', '')} AS cost_usd
                    FROM spend_events
                    WHERE day = ?
                    GROUP BY model, kind
                    ORDER BY requests DESC
                    LIMIT 15
                    """,
                    (day,),
                ).fetchall()
            ]
    return {
        "day": day,
        "global_used_usd": round(float(g_row["total"] or 0.0), 4),
        "global_limit_usd": global_daily_limit_usd(),
        "global_requests": int(g_row["reqs"] or 0),
        "default_tenant_limit_usd": daily_limit_usd(),
        "rpm_limit": rpm_limit(),
        "tenants": tenants,
        "top_models": top_models,
    }
