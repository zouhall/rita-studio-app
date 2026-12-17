"""Client Review & Shareable Campaign Links routes for RITA STUDIO.

Studio owner routes live on `gateway.studio._router.router` (`/studio/api/shares*`).
Public anonymous client review routes live on `public_router` (`/share/{token}` and `/api/public/shares/{token}*`)
so external reviewers can inspect, approve, request changes, and comment without an API key cookie.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

import library
from gateway import share_store
from ._router import router
from .core import _auth_err, _current_org_id, _gate

public_router = APIRouter()
WEB = Path(__file__).resolve().parents[3] / "web"


def _err(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"message": message}})


def _tenant_id() -> str:
    return library.tenant.get() or ""


def _safe_media_url(url: str) -> Optional[str]:
    u = (url or "").strip()
    if not u or len(u) > 2000:
        return None
    if u.startswith(("/files/", "/assets/")):
        return u
    parsed = urlparse(u)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return u
    return None


# ── studio owner routes (/studio/api/shares) ──────────────────────────────────

@router.get("/studio/api/shares")
async def list_shares(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    return {"shares": share_store.list_shares(_tenant_id(), _current_org_id(user))}


@router.post("/studio/api/shares")
async def create_share(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    try:
        body = await request.json()
    except Exception:
        return _err(400, "Invalid JSON body.")
    if not isinstance(body, dict):
        return _err(400, "Invalid JSON body.")
    media_url = _safe_media_url(str(body.get("media_url") or ""))
    if not media_url:
        return _err(400, "A valid media_url is required.")
    share = share_store.create_share(
        tenant=_tenant_id(),
        org_id=_current_org_id(user),
        media_url=media_url,
        media_type=str(body.get("media_type") or "image"),
        title=str(body.get("title") or ""),
        client_name=str(body.get("client_name") or ""),
        note=str(body.get("note") or ""),
        prompt=str(body.get("prompt") or ""),
        model=str(body.get("model") or ""),
        brand_name=str(body.get("brand_name") or ""),
        watermark=bool(body.get("watermark", True)),
        allow_download=bool(body.get("allow_download", True)),
    )
    return JSONResponse(status_code=201, content={"share": share, "url": share["share_url"]})


@router.patch("/studio/api/shares/{token}")
async def update_share(token: str, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    try:
        body = await request.json()
    except Exception:
        return _err(400, "Invalid JSON body.")
    if not isinstance(body, dict):
        return _err(400, "Invalid JSON body.")
    updated = share_store.update_share(
        token,
        _tenant_id(),
        _current_org_id(user),
        title=body.get("title"),
        client_name=body.get("client_name"),
        note=body.get("note"),
        brand_name=body.get("brand_name"),
        watermark=body.get("watermark"),
        allow_download=body.get("allow_download"),
        status=body.get("status"),
    )
    if not updated:
        return _err(404, "Share link not found.")
    return {"share": updated}


@router.delete("/studio/api/shares/{token}")
async def delete_share(token: str, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if not share_store.delete_share(token, _tenant_id(), _current_org_id(user)):
        return _err(404, "Share link not found.")
    return {"ok": True}


# ── public client review routes (no tenant key required) ──────────────────────

@public_router.get("/share/{token}")
async def share_page(token: str):
    return FileResponse(WEB / "pages/share.html", headers={"Cache-Control": "no-store"})


@public_router.get("/api/public/shares/{token}")
async def public_get_share(token: str):
    share = share_store.get_share(token)
    if not share:
        return _err(404, "This review link has expired or does not exist.")
    return {"share": share}


@public_router.get("/api/public/shares/{token}/media")
async def public_share_media(token: str):
    raw = share_store.get_share_raw(token)
    if not raw:
        return _err(404, "Share link not found.")
    url = str(raw.get("media_url") or "")
    if url.startswith("/files/"):
        name = url.split("/files/", 1)[1].split("?", 1)[0]
        path = library.file_path(name)
        if not path or not path.is_file():
            return _err(404, "Shared media file is no longer available.")
        ct, _ = mimetypes.guess_type(path.name)
        return FileResponse(path, media_type=ct or "application/octet-stream", headers={"Cache-Control": "private, max-age=3600"})
    if url.startswith("/assets/"):
        rel = url.lstrip("/").split("?", 1)[0]
        target = (WEB / rel).resolve()
        if WEB.resolve() not in target.parents or not target.is_file():
            return _err(404, "Shared asset not found.")
        return FileResponse(target, headers={"Cache-Control": "public, max-age=3600"})
    parsed = urlparse(url)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return RedirectResponse(url)
    return _err(404, "Media unavailable.")


@public_router.post("/api/public/shares/{token}/comments")
async def public_add_comment(token: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        return _err(400, "Invalid JSON body.")
    if not isinstance(body, dict):
        return _err(400, "Invalid JSON body.")
    author = str(body.get("author") or "").strip() or "Client"
    text = str(body.get("body") or "").strip()
    decision = body.get("decision")
    if decision is not None and decision not in share_store.VALID_STATUSES:
        return _err(400, "Invalid status decision.")
    if not text and not decision:
        return _err(400, "Write a note or pick Approve / Request Changes.")
    updated = share_store.add_comment(token, author=author, body=text, decision=decision)
    if not updated:
        return _err(404, "Share link not found.")
    return {"share": updated}
