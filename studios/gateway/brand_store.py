"""Brand kits (palette, fonts, tone, logo) and the products saved under each one. One kit per org is active."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from database import connection

BRAND_FIELDS = ("name", "tagline", "primary_color", "secondary_color", "accent_color", "bg_color",
                "display_font", "body_font", "tone", "guidelines", "logo_key", "logo_url_external")
PRODUCT_FIELDS = ("name", "category", "description", "price", "cta_text", "image_keys")

_BRAND_COLS = "id, org_id, user_id, " + ", ".join(BRAND_FIELDS) + ", is_active, created_at, updated_at"
_PRODUCT_COLS = "id, org_id, brand_id, " + ", ".join(PRODUCT_FIELDS) + ", created_at"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS brand_kits (
                id                SERIAL PRIMARY KEY,
                org_id            INTEGER NOT NULL,
                user_id           INTEGER NOT NULL,
                name              TEXT NOT NULL,
                tagline           TEXT NOT NULL DEFAULT '',
                primary_color     TEXT NOT NULL DEFAULT '#D92B7A',
                secondary_color   TEXT NOT NULL DEFAULT '#24112F',
                accent_color      TEXT NOT NULL DEFAULT '#F4C95D',
                bg_color          TEXT NOT NULL DEFAULT '#FAF8F6',
                display_font      TEXT NOT NULL DEFAULT 'Unbounded',
                body_font         TEXT NOT NULL DEFAULT 'Golos Text',
                tone              TEXT NOT NULL DEFAULT '',
                guidelines        TEXT NOT NULL DEFAULT '',
                logo_key          TEXT,                            -- uploaded logo in the library
                logo_url_external TEXT,                            -- or a fixed URL, e.g. /assets/brand/logo.png
                is_active         INTEGER NOT NULL DEFAULT 0,
                created_at        TEXT NOT NULL,
                updated_at        TEXT NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_brand_kits_org ON brand_kits(org_id, id DESC)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS brand_products (
                id          SERIAL PRIMARY KEY,
                org_id      INTEGER NOT NULL,
                brand_id    INTEGER NOT NULL,
                name        TEXT NOT NULL,
                category    TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                price       TEXT NOT NULL DEFAULT '',
                cta_text    TEXT NOT NULL DEFAULT '',
                image_keys  TEXT NOT NULL DEFAULT '[]',
                created_at  TEXT NOT NULL
            )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_brand_products_brand ON brand_products(org_id, brand_id, id)")


def _brand_out(row: dict, products: list[dict]) -> dict:
    d = dict(row)
    d["is_active"] = bool(d["is_active"])
    d["products"] = products
    return d


def _product_out(row: dict) -> dict:
    d = dict(row)
    d["image_keys"] = json.loads(d.get("image_keys") or "[]")
    return d


def _products(conn, org_id: int, brand_ids: list[int]) -> dict[int, list[dict]]:
    by_brand: dict[int, list[dict]] = {b: [] for b in brand_ids}
    if brand_ids:
        rows = conn.execute(f"SELECT {_PRODUCT_COLS} FROM brand_products WHERE org_id = %s AND brand_id = ANY(%s) "
                            "ORDER BY id", (org_id, brand_ids)).fetchall()
        for r in rows:
            by_brand[r["brand_id"]].append(_product_out(r))
    return by_brand


def list_brands(org_id: int) -> list[dict]:
    with connection() as conn:
        rows = conn.execute(f"SELECT {_BRAND_COLS} FROM brand_kits WHERE org_id = %s ORDER BY id DESC",
                            (org_id,)).fetchall()
        products = _products(conn, org_id, [r["id"] for r in rows])
    return [_brand_out(r, products[r["id"]]) for r in rows]


def get_brand(org_id: int, brand_id: int) -> Optional[dict]:
    with connection() as conn:
        row = conn.execute(f"SELECT {_BRAND_COLS} FROM brand_kits WHERE id = %s AND org_id = %s",
                           (brand_id, org_id)).fetchone()
        return _brand_out(row, _products(conn, org_id, [brand_id])[brand_id]) if row else None


def active_brand_id(org_id: int) -> Optional[int]:
    with connection() as conn:
        row = conn.execute("SELECT id FROM brand_kits WHERE org_id = %s AND is_active = 1 ORDER BY id DESC LIMIT 1",
                           (org_id,)).fetchone()
    return row["id"] if row else None


def create_brand(org_id: int, user_id: int, fields: dict) -> dict:
    """`fields` holds BRAND_FIELDS already checked by the caller. The org's first kit becomes the active one."""
    cols = [f for f in BRAND_FIELDS if f in fields]
    now = _now()
    with connection() as conn:
        first = conn.execute("SELECT 1 FROM brand_kits WHERE org_id = %s LIMIT 1", (org_id,)).fetchone() is None
        row = conn.execute(
            f"INSERT INTO brand_kits (org_id, user_id, {', '.join(cols)}, is_active, created_at, updated_at) "
            f"VALUES (%s, %s, {', '.join(['%s'] * len(cols))}, %s, %s, %s) RETURNING {_BRAND_COLS}",
            (org_id, user_id, *[fields[c] for c in cols], 1 if first else 0, now, now)).fetchone()
    return _brand_out(row, [])


def update_brand(org_id: int, brand_id: int, fields: dict) -> Optional[dict]:
    cols = [f for f in BRAND_FIELDS if f in fields]
    if cols:
        with connection() as conn:
            conn.execute(f"UPDATE brand_kits SET {', '.join(c + ' = %s' for c in cols)}, updated_at = %s "
                         "WHERE id = %s AND org_id = %s", (*[fields[c] for c in cols], _now(), brand_id, org_id))
    return get_brand(org_id, brand_id)


def activate_brand(org_id: int, brand_id: int) -> bool:
    with connection() as conn:
        if conn.execute("SELECT 1 FROM brand_kits WHERE id = %s AND org_id = %s", (brand_id, org_id)).fetchone() is None:
            return False
        conn.execute("UPDATE brand_kits SET is_active = CASE WHEN id = %s THEN 1 ELSE 0 END WHERE org_id = %s",
                     (brand_id, org_id))
    return True


def delete_brand(org_id: int, brand_id: int) -> bool:
    """Deletes the kit and its products. If it was the active kit, the newest remaining kit takes over."""
    with connection() as conn:
        cur = conn.execute("DELETE FROM brand_kits WHERE id = %s AND org_id = %s", (brand_id, org_id))
        if cur.rowcount == 0:
            return False
        conn.execute("DELETE FROM brand_products WHERE brand_id = %s AND org_id = %s", (brand_id, org_id))
        if conn.execute("SELECT 1 FROM brand_kits WHERE org_id = %s AND is_active = 1", (org_id,)).fetchone() is None:
            conn.execute("UPDATE brand_kits SET is_active = 1 WHERE id = "
                         "(SELECT MAX(id) FROM brand_kits WHERE org_id = %s)", (org_id,))
    return True


def add_product(org_id: int, brand_id: int, fields: dict) -> Optional[dict]:
    """`fields` holds PRODUCT_FIELDS already checked by the caller; `image_keys` is a list."""
    cols = [f for f in PRODUCT_FIELDS if f in fields]
    values = [json.dumps(fields[c]) if c == "image_keys" else fields[c] for c in cols]
    with connection() as conn:
        if conn.execute("SELECT 1 FROM brand_kits WHERE id = %s AND org_id = %s", (brand_id, org_id)).fetchone() is None:
            return None
        row = conn.execute(
            f"INSERT INTO brand_products (org_id, brand_id, {', '.join(cols)}, created_at) "
            f"VALUES (%s, %s, {', '.join(['%s'] * len(cols))}, %s) RETURNING {_PRODUCT_COLS}",
            (org_id, brand_id, *values, _now())).fetchone()
    return _product_out(row)


def delete_product(org_id: int, product_id: int) -> bool:
    with connection() as conn:
        cur = conn.execute("DELETE FROM brand_products WHERE id = %s AND org_id = %s", (product_id, org_id))
        return cur.rowcount > 0
