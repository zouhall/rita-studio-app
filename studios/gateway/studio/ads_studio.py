from __future__ import annotations

import asyncio
import contextvars
import hashlib
import html as html_lib
import json
import logging
import re
from pathlib import Path
from html.parser import HTMLParser
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import BackgroundTasks, Request
from fastapi.responses import JSONResponse, RedirectResponse

from auth import orgs as auth_orgs
from auth import store as auth_store
from gateway import ads_store, asset_quota, r2_uploads
from gateway.server._shared import _UnsafeURLError, _assert_public_http_url, _extract_media_urls
from gateway.server.chat import chat_completions
from gateway.server.images import images_unified
from gateway.server.video import _video_caps, videos_create, videos_status

from ._router import router
from .core import _ShimRequest, _auth_err, _catalog, _current_org_id, _gate, _json_body, _unverified_err
from .elements import _element_media_ref_url, _valid_element_key

log = logging.getLogger(__name__)

LLM_MODEL = "claude-sonnet-5"
LLM_TIMEOUT_S = 60
PENDING_GRACE_S = 15 * 60
MAX_BRIEF_LEN = 4000
_ASPECT_RE = re.compile(r"^\d{1,2}:\d{1,2}$")
MAX_IMAGES_PER_REQUEST = 4

_STYLES_PATH = Path(__file__).resolve().parent.parent / "ads_styles.json"
_STYLE_KEYS = ("id", "label", "kind", "glyph", "colors", "blurb", "direction")


def _load_styles() -> list[dict]:
    with open(_STYLES_PATH, encoding="utf-8") as f:
        styles = json.load(f)["styles"]
    ids = [st["id"] for st in styles]
    assert len(set(ids)) == len(ids), "duplicate style id"
    for st in styles:
        missing = [k for k in _STYLE_KEYS if not st.get(k)]
        assert not missing and st["kind"] in ("image", "video"), f"bad style {st.get('id')}: {missing}"
    return styles


STYLES: list[dict] = _load_styles()
_STYLE_BY_ID = {s["id"]: s for s in STYLES}

PROMPT_ASSISTANTS: list[dict] = [
    {"id": "off", "label": "Off", "model": None, "note": "No AI rewrite — the stored style text + a template (default, free)"},
    {"id": "deepseek-v4-1-flash", "label": "DeepSeek V4.1 Flash", "model": "deepseek-v4-1-flash",
     "note": "Fast and inexpensive"},
    {"id": "glm-5-3-flash-abliterated", "label": "GLM 5.3 Flash", "model": "glm-5-3-flash-abliterated", "note": "Cheapest"},
    {"id": "gemini-3-8-flash", "label": "Gemini 3.8 Flash", "model": "gemini-3-8-flash", "note": "Fast, strong at visuals"},
    {"id": "claude-sonnet-5", "label": "Claude Sonnet 5", "model": "claude-sonnet-5", "note": "Best writing quality"},
]
DEFAULT_ASSISTANT = "off"
_ASSISTANT_BY_ID = {a["id"]: a for a in PROMPT_ASSISTANTS}
assert len(PROMPT_ASSISTANTS) <= 5

_IMAGE_EDIT_PREFS = ("seedream55edit", "seedream50flashedit", "nanobanana3edit", "nanobananaproedit")
_IMAGE_T2I_PREFS = ("nanobanana3", "bytedanceseedream50pro", "seedream50flash", "nanobananapro")
_VIDEO_PREFS = ("seedance25flashtexttovideo", "seedance25texttovideo", "seedance2texttovideofast", "klingv30protexttovideo")


def _err(status: int, message: str, typ: str = "invalid_request_error") -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"message": message, "type": typ}})


def _resp_json(resp: Any) -> tuple[int, dict]:
    if isinstance(resp, dict):
        return 200, resp
    try:
        return resp.status_code, json.loads(bytes(resp.body))
    except (ValueError, AttributeError, TypeError):
        return getattr(resp, "status_code", 500), {}


def _err_message(d: dict, default: str) -> str:
    e = d.get("error") if isinstance(d, dict) else None
    if isinstance(e, dict):
        return str(e.get("message") or default)
    return e if isinstance(e, str) and e else default


def _is_admin(user: dict, org_id: int) -> bool:
    try:
        return bool(auth_orgs.is_org_admin(org_id, user["id"]))
    except Exception:
        return False


def _media_url(key: Optional[str]) -> Optional[str]:
    return f"/studio/api/ads/media/{key}" if key else None


def _product_out(p: dict) -> dict:
    return {"id": p["id"], "brand": p["brand"], "name": p["name"], "description": p["description"],
            "link": p["link"], "image_urls": [_media_url(k) for k in p["image_keys"]],
            "created_by_user_id": p["user_id"], "created_at": p["created_at"]}


def _avatar_out(a: dict) -> dict:
    return {"id": a["id"], "name": a["name"], "image_url": _media_url(a["image_key"]), "source": a["source"],
            "prompt": a["prompt"], "pinned": bool(a["pinned"]), "created_by_user_id": a["user_id"],
            "created_at": a["created_at"]}


def _gen_out(g: dict, style_label: Optional[str] = None) -> dict:
    return {"id": g["id"], "style_id": g["style_id"], "style": style_label or (_STYLE_BY_ID.get(g["style_id"]) or {}).get("label"),
            "kind": g["kind"], "brief": g["brief"], "prompt": g["prompt"], "model": g["model"],
            "product_id": g["product_id"], "avatar_id": g["avatar_id"], "aspect_ratio": g["aspect_ratio"],
            "status": g["status"], "media_urls": g["media_urls"], "error": g["error"], "created_at": g["created_at"]}


_CUSTOM_PALETTES = [["#0ea5e9", "#6366f1"], ["#f43f5e", "#f97316"], ["#10b981", "#14b8a6"], ["#a855f7", "#ec4899"],
                    ["#eab308", "#f97316"], ["#64748b", "#0f172a"], ["#22c55e", "#84cc16"], ["#ef4444", "#7c3aed"]]


def _user_style_out(row: dict) -> dict:
    return {"id": f"u{row['id']}", "label": row["label"], "kind": row["kind"], "glyph": "✨",
            "colors": _CUSTOM_PALETTES[row["id"] % len(_CUSTOM_PALETTES)],
            "blurb": row["blurb"] or (row["direction"][:90].rstrip() + ("…" if len(row["direction"]) > 90 else "")),
            "direction": row["direction"], "custom": True, "created_by_user_id": row["user_id"]}


def _style_out(st: dict) -> dict:
    return {**{k: st[k] for k in ("id", "label", "kind", "glyph", "colors", "blurb", "direction")}, "custom": False}


async def _resolve_style(org_id: int, style_id: str) -> Optional[dict]:
    if style_id in _STYLE_BY_ID:
        return _STYLE_BY_ID[style_id]
    if re.fullmatch(r"u\d+", style_id or ""):
        row = await asyncio.to_thread(ads_store.get_user_style, org_id, int(style_id[1:]))
        return _user_style_out(row) if row else None
    return None


@router.get("/studio/api/ads/styles")
async def ads_styles(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    mine = await asyncio.to_thread(ads_store.list_user_styles, _current_org_id(user))
    return {"styles": [_user_style_out(r) for r in mine] + [_style_out(s) for s in STYLES],
            "assistants": [{k: a[k] for k in ("id", "label", "note")} for a in PROMPT_ASSISTANTS],
            "default_assistant": DEFAULT_ASSISTANT,
            "model_prefs": {"image_edit": list(_IMAGE_EDIT_PREFS), "image_t2i": list(_IMAGE_T2I_PREFS),
                            "video": list(_VIDEO_PREFS)}}


def _clean_style_body(body: dict) -> tuple[Optional[dict], Optional[JSONResponse]]:
    label = str(body.get("label") or "").strip()[:ads_store.MAX_STYLE_LABEL_LEN]
    kind = str(body.get("kind") or "")
    direction = str(body.get("direction") or "").strip()
    if not label:
        return None, _err(400, "give the style a name")
    if kind not in ("image", "video"):
        return None, _err(400, "choose Image or Video")
    if len(direction) < ads_store.MIN_STYLE_DIRECTION_LEN:
        return None, _err(400, "describe the style in a sentence or two — its look, mood, camera and sound")
    if len(direction) > ads_store.MAX_STYLE_DIRECTION_LEN:
        return None, _err(400, f"the style text is too long (max {ads_store.MAX_STYLE_DIRECTION_LEN} characters)")
    return {"label": label, "kind": kind, "direction": direction,
            "blurb": str(body.get("blurb") or "").strip()[:140]}, None


@router.post("/studio/api/ads/styles")
async def ads_create_style(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    clean, err = _clean_style_body(body)
    if err:
        return err
    org_id = _current_org_id(user)
    if len(await asyncio.to_thread(ads_store.list_user_styles, org_id)) >= ads_store.MAX_USER_STYLES:
        return _err(400, f"you can save up to {ads_store.MAX_USER_STYLES} styles — delete one first")
    row = await asyncio.to_thread(ads_store.create_user_style, org_id=org_id, user_id=user["id"], **clean)
    return _user_style_out(row)


@router.put("/studio/api/ads/styles/{style_id}")
async def ads_update_style(style_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    clean, err = _clean_style_body(body)
    if err:
        return err
    org_id = _current_org_id(user)
    row = await asyncio.to_thread(ads_store.update_user_style, org_id, style_id, user_id=user["id"],
                                  is_admin=_is_admin(user, org_id), **clean)
    return _user_style_out(row) if row else _err(404, "style not found, or you can't edit it")


@router.delete("/studio/api/ads/styles/{style_id}")
async def ads_delete_style(style_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    ok = await asyncio.to_thread(ads_store.delete_user_style, org_id, style_id, user_id=user["id"],
                                 is_admin=_is_admin(user, org_id))
    return {"ok": True} if ok else _err(404, "style not found, or you can't delete it")


@router.get("/studio/api/ads/media/{key:path}")
async def ads_media(key: str, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if not _valid_element_key(key):
        return _err(404, "not found")
    org_id = _current_org_id(user)
    products = await asyncio.to_thread(ads_store.list_products, org_id)
    ok = any(key in p["image_keys"] for p in products)
    if not ok:
        avatars = await asyncio.to_thread(ads_store.list_avatars, org_id)
        ok = any(key == a["image_key"] for a in avatars)
    if not ok:
        return _err(404, "not found")
    return RedirectResponse(url=r2_uploads.presigned_url_for_key(key, expires_in=300), status_code=302)


@router.get("/studio/api/ads/products")
async def ads_list_products(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    rows = await asyncio.to_thread(ads_store.list_products, _current_org_id(user))
    return {"products": [_product_out(p) for p in rows]}


def _clean_product_body(body: dict) -> tuple[Optional[dict], Optional[JSONResponse]]:
    name = str(body.get("name") or "").strip()[:ads_store.MAX_NAME_LEN]
    if not name:
        return None, _err(400, "product name is required")
    keys = body.get("image_keys") or []
    if not isinstance(keys, list) or not (1 <= len(keys) <= ads_store.MAX_PRODUCT_IMAGES) \
            or not all(_valid_element_key(k) for k in keys):
        return None, _err(400, f"add 1-{ads_store.MAX_PRODUCT_IMAGES} product photos")
    link = str(body.get("link") or "").strip()[:ads_store.MAX_LINK_LEN]
    if link and urlparse(link).scheme not in ("http", "https"):
        return None, _err(400, "product link must start with http:// or https://")
    return {"name": name, "brand": str(body.get("brand") or "").strip()[:ads_store.MAX_BRAND_LEN],
            "description": str(body.get("description") or "").strip()[:ads_store.MAX_DESCRIPTION_LEN],
            "link": link, "image_keys": keys}, None


@router.post("/studio/api/ads/products")
async def ads_create_product(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    clean, err = _clean_product_body(body)
    if err:
        return err
    p = await asyncio.to_thread(ads_store.create_product, org_id=_current_org_id(user), user_id=user["id"], **clean)
    return _product_out(p)


@router.delete("/studio/api/ads/products/{product_id}")
async def ads_delete_product(product_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    ok = await asyncio.to_thread(ads_store.delete_product, org_id, product_id, user_id=user["id"],
                                 is_admin=_is_admin(user, org_id))
    return {"ok": True} if ok else _err(404, "product not found, or you can't delete it")


_MAX_PAGE_BYTES = 2 * 1024 * 1024
_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MIN_IMAGE_BYTES = 4 * 1024
_FETCH_UA = "Mozilla/5.0 (compatible; VideoRouterBot/1.0; +https://videorouter.sh)"


class _MetaParser(HTMLParser):

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, list[str]] = {}
        self.title = ""
        self.imgs: list[str] = []
        self.jsonld: list[str] = []
        self._in_title = False
        self._in_ld = False
        self._ld_buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, []).append(a["content"].strip())
        elif tag == "title":
            self._in_title = True
        elif tag == "img":
            src = a.get("src") or a.get("data-src") or ""
            if src and not src.startswith("data:"):
                self.imgs.append(src)
        elif tag == "script" and "ld+json" in a.get("type", "").lower():
            self._in_ld, self._ld_buf = True, []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_ld:
            self._in_ld = False
            self.jsonld.append("".join(self._ld_buf))

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._in_ld:
            self._ld_buf.append(data)


def _walk_products(node: Any):
    if isinstance(node, list):
        for n in node:
            yield from _walk_products(n)
    elif isinstance(node, dict):
        t = node.get("@type")
        if t == "Product" or (isinstance(t, list) and "Product" in t):
            yield node
        for v in node.values():
            if isinstance(v, (list, dict)):
                yield from _walk_products(v)


def _parse_product_page(page_url: str, markup: str) -> dict:
    p = _MetaParser()
    try:
        p.feed(markup)
    except Exception:
        pass
    first = lambda *ks: next((p.meta[k][0] for k in ks if p.meta.get(k)), "")
    name = first("og:title", "twitter:title") or p.title.strip()
    desc = first("og:description", "twitter:description", "description")
    brand = first("og:site_name")
    images: list[str] = [u for k in ("og:image:secure_url", "og:image", "twitter:image") for u in p.meta.get(k, [])]
    for blob in p.jsonld:
        try:
            data = json.loads(blob)
        except ValueError:
            continue
        for prod in _walk_products(data):
            name = str(prod.get("name") or name)
            desc = str(prod.get("description") or desc)
            b = prod.get("brand")
            brand = str((b.get("name") if isinstance(b, dict) else b) or brand)
            imgs = prod.get("image")
            for im in (imgs if isinstance(imgs, list) else [imgs]):
                images.append(str(im.get("url") if isinstance(im, dict) else im or ""))
            break
    images += [i for i in p.imgs if not re.search(r"(sprite|logo|icon|pixel|tracking|avatar)", i, re.I)][:12]
    seen, out = set(), []
    for u in images:
        u = urljoin(page_url, u.strip())
        if u and u not in seen and urlparse(u).scheme in ("http", "https"):
            seen.add(u)
            out.append(u)
    clean = lambda s: re.sub(r"\s+", " ", html_lib.unescape(s or "")).strip()
    return {"name": clean(name)[:ads_store.MAX_NAME_LEN], "description": clean(desc)[:ads_store.MAX_DESCRIPTION_LEN],
            "brand": clean(brand)[:ads_store.MAX_BRAND_LEN], "images": out}


async def _fetch_public(client: httpx.AsyncClient, url: str, max_bytes: int) -> httpx.Response:
    for _ in range(4):
        await asyncio.to_thread(_assert_public_http_url, url)
        async with client.stream("GET", url, headers={"User-Agent": _FETCH_UA, "Accept": "*/*"},
                                 follow_redirects=False) as resp:
            if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                url = urljoin(url, resp.headers["location"])
                continue
            chunks, size = [], 0
            async for chunk in resp.aiter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise ValueError("response too large")
                chunks.append(chunk)
            resp._content = b"".join(chunks)
            return resp
    raise ValueError("too many redirects")


@router.post("/studio/api/ads/products/from-link")
async def ads_product_from_link(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    url = str(body.get("url") or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    if not url or len(url) > ads_store.MAX_LINK_LEN:
        return _err(400, "enter a product link")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            page = await _fetch_public(client, url, _MAX_PAGE_BYTES)
            if page.status_code >= 400:
                return _err(400, f"couldn't open that link (HTTP {page.status_code}) — add the product manually instead")
            info = _parse_product_page(url, page.text)
            keys: list[str] = []
            for img_url in info["images"][:10]:
                if len(keys) >= ads_store.MAX_PRODUCT_IMAGES:
                    break
                try:
                    r = await _fetch_public(client, img_url, _MAX_IMAGE_BYTES)
                except (ValueError, _UnsafeURLError, httpx.HTTPError):
                    continue
                ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
                if r.status_code >= 400 or not ctype.startswith("image/") or ctype == "image/svg+xml" \
                        or len(r.content) < _MIN_IMAGE_BYTES:
                    continue
                if await asyncio.to_thread(asset_quota.over_quota, user["id"], len(r.content)):
                    break
                name = urlparse(img_url).path.rsplit("/", 1)[-1] or "product.jpg"
                key = await asyncio.to_thread(r2_uploads.upload_element_asset, r.content, name, ctype)
                await asyncio.to_thread(asset_quota.record, user["id"], key, len(r.content))
                keys.append(key)
    except _UnsafeURLError as exc:
        return _err(400, f"that link can't be used: {exc}")
    except (ValueError, httpx.HTTPError) as exc:
        return _err(400, f"couldn't read that link ({exc}) — add the product manually instead")
    return {"name": info["name"], "brand": info["brand"], "description": info["description"], "link": url,
            "image_keys": keys,
            "image_urls": [r2_uploads.presigned_url_for_key(k, expires_in=r2_uploads.ELEMENTS_URL_TTL_SECONDS)
                           for k in keys]}


@router.get("/studio/api/ads/avatars")
async def ads_list_avatars(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    rows = await asyncio.to_thread(ads_store.list_avatars, _current_org_id(user))
    return {"avatars": [_avatar_out(a) for a in rows]}


def _avatar_name(raw: Any, fallback: str) -> str:
    return (str(raw or "").strip() or fallback)[:ads_store.MAX_NAME_LEN]


@router.post("/studio/api/ads/avatars")
async def ads_create_avatar(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    key = body.get("image_key")
    if not _valid_element_key(key):
        return _err(400, "upload a photo first")
    org_id = _current_org_id(user)
    count = len(await asyncio.to_thread(ads_store.list_avatars, org_id))
    a = await asyncio.to_thread(ads_store.create_avatar, org_id=org_id, user_id=user["id"],
                                name=_avatar_name(body.get("name"), f"Avatar {count + 1}"),
                                image_key=key, source="upload")
    return _avatar_out(a)


def _pick_provider(kind: str, prefs: tuple[str, ...], mode: str) -> Optional[dict]:
    catalog = _catalog(kind)
    by_key = {g["key"]: g for g in catalog}
    for key in prefs:
        for p in (by_key.get(key) or {}).get("providers", []):
            if mode in p["modes"]:
                return p
    best: Optional[dict] = None
    for g in catalog:
        for p in g["providers"]:
            if mode in p["modes"] and p.get("price_value") is not None \
                    and (best is None or p["price_value"] < best["price_value"]):
                best = p
    return best


def _closest(options: list[float], want: float) -> float:
    return min(options, key=lambda o: abs(o - want))


def _provider_by_slug(kind: str, slug: str) -> Optional[dict]:
    for g in _catalog(kind):
        for p in g["providers"]:
            if p["slug"] == slug:
                return p
    return None


async def _dispatch_image(api_user: dict, provider: dict, prompt: str, aspect: str, ref_urls: list[str],
                          extra: dict) -> tuple[list[str], Optional[str]]:
    body: dict[str, Any] = {"model": provider["slug"], "prompt": prompt, "n": 1, **extra}
    ratios = provider.get("ratios")
    if aspect and (not ratios or aspect in ratios):
        body["aspect_ratio"] = aspect
    if ref_urls and "reference_to_image" in provider["modes"]:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": u}} for u in ref_urls]
    bg = BackgroundTasks()
    try:
        status, data = _resp_json(await images_unified(_ShimRequest(body, api_user), bg))
    finally:
        await bg()
    if status >= 400:
        return [], _err_message(data, "image generation failed")
    urls = _extract_media_urls(data)
    return urls, (None if urls else "the model returned no image")


async def _run_image(api_user: dict, provider: dict, prompt: str, aspect: str, ref_urls: list[str]) -> tuple[list[str], Optional[str]]:
    body: dict[str, Any] = {"model": provider["slug"], "prompt": prompt, "n": 1}
    ratios = provider.get("ratios")
    if aspect and (not ratios or aspect in ratios):
        body["aspect_ratio"] = aspect
    if ref_urls and "reference_to_image" in provider["modes"]:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": u}} for u in ref_urls]
    bg = BackgroundTasks()
    try:
        status, data = _resp_json(await images_unified(_ShimRequest(body, api_user), bg))
    finally:
        await bg()
    if status >= 400:
        return [], _err_message(data, "image generation failed")
    urls = _extract_media_urls(data)
    if not urls:
        b64 = next((x.get("b64_json") for x in (data.get("data") or []) if isinstance(x, dict) and x.get("b64_json")), None)
        if b64:
            urls = [f"data:image/png;base64,{b64}"]
    return urls, (None if urls else "the model returned no image")


async def _fetch_image_bytes(url: str) -> tuple[bytes, str]:
    if url.startswith("data:"):
        import base64
        head, _, payload = url.partition(",")
        return base64.b64decode(payload), (head[5:].split(";")[0] or "image/png")
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.content, (r.headers.get("content-type") or "image/png").split(";")[0]


@router.post("/studio/api/ads/avatars/generate")
async def ads_generate_avatar(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if auth_store.is_unverified_blocked(user):
        return _unverified_err()
    body, err = await _json_body(request)
    if err:
        return err
    desc = str(body.get("prompt") or "").strip()[:500]
    if len(desc) < 3:
        return _err(400, "describe the person, e.g. “Young UGC creator, 25, curly hair, friendly smile”")
    provider = _pick_provider("image", _IMAGE_T2I_PREFS, "text_to_image")
    if not provider:
        return _err(503, "no image model is available right now", "service_unavailable")
    org_id = _current_org_id(user)
    api_user = auth_store.get_or_create_studio_key(user["id"], org_id)
    prompt = (f"Photorealistic portrait of a real-looking person for use as a recurring on-camera ad "
              f"spokesperson: {desc}. Full upper body, facing the camera with a natural relaxed expression, "
              f"soft natural light, plain uncluttered background, sharp focus on the face, authentic "
              f"candid phone-photo quality, no text, no watermark.")
    urls, error = await _run_image(api_user, provider, prompt, "3:4", [])
    if error:
        return _err(502, error, "upstream_error")
    content, ctype = await _fetch_image_bytes(urls[0])
    if await asyncio.to_thread(asset_quota.over_quota, user["id"], len(content)):
        return await asyncio.to_thread(asset_quota.quota_error, user["id"])
    key = await asyncio.to_thread(r2_uploads.upload_element_asset, content, "avatar.png", ctype)
    await asyncio.to_thread(asset_quota.record, user["id"], key, len(content))
    count = len(await asyncio.to_thread(ads_store.list_avatars, org_id))
    a = await asyncio.to_thread(ads_store.create_avatar, org_id=org_id, user_id=user["id"],
                                name=_avatar_name(body.get("name"), f"Avatar {count + 1}"),
                                image_key=key, source="generated", prompt=desc)
    return _avatar_out(a)


@router.post("/studio/api/ads/avatars/{avatar_id}/pin")
async def ads_pin_avatar(avatar_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    ok = await asyncio.to_thread(ads_store.set_avatar_pinned, _current_org_id(user), avatar_id, bool(body.get("pinned")))
    return {"ok": True} if ok else _err(404, "avatar not found")


@router.delete("/studio/api/ads/avatars/{avatar_id}")
async def ads_delete_avatar(avatar_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    ok = await asyncio.to_thread(ads_store.delete_avatar, org_id, avatar_id, user_id=user["id"],
                                 is_admin=_is_admin(user, org_id))
    return {"ok": True} if ok else _err(404, "avatar not found, or you can't delete it")


_IMAGE_WORDS = re.compile(r"\b(static|poster|banner|image|photo|picture|billboard|thumbnail|flyer)\b", re.I)


def number_attachment_tags(brief: str, before: int, count: int) -> str:
    def swap(m: "re.Match[str]") -> str:
        n = int(m.group(1))
        return f"reference image {before + n}" if 1 <= n <= count else m.group(0)
    return re.sub(r"@image\s?(\d+)(?![A-Za-z0-9_])", swap, brief, flags=re.I)


def _infer_kind(style: Optional[dict], fmt: str, brief: str) -> str:
    if fmt in ("image", "video"):
        return fmt
    if style:
        return style["kind"]
    return "image" if _IMAGE_WORDS.search(brief) else "video"


def _fallback_prompt(kind: str, style: Optional[dict], brief: str, product: Optional[dict],
                     has_avatar: bool, duration: int, speech: bool) -> str:
    parts = []
    if style:
        parts.append(style["direction"])
    if product:
        parts.append(f"The advertised product is “{product['name']}”"
                     + (f" by {product['brand']}" if product["brand"] else "")
                     + (f": {product['description']}" if product["description"] else "")
                     + ". Reproduce the product from the reference image faithfully (shape, colors, packaging, logo).")
    if has_avatar:
        parts.append("The on-camera person is the person shown in the reference image — keep their face and look consistent.")
    if brief:
        parts.append(brief)
    if kind == "video":
        parts.append(f"{duration} seconds, vertical-friendly composition, end on a clear hero shot of the product."
                     + (" Include natural spoken dialogue." if speech else ""))
    else:
        parts.append("Single finished advertisement image, commercial quality.")
    return " ".join(parts)


def _director_system(kind: str, style: Optional[dict], duration: int, aspect: str, speech: bool) -> str:
    direction = style["direction"] if style else "Choose whichever ad treatment best sells this product."
    if kind == "video":
        task = (f"Write ONE prompt for an AI text/reference-to-video model that will render a {duration}-second {aspect} "
                f"video ad. Structure it shot by shot with rough timestamps; specify camera movement, lighting, "
                f"setting and action"
                + ("; include any spoken or sung line verbatim in quotes" if speech else "; no spoken dialogue")
                + ". The final beat must be a clear hero shot of the product.")
    else:
        task = (f"Write ONE prompt for an AI image model that will render a single {aspect} static advertisement. "
                f"Describe composition, setting, lighting and style. If the ad has a headline, give it verbatim in "
                f"quotes (6 words max) and say where it sits.")
    return ("You are a senior performance-marketing creative director who writes production-ready prompts for "
            "generative media models.\n" + task + "\nCreative style to follow: " + direction +
            "\nIf a product reference image is supplied, refer to it as “the product in the reference image” and "
            "require its packaging, colors and logo to be reproduced exactly. If an avatar reference is supplied, "
            "refer to “the person in the reference image” and keep them consistent. Never invent claims, prices or "
            "certifications. Reply with JSON only: {\"title\": \"<3-6 word ad title>\", \"prompt\": \"<the prompt>\"}")


async def _write_prompt(api_user: dict, *, kind: str, style: Optional[dict], brief: str, product: Optional[dict],
                        has_avatar: bool, ref_urls: list[str], duration: int, aspect: str, speech: bool,
                        model: str = LLM_MODEL) -> str:
    fallback = _fallback_prompt(kind, style, brief, product, has_avatar, duration, speech)
    lines = []
    if product:
        lines.append(f"Product: {product['name']}" + (f" (brand: {product['brand']})" if product["brand"] else ""))
        if product["description"]:
            lines.append(f"About the product: {product['description']}")
    if has_avatar:
        lines.append("An avatar (the on-camera person) is supplied as a reference image.")
    lines.append(f"Brief from the advertiser: {brief or '(none — propose the best concept)'}")
    text = "\n".join(lines)
    system = _director_system(kind, style, duration, aspect, speech)
    attempts: list[Any] = []
    if ref_urls:
        attempts.append([{"type": "text", "text": text}] + [{"type": "image_url", "image_url": {"url": u}} for u in ref_urls[:2]])
    attempts.append(text)
    for content in attempts:
        chat_body = {"model": model, "stream": False, "max_tokens": 1200,
                     "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}
        bg = BackgroundTasks()
        try:
            resp = await asyncio.wait_for(chat_completions(_ShimRequest(chat_body, api_user), bg), LLM_TIMEOUT_S)
            status, data = _resp_json(resp)
            if status >= 400:
                continue
            raw = (data["choices"][0]["message"].get("content") or "").strip()
            m = re.search(r"\{.*\}", raw, re.S)
            prompt = str(json.loads(m.group(0)).get("prompt") or "").strip() if m else ""
            if len(prompt) > 20:
                return prompt[:3800]
        except Exception:
            log.warning("ads prompt writer failed", exc_info=True)
        finally:
            try:
                await bg()
            except Exception:
                pass
    return fallback


_TASKS: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    task = asyncio.create_task(coro, context=contextvars.copy_context())
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


def _prompt_cache_key(ctx: dict) -> str:
    st, pr = ctx["style"], ctx["product"]
    blob = json.dumps({"m": ctx["assistant_model"], "k": ctx["kind"], "s": (st or {}).get("direction", ""),
                       "b": ctx["brief"], "p": [pr["id"], pr["name"], pr["brand"], pr["description"]] if pr else None,
                       "a": bool(ctx["avatar"]), "r": len(ctx["ref_urls"]), "d": ctx["duration"], "x": ctx["aspect"],
                       "sp": ctx["speech"]}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


_PROMPT_INFLIGHT: dict[str, "asyncio.Future[str]"] = {}


async def _write_and_store(api_user: dict, ctx: dict, key: str, template: str, args: dict) -> str:
    prompt = await _write_prompt(api_user, ref_urls=ctx["ref_urls"], aspect=ctx["aspect"], model=ctx["assistant_model"], **args)
    if prompt != template:
        await asyncio.to_thread(ads_store.put_cached_prompt, key, prompt, ctx["assistant_model"])
    return prompt


async def _final_prompt(api_user: dict, ctx: dict) -> str:
    kind, style = ctx["kind"], ctx["style"]
    args = dict(kind=kind, style=style, brief=ctx["brief"], product=ctx["product"], has_avatar=bool(ctx["avatar"]),
                duration=ctx["duration"], speech=ctx["speech"])
    template = _fallback_prompt(args["kind"], style, ctx["brief"], ctx["product"], args["has_avatar"], ctx["duration"], ctx["speech"])
    if not ctx["assistant_model"]:
        return template
    key = _prompt_cache_key(ctx)
    cached = await asyncio.to_thread(ads_store.get_cached_prompt, key)
    if cached:
        return cached
    task = _PROMPT_INFLIGHT.get(key)
    if task is None:
        task = asyncio.ensure_future(_write_and_store(api_user, ctx, key, template, args))
        _PROMPT_INFLIGHT[key] = task
        task.add_done_callback(lambda _t, k=key: _PROMPT_INFLIGHT.pop(k, None))
    return await task


async def _run_generation(gen_id: int, api_user: dict, ctx: dict) -> None:
    try:
        kind = ctx["kind"]
        prompt = await _final_prompt(api_user, ctx)
        await asyncio.to_thread(ads_store.update_generation, gen_id, prompt=prompt)
        provider = ctx["provider"]
        if kind == "image":
            urls, error = await _dispatch_image(api_user, provider, prompt, ctx["aspect"], ctx["ref_urls"],
                                                ctx["image_extra"])
            await asyncio.to_thread(ads_store.update_generation, gen_id, status="completed" if urls else "failed",
                                    media_urls=urls, error=error)
            return
        body: dict[str, Any] = {"model": provider["slug"], "prompt": prompt, "aspect_ratio": ctx["aspect"],
                                "duration_secs": ctx["duration_secs"]}
        if ctx["resolution"]:
            body["resolution"] = ctx["resolution"]
        if ctx["pinned"]:
            body["provider"] = {"allow_fallbacks": False}
        refs = ctx["ref_urls"]
        if refs:
            if "reference_to_video" in provider["modes"]:
                body["input_references"] = [{"type": "image_url", "image_url": {"url": u}} for u in refs]
            elif "image_to_video" in provider["modes"]:
                body["start_image_url"] = refs[0]
        bg = BackgroundTasks()
        try:
            status, data = _resp_json(await videos_create(_ShimRequest(body, api_user), bg))
        finally:
            await bg()
        if status >= 400 or not data.get("id"):
            await asyncio.to_thread(ads_store.update_generation, gen_id, status="failed",
                                    error=_err_message(data, "video generation failed"))
            return
        await asyncio.to_thread(ads_store.update_generation, gen_id, video_id=str(data["id"]))
    except Exception as exc:
        log.exception("ads generation %s crashed", gen_id)
        await asyncio.to_thread(ads_store.update_generation, gen_id, status="failed", error=f"generation failed: {exc}")


@router.post("/studio/api/ads/generate")
async def ads_generate(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if auth_store.is_unverified_blocked(user):
        return _unverified_err()
    body, err = await _json_body(request)
    if err:
        return err
    org_id = _current_org_id(user)
    brief = str(body.get("brief") or "").strip()[:MAX_BRIEF_LEN]
    style = await _resolve_style(org_id, str(body.get("style_id") or ""))
    if body.get("style_id") and not style:
        return _err(400, "that style no longer exists")
    product = avatar = None
    if body.get("product_id") is not None:
        product = await asyncio.to_thread(ads_store.get_product, org_id, int(body["product_id"]))
        if not product:
            return _err(400, "that product no longer exists")
    if body.get("avatar_id") is not None:
        avatar = await asyncio.to_thread(ads_store.get_avatar, org_id, int(body["avatar_id"]))
        if not avatar:
            return _err(400, "that avatar no longer exists")
    if not (brief or style or product):
        return _err(400, "describe your ad, or pick a style or a product")
    kind = _infer_kind(style, str(body.get("format") or ""), brief)
    aspect = str(body.get("aspect_ratio") or "")
    if not _ASPECT_RE.match(aspect):
        aspect = "9:16" if kind == "video" else "1:1"
    try:
        want_dur = max(1.0, min(60.0, float(body.get("duration") or 8)))
    except (TypeError, ValueError):
        want_dur = 8.0
    speech = bool(body.get("speech", True))
    assistant = _ASSISTANT_BY_ID.get(str(body.get("assistant") or DEFAULT_ASSISTANT))
    if not assistant:
        return _err(400, "unknown prompt assistant")
    try:
        n_images = max(1, min(MAX_IMAGES_PER_REQUEST, int(body.get("n") or 1)))
    except (TypeError, ValueError):
        n_images = 1

    ref_keys: list[str] = []
    if avatar:
        ref_keys.append(avatar["image_key"])
    if product:
        ref_keys += product["image_keys"]
    own_start = len(ref_keys)
    for k in (body.get("extra_image_keys") or [])[:3]:
        if _valid_element_key(k):
            ref_keys.append(k)
    tagged_brief = number_attachment_tags(brief, own_start, len(ref_keys) - own_start)
    has_refs = bool(ref_keys)

    model_slug = str(body.get("model") or "").strip()
    if model_slug:
        provider = await asyncio.to_thread(_provider_by_slug, kind, model_slug)
        if not provider:
            return _err(400, f"model '{model_slug}' isn't available for {kind} ads")
        modes = provider["modes"]
        if kind == "image":
            ok = ("reference_to_image" if has_refs else "text_to_image") in modes
        else:
            ok = ("reference_to_video" in modes or "image_to_video" in modes) if has_refs else "text_to_video" in modes
        if not ok:
            return _err(400, "This model can't use reference images — pick another model or remove the product, "
                             "avatar and attachments." if has_refs else
                        "This model needs a reference image — attach a product, avatar or image, or pick another model.")
    elif kind == "image":
        provider = _pick_provider("image", _IMAGE_EDIT_PREFS, "reference_to_image") if has_refs \
            else _pick_provider("image", _IMAGE_T2I_PREFS, "text_to_image")
    else:
        mode = "reference_to_video" if has_refs else "text_to_video"
        provider = _pick_provider("video", _VIDEO_PREFS, mode) or (
            _pick_provider("video", _VIDEO_PREFS, "image_to_video") if has_refs else None)
    if not provider:
        return _err(503, f"no {kind} model is available right now", "service_unavailable")

    pinned = user.get("fallback_strategy") == "pinned"
    image_extra: dict[str, Any] = {}
    resolution = None
    duration_secs: float = 0
    if kind == "image":
        max_refs = 4
        image_extra["n"] = n_images
        tiers, quals = provider.get("img_tiers") or [], provider.get("img_qualities") or []
        if str(body.get("resolution") or "") in tiers:
            image_extra["resolution"] = str(body["resolution"])
        if str(body.get("quality") or "") in quals:
            image_extra["quality"] = str(body["quality"])
        if pinned:
            image_extra["provider"] = {"allow_fallbacks": False}
    else:
        caps = _video_caps(provider["slug"])
        max_refs = int((caps.refs or {}).get("images") or 1)
        durs = provider.get("durations")
        duration_secs = _closest(durs, want_dur) if durs else want_dur
        res_opts = provider.get("resolutions") or []
        want_res = str(body.get("resolution") or "")
        resolution = want_res if want_res in res_opts else (
            "720p" if "720p" in res_opts else (provider.get("default_resolution") or (res_opts[0] if res_opts else None)))
    ref_keys = ref_keys[:max(1, min(max_refs, 5))]
    ref_urls = [u for u in (_element_media_ref_url(k) for k in ref_keys) if u]

    gen = await asyncio.to_thread(
        ads_store.create_generation, org_id=org_id, user_id=user["id"], style_id=(style or {}).get("id", ""),
        kind=kind, brief=brief, prompt="", model=provider["slug"], product_id=product["id"] if product else None,
        avatar_id=avatar["id"] if avatar else None, aspect_ratio=aspect)
    api_user = auth_store.get_or_create_studio_key(user["id"], org_id)
    ctx = {"kind": kind, "style": style, "brief": tagged_brief, "product": product, "avatar": avatar, "ref_urls": ref_urls,
           "duration": int(round(duration_secs or want_dur)), "duration_secs": duration_secs, "aspect": aspect,
           "speech": speech, "provider": provider, "resolution": resolution, "image_extra": image_extra,
           "pinned": pinned, "assistant_model": assistant["model"]}
    _spawn(_run_generation(gen["id"], api_user, ctx))
    return _gen_out(gen, (style or {}).get("label"))


async def _advance_video(g: dict, api_user: dict) -> dict:
    status, data = _resp_json(await videos_status(g["video_id"], _ShimRequest({}, api_user)))
    if status >= 400:
        return g
    st = data.get("status")
    if st in ("completed", "succeeded"):
        urls = _extract_media_urls(data)
        if urls:
            await asyncio.to_thread(ads_store.update_generation, g["id"], status="completed", media_urls=urls)
            return {**g, "status": "completed", "media_urls": urls}
    elif st == "failed":
        msg = _err_message(data, "video generation failed")
        await asyncio.to_thread(ads_store.update_generation, g["id"], status="failed", error=msg)
        return {**g, "status": "failed", "error": msg}
    return g


@router.get("/studio/api/ads/generations")
async def ads_list_generations(request: Request, limit: int = 30, offset: int = 0):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    rows = await asyncio.to_thread(ads_store.list_generations, org_id, max(1, min(limit, 60)), max(0, offset))
    api_user = None
    out = []
    custom_labels = {f"u{r['id']}": r["label"] for r in await asyncio.to_thread(ads_store.list_user_styles, org_id)}
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    for g in rows:
        if g["status"] == "pending":
            if g.get("video_id"):
                api_user = api_user or auth_store.get_or_create_studio_key(user["id"], org_id)
                try:
                    g = await _advance_video(g, api_user)
                except Exception:
                    log.warning("ads video poll failed", exc_info=True)
            else:
                try:
                    age = (now - datetime.fromisoformat(g["created_at"])).total_seconds()
                except ValueError:
                    age = 0
                if age > PENDING_GRACE_S and not any(not t.done() for t in _TASKS):
                    await asyncio.to_thread(ads_store.update_generation, g["id"], status="failed",
                                            error="generation was interrupted — please try again")
                    g = {**g, "status": "failed", "error": "generation was interrupted — please try again"}
        out.append(_gen_out(g, custom_labels.get(g["style_id"])))
    return {"generations": out}
