"""Saved Elements (characters, locations, props, styles, voices) you call into a prompt with @handle,
plus the studios' view of your cloned voices (saved on the Audio page)."""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from typing import Iterable, Optional

import library
from context import current
from database import connection

CATEGORIES = ("character", "location", "prop", "style", "voice")
MAX_REFS = 4   # a front photo plus up to 3 more angles (the 3-Photo Character Lock)
HANDLE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

_COLS = ("id, org_id, user_id, name, handle, category, description, tags, cover_key, ref_keys, voice_key, "
         "created_at, updated_at")


class HandleTaken(ValueError):
    """Another Element in this workspace already answers to this @handle."""


def list_voices(org_id: int) -> list[dict]:
    return [{"id": v["id"], "name": v["name"], "is_preset": False, "tts_ref": f"{v['model']}:{v['voice']}",
             "sample_key": "elements-media/" + v["sample"]} for v in library.list_voices(current.get()[0].id)]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def slugify(text: str) -> str:
    """'Ana Lúcia 2' -> 'ana-lucia-2'. Empty when nothing usable is left."""
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9_-]+", "-", ascii_text.lower()).strip("-_")
    return re.sub(r"-{2,}", "-", slug)[:32].rstrip("-_")


def init_db() -> None:
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS studio_elements (
                id          SERIAL PRIMARY KEY,
                org_id      INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                name        TEXT NOT NULL,
                handle      TEXT NOT NULL,                   -- what you type after @, unique per org
                category    TEXT NOT NULL,                   -- character | location | prop | style | voice
                description TEXT NOT NULL DEFAULT '',        -- prompt DNA: what must stay the same
                tags        TEXT NOT NULL DEFAULT '[]',
                cover_key   TEXT,                            -- the main picture, always also in ref_keys
                ref_keys    TEXT NOT NULL DEFAULT '[]',      -- up to 4 pictures
                voice_key   TEXT,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            )""")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_studio_elements_handle "
                     "ON studio_elements(org_id, handle)")


def _out(row: dict) -> dict:
    d = dict(row)
    d["tags"] = json.loads(d.get("tags") or "[]")
    d["ref_keys"] = json.loads(d.get("ref_keys") or "[]")
    return d


def _media(cover_key: Optional[str], ref_keys: Iterable[str]) -> tuple[Optional[str], list[str]]:
    """The cover is always the first reference, and there are never more than MAX_REFS."""
    refs = list(dict.fromkeys(k for k in ref_keys if k))
    if cover_key:
        refs = [cover_key] + [k for k in refs if k != cover_key]
    refs = refs[:MAX_REFS]
    return (refs[0] if refs else None), refs


def _free_handle(conn, org_id: int, base: str, exclude_id: Optional[int] = None) -> str:
    taken = {r["handle"] for r in conn.execute(
        "SELECT handle FROM studio_elements WHERE org_id = %s AND id != %s AND handle LIKE %s",
        (org_id, exclude_id or 0, base + "%")).fetchall()}
    if base not in taken:
        return base
    n = 2
    while f"{base[:28]}-{n}" in taken:
        n += 1
    return f"{base[:28]}-{n}"


def _check_handle(conn, org_id: int, handle: str, exclude_id: Optional[int] = None) -> None:
    if conn.execute("SELECT 1 FROM studio_elements WHERE org_id = %s AND handle = %s AND id != %s",
                    (org_id, handle, exclude_id or 0)).fetchone():
        raise HandleTaken(handle)


def list_elements(org_id: int, category: Optional[str] = None, q: Optional[str] = None) -> list[dict]:
    where, args = ["org_id = %s"], [org_id]
    if category:
        where.append("category = %s")
        args.append(category)
    for word in (q or "").lower().split():
        where.append("(LOWER(name) LIKE %s OR handle LIKE %s OR LOWER(description) LIKE %s OR LOWER(tags) LIKE %s)")
        args.extend([f"%{word}%"] * 4)
    with connection() as conn:
        rows = conn.execute(f"SELECT {_COLS} FROM studio_elements WHERE {' AND '.join(where)} "
                            "ORDER BY updated_at DESC, id DESC", args).fetchall()
    return [_out(r) for r in rows]


def get_element(org_id: int, element_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_COLS} FROM studio_elements WHERE id = %s AND org_id = %s",
                           (element_id, org_id)).fetchone()
    return _out(row) if row else None


def handle_taken(org_id: int, handle: str) -> bool:
    with connection() as conn:
        return conn.execute("SELECT 1 FROM studio_elements WHERE org_id = %s AND handle = %s",
                            (org_id, handle)).fetchone() is not None


def create_element(*, org_id: int, user_id: int, name: str, category: str, handle: Optional[str] = None,
                   description: str = "", tags: Iterable[str] = (), cover_key: Optional[str] = None,
                   ref_keys: Iterable[str] = (), voice_key: Optional[str] = None) -> dict:
    """An explicit handle must be free (HandleTaken otherwise); one made from the name gets -2, -3… instead."""
    cover_key, refs = _media(cover_key, ref_keys)
    now = _now()
    try:
        with connection() as conn:
            if handle:
                _check_handle(conn, org_id, handle)
            else:
                handle = _free_handle(conn, org_id, slugify(name) or "element")
            row = conn.execute(
                f"""INSERT INTO studio_elements (org_id, user_id, name, handle, category, description, tags,
                                                 cover_key, ref_keys, voice_key, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_COLS}""",
                (org_id, user_id, name, handle, category, description, json.dumps(list(tags)), cover_key,
                 json.dumps(refs), voice_key, now, now)).fetchone()
    except sqlite3.IntegrityError as exc:   # a second writer got there first
        raise HandleTaken(handle) from exc
    return _out(row)


_UNSET = object()


def update_element(org_id: int, element_id: int, *, name=_UNSET, handle=_UNSET, category=_UNSET,
                   description=_UNSET, tags=_UNSET, cover_key=_UNSET, ref_keys=_UNSET,
                   voice_key=_UNSET) -> Optional[dict]:
    """Change only what is passed. Renaming keeps the @handle, so prompts that use it still work."""
    try:
        with connection() as conn:
            row = conn.execute(f"SELECT {_COLS} FROM studio_elements WHERE id = %s AND org_id = %s",
                               (element_id, org_id)).fetchone()
            if not row:
                return None
            old = _out(row)
            sets: dict = {}
            if name is not _UNSET:
                sets["name"] = name
            if handle is not _UNSET and handle != old["handle"]:
                _check_handle(conn, org_id, handle, element_id)
                sets["handle"] = handle
            if category is not _UNSET:
                sets["category"] = category
            if description is not _UNSET:
                sets["description"] = description
            if tags is not _UNSET:
                sets["tags"] = json.dumps(list(tags))
            if voice_key is not _UNSET:
                sets["voice_key"] = voice_key
            if cover_key is not _UNSET or ref_keys is not _UNSET:
                refs = old["ref_keys"] if ref_keys is _UNSET else list(ref_keys)
                cover = cover_key if cover_key is not _UNSET else (old["cover_key"] if old["cover_key"] in refs
                                                                   else None)
                sets["cover_key"], refs = _media(cover, refs)
                sets["ref_keys"] = json.dumps(refs)
            if not sets:
                return old
            sets["updated_at"] = _now()
            row = conn.execute(
                f"UPDATE studio_elements SET {', '.join(k + ' = %s' for k in sets)} "
                f"WHERE id = %s AND org_id = %s RETURNING {_COLS}",
                (*sets.values(), element_id, org_id)).fetchone()
    except sqlite3.IntegrityError as exc:
        raise HandleTaken(handle) from exc
    return _out(row)


def delete_element(org_id: int, element_id: int) -> bool:
    with connection() as conn:
        return conn.execute("DELETE FROM studio_elements WHERE id = %s AND org_id = %s",
                            (element_id, org_id)).rowcount > 0
