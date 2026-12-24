#!/usr/bin/env python3
"""RITA STUDIO: a local AI image, video and audio studio. Run `python app.py` and open http://localhost:8787."""

from __future__ import annotations

import asyncio
import hmac
import logging
import os
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

import audio_routes
import accounts as auth
import clipping
import db
import vibe
import hosted
import layers
import library
import localgen
import mcp_server
import portrait
import quota
import storage
from common import (
    PLATFORM_MISSING_MSG,
    cookie_key,
    current,
    error,
    is_platform_provider,
    json_body,
    need_key,
    platform_key,
    seen_keys,
    seen_name,
    seen_tenants,
)
from providers import DEFAULT, PROVIDERS, Provider, ProviderError
import studios_app
from saving import collect_video, keep, publish_local

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8787"))
LOOPBACK = HOST in ("127.0.0.1", "localhost", "::1")
WEB = Path(__file__).parent / "web"
YEAR = 365 * 24 * 3600
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
POLL_SECONDS = float(os.environ.get("POLL_SECONDS", "15"))
log = logging.getLogger("rita-studio")

# Static/public paths that do not need to mint a visitor workspace cookie
_STATIC_PREFIXES = (
    "/assets/", "/js/", "/files/", "/samples/", "/share/",
    "/studio/api/share/public/", "/api/public/", "/.well-known/",
)
_STATIC_EXTS = (".css", ".js", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".woff", ".woff2", ".mp4", ".mp3")
_PUBLIC_PATHS = {"/health", "/login", "/register", "/oh.py", "/mcp", "/.well-known/mcp.json"}

# what calls a model (and costs money): without a key the page is sent to Settings (or 503 if platform key missing)
NEEDS_KEY = re.compile(
    r"^POST /studio/api/(generate/(lipsync|face-swap|face-swap-photo|ai-influencer|model)|pet-lipsync/(tts|song)|voices|voice-changer/convert|music/generate"
    r"|agent/sessions(/\d+/messages)?|ads/(generate|avatars/generate)|marketing/generate|shorts/(generate|script)"
    r"|faceless/(reference|channels(/\d+/(topics|episodes))?))$"
    r"|^GET /studio/api/shorts/voice-preview$")


def _is_public_path(path: str) -> bool:
    if path in _PUBLIC_PATHS or path.startswith(_STATIC_PREFIXES) or path.startswith("/api/auth/"):
        return True
    return path.endswith(_STATIC_EXTS)


def _needs_workspace(path: str) -> bool:
    if path == "/health" or path.startswith(_STATIC_PREFIXES):
        return False
    if path.startswith("/studio/api/") or path == "/mcp":
        return True
    return not path.endswith(_STATIC_EXTS)


def _hosted_owners() -> set[str]:
    owners = set(seen_tenants) | {name.split("/")[0] for name in list(seen_keys)}
    tenants_root = library.DATA / "tenants"
    if tenants_root.is_dir():
        for child in tenants_root.iterdir():
            if child.is_dir() and child.name != hosted.NO_KEY:
                owners.add(child.name)
    owners.discard(hosted.NO_KEY)
    owners.discard("")
    return owners


# ── videos ───────────────────────────────────────────────────────────────────────────────
async def collector() -> None:
    while True:
        await asyncio.sleep(POLL_SECONDS)
        # hosted: unfinished videos across all tenant libraries (platform engine key works across restarts too)
        for owner in (_hosted_owners() if hosted.HOSTED else {""}):
            library.tenant.set(owner)
            try:
                jobs = library.pending_jobs()
            except Exception:
                continue
            for creation in jobs:
                provider = PROVIDERS.get(creation["provider"])
                if not provider:
                    continue
                if is_platform_provider(provider.id):
                    key = platform_key(provider)
                else:
                    key = seen_keys.get(seen_name(creation["provider"])) or (
                        "" if hosted.HOSTED else platform_key(provider))
                if not key:
                    continue
                try:
                    await collect_video(provider, key, creation["job_id"])
                except Exception as exc:  # noqa: BLE001 — one job must not stop the others
                    log.warning("could not check a video job: %s", exc)


@asynccontextmanager
async def lifespan(_: FastAPI):
    restored = db.hydrate_sqlite_from_r2(library.DATA)
    if restored:
        log.info("Hydrated %d SQLite store(s) from Cloudflare R2", restored)
    library.init()
    auth.init_db()
    studios_app.init(f"http://127.0.0.1:{PORT}")
    library.ensure_tenant(hosted.NO_KEY)
    task = asyncio.create_task(collector())
    yield
    task.cancel()


app = FastAPI(title="RITA STUDIO", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
COOKIE = {"max_age": YEAR, "httponly": True, "samesite": "strict", "secure": hosted.HOSTED,
          "path": hosted.BASE or "/"}


def _cookie_opts(request: Request, *, samesite: str = "strict", max_age: int = YEAR) -> dict:
    return {
        "max_age": max_age,
        "httponly": True,
        "samesite": samesite,
        "secure": hosted.is_https(request),
        "path": hosted.BASE or "/",
    }


def key_required(provider: Optional[Provider] = None) -> JSONResponse:
    """The page prompts for a personal BYOK key on this, or reports missing platform key."""
    if provider and is_platform_provider(provider.id):
        return platform_key_missing()
    return JSONResponse(status_code=401, content={"error": {
        "message": "Add your API key in Settings first.", "code": "api_key_required"}})


def platform_key_missing() -> JSONResponse:
    """Platform-managed engine has no server env key configured yet."""
    return JSONResponse(status_code=503, content={"error": {
        "message": PLATFORM_MISSING_MSG, "code": "platform_key_missing"}})


@app.middleware("http")
async def guard(request: Request, call_next):
    """Enforce host/origin checks, user authentication, personal API keys, and workspace isolation."""
    host = request.headers.get("host", "")
    fwd_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    allowed_hosts = {h.lower() for h in (host, fwd_host) if h}
    if LOOPBACK and not re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\])(:\d+)?", host):
        return error(403, "Forbidden host")
    has_bearer = bool(auth.extract_bearer(request))
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and urlparse(origin).netloc.lower() not in allowed_hosts and not has_bearer and request.url.path != "/mcp":
        return error(403, "Cross-origin request refused")

    user = await run_in_threadpool(auth.authenticate_request, request)
    user_token = auth.current_user_var.set(user)
    mint_sid: Optional[str] = None
    try:
        path = request.url.path
        if auth.require_auth() and user is None and not _is_public_path(path):
            if path.startswith(("/studio/api/", "/api/")):
                return JSONResponse(status_code=401, content={"error": {"message": "Sign in required.", "code": "auth_required"}})
            nxt = path + (f"?{request.url.query}" if request.url.query else "")
            from urllib.parse import quote
            return RedirectResponse(f"{hosted.BASE}/login?next={quote(nxt, safe='/?=&')}", status_code=302)

        if user is not None:
            owner = auth.tenant_for_user(user)
            library.tenant.set(owner)
            seen_tenants.add(owner)
            await run_in_threadpool(library.ensure_tenant, owner)
        elif hosted.HOSTED:
            if _needs_workspace(path):
                sid = request.cookies.get(hosted.SESSION_COOKIE) or ""
                if hosted.SESSION_RE.fullmatch(sid):
                    owner = hosted.tenant_of(f"sid:{sid}")
                else:
                    legacy_key = cookie_key(request.cookies)
                    if legacy_key:
                        owner = hosted.tenant_of(legacy_key)
                    else:
                        mint_sid = hosted.new_session_id()
                        owner = hosted.tenant_of(f"sid:{mint_sid}")
                library.tenant.set(owner)
                seen_tenants.add(owner)
                await run_in_threadpool(library.ensure_tenant, owner)
            else:
                library.tenant.set(hosted.NO_KEY)

        if NEEDS_KEY.match(f"{request.method} {path}"):
            provider, key = current(request)
            if not key:
                return platform_key_missing() if is_platform_provider(provider.id) else key_required()
            if not quota.access_granted(request):
                return error(403, "An invite access code is required to generate. Enter your code in Settings.")
        response = await call_next(request)
        if mint_sid:
            response.set_cookie(hosted.SESSION_COOKIE, mint_sid, **_cookie_opts(request, samesite="lax"))
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return response
    finally:
        auth.current_user_var.reset(user_token)


app.add_middleware(hosted.PathPrefix)   # added last, so it is the outermost: it sees what the guard sends and gets


@app.exception_handler(ProviderError)
async def provider_error(_: Request, exc: ProviderError):
    return error(exc.status if 400 <= exc.status < 600 else 502, exc.message)


@app.exception_handler(library.LibraryError)
async def library_error(_: Request, exc: library.LibraryError):
    return error(exc.status, exc.message)


# ── key & provider ───────────────────────────────────────────────────────────────────────
@app.get("/studio/api/providers")
async def providers(request: Request):
    provider, key = current(request)
    platform_managed = is_platform_provider(provider.id)
    from_env = bool(key) and (platform_managed or not request.cookies.get(f"oh_key_{provider.id}"))
    # Never leak any suffix of a platform-managed key to browser clients
    key_hint = "" if (platform_managed or (hosted.HOSTED and from_env)) else (key[-4:] if key else "")
    return {
        "current": provider.id,
        "has_key": bool(key),
        "key_hint": key_hint,
        "from_env": from_env,
        "platform_managed": platform_managed,
        "platform_configured": bool(platform_key(PROVIDERS.get("rita"))),
        "hosted": hosted.HOSTED,
        "providers": [
            {
                "id": p.id,
                "name": p.name,
                "key_url": "" if is_platform_provider(p.id) else p.key_url,
                "placeholder": "" if is_platform_provider(p.id) else p.key_placeholder,
                "platform_managed": is_platform_provider(p.id),
                "configured": bool(platform_key(p)) if is_platform_provider(p.id) else False,
            }
            for p in sorted(PROVIDERS.values(), key=lambda p: (p.id != DEFAULT, p.name))
        ],
    }


@app.post("/studio/api/provider")
async def set_provider(request: Request):
    """Switch active provider (selects the platform-managed RITA Engine)."""
    body = await json_body(request)
    req_id = str(body.get("provider") or DEFAULT).strip().lower()
    if req_id == "muapi":
        req_id = "rita"
    provider = PROVIDERS.get(req_id)
    if not provider:
        return error(400, "Unknown provider.")
    if not is_platform_provider(provider.id):
        return error(400, "Use /studio/api/key to configure a personal BYOK provider.")
    response = JSONResponse({"ok": True, "provider": provider.id, "platform_managed": True})
    response.set_cookie("oh_provider", provider.id, **_cookie_opts(request))
    return response


@app.post("/studio/api/key")
async def set_key(request: Request):
    body = await json_body(request)
    req_id = str(body.get("provider") or DEFAULT).strip().lower()
    if req_id == "muapi":
        req_id = "rita"
    provider = PROVIDERS.get(req_id)
    if not provider:
        return error(400, "Unknown provider.")
    if is_platform_provider(provider.id):
        return error(403, "RITA Engine is managed at the platform level — no personal API key is needed.")
    key = str(body.get("key") or "").strip()
    if not re.fullmatch(r"[\x21-\x7e]{8,300}", key):
        return error(400, "Paste your API key.")
    await provider.check_key(key)
    response = JSONResponse({"ok": True})
    opts = _cookie_opts(request)
    for name, value in (("oh_provider", provider.id), (f"oh_key_{provider.id}", key)):
        response.set_cookie(name, value, **opts)
    return response


@app.delete("/studio/api/key")
async def forget_key(request: Request):
    provider, _ = current(request)
    if is_platform_provider(provider.id):
        return error(403, "RITA Engine is managed at the platform level and cannot be removed from the browser.")
    seen_keys.pop(seen_name(provider.id), None)
    response = JSONResponse({"ok": True})
    response.delete_cookie(f"oh_key_{provider.id}", path=COOKIE["path"])
    response.delete_cookie("oh_provider", path=COOKIE["path"])
    return response


@app.get("/studio/api/providers/balance")
async def provider_balance(request: Request):
    provider, key = current(request)
    platform_managed = is_platform_provider(provider.id)
    # Never expose platform billing balance or raw billing JSON to hosted end-users
    if hosted.HOSTED and (platform_managed or not request.cookies.get(f"oh_key_{provider.id}")):
        return {
            "supported": hasattr(provider, "get_balance"),
            "has_key": bool(key),
            "provider": provider.id,
            "platform_managed": platform_managed,
            "balance_hidden": True,
        }
    if not key or not hasattr(provider, "get_balance"):
        return {"supported": hasattr(provider, "get_balance"), "has_key": bool(key), "provider": provider.id}
    try:
        raw = await provider.get_balance(key)
    except ProviderError as exc:
        return {"supported": True, "has_key": True, "provider": provider.id, "error": exc.message}
    bal = None
    if isinstance(raw, dict):
        for k in ("balance", "credits", "remaining_balance", "usd_balance"):
            if raw.get(k) is not None:
                bal = raw.get(k)
                break
        if bal is None and isinstance(raw.get("data"), dict):
            for k in ("balance", "credits", "remaining_balance", "usd_balance"):
                if raw["data"].get(k) is not None:
                    bal = raw["data"].get(k)
                    break
    return {"supported": True, "has_key": True, "provider": provider.id, "balance": bal, "raw": raw}


# ── quota, access codes, user auth & admin management ────────────────────────────────────
def _check_admin(request: Request) -> Optional[JSONResponse]:
    u = auth.current_user()
    if u and u.get("role") == "admin" and u.get("status") == "active":
        return None
    token = quota.admin_token()
    if token:
        auth_hdr = (request.headers.get("authorization") or "").strip()
        supplied = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else (request.headers.get("x-rita-admin-token") or "").strip()
        if supplied and hmac.compare_digest(supplied, token):
            return None
    return error(403, "Administrator privileges required.")


@app.get("/api/auth/me")
async def auth_me():
    u = auth.current_user()
    return {
        "authenticated": u is not None,
        "user": u,
        "require_auth": auth.require_auth(),
        "signup_mode": auth.signup_mode(),
        "user_count": await run_in_threadpool(auth.user_count),
        "require_invite_for_first_admin": bool(auth.bootstrap_admin_invite_code()),
        "db_mode": "postgres" if db.is_postgres() else "sqlite",
        "storage_mode": storage.mode(),
    }


@app.post("/api/auth/register")
async def auth_register(request: Request):
    body = await json_body(request)
    try:
        user = await run_in_threadpool(
            auth.register_user,
            email=str(body.get("email") or ""),
            password=str(body.get("password") or ""),
            name=str(body.get("name") or ""),
            invite_code=str(body.get("invite_code") or ""),
        )
    except PermissionError as exc:
        return error(403, str(exc))
    except ValueError as exc:
        return error(400, str(exc))
    tok = await run_in_threadpool(auth.create_session, user["id"], request.headers.get("user-agent") or "")
    response = JSONResponse({"ok": True, "user": user})
    response.set_cookie(auth.AUTH_COOKIE, tok, **_cookie_opts(request, samesite="lax", max_age=auth.SESSION_TTL_SECONDS))
    return response


@app.post("/api/auth/login")
async def auth_login(request: Request):
    body = await json_body(request)
    try:
        user = await run_in_threadpool(
            auth.authenticate_password,
            str(body.get("email") or ""),
            str(body.get("password") or ""),
        )
    except PermissionError as exc:
        return error(403, str(exc))
    except ValueError as exc:
        return error(401, str(exc))
    tok = await run_in_threadpool(auth.create_session, user["id"], request.headers.get("user-agent") or "")
    response = JSONResponse({"ok": True, "user": user})
    response.set_cookie(auth.AUTH_COOKIE, tok, **_cookie_opts(request, samesite="lax", max_age=auth.SESSION_TTL_SECONDS))
    return response


@app.post("/api/auth/logout")
async def auth_logout(request: Request):
    tok = (request.cookies.get(auth.AUTH_COOKIE) or "").strip()
    if tok:
        await run_in_threadpool(auth.revoke_session, tok)
    response = JSONResponse({"ok": True})
    response.delete_cookie(auth.AUTH_COOKIE, path=COOKIE["path"])
    return response


@app.post("/api/auth/password")
async def auth_change_password(request: Request):
    u = auth.current_user()
    if not u:
        return error(401, "Sign in required.")
    body = await json_body(request)
    try:
        await run_in_threadpool(
            auth.change_password,
            u["id"],
            str(body.get("current_password") or ""),
            str(body.get("new_password") or ""),
        )
    except ValueError as exc:
        return error(400, str(exc))
    return {"ok": True}


@app.get("/api/auth/keys")
async def auth_list_keys():
    u = auth.current_user()
    if not u:
        return error(401, "Sign in required.")
    keys = await run_in_threadpool(auth.list_api_keys, u["id"])
    return {"keys": keys}


@app.post("/api/auth/keys")
async def auth_create_key(request: Request):
    u = auth.current_user()
    if not u:
        return error(401, "Sign in required.")
    body = await json_body(request)
    try:
        created = await run_in_threadpool(
            auth.create_api_key,
            u["id"],
            str(body.get("name") or "MCP & API Key"),
            str(body.get("scopes") or "all"),
        )
    except ValueError as exc:
        return error(400, str(exc))
    return {"ok": True, **created}


@app.delete("/api/auth/keys/{key_id}")
async def auth_delete_key(key_id: int):
    u = auth.current_user()
    if not u:
        return error(401, "Sign in required.")
    ok = await run_in_threadpool(auth.revoke_api_key, u["id"], key_id, is_admin=(u.get("role") == "admin"))
    if not ok:
        return error(404, "API key not found.")
    return {"ok": True}


@app.get("/api/admin/overview")
async def admin_overview(request: Request):
    denied = _check_admin(request)
    if denied:
        return denied
    users = await run_in_threadpool(auth.list_users)
    usage = await run_in_threadpool(quota.usage_by_tenant_today)
    summary = await run_in_threadpool(quota.admin_summary)
    invites = await run_in_threadpool(auth.list_invites)
    for u in users:
        t = auth.tenant_for_user(u)
        st = usage.get(t) or {"used_usd": 0.0, "requests": 0}
        u["used_today_usd"] = st["used_usd"]
        u["requests_today"] = st["requests"]
    return {
        "db_mode": "postgres" if db.is_postgres() else "sqlite",
        "storage_mode": storage.mode(),
        "require_auth": auth.require_auth(),
        "signup_mode": auth.signup_mode(),
        "summary": summary,
        "users": users,
        "invites": invites,
    }


@app.get("/api/admin/users")
async def admin_list_users(request: Request):
    denied = _check_admin(request)
    if denied:
        return denied
    return {"users": await run_in_threadpool(auth.list_users)}


@app.post("/api/admin/users")
async def admin_create_user(request: Request):
    denied = _check_admin(request)
    if denied:
        return denied
    body = await json_body(request)
    try:
        user = await run_in_threadpool(
            auth.register_user,
            email=str(body.get("email") or ""),
            password=str(body.get("password") or ""),
            name=str(body.get("name") or ""),
            role=str(body.get("role") or "user"),
            bypass_policy=True,
        )
        if body.get("daily_limit_usd") not in (None, "") or body.get("rpm_limit") not in (None, ""):
            user = await run_in_threadpool(
                auth.update_user_admin,
                user["id"],
                {"daily_limit_usd": body.get("daily_limit_usd"), "rpm_limit": body.get("rpm_limit")},
            )
    except ValueError as exc:
        return error(400, str(exc))
    return {"ok": True, "user": user}


@app.patch("/api/admin/users/{user_id}")
async def admin_patch_user(request: Request, user_id: int):
    denied = _check_admin(request)
    if denied:
        return denied
    body = await json_body(request)
    try:
        user = await run_in_threadpool(auth.update_user_admin, user_id, body)
    except ValueError as exc:
        return error(400, str(exc))
    if not user:
        return error(404, "User not found.")
    if body.get("reset_today"):
        await run_in_threadpool(quota.reset_tenant_today, auth.tenant_for_user(user))
    return {"ok": True, "user": user}


@app.delete("/api/admin/users/{user_id}")
async def admin_delete_user(request: Request, user_id: int):
    denied = _check_admin(request)
    if denied:
        return denied
    me = auth.current_user()
    if me and int(me["id"]) == user_id:
        return error(400, "You cannot delete your own admin account.")
    ok = await run_in_threadpool(auth.delete_user_admin, user_id)
    if not ok:
        return error(404, "User not found.")
    return {"ok": True}


@app.get("/api/admin/invites")
async def admin_list_invites(request: Request):
    denied = _check_admin(request)
    if denied:
        return denied
    return {"invites": await run_in_threadpool(auth.list_invites)}


@app.post("/api/admin/invites")
async def admin_create_invite(request: Request):
    denied = _check_admin(request)
    if denied:
        return denied
    body = await json_body(request)
    me = auth.current_user()
    try:
        inv = await run_in_threadpool(
            auth.create_invite,
            created_by=int(me["id"]) if me else 0,
            note=str(body.get("note") or ""),
            role=str(body.get("role") or "user"),
            max_uses=int(body.get("max_uses") if body.get("max_uses") is not None else 5),
            expires_days=int(body["expires_days"]) if body.get("expires_days") not in (None, "") else None,
            custom_code=str(body.get("code") or ""),
        )
    except (ValueError, TypeError) as exc:
        return error(400, str(exc))
    return {"ok": True, "invite": inv}


@app.delete("/api/admin/invites/{code}")
async def admin_delete_invite(request: Request, code: str):
    denied = _check_admin(request)
    if denied:
        return denied
    ok = await run_in_threadpool(auth.delete_invite, code)
    if not ok:
        return error(404, "Invite code not found.")
    return {"ok": True}


@app.get("/studio/api/quota")
async def get_quota(request: Request):
    return quota.status_for(request)


@app.post("/studio/api/access")
async def unlock_access(request: Request):
    codes = quota.access_codes()
    if not codes:
        return {"ok": True, "quota": quota.status_for(request)}
    body = await json_body(request)
    code = str(body.get("code") or "").strip()
    if not code or code not in codes:
        return error(403, "Invalid access code.")
    signed = quota.sign_access_code(code)
    st = quota.status_for(request)
    st["access_granted"] = True
    response = JSONResponse({"ok": True, "quota": st})
    response.set_cookie(quota.ACCESS_COOKIE, signed, **_cookie_opts(request, samesite="lax"))
    return response


@app.delete("/studio/api/access")
async def clear_access():
    response = JSONResponse({"ok": True})
    response.delete_cookie(quota.ACCESS_COOKIE, path=COOKIE["path"])
    return response


@app.get("/studio/api/admin/usage")
async def admin_usage(request: Request):
    denied = _check_admin(request)
    if denied:
        return denied
    return quota.admin_summary()


@app.post("/studio/api/admin/quota")
async def admin_quota(request: Request):
    denied = _check_admin(request)
    if denied:
        return denied
    body = await json_body(request)
    tid = str(body.get("tenant_id") or "").strip()
    if not tid:
        return error(400, "tenant_id is required.")
    if body.get("reset_today"):
        quota.reset_tenant_today(tid)
    if body.get("daily_limit_usd") is not None:
        try:
            quota.set_tenant_limit(tid, float(body["daily_limit_usd"]))
        except (TypeError, ValueError):
            return error(400, "daily_limit_usd must be a number.")
    return {"ok": True, "summary": quota.admin_summary()}


# ── models ───────────────────────────────────────────────────────────────────────────────
@app.get("/studio/api/catalog")
async def catalog(request: Request, kind: str = "video", local: bool = False):
    models = current(request)[0].catalog(kind)
    # only the create page asks for local models: the studios' pickers cannot run them
    return {"models": localgen.add_to_catalog(models, kind) if local and not hosted.HOSTED else models}


@app.get("/studio/api/local/models/{name}")
async def local_model(name: str):
    if hosted.HOSTED or f"local/{name}" not in localgen.MODELS:
        return error(404, "No such local model")
    return localgen.status(f"local/{name}")


@app.post("/studio/api/local/wan2gp")
async def set_wan2gp(request: Request):
    if hosted.HOSTED:
        return error(404, "Wan2GP runs on your own computer: use the desktop app.")
    where = str((await json_body(request)).get("target") or "")
    await localgen.wan2gp.save(where)
    return {"target": localgen.wan2gp.target()}


@app.post("/studio/api/local/engine/install")
async def install_local_engine():
    localgen.start_engine_install()
    return localgen.engine_status()


@app.post("/studio/api/local/models/{name}/download")
async def download_local_model(name: str):
    if hosted.HOSTED:
        return error(404, "No such local model")
    localgen.start_download(f"local/{name}")
    return localgen.status(f"local/{name}")


@app.get("/studio/api/task-pin-caps")
async def task_pin_caps(request: Request):
    return current(request)[0].options()


@app.get("/studio/api/{tool}-video/models")
@app.get("/studio/api/tools/{tool}/models")
async def tool_models(request: Request, tool: str):
    return {"models": current(request)[0].tool_models(tool)}


@app.get("/studio/api/models/all")
async def all_models(request: Request):
    provider = current(request)[0]
    if hasattr(provider, "all_models"):
        return provider.all_models()
    return {"image": provider.catalog("image"), "video": provider.catalog("video")}


@app.get("/studio/api/act/examples")
async def act_examples():
    return {"examples": []}


@app.get("/studio/api/estimate")
async def estimate(request: Request):
    provider, key = current(request)
    if not key or localgen.is_local(request.query_params.get("model")):
        return {"available": False}
    try:
        return await provider.estimate(key, dict(request.query_params))
    except ProviderError:
        return {"available": False}


# ── generating ───────────────────────────────────────────────────────────────────────────
TOOL_ONLY = ("input_video_url", "input_audio_url", "scale_factor", "character_orientation")
# The upscalers the Image page's Upscale tab offers (they list under "Upscale Image" in history).
UPSCALE_IMAGE_MODELS = (
    "topaz-upscale-image-precision",
    "topaz-upscale-image-generative",
    "topaz-upscale-image-creative",
    "topaz-image-upscale",
    "seedvr2-image-upscale",
    "nano-banana-3-upscale",
    "ai-image-upscaler",
    "ai-skin-enhancer",
    "midjourney-upscale",
)


def reuse_params(mode: str, body: dict) -> Optional[dict]:
    """What the "Reuse" button puts back into the composer."""
    if not body.get("model") or any(body.get(k) for k in TOOL_ONLY):
        return None

    def refs(kind: str) -> list:
        return [r[kind]["url"] for r in body.get("input_references") or []
                if isinstance(r, dict) and r.get("type") == kind and r.get(kind, {}).get("url")]

    out = {k: body.get(k) for k in ("model", "aspect_ratio", "resolution", "prompt_extend")}
    out["image_refs"] = refs("image_url")
    if mode == "images":
        return {**out, **{k: body.get(k) for k in ("n", "quality", "size", "output_format", "background")}}
    out.update({k: body.get(k) for k in ("duration_secs", "task_type", "seed", "generate_audio", "start_image_url",
                                         "end_image_url")})
    out.update(auto_upscale=bool(body.get("auto_upscale")), draft=bool(body.get("draft")),
               video_refs=refs("video_url"), audio_refs=refs("audio_url"),
               start_image=out.pop("start_image_url"), end_image=out.pop("end_image_url"))
    return out


# The Remix panel's models. Some are shared with Motion Control (which sends the photo as the start frame) and with
# Edit Video (told apart by the sentence the Remix panel always sends first).
REMIX_MODELS = (
    "remix-video",
    "wan2.2-animate",
    "seedance-2.5-video-edit",
    "seedance-2.5-flash-video-edit",
    "wan2.7-video-edit",
    "wan2.2-edit-video",
    "kling-v3.0-pro-motion-control",
    "kling-v3.0-std-motion-control",
)
REMIX_PROMPT = "Replace the person or object in the video with the one in the reference image."


def is_remix(body: dict) -> bool:
    model = str(body.get("model") or "")
    if model not in REMIX_MODELS or body.get("start_image_url") or not body.get("input_video_url"):
        return False
    return model not in ("seedance-2.5-video-edit", "seedance-2.5-flash-video-edit") or str(body.get("prompt") or "").startswith(REMIX_PROMPT)


def tool_of(provider: Provider, mode: str, body: dict) -> str:
    """Which tool tab's list a creation belongs to ("" = only the main gallery)."""
    model = str(body.get("model") or "")
    if mode == "images":
        if body.get("studio_tool") in portrait.TOOLS.values():
            return body["studio_tool"]
        return "upscale_image" if model in UPSCALE_IMAGE_MODELS else ""

    def listed(tool: str) -> bool:
        return any(row.get("slug") == model for row in provider.tool_models(tool))

    has_video = bool(body.get("input_video_url")) or any(
        isinstance(r, dict) and r.get("type") == "video_url" for r in body.get("input_references") or [])
    if body.get("studio_tool") == "edit_video":   # the Edit Video card says so: some models are also Remix / Motion Control models
        return "edit_video"
    if is_remix(body):
        return "remix"
    if listed("reframe"):
        return "reframe_video"
    if listed("upscale"):
        return "upscale_video"
    if body.get("task_type") == "extend" or (listed("extend") and body.get("input_video_url")):
        return "extend_video"
    if re.search(r"motion-control|animate", model):
        return "motion_control"
    if body.get("task_type") == "edit" or (listed("edit") and has_video):
        return "edit_video"
    return ""


@app.post("/studio/api/generate/image")
async def generate_image(request: Request):
    provider, key = current(request)
    return await make_image(request, provider, key, await json_body(request))


async def make_image(request: Request, provider: Provider, key: str, body: dict):
    local = localgen.is_local(body.get("model"))
    if not local and not key:
        return key_required(provider)
    if not local:
        quota.check_and_record(request, provider=provider, model=str(body.get("model") or ""), kind="image", body=body)
    creation = library.add_creation(provider=localgen.PROVIDER_ID if local else provider.id, mode="images", body=body,
                                    running=True, params=reuse_params("images", body),
                                    tool="" if local else tool_of(provider, "images", body))
    body.pop("studio_tool", None)           # the page's own label, not for the provider
    try:
        if local:
            outputs = await localgen.generate_image(body)
        else:
            outputs = await provider.generate_image(key, await publish_local(provider, key, body, {}))
        urls = [await keep(o, "png") for o in outputs]
    except ProviderError as exc:
        library.finish_creation(creation, error=exc.message, status=exc.status)
        raise
    except Exception:
        library.finish_creation(creation, error="Generation failed")
        raise
    library.finish_creation(creation, media=urls)
    return {"data": [{"url": u} for u in urls]}


def portrait_error(provider: Provider, key: str, built):
    """AI Influencer and photo Face Swap send only option ids and photo links; `built` is the request or a refusal."""
    if not key:
        return key_required(provider)
    return error(400, built) if isinstance(built, str) else None


@app.post("/studio/api/generate/ai-influencer")
async def generate_ai_influencer(request: Request):
    provider, key = current(request)
    sent = await json_body(request)
    built = portrait.influencer_request(sent if isinstance(sent, dict) else {})
    return portrait_error(provider, key, built) or await make_image(request, provider, key, built)


@app.post("/studio/api/generate/face-swap-photo")
async def generate_face_swap_photo(request: Request):
    provider, key = current(request)
    sent = await json_body(request)
    built = portrait.face_swap_request(sent if isinstance(sent, dict) else {})
    return portrait_error(provider, key, built) or await make_image(request, provider, key, built)


@app.get("/studio/api/face-swap-photo/price")
async def face_swap_photo_price(request: Request, model: str = ""):
    provider, key = current(request)
    if not key or model not in portrait.PORTRAIT_MODELS:
        return {"available": False}
    try:
        return await provider.estimate(key, {"kind": "image", "model": model, "n": "1", **portrait.swap_shape(model, None, None)})
    except ProviderError:
        return {"available": False}


@app.post("/studio/api/layers/ai")
async def layers_ai(request: Request):
    provider, key = current(request)
    sent = await json_body(request)
    built = layers.ai_request(sent if isinstance(sent, dict) else {})
    return portrait_error(provider, key, built) or await make_image(request, provider, key, built)


@app.post("/studio/api/layers/detect-text")
async def layers_detect_text(request: Request):
    provider, key = current(request)
    sent = await json_body(request)
    url = sent.get("image_url") if isinstance(sent, dict) else None
    if not key:
        return key_required(provider)
    if not portrait.link_ok(url):
        return error(400, "Add a picture first.")
    quota.check_and_record(request, provider=provider, model=layers.TEXT_MODEL, kind="chat")
    try:
        body = layers.detect_request(await publish_local(provider, key, url, {}))
        status, data = await provider.chat(key, body)
        if status >= 400:
            raise ProviderError("", status)
        return {"items": layers.parse_texts(data["choices"][0]["message"].get("content") or "")}
    except (ProviderError, KeyError, IndexError, TypeError):
        return error(502, "Couldn't read the text. Try again.")


@app.post("/studio/api/generate/background-remove")
async def generate_background_remove(request: Request):
    provider, key = current(request)
    sent = await json_body(request)
    url = sent.get("image_url") if isinstance(sent, dict) else None
    if not key:
        return key_required(provider)
    if not portrait.link_ok(url):
        return error(400, "image_url is required")
    return await make_image(request, provider, key, {"model": layers.BACKGROUND_REMOVE_MODEL, "input_references": [{"image_url": {"url": url}}]})


@app.post("/studio/api/media-download")
async def media_download(url: str = Form(), filename: str = Form()):
    """The editor reads its own pictures back as files, so only this app's own /files/ links are served."""
    path = library.file_path(url.rsplit("/", 1)[-1]) if url.startswith("/files/") else None
    if not path or not re.fullmatch(r"(?:rita-studio|open-higgsfield|llmrouter)-(?:image|video|audio)-[0-9]+\.[a-zA-Z0-9]{2,5}", filename):
        return error(400, "Invalid media download.")
    return FileResponse(path, media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/studio/api/video-eta")
async def video_eta():
    return {"seconds": None}


_local_videos: set[asyncio.Task] = set()       # keeps the running tasks from being garbage collected


async def make_local_video(creation: str, job: dict) -> None:
    try:
        output = await localgen.generate_video(job)
        library.finish_creation(creation, media=[await keep(output, "mp4")])
    except ProviderError as exc:
        library.finish_creation(creation, error=exc.message, status=exc.status)
    except Exception:  # noqa: BLE001 — the page must learn that it failed
        log.exception("local video failed")
        library.finish_creation(creation, error="Generation failed")


def start_local_video(body: dict) -> dict:
    job = localgen.video_job(body, library.file_path)
    job_id = "local-" + uuid.uuid4().hex
    creation = library.add_creation(provider=localgen.PROVIDER_ID, mode="video", body=body, running=True,
                                    job_id=job_id, params=reuse_params("video", body), tool="")
    task = asyncio.create_task(make_local_video(creation, job))
    _local_videos.add(task)
    task.add_done_callback(_local_videos.discard)
    return {"id": job_id, "status": "queued"}


def local_video_status(job_id: str):
    creation = library.creation_by_job(localgen.PROVIDER_ID, job_id)
    if not creation:
        return error(404, "That video is not in your library")
    if creation["media"]:
        return {"id": job_id, "status": "completed", "data": [{"url": u} for u in creation["media"]]}
    if creation["status"] >= 400:
        return {"id": job_id, "status": "failed", "error": creation["error"]}
    return {"id": job_id, "status": "queued"}


@app.post("/studio/api/generate/video")
async def generate_video(request: Request):
    body = await json_body(request)
    if localgen.is_local(body.get("model")):
        return start_local_video(body)
    provider, key = current(request)
    if not key:
        return key_required(provider)
    quota.check_and_record(request, provider=provider, model=str(body.get("model") or ""), kind="video", body=body)
    record = {"provider": provider.id, "mode": "video", "body": body, "params": reuse_params("video", body),
              "tool": tool_of(provider, "video", body)}
    try:
        job_id = await provider.start_video(key, await publish_local(provider, key, body, {}))
    except ProviderError as exc:
        library.add_creation(**record, status=exc.status, error=exc.message)
        raise
    library.add_creation(**record, job_id=job_id)
    return {"id": job_id, "status": "queued"}


@app.get("/studio/api/generate/video/{job_id:path}")
async def video_status(request: Request, job_id: str):
    if job_id.startswith("local-"):
        return local_video_status(job_id)
    provider, key = need_key(request)
    creation = library.creation_by_job(provider.id, job_id)
    if not creation:
        return error(404, "That video is not in your library")
    return await collect_video(provider, key, job_id)


# ── lip sync and face swap ───────────────────────────────────────────────────────────────
async def start_tool_job(request: Request, provider: Provider, key: str, start, tool: str, body: dict, prompt: str) -> dict:
    quota.check_and_record(request, provider=provider, model=str(body.get("model") or ""), kind="video", body=body)
    record = {"provider": provider.id, "mode": "video", "body": {"model": body["model"], "prompt": prompt},
              "params": None, "tool": tool}
    try:
        job_id = await start(key, await publish_local(provider, key, body, {}))
    except ProviderError as exc:
        library.add_creation(**record, status=exc.status, error=exc.message)
        raise
    library.add_creation(**record, job_id=job_id)
    return {"id": job_id, "status": "queued"}


@app.post("/studio/api/generate/lipsync")
async def generate_lipsync(request: Request):
    provider, key = need_key(request)
    body = await json_body(request)
    if not body.get("model"):
        return error(400, "Pick a model.")
    return await start_tool_job(request, provider, key, provider.lipsync, "lip_sync", body, str(body.get("prompt") or ""))


# ── language swap (dubbing) ──────────────────────────────────────────────────────────────
DUBBING_MODEL = "seed-audio-1.5-video-dubbing"
DUBBING_LANGUAGES = ("ko en zh ja de fr pt-BR th id vi ms fil it ru nl pl tr sv es-ES es-MX ar pt-PT fi da no cs hu el ro hi").split()


@app.post("/studio/api/language-swap")
async def language_swap(request: Request):
    provider, key = need_key(request)
    body = await json_body(request)
    if body.get("consent") is not True or body.get("language") not in DUBBING_LANGUAGES or not body.get("video_url"):
        return error(400, "Select a target language and confirm speaker permission.")
    quota.check_and_record(request, provider=provider, model=DUBBING_MODEL, kind="video", body=body)
    call = await publish_local(provider, key, {"model": DUBBING_MODEL, "video_url": body["video_url"],
                                               "language": body["language"], "enable_video_output": True,
                                               "enable_subtitles": True}, {})
    return {"data": await provider.dub(key, call)}


@app.get("/studio/api/face-swap/examples")
async def face_swap_examples():
    return {"videos": [], "faces": []}


@app.post("/studio/api/generate/face-swap")
async def generate_face_swap(request: Request):
    provider, key = need_key(request)
    body = await json_body(request)
    if body.get("source_face_consent") is not True:
        return error(400, "Confirm you have the right to use this face.")
    body.setdefault("model", "ai-video-face-swap")
    return await start_tool_job(request, provider, key, provider.face_swap, "face_swap", body, "Face swap")


@app.get("/studio/api/generate/lipsync/{job_id:path}")
@app.get("/studio/api/generate/face-swap/{job_id:path}")
async def tool_job_status(request: Request, job_id: str):
    return await video_status(request, job_id)


# ── unified 920-model runner (3D, LoRA, Audio, Utility & any live catalog model) ────────
def _is_keepable_media(url: str, content_type: str) -> Optional[str]:
    ct = (content_type or "").lower()
    low = (url or "").lower().split("?", 1)[0]
    if ct.startswith("image/") or low.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return "png"
    if ct.startswith("video/") or low.endswith((".mp4", ".webm", ".mov")):
        return "mp4"
    if ct.startswith("audio/") or low.endswith((".mp3", ".wav", ".m4a", ".ogg", ".flac")):
        return "mp3"
    return None


async def _store_generic_outputs(outputs: list) -> list[dict]:
    items = []
    for o in outputs:
        ext = _is_keepable_media(o.url or "", o.content_type or "")
        if ext:
            try:
                saved = await keep(o, ext)
                items.append({"url": saved, "kind": "image" if ext == "png" else ("video" if ext == "mp4" else "audio")})
                continue
            except Exception:
                pass
        if o.url:
            low = o.url.lower().split("?", 1)[0]
            kind = "3d" if low.endswith((".glb", ".gltf", ".obj", ".fbx", ".usdz")) else "file"
            items.append({"url": o.url, "kind": kind})
    return items


@app.post("/studio/api/generate/model")
async def generate_model(request: Request):
    provider, key = need_key(request)
    if not hasattr(provider, "run_model"):
        return error(400, "Active provider does not support generic model execution.")
    body = await json_body(request)
    slug = str(body.get("model") or "").strip()
    if not slug:
        return error(400, "model is required.")
    inputs = body.get("inputs") if isinstance(body.get("inputs"), dict) else {k: v for k, v in body.items() if k != "model"}
    meta = provider.model_meta(slug) if hasattr(provider, "model_meta") else None
    if not meta:
        return error(404, f"Unknown model '{slug}'.")
    cat = (meta.get("category") or "").lower()
    kind = "video" if "video" in cat else ("3d" if "3d" in cat else ("music" if "audio" in cat else ("chat" if "text-to-text" in cat else "image")))
    quota.check_and_record(request, provider=provider, model=slug, kind=kind, body=inputs)
    published = await publish_local(provider, key, inputs, {})
    res = await provider.run_model(key, slug, published)
    if res.get("status") == "completed":
        if res.get("text") is not None:
            return {"status": "completed", "model": slug, "text": res["text"]}
        items = await _store_generic_outputs(res.get("outputs") or [])
        prompt_txt = str(inputs.get("prompt") or inputs.get("text") or slug)
        mode = "images" if any(i["kind"] == "image" for i in items) else ("video" if any(i["kind"] == "video" for i in items) else "model")
        c = library.add_creation(provider=provider.id, mode=mode, body={"model": slug, "prompt": prompt_txt}, params=None, tool="explorer")
        library.finish_creation(c, media=[i["url"] for i in items])
        return {"status": "completed", "model": slug, "data": items}
    job_id = str(res["job_id"])
    prompt_txt = str(inputs.get("prompt") or inputs.get("text") or slug)
    library.add_creation(provider=provider.id, mode="model", body={"model": slug, "prompt": prompt_txt}, params=None, tool="explorer", job_id=job_id)
    return {"id": job_id, "status": "queued", "model": slug}


@app.get("/studio/api/generate/model/{job_id:path}")
async def generate_model_status(request: Request, job_id: str):
    provider, key = need_key(request)
    creation = library.creation_by_job(provider.id, job_id)
    if not creation:
        return error(404, "That job is not in your library")
    if creation["media"]:
        items = []
        for u in creation["media"]:
            low = u.lower().split("?", 1)[0]
            k = "image" if low.endswith((".png", ".jpg", ".jpeg", ".webp")) else ("video" if low.endswith((".mp4", ".webm", ".mov")) else ("audio" if low.endswith((".mp3", ".wav", ".ogg", ".m4a")) else ("3d" if low.endswith((".glb", ".gltf", ".obj", ".usdz")) else "file")))
            items.append({"url": u, "kind": k})
        return {"id": job_id, "status": "completed", "data": items}
    if creation["status"] >= 400:
        return {"id": job_id, "status": "failed", "error": creation["error"]}
    st = await provider.model_status(key, job_id) if hasattr(provider, "model_status") else await provider.video_status(key, job_id)
    if st.state == "done":
        items = await _store_generic_outputs(st.outputs or [])
        library.finish_creation(creation["id"], media=[i["url"] for i in items])
        return {"id": job_id, "status": "completed", "data": items}
    if st.state == "failed":
        library.finish_creation(creation["id"], error=st.error or "Generation failed", status=502)
        return {"id": job_id, "status": "failed", "error": st.error or "Generation failed"}
    return {"id": job_id, "status": "queued"}


# ── library ──────────────────────────────────────────────────────────────────────────────
@app.get("/studio/api/workflows")
async def workflows_list():
    return {"workflows": library.list_workflows()}


@app.post("/studio/api/workflows")
async def workflows_save(request: Request):
    body = await json_body(request)
    workflow_id = body.get("id")
    if workflow_id is not None and not isinstance(workflow_id, int):
        return error(400, "Bad workflow id.")
    return {"id": library.save_workflow(workflow_id, body.get("name"), body.get("steps"))}


@app.delete("/studio/api/workflows/{workflow_id}")
async def workflows_delete(workflow_id: int):
    library.delete_workflow(workflow_id)
    return {"ok": True}


PAGE_TITLES = {"face_swap_image": "Face Swap", "ai_influencer": "AI Influencer"}   # the card says what the tool is, not its fixed prompt


@app.get("/studio/api/history")
async def history(limit: int = 60, offset: int = 0, tool: str = "", kind: str = "", q: str = "", job: str = ""):
    if job:    # one creation, by its id or its job id: a card that just finished asks for its saved row
        one = library.creation_by_id(job)
        rows = [one] if one else []
    else:
        rows = library.list_creations(limit=max(1, min(limit, 200)), offset=max(0, offset), tool=tool, kind=kind, query=q)
    return {"items": [{
        "trace_id": r["id"], "request_id": None, "ts": r["ts"], "mode": r["mode"], "model": r["model"],
        "status": r["status"], "media_urls": r["media"], "video_id": r["job_id"], "running": bool(r["running"]),
        "prompt": PAGE_TITLES.get(r["tool"]) or r["prompt"], "error": r["error"], "params": r["params"], "from_studio": True, "sensitive": False,
    } for r in rows]}


@app.get("/studio/api/history/running")
async def history_running():
    return {"ids": library.running_ids()}


@app.post("/studio/api/uploads")
async def upload(file: UploadFile, drive: Optional[bool] = Form(None), folder_id: str = Form("")):
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    guessed = library.TYPES.get(Path(file.filename or "").suffix.lstrip(".").lower())
    if content_type not in library.EXTENSIONS:
        content_type = guessed or content_type
    if content_type not in library.EXTENSIONS:       # a fixed list: nothing a browser would run (no SVG, no HTML)
        return error(400, "Add an image, video or audio file.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        return error(400, "Files can be at most 200 MB.")
    url = library.save_file(content, content_type)
    media_type = content_type.split("/")[0]
    library.add_upload(url, media_type, file.filename, drive is True, folder_id or None)
    return {"url": url, "media_type": media_type}


@app.get("/studio/api/uploads")
async def list_uploads(limit: int = 60, offset: int = 0, drive: bool = False, folder: str = "", q: str = ""):
    return {"items": library.list_uploads(limit=max(1, min(limit, 200)), offset=max(0, offset), drive=drive,
                                          folder=folder, query=q)}


@app.patch("/studio/api/uploads/{upload_id}")
async def move_upload(request: Request, upload_id: int):
    library.move_upload(upload_id, (await json_body(request)).get("folder_id") or None)
    return {"ok": True}


@app.delete("/studio/api/uploads/{upload_id}")
async def delete_upload(upload_id: int):
    library.delete_upload(upload_id)
    return {"ok": True}


@app.get("/studio/api/folders")
async def list_folders():
    return {"folders": library.list_folders()}


@app.post("/studio/api/folders")
async def create_folder(request: Request):
    body = await json_body(request)
    return library.create_folder(body.get("name"), body.get("parent_id"))


@app.patch("/studio/api/folders/{folder_id}")
async def update_folder(request: Request, folder_id: str):
    return library.update_folder(folder_id, await json_body(request))


@app.delete("/studio/api/folders/{folder_id}")
async def delete_folder(folder_id: str):
    library.delete_folder(folder_id)
    return {"ok": True}


@app.get("/files/{name}")
async def files(name: str):
    path = library.file_path(name)
    if not path:
        return error(404, "Not found")
    return FileResponse(path, media_type=library.content_type_of(path),
                        headers={"Content-Security-Policy": "sandbox", "Cache-Control": "private, max-age=31536000"})


app.include_router(audio_routes.router)
app.include_router(clipping.router)
app.include_router(vibe.router)
app.include_router(studios_app.router)
app.include_router(studios_app.public_router)
app.include_router(mcp_server.router)


@app.get("/health")
async def health():
    return {
        "ok": True,
        "default_provider": DEFAULT,
        "hosted": hosted.HOSTED,
        "platform_engine_configured": bool(platform_key(PROVIDERS.get("rita"))),
        "db_mode": "postgres" if db.is_postgres() else "sqlite",
        "storage_mode": storage.mode(),
        "require_auth": auth.require_auth(),
        "mcp_endpoint": "/mcp",
    }


# ── pages ────────────────────────────────────────────────────────────────────────────────
def page(name: str) -> FileResponse:
    return FileResponse(WEB / name, headers={"Cache-Control": "no-store"})


@app.get("/login")
@app.get("/register")
async def auth_page():
    return page("pages/auth.html")


@app.get("/admin")
async def admin_page(request: Request):
    u = auth.current_user()
    if not u:
        return RedirectResponse(f"{hosted.BASE}/login?next=/admin", status_code=302)
    if u.get("role") != "admin":
        return error(403, "Administrator access required.")
    return page("pages/admin.html")


@app.get("/settings")
async def settings_page():
    return page("pages/settings.html")


@app.get("/studio/apps")
async def apps_page():
    return page("pages/apps.html")


@app.get("/studio/mcp-cli")
async def mcp_cli_page():
    return page("pages/mcp-cli.html")


@app.get("/docs")
@app.get("/studio/docs")
async def docs_page():
    return page("pages/docs.html")


@app.get("/oh.py")
async def oh_script():
    """The command line tool and MCP server, so the page can hand it out (the desktop app has no source tree)."""
    return FileResponse(Path(__file__).parent / "oh.py", media_type="text/x-python", filename="oh.py")


@app.get("/studio/influencer")
async def influencer_page():
    return RedirectResponse("/studio?kind=image&tab=ai_influencer")


@app.get("/studio/vibe-motion")
async def vibe_page():
    return page("pages/vibe-motion.html")


@app.get("/studio/clipping")
async def clipping_page():
    return page("pages/clipping.html")


@app.get("/studio/workflows")
async def workflows_page():
    return page("pages/workflows.html")


@app.get("/")
async def root():
    return RedirectResponse("/studio")


@app.get("/studio")
@app.get("/studio/assets")
@app.get("/studio/tools/{tool}")
async def studio(tool: str = ""):
    return page("index.html")


@app.get("/studio/agent")
@app.get("/studio/agent/{session_id}")
async def agent_page(session_id: str = ""):
    return page("pages/agent.html")


@app.get("/layers")
@app.get("/studio/layers")
async def layers_page():
    return page("pages/layers.html")


@app.get("/ads-studio")
async def ads_page():
    return page("pages/ads.html")


@app.get("/marketing-studio")
async def marketing_page():
    return page("pages/marketing.html")


@app.get("/shorts-studio")
async def shorts_page():
    return page("pages/shorts.html")


@app.get("/faceless-studio")
@app.get("/faceless-studio/{channel_id:int}")
async def faceless_page(channel_id: int = 0):
    return page("pages/faceless.html")


@app.get("/samples/shorts-preset-{number:int}.mp4")
async def shorts_preview(number: int):
    """Preset preview clips are large, so they are played from VideoRouter instead of being shipped with the app."""
    return RedirectResponse(f"https://videorouter.sh/samples/shorts-preset-{number}.mp4")


@app.get("/{path:path}")
async def static(path: str):
    target = (WEB / path).resolve()
    if WEB.resolve() not in target.parents or not target.is_file():
        return error(404, "Not found")
    return FileResponse(target, headers={"Cache-Control": "no-cache"})   # always check for a newer copy, so a deploy shows at once


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    print(f"RITA STUDIO is running at http://{'localhost' if HOST == '0.0.0.0' else HOST}:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
