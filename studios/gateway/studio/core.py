"""What the studios share with the main app: authenticated user/org, model catalog, request helpers."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

import accounts as auth
from bridge import request_for as _ShimRequest
from common import provider_and_key
from context import current

LOCAL_USER = {"id": 1, "email": "local@rita.studio", "name": "Local", "role": "admin", "active_org_id": 1, "fallback_strategy": "cheapest"}


def _gate(request: Request):
    provider, key = provider_and_key(request.cookies)
    current.set((provider, key))
    u = auth.current_user()
    if u:
        return {
            "id": int(u["id"]),
            "email": u["email"],
            "name": u.get("name") or u["email"].split("@")[0],
            "role": u.get("role") or "user",
            "active_org_id": int(u["id"]),
            "fallback_strategy": "cheapest",
        }
    org_id = auth.org_id_for_context()
    return {**LOCAL_USER, "id": org_id, "active_org_id": org_id, "role": "user"}


def _auth_err() -> JSONResponse:
    return JSONResponse(status_code=401, content={"error": {"message": "Sign in required.", "type": "auth"}})


def _unverified_err() -> JSONResponse:
    return _auth_err()


def _current_org_id(user: dict) -> int:
    if isinstance(user, dict) and user.get("active_org_id"):
        return int(user["active_org_id"])
    return auth.org_id_for_context()


def _principal(request: Request):
    user = _gate(request)
    if not user:
        return None, _auth_err()
    provider, key = current.get()
    org_id = _current_org_id(user)
    return {"user_id": int(user["id"]), "org_id": org_id, "provider": provider, "key": key}, None


async def _json_body(request: Request):
    try:
        return await request.json(), None
    except ValueError:
        return None, JSONResponse(status_code=400, content={"error": {"message": "invalid JSON body"}})


def _catalog(kind: str, nsfw_priority: bool = False) -> list[dict]:
    return current.get()[0].catalog(kind)
