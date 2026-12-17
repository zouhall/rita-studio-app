"""Files a studio keeps (product photos, avatars, reference clips) and where the page loads them from,
plus the Elements library: saved characters, locations, props, styles and voices you call with @handle."""

from __future__ import annotations

import asyncio
import mimetypes
from pathlib import Path
from typing import Any, Optional

from fastapi import Request, UploadFile
from fastapi.responses import JSONResponse

import library
from gateway import elements_store, r2_uploads

from ._router import router
from .core import _auth_err, _current_org_id, _gate, _json_body

_AUDIO_EXT_TYPES = {".wav": "audio/wav", ".wave": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
                    ".aac": "audio/aac", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg",
                    ".flac": "audio/flac", ".webm": "audio/webm", ".mp4": "audio/mp4"}

# The bundled RITA pictures an Element may start from. They are copied into your library when used,
# so a generation reads them like any other upload.
_RITA_ASSETS = Path(__file__).resolve().parents[3] / "web" / "assets" / "rita"
_RITA_PREFIX = "/assets/rita/"

# The legacy pickers filter on these tags (media-picker.js MP_CATS).
_CATEGORY_TAG = {"character": "characters", "location": "scenes", "prop": "items", "style": "styles",
                 "voice": "voices"}
_TAG_CATEGORY = {"characters": "character", "animals": "character", "scenes": "location", "items": "prop",
                 "costumes": "prop", "styles": "style", "effects": "style", "voices": "voice"}

_STARTER_CAST = [
    {"name": "Anastasia", "category": "character", "refs": ["casting-anastasia.jpg"], "tags": ["casting", "model"],
     "description": "Editorial fashion model. Keep the same face, bone structure, hair colour and length, "
                    "and skin tone in every shot."},
    {"name": "Elara", "category": "character", "refs": ["casting-elara.jpg"], "tags": ["casting", "model"],
     "description": "Editorial fashion model. Keep the same face, hair and skin tone; natural, soft makeup."},
    {"name": "Jiae", "category": "character", "refs": ["casting-jiae.jpg"], "tags": ["casting", "model"],
     "description": "Editorial fashion model. Keep the same face, hairstyle and skin tone in every shot."},
    {"name": "Maria", "category": "character", "refs": ["casting-maria.jpg"], "tags": ["casting", "model"],
     "description": "Editorial fashion model. Keep the same face, hair and skin tone in every shot."},
    {"name": "Sandra", "category": "character", "refs": ["casting-sandra.jpg"], "tags": ["casting", "model"],
     "description": "Editorial fashion model. Keep the same face, hair and skin tone in every shot."},
    {"name": "Mimi", "category": "character", "refs": ["mimi-sheet.webp"], "tags": ["mascot", "rita"],
     "description": "RITA's mascot, drawn as on the character sheet: same proportions, colours and outfit."},
    {"name": "Portofino", "category": "location", "refs": ["worlds-portofino.webp"], "tags": ["italy", "riviera"],
     "description": "A yacht deck off the Portofino coast: cream cushions, steel rail, deep blue sea, pastel "
                    "hillside villas behind, bright summer sun."},
    {"name": "Blue Bag", "handle": "blue-bag", "category": "prop", "refs": ["blue-bag-desert.webp"],
     "tags": ["bag", "product"],
     "description": "The blue leather handbag: keep its exact shape, colour, hardware and stitching."},
]


def _element_media_url(key: Optional[str]) -> Optional[str]:
    return r2_uploads.presigned_url_for_key(key) if key else None


_element_media_ref_url = _element_media_url


def _platform_preset_media_url(key: Optional[str]) -> Optional[str]:
    return None


def _valid_element_key(key: Any) -> bool:
    return (isinstance(key, str) and key.startswith(r2_uploads.ELEMENTS_PREFIX)
            and library.file_path(key) is not None)


def _import_rita_asset(name: str) -> Optional[str]:
    path = (_RITA_ASSETS / name).resolve()
    if path.parent != _RITA_ASSETS.resolve() or not path.is_file():
        return None
    content_type = mimetypes.guess_type(path.name)[0] or ""
    if not content_type.startswith("image/"):
        return None
    return r2_uploads.upload_element_asset(path.read_bytes(), path.name, content_type)


def _media_key(value: Any, kind: str) -> Optional[str]:
    """A stored key from what the page sends: an Element key, one of your /files/ links, or a bundled
    /assets/rita/ picture (copied into your library). None when it is none of those or the wrong kind."""
    if not isinstance(value, str):
        return None
    value = value.split("?", 1)[0].strip()
    if value.startswith(_RITA_PREFIX):
        return _import_rita_asset(value[len(_RITA_PREFIX):]) if kind == "image" else None
    if value.startswith("/files/"):
        value = r2_uploads.ELEMENTS_PREFIX + value.rsplit("/", 1)[-1]
    path = library.file_path(value) if value.startswith(r2_uploads.ELEMENTS_PREFIX) else None
    return value if path and library.content_type_of(path).startswith(kind + "/") else None


def _element_out(el: dict) -> dict:
    """One Element as every page reads it: the Elements Studio fields plus the names the older pickers use."""
    ref_urls = [_element_media_url(k) for k in el["ref_keys"]]
    cover_url = _element_media_url(el["cover_key"])
    voice_url = _element_media_url(el["voice_key"])
    return {
        "id": el["id"], "name": el["name"], "handle": el["handle"], "mention": "@" + el["handle"],
        "category": el["category"], "type": el["category"], "tag": _CATEGORY_TAG[el["category"]],
        "tags": el["tags"], "description": el["description"],
        "cover_key": el["cover_key"], "ref_keys": el["ref_keys"], "voice_key": el["voice_key"],
        "cover_url": cover_url, "image_url": cover_url, "preview_url": cover_url, "frontal_url": cover_url,
        "ref_urls": ref_urls, "refs": ref_urls, "image_urls": ref_urls, "ref_image_urls": ref_urls,
        "video_url": None, "ref_video_url": None,
        "voice_url": voice_url,
        "voice": {"name": el["name"], "ref_audio_url": voice_url} if voice_url else None,
        "created_at": el["created_at"], "updated_at": el["updated_at"],
    }


def _bad(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"message": message}})


def _parse_fields(body: Any, partial: bool) -> tuple[dict, Optional[str]]:
    """Turn the page's JSON into store arguments. Returns (fields, error message)."""
    if not isinstance(body, dict):
        return {}, "Send the Element as a JSON object."
    out: dict = {}
    if "name" in body or not partial:
        name = body.get("name")
        name = name.strip() if isinstance(name, str) else ""
        if not 1 <= len(name) <= 60:
            return {}, "Give the Element a name (up to 60 characters)."
        out["name"] = name
    if "category" in body or "tag" in body or not partial:
        raw = body.get("category") or body.get("type") or body.get("tag") or ""
        category = raw if raw in elements_store.CATEGORIES else _TAG_CATEGORY.get(raw)
        if not category:
            return {}, "Pick a category: character, location, prop, style or voice."
        out["category"] = category
    if "handle" in body:
        handle = body.get("handle")
        handle = handle.strip().lstrip("@").lower() if isinstance(handle, str) else ""
        if handle and not elements_store.HANDLE_RE.match(handle):
            return {}, "A handle uses up to 32 lowercase letters, digits, - or _."
        if handle:
            out["handle"] = handle
        elif partial:
            return {}, "A handle can't be empty."
    if "description" in body:
        description = body.get("description")
        description = description.strip() if isinstance(description, str) else ""
        if len(description) > 2000:
            return {}, "Keep the description under 2000 characters."
        out["description"] = description
    if "tags" in body:
        raw = body.get("tags")
        raw = raw.split(",") if isinstance(raw, str) else raw if isinstance(raw, list) else []
        tags = [t.strip().lstrip("#").lower()[:32] for t in raw if isinstance(t, str) and t.strip()]
        out["tags"] = list(dict.fromkeys(tags))[:12]
    images = body.get("ref_keys", body.get("ref_urls"))
    if images is not None:
        if not isinstance(images, list) or len(images) > elements_store.MAX_REFS:
            return {}, f"Add up to {elements_store.MAX_REFS} reference pictures."
        keys = [_media_key(v, "image") for v in images]
        if None in keys:
            return {}, "One of the reference pictures isn't in your library any more. Upload it again."
        out["ref_keys"] = keys
    cover = body.get("cover_key", body.get("cover_url"))
    if cover is not None or "cover_key" in body:
        key = _media_key(cover, "image") if cover else None
        if cover and not key:
            return {}, "The cover picture isn't in your library any more. Upload it again."
        out["cover_key"] = key
    voice = body.get("voice_key", body.get("voice_url"))
    if voice is not None or "voice_key" in body:
        key = _media_key(voice, "audio") if voice else None
        if voice and not key:
            return {}, "The voice sample isn't in your library any more. Upload it again."
        out["voice_key"] = key
    return out, None


@router.post("/studio/api/elements/upload")
async def studio_element_upload(request: Request, file: UploadFile):
    if not _gate(request):
        return _auth_err()
    content_type = (file.content_type or "").split(";")[0]
    if not content_type.startswith(("image/", "video/", "audio/")):
        content_type = _AUDIO_EXT_TYPES.get(Path(file.filename or "").suffix.lower(), content_type)
    prefix = content_type.split("/")[0] + "/"
    if prefix not in ("image/", "video/", "audio/") or content_type not in library.EXTENSIONS:
        return _bad("Add an image, video or audio file.")
    content = await file.read(r2_uploads.MAX_UPLOAD_BYTES_BY_PREFIX[prefix] + 1)
    if len(content) > r2_uploads.MAX_UPLOAD_BYTES_BY_PREFIX[prefix]:
        return _bad("That file is too large.")
    key = r2_uploads.upload_element_asset(content, file.filename or "upload", content_type)
    return {"key": key, "url": _element_media_url(key), "type": prefix[:-1]}


@router.get("/studio/api/elements")
async def studio_elements_list(request: Request, category: Optional[str] = None, q: Optional[str] = None):
    user = _gate(request)
    if not user:
        return _auth_err()
    category = category if category in elements_store.CATEGORIES else _TAG_CATEGORY.get(category or "")
    rows = await asyncio.to_thread(elements_store.list_elements, _current_org_id(user), category, q)
    return {"elements": [_element_out(r) for r in rows]}


@router.post("/studio/api/elements")
async def studio_elements_create(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    fields, message = await asyncio.to_thread(_parse_fields, body, False)
    if message:
        return _bad(message)
    try:
        el = await asyncio.to_thread(elements_store.create_element, org_id=_current_org_id(user),
                                     user_id=user["id"], **fields)
    except elements_store.HandleTaken:
        return _bad(f"@{fields.get('handle')} is already used by another Element.", 409)
    return JSONResponse(status_code=201, content={"element": _element_out(el)})


@router.post("/studio/api/elements/presets")
async def studio_elements_presets(request: Request):
    """Add the RITA starter cast. Elements whose @handle you already use are left alone."""
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)

    def seed() -> list[dict]:
        added = []
        for preset in reversed(_STARTER_CAST):   # the list shows newest first, so the cast leads
            handle = preset.get("handle") or elements_store.slugify(preset["name"])
            if elements_store.handle_taken(org_id, handle):
                continue
            keys = [k for k in (_import_rita_asset(n) for n in preset["refs"]) if k]
            try:
                added.append(elements_store.create_element(
                    org_id=org_id, user_id=user["id"], name=preset["name"], handle=handle,
                    category=preset["category"], description=preset["description"], tags=preset["tags"],
                    ref_keys=keys))
            except elements_store.HandleTaken:
                continue
        return added

    added = await asyncio.to_thread(seed)
    return {"added": [_element_out(el) for el in added]}


@router.patch("/studio/api/elements/{element_id}")
async def studio_elements_update(request: Request, element_id: int):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    fields, message = await asyncio.to_thread(_parse_fields, body, True)
    if message:
        return _bad(message)
    try:
        el = await asyncio.to_thread(elements_store.update_element, _current_org_id(user), element_id, **fields)
    except elements_store.HandleTaken:
        return _bad(f"@{fields.get('handle')} is already used by another Element.", 409)
    if not el:
        return _bad("That Element no longer exists.", 404)
    return {"element": _element_out(el)}


@router.delete("/studio/api/elements/{element_id}")
async def studio_elements_delete(request: Request, element_id: int):
    user = _gate(request)
    if not user:
        return _auth_err()
    if not await asyncio.to_thread(elements_store.delete_element, _current_org_id(user), element_id):
        return _bad("That Element no longer exists.", 404)
    return {"ok": True}
