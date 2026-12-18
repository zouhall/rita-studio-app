"""Hosting RITA STUDIO for several people at one address (`OH_HOSTED=1`).

Hosted, RITA Engine runs at the platform level via the server's `RITA_ENGINE_API_KEY`, so visitors never enter an API key.
Each browser receives an automatic HttpOnly session cookie (`rita_sid`) whose keyed hash decides its isolated workspace
(`DATA_DIR/tenants/<id>/`). Nobody can list another visitor's library, Brand Kits, Elements, or studio projects. Files
are kept in one folder under random 128-bit names: whoever has the link to a file can open it.

Behind a reverse proxy at a sub-path (`OH_BASE_PATH=/rita-studio`, the proxy removes the prefix), the page's links
are rewritten on the way out and the app's own links are accepted on the way in, so the pages need no change.

Models that run on this computer are off in hosted mode, and each visitor has a storage limit.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path
from urllib.parse import quote

HOSTED = os.environ.get("OH_HOSTED") == "1"
BASE = os.environ.get("OH_BASE_PATH", "").rstrip("/")
SECRET = os.environ.get("OH_TENANT_SECRET", "")
QUOTA_BYTES = int(os.environ.get("HOSTED_QUOTA_MB", "2048")) * 1024 * 1024
WEB = Path(__file__).parent / "web"
NO_KEY = "_none"     # fallback empty tenant for read-only / non-session paths
SESSION_COOKIE = "rita_sid"
SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{24,80}$")

if HOSTED and len(SECRET) < 32:
    raise SystemExit("OH_HOSTED=1 needs OH_TENANT_SECRET: at least 32 random characters.")
if BASE and not re.fullmatch(r"/[a-z0-9-]+", BASE):
    raise SystemExit("OH_BASE_PATH must look like /rita-studio.")


def tenant_of(key: str) -> str:
    """Who this visitor is: the same token always gives the same id, and the id does not reveal the token."""
    return hmac.new(SECRET.encode(), key.encode(), hashlib.sha256).hexdigest()[:32]


def new_session_id() -> str:
    """Create a fresh opaque browser session identifier for hosted multi-tenant isolation."""
    return secrets.token_urlsafe(24)


def is_https(request) -> bool:
    """True when the request arrived over HTTPS (directly or behind a TLS-terminating proxy)."""
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https"


# ── links ────────────────────────────────────────────────────────────────────────────────
# the top-level paths this app serves (routes, and every file and folder in web/ that the pages load)
_NAMES = sorted({"studio", "files", "samples", "settings", "login", "register", "admin", "api", "mcp",
                 "ads-studio", "faceless-studio", "marketing-studio", "shorts-studio",
                 *(p.name for p in WEB.iterdir() if p.name not in ("pages", "index.html"))},
                key=len, reverse=True)
_ALT = "|".join(re.escape(n) for n in _NAMES)
# out: "/studio/api/x", '/files/a.png', url(/assets/a.svg), href="/", and the regular expressions the pages use
_OUT_LINK = re.compile(r"""(["'`(])/(%s)(?![\w.-])""" % _ALT)
_OUT_HOME = re.compile(r"""(href=")/(")""")
_OUT_REGEX = re.compile(r"""(\^)\\/(%s)(?![\w.-])""" % _ALT)
# in: the same links with the prefix, as the page sends them back (in a query, a JSON body or a form)
_IN_LINK = re.compile(r"%s/(?=(?:%s)(?![\w.-]))" % (re.escape(BASE), _ALT)) if BASE else None
_IN_ENCODED = re.compile(r"%s%%2F(?=(?:%s)(?![\w.-]))" % (re.escape(quote(BASE, safe="")), _ALT),
                         re.I) if BASE else None
REWRITTEN_TYPES = ("text/html", "text/css", "application/javascript", "text/javascript", "application/json")


def link_out(text: str) -> str:
    """The page's links, with the prefix."""
    text = _OUT_LINK.sub(lambda m: f"{m.group(1)}{BASE}/{m.group(2)}", text)
    text = _OUT_HOME.sub(lambda m: f"{m.group(1)}{BASE}/{m.group(2)}", text)
    return _OUT_REGEX.sub(lambda m: f"{m.group(1)}\\/{BASE[1:]}\\/{m.group(2)}", text)


def link_in(text: str) -> str:
    """The app's own links, without the prefix."""
    text = _IN_LINK.sub("/", text)
    return _IN_ENCODED.sub("%2F", text)


def location_out(location: str) -> str:
    return link_out('"' + location + '"')[1:-1] if location.startswith("/") else location


class PathPrefix:
    """ASGI middleware for `OH_BASE_PATH`."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not BASE:
            return await self.app(scope, receive, send)
        scope = dict(scope, query_string=link_in(scope["query_string"].decode("latin-1")).encode("latin-1"))
        headers = {k.lower(): v for k, v in scope["headers"]}
        content_type = headers.get(b"content-type", b"").decode("latin-1").split(";")[0].strip().lower()
        if content_type in ("application/json", "application/x-www-form-urlencoded"):
            receive = await self._rewritten_body(scope, receive)
        await self.app(scope, receive, self._rewriting_send(send))

    @staticmethod
    async def _rewritten_body(scope, receive):
        body, more = b"", True
        while more:
            message = await receive()
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > 8 * 1024 * 1024:   # far more than a request of this app holds: leave it as it is
                break
        text = link_in(body.decode("utf-8", errors="surrogateescape")).encode("utf-8", errors="surrogateescape")
        scope["headers"] = [(k, str(len(text)).encode() if k == b"content-length" else v)
                            for k, v in scope["headers"]]
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {"type": "http.request", "body": text, "more_body": False}

        return replay

    @staticmethod
    def _rewriting_send(send):
        start, parts = None, []

        async def wrapped(message):
            nonlocal start
            if message["type"] == "http.response.start":
                headers = [(k, location_out(v.decode("latin-1")).encode("latin-1") if k.lower() == b"location" else v)
                           for k, v in message["headers"]]
                kind = next((v.decode("latin-1").split(";")[0].strip().lower() for k, v in headers
                             if k.lower() == b"content-type"), "")
                if kind in REWRITTEN_TYPES:
                    start = dict(message, headers=headers)     # held back until the body is here
                    return
                return await send(dict(message, headers=headers))
            if start is None or message["type"] != "http.response.body":
                return await send(message)
            parts.append(message.get("body", b""))
            if message.get("more_body"):
                return
            text = link_out(b"".join(parts).decode("utf-8", errors="surrogateescape")).encode(
                "utf-8", errors="surrogateescape")
            start["headers"] = [(k, str(len(text)).encode() if k.lower() == b"content-length" else v)
                                for k, v in start["headers"]]
            await send(start)
            await send({"type": "http.response.body", "body": text})

        return wrapped
