"""Loads the AI Agent and the studios into the app."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent / "studios"))

from gateway import (ads_store, agent_store, brand_store, elements_store, faceless_store,  # noqa: E402
                     marketing_store, share_store, shorts_store)
from gateway.studio import (agent_routes, ads_studio, brand, elements, faceless_studio,  # noqa: E402,F401
                            marketing_studio, share, shorts_studio)
from gateway.studio._router import router  # noqa: E402

import hosted  # noqa: E402
import library  # noqa: E402

public_router = share.public_router
__all__ = ["router", "public_router", "init"]


class _LocalAwareHttpx:
    """`httpx` for the studio modules: a `/files/...` link is fetched from this app itself."""

    def __init__(self, base: str):
        self._base = base

    def __getattr__(self, name: str):
        return getattr(httpx, name)

    def AsyncClient(self, *args, **kwargs):
        return httpx.AsyncClient(*args, base_url=self._base, **kwargs)


def init_stores() -> None:
    for store in (agent_store, ads_store, brand_store, elements_store, marketing_store, shorts_store, faceless_store):
        store.init_db()


def init(base_url: str) -> None:
    share_store.init_db()
    if not hosted.HOSTED:
        init_stores()
    else:
        library.tenant_hooks.append(init_stores)   # each visitor's own database is set up when they first arrive
    for module in (ads_studio, faceless_studio):
        module.httpx = _LocalAwareHttpx(base_url)
