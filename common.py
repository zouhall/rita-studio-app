"""What every route needs: the current provider and key, and request helpers."""

from __future__ import annotations

import os

from fastapi import Request
from fastapi.responses import JSONResponse

import hosted
from providers import DEFAULT, PROVIDERS, Provider, ProviderError
import library

# keys seen since the app started, so unfinished videos are collected even with the page closed
# (hosted: one entry per visitor and provider, named "<visitor>/<provider>")
seen_keys: dict[str, str] = {}
seen_tenants: set[str] = set()

# Providers managed at the platform level via server environment variables (never per-user browser keys).
PLATFORM_PROVIDERS: frozenset[str] = frozenset({"rita"})
PLATFORM_MISSING_MSG = (
    "RITA STUDIO's generation engine is not configured on this server yet."
)


def is_platform_provider(provider_id: str) -> bool:
    return provider_id in PLATFORM_PROVIDERS


def platform_key(provider: Provider | None) -> str:
    if not provider:
        return ""
    return (
        os.environ.get(provider.key_env, "").strip()
        or os.environ.get("RITA_ENGINE_API_KEY", "").strip()
    )


def seen_name(provider_id: str) -> str:
    return f"{library.tenant.get()}/{provider_id}" if hosted.HOSTED else provider_id


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"message": message}})


def _resolve_provider(cookies: dict) -> Provider:
    cid = (cookies.get("oh_provider") or "").strip().lower()
    if cid == "muapi":
        cid = "rita"
    return PROVIDERS.get(cid, PROVIDERS[DEFAULT])


def cookie_key(cookies: dict) -> str:
    """The key this browser has saved for an optional BYOK provider, never for platform providers."""
    provider = _resolve_provider(cookies)
    if is_platform_provider(provider.id):
        return ""
    return cookies.get(f"oh_key_{provider.id}") or ""


def provider_and_key(cookies: dict) -> tuple[Provider, str]:
    provider = _resolve_provider(cookies)
    if is_platform_provider(provider.id):
        key = platform_key(provider)
    else:
        key = cookies.get(f"oh_key_{provider.id}") or ("" if hosted.HOSTED else platform_key(provider))
        if key:
            seen_keys[seen_name(provider.id)] = key
    if hosted.HOSTED and library.tenant.get() and library.tenant.get() != hosted.NO_KEY:
        seen_tenants.add(library.tenant.get())
    return provider, key


def current(request: Request) -> tuple[Provider, str]:
    return provider_and_key(request.cookies)


def need_key(request: Request) -> tuple[Provider, str]:
    provider, key = current(request)
    if not key:
        if is_platform_provider(provider.id):
            raise ProviderError(PLATFORM_MISSING_MSG, 503)
        raise ProviderError("Add your API key first.", 401)
    return provider, key


async def json_body(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise ProviderError("The request body must be a JSON object", 400)
    return body
