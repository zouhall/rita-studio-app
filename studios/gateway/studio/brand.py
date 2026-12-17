"""Brand Kit routes: saved palettes, fonts, tone, logo and products that every studio can pull into a prompt."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Optional

from fastapi import Request, UploadFile
from fastapi.responses import JSONResponse

import library
from gateway import brand_store, r2_uploads

from ._router import router
from .core import _auth_err, _current_org_id, _gate, _json_body
from .elements import _element_media_url, _valid_element_key

FONTS = ("Unbounded", "Golos Text", "Playfair Display", "Inter", "JetBrains Mono", "Space Grotesk")
COLOR_FIELDS = ("primary_color", "secondary_color", "accent_color", "bg_color")
TEXT_LIMITS = {"name": 80, "tagline": 160, "tone": 400, "guidelines": 2000}
PRODUCT_LIMITS = {"name": 80, "category": 60, "description": 1000, "price": 40, "cta_text": 40}
MAX_PRODUCT_IMAGES = 6
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_EXTERNAL_URL = re.compile(r"^(/assets/|/files/|https://)[^\s\"'<>]{1,490}$")


def _bad(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"message": message}})


def _brand_fields(body: Any, creating: bool) -> tuple[Optional[dict], Optional[str]]:
    """The brand fields present in `body`, checked and trimmed; or an error message."""
    if not isinstance(body, dict):
        return None, "Send a JSON object."
    out: dict = {}
    for f, limit in TEXT_LIMITS.items():
        if f in body:
            v = body[f]
            if not isinstance(v, str):
                return None, f"{f} must be text."
            out[f] = v.strip()[:limit]
    if creating and not out.get("name"):
        return None, "Give the brand a name."
    if "name" in out and not out["name"]:
        return None, "The brand name can't be empty."
    for f in COLOR_FIELDS:
        if f in body:
            if not isinstance(body[f], str) or not _HEX.match(body[f]):
                return None, f"{f} must be a hex color like #D92B7A."
            out[f] = body[f].upper()
    for f in ("display_font", "body_font"):
        if f in body:
            if body[f] not in FONTS:
                return None, f"{f} must be one of: {', '.join(FONTS)}."
            out[f] = body[f]
    if "logo_key" in body:
        key = body["logo_key"] or None
        if key is not None and not _valid_element_key(key):
            return None, "That logo upload was not found. Upload it again."
        out["logo_key"] = key
    if "logo_url_external" in body:
        url = body["logo_url_external"] or None
        if url is not None and not (isinstance(url, str) and _EXTERNAL_URL.match(url)):
            return None, "The logo link must start with /assets/, /files/ or https://."
        out["logo_url_external"] = url
    return out, None


def _product_fields(body: Any) -> tuple[Optional[dict], Optional[str]]:
    if not isinstance(body, dict):
        return None, "Send a JSON object."
    out: dict = {}
    for f, limit in PRODUCT_LIMITS.items():
        v = body.get(f, "")
        if not isinstance(v, (str, int, float)) or isinstance(v, bool):
            return None, f"{f} must be text."
        out[f] = str(v).strip()[:limit]
    if not out["name"]:
        return None, "Give the product a name."
    keys = body.get("image_keys") or []
    if not isinstance(keys, list) or len(keys) > MAX_PRODUCT_IMAGES or not all(_valid_element_key(k) for k in keys):
        return None, f"Add up to {MAX_PRODUCT_IMAGES} uploaded product photos."
    out["image_keys"] = keys
    return out, None


def _brand_out(b: dict) -> dict:
    d = dict(b)
    d["logo_url"] = _element_media_url(b.get("logo_key")) or b.get("logo_url_external") or None
    d["products"] = [_product_out(p) for p in b.get("products", [])]
    return d


def _product_out(p: dict) -> dict:
    d = dict(p)
    d["image_urls"] = [_element_media_url(k) for k in p.get("image_keys", [])]
    return d


@router.get("/studio/api/brands")
async def brands_list(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    brands = await asyncio.to_thread(brand_store.list_brands, org_id)
    active = next((b["id"] for b in brands if b["is_active"]), None)
    return {"brands": [_brand_out(b) for b in brands], "active_brand_id": active, "fonts": list(FONTS)}


@router.post("/studio/api/brands")
async def brands_create(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    fields, msg = _brand_fields(body, creating=True)
    if msg:
        return _bad(msg)
    brand = await asyncio.to_thread(brand_store.create_brand, _current_org_id(user), user["id"], fields)
    return {"brand": _brand_out(brand)}


@router.post("/studio/api/brands/upload")
async def brands_upload(request: Request, file: UploadFile):
    if not _gate(request):
        return _auth_err()
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if not content_type.startswith("image/") or content_type not in library.EXTENSIONS:
        return _bad("Add an image file (PNG, JPG, WebP…).")
    limit = r2_uploads.MAX_UPLOAD_BYTES_BY_PREFIX["image/"]
    content = await file.read(limit + 1)
    if len(content) > limit:
        return _bad("That image is too large.")
    key = await asyncio.to_thread(r2_uploads.upload_element_asset, content, file.filename or "upload", content_type)
    return {"key": key, "url": _element_media_url(key)}


@router.patch("/studio/api/brands/{brand_id}")
async def brands_update(request: Request, brand_id: int):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    fields, msg = _brand_fields(body, creating=False)
    if msg:
        return _bad(msg)
    brand = await asyncio.to_thread(brand_store.update_brand, _current_org_id(user), brand_id, fields)
    return {"brand": _brand_out(brand)} if brand else _bad("Brand not found.", 404)


@router.post("/studio/api/brands/{brand_id}/activate")
async def brands_activate(request: Request, brand_id: int):
    user = _gate(request)
    if not user:
        return _auth_err()
    ok = await asyncio.to_thread(brand_store.activate_brand, _current_org_id(user), brand_id)
    return {"ok": True, "active_brand_id": brand_id} if ok else _bad("Brand not found.", 404)


@router.delete("/studio/api/brands/{brand_id}")
async def brands_delete(request: Request, brand_id: int):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    ok = await asyncio.to_thread(brand_store.delete_brand, org_id, brand_id)
    if not ok:
        return _bad("Brand not found.", 404)
    return {"ok": True, "active_brand_id": await asyncio.to_thread(brand_store.active_brand_id, org_id)}


@router.post("/studio/api/brands/{brand_id}/products")
async def brands_add_product(request: Request, brand_id: int):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    fields, msg = _product_fields(body)
    if msg:
        return _bad(msg)
    product = await asyncio.to_thread(brand_store.add_product, _current_org_id(user), brand_id, fields)
    return {"product": _product_out(product)} if product else _bad("Brand not found.", 404)


@router.delete("/studio/api/brands/products/{product_id}")
async def brands_delete_product(request: Request, product_id: int):
    user = _gate(request)
    if not user:
        return _auth_err()
    ok = await asyncio.to_thread(brand_store.delete_product, _current_org_id(user), product_id)
    return {"ok": True} if ok else _bad("Product not found.", 404)
