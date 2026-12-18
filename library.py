"""Your library: SQLite (local dev) or PlanetScale Postgres (`DATABASE_URL`) index, plus local/Cloudflare R2 files."""

from __future__ import annotations

import contextvars
import json
import mimetypes
import os
import re
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

import db
import hosted
import storage

DATA = Path(os.environ.get("DATA_DIR") or Path(__file__).parent / "data").resolve()
FILES = DATA / "files"
FILE_NAME = re.compile(r"^[0-9a-f]{32}\.[a-z0-9]{2,5}$")
EXTENSIONS = {
    "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif", "image/avif": "avif",
    "image/heic": "heic", "image/heif": "heif", "video/mp4": "mp4", "video/webm": "webm", "video/quicktime": "mov",
    "audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "audio/mp4": "m4a", "audio/aac": "aac",
    "audio/ogg": "ogg", "audio/flac": "flac", "audio/webm": "weba", "model/gltf-binary": "glb",
}
TYPES = {ext: kind for kind, ext in EXTENSIONS.items()}

_lock = threading.Lock()
_pg_initialized = False

# Hosted / multi-user isolation: whose library this request works with
tenant: contextvars.ContextVar[str] = contextvars.ContextVar("library_tenant", default="")
tenant_hooks: list[Callable[[], None]] = []
_known_tenants: set[str] = set()


def _cur_tenant() -> str:
    if not hosted.HOSTED and not db.is_postgres():
        return ""
    return tenant.get() or hosted.NO_KEY


def data_dir() -> Path:
    """Where the current library's SQLite files live (used in SQLite mode)."""
    if not hosted.HOSTED:
        return DATA
    return DATA / "tenants" / (tenant.get() or hosted.NO_KEY)


def ensure_tenant(name: str) -> None:
    """Ensure tables exist for this visitor/user the first time this process sees them."""
    if not name or name in _known_tenants:
        return
    if db.is_postgres():
        init()
        token = tenant.set(name)
        try:
            for hook in tenant_hooks:
                hook()
        finally:
            tenant.reset(token)
        _known_tenants.add(name)
        return
    if not hosted.HOSTED:
        return
    token = tenant.set(name)
    try:
        data_dir().mkdir(parents=True, exist_ok=True)
        _create_tables()
        for hook in tenant_hooks:
            hook()
    finally:
        tenant.reset(token)
    _known_tenants.add(name)


def used_bytes() -> int:
    """Storage used by the current tenant/workspace."""
    t = _cur_tenant()
    with _db() as conn:
        row = conn.execute("SELECT COALESCE(SUM(size_bytes), 0) AS total FROM files_meta WHERE tenant = ?", (t,)).fetchone()
        tracked = int(row["total"] or 0) if row else 0
    if tracked > 0 or storage.enabled():
        return tracked
    # Legacy fallback for existing local SQLite files created before files_meta existed
    names: set[str] = set()
    with _db() as conn:
        for r in conn.execute("SELECT media FROM creations WHERE tenant = ?", (t,)):
            names.update(str(u).rsplit("/", 1)[-1] for u in json.loads(r["media"] or "[]"))
        names.update(r["file"] for r in conn.execute("SELECT file FROM uploads WHERE tenant = ?", (t,)))
        names.update(r["sample"] for r in conn.execute("SELECT sample FROM voices WHERE tenant = ?", (t,)))
    total = 0
    for name in names:
        p = FILES / name
        if p.is_file():
            total += p.stat().st_size
    return total


class LibraryError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@contextmanager
def _db() -> Iterator[db.PGConnection | db.SQLiteConnection]:
    if db.is_postgres():
        with db.connect(DATA / "library.db") as conn:
            yield conn
        return
    with _lock:
        with db.connect(data_dir() / "library.db") as conn:
            yield conn


def init() -> None:
    global _pg_initialized
    FILES.mkdir(parents=True, exist_ok=True)
    if db.is_postgres():
        if _pg_initialized:
            return
        with _lock:
            if not _pg_initialized:
                _create_tables()
                _pg_initialized = True
        return
    if not hosted.HOSTED:
        _create_tables()


def _ensure_column(conn, table: str, col: str, ddl: str) -> None:
    if conn.is_pg:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {ddl}")
        return
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def _create_tables() -> None:
    with _db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS creations (
                id TEXT PRIMARY KEY, tenant TEXT NOT NULL DEFAULT '', ts TEXT NOT NULL, provider TEXT NOT NULL,
                mode TEXT NOT NULL, model TEXT NOT NULL, status INTEGER NOT NULL, running INTEGER NOT NULL DEFAULT 0,
                prompt TEXT NOT NULL DEFAULT '', error TEXT, params TEXT, tool TEXT NOT NULL DEFAULT '',
                job_id TEXT, media TEXT NOT NULL DEFAULT '[]');
            CREATE INDEX IF NOT EXISTS creations_job ON creations (job_id);
            CREATE TABLE IF NOT EXISTS uploads (
                id INTEGER PRIMARY KEY AUTOINCREMENT, tenant TEXT NOT NULL DEFAULT '', file TEXT NOT NULL,
                media_type TEXT NOT NULL, filename TEXT, created_at TEXT NOT NULL, in_drive INTEGER NOT NULL DEFAULT 0,
                folder_id TEXT);
            CREATE TABLE IF NOT EXISTS folders (
                id TEXT PRIMARY KEY, tenant TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, parent_id TEXT,
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS voices (
                id INTEGER PRIMARY KEY AUTOINCREMENT, tenant TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL,
                name TEXT NOT NULL, voice TEXT NOT NULL, model TEXT NOT NULL, sample TEXT NOT NULL,
                created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS workflows (
                id INTEGER PRIMARY KEY AUTOINCREMENT, tenant TEXT NOT NULL DEFAULT '', name TEXT NOT NULL,
                steps TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS files_meta (
                name TEXT PRIMARY KEY, tenant TEXT NOT NULL DEFAULT '', size_bytes INTEGER NOT NULL DEFAULT 0,
                content_type TEXT NOT NULL DEFAULT 'application/octet-stream', created_at TEXT NOT NULL);
        """)
        for tbl in ("creations", "uploads", "folders", "voices", "workflows"):
            _ensure_column(conn, tbl, "tenant", "TEXT NOT NULL DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS creations_tenant_ts ON creations (tenant, ts DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS uploads_tenant_id ON uploads (tenant, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS files_meta_tenant ON files_meta (tenant)")
        if not db.is_postgres():
            conn.execute("UPDATE creations SET running = 0, status = 500, error = 'Interrupted: the app was restarted.' "
                         "WHERE running = 1")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── files ────────────────────────────────────────────────────────────────────────────────
def save_file(content: bytes, content_type: str, fallback_ext: str = "bin") -> str:
    """Store bytes under a random name (local cache + Cloudflare R2 when configured); returns `/files/<name>`."""
    ct = (content_type or "").split(";")[0].strip().lower()
    ext = EXTENSIONS.get(ct, fallback_ext)
    if hosted.HOSTED and used_bytes() + len(content) > hosted.QUOTA_BYTES:
        raise LibraryError(413, f"Your storage is full ({hosted.QUOTA_BYTES // 2**20} MB). Delete some creations or "
                                "uploads to make room.")
    name = f"{uuid.uuid4().hex}.{ext}"
    FILES.mkdir(parents=True, exist_ok=True)
    partial = FILES / (name + ".part")
    partial.write_bytes(content)
    partial.replace(FILES / name)
    mime = ct or TYPES.get(ext) or mimetypes.guess_type(name)[0] or "application/octet-stream"
    if storage.enabled():
        storage.put_bytes(name, content, mime)
    try:
        with _db() as conn:
            conn.execute(
                "INSERT INTO files_meta (name, tenant, size_bytes, content_type, created_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT (name) DO NOTHING",
                (name, _cur_tenant(), len(content), mime, now()),
            )
    except Exception:
        pass
    return f"/files/{name}"


def file_path(url_or_name: str) -> Optional[Path]:
    name = url_or_name.rsplit("/", 1)[-1]
    if not FILE_NAME.match(name):
        return None
    path = FILES / name
    if path.is_file():
        return path
    return storage.fetch_to_local(name, path)


def delete_file(url_or_name: str) -> None:
    name = url_or_name.rsplit("/", 1)[-1]
    if not FILE_NAME.match(name):
        return
    p = FILES / name
    if p.is_file():
        try:
            p.unlink()
        except OSError:
            pass
    if storage.enabled():
        storage.delete_object(name)
    try:
        with _db() as conn:
            conn.execute("DELETE FROM files_meta WHERE name = ?", (name,))
    except Exception:
        pass


def content_type_of(path: Path) -> str:
    ext = path.suffix.lstrip(".")
    return TYPES.get(ext) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


# ── creations ────────────────────────────────────────────────────────────────────────────
def add_creation(*, provider: str, mode: str, body: dict, params: Optional[dict], tool: str, running: bool = False,
                 job_id: Optional[str] = None, status: int = 200, error: Optional[str] = None) -> str:
    creation_id = "local_" + uuid.uuid4().hex
    with _db() as conn:
        conn.execute(
            "INSERT INTO creations (id, tenant, ts, provider, mode, model, status, running, prompt, error, params, tool, job_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (creation_id, _cur_tenant(), now(), provider, mode, str(body.get("model") or ""), status, int(running),
             str(body.get("prompt") or ""), error, json.dumps(params) if params else None, tool, job_id))
    return creation_id


def finish_creation(creation_id: str, media: Optional[list[str]] = None, error: Optional[str] = None,
                    status: int = 500) -> None:
    with _db() as conn:
        if error:
            conn.execute("UPDATE creations SET running = 0, status = ?, error = ? WHERE id = ?",
                         (status, error, creation_id))
        else:
            conn.execute("UPDATE creations SET running = 0, status = 200, error = NULL, media = ? WHERE id = ?",
                         (json.dumps(media or []), creation_id))


def set_params(creation_id: str, params: dict) -> None:
    with _db() as conn:
        conn.execute("UPDATE creations SET params = ? WHERE id = ?", (json.dumps(params), creation_id))


def _creation(row) -> dict:
    d = dict(row)
    d.pop("tenant", None)
    return {**d, "media": json.loads(d["media"]), "params": json.loads(d["params"]) if d["params"] else None}


def creation_by_job(provider: str, job_id: str) -> Optional[dict]:
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM creations WHERE tenant = ? AND provider = ? AND job_id = ?",
            (_cur_tenant(), provider, job_id),
        ).fetchone()
    return _creation(row) if row else None


def creation_by_id(ref: str) -> Optional[dict]:
    """A creation by its own id or by its job id."""
    with _db() as conn:
        row = conn.execute(
            "SELECT * FROM creations WHERE tenant = ? AND (id = ? OR job_id = ?) LIMIT 1",
            (_cur_tenant(), ref, ref),
        ).fetchone()
    return _creation(row) if row else None


def pending_jobs() -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT * FROM creations WHERE tenant = ? AND job_id IS NOT NULL AND status < 400 AND media = '[]'",
            (_cur_tenant(),),
        ).fetchall()
    return [_creation(r) for r in rows]


def running_ids() -> list[str]:
    with _db() as conn:
        return [r["id"] for r in conn.execute("SELECT id FROM creations WHERE tenant = ? AND running = 1", (_cur_tenant(),))]


def list_creations(*, limit: int, offset: int, tool: str = "", kind: str = "", query: str = "",
                   modes: tuple = ("images", "video")) -> list[dict]:
    """Pictures and videos by default; audio has its own lists (`modes`)."""
    where, args = ["tenant = ?", f"mode IN ({','.join('?' * len(modes))})"], [_cur_tenant(), *modes]
    if tool:
        where.append("tool = ?")
        args.append(tool)
    if kind:
        where.append("mode = ?")
        args.append("images" if kind == "image" else kind)
    for word in query.split():
        where.append("LOWER(prompt || ' ' || model) LIKE LOWER(?) ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM creations WHERE {' AND '.join(where)} ORDER BY ts DESC LIMIT ? OFFSET ?",
                            (*args, limit, offset)).fetchall()
    return [_creation(r) for r in rows]


def count_creations(modes: tuple, query: str = "") -> int:
    where, args = ["tenant = ?", f"mode IN ({','.join('?' * len(modes))})", "running = 0", "status < 400"], [_cur_tenant(), *modes]
    for word in query.split():
        where.append("LOWER(prompt || ' ' || model) LIKE LOWER(?) ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        return int(conn.execute(f"SELECT COUNT(*) FROM creations WHERE {' AND '.join(where)}", args).fetchone()[0])


def finished_creations(modes: tuple, *, limit: int, offset: int, query: str = "") -> list[dict]:
    where, args = ["tenant = ?", f"mode IN ({','.join('?' * len(modes))})", "running = 0", "status < 400"], [_cur_tenant(), *modes]
    for word in query.split():
        where.append("LOWER(prompt || ' ' || model) LIKE LOWER(?) ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM creations WHERE {' AND '.join(where)} ORDER BY ts DESC LIMIT ? OFFSET ?",
                            (*args, limit, offset)).fetchall()
    return [_creation(r) for r in rows]


def _like(word: str) -> str:
    return "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


# ── uploads and folders (My Drive) ───────────────────────────────────────────────────────
def add_upload(url: str, media_type: str, filename: Optional[str], in_drive: bool, folder_id: Optional[str]) -> None:
    with _db() as conn:
        if folder_id:
            _folder(conn, folder_id)
        conn.execute(
            "INSERT INTO uploads (tenant, file, media_type, filename, created_at, in_drive, folder_id) VALUES (?,?,?,?,?,?,?)",
            (_cur_tenant(), url.rsplit("/", 1)[-1], media_type, filename, now(), int(in_drive), folder_id or None),
        )


def list_uploads(*, limit: int, offset: int, drive: bool = False, folder: str = "", query: str = "") -> list[dict]:
    where, args = ["tenant = ?"], [_cur_tenant()]
    if drive or folder:
        where.append("in_drive = 1")
    if folder == "root":
        where.append("folder_id IS NULL")
    elif folder:
        where.append("folder_id = ?")
        args.append(folder)
    for word in query.split():
        where.append("LOWER(COALESCE(filename, '')) LIKE LOWER(?) ESCAPE '\\'")
        args.append(_like(word))
    with _db() as conn:
        rows = conn.execute(f"SELECT * FROM uploads WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ? OFFSET ?",
                            (*args, limit, offset)).fetchall()
    return [{"id": r["id"], "url": f"/files/{r['file']}", "media_type": r["media_type"], "filename": r["filename"],
             "ts": r["created_at"], "in_drive": bool(r["in_drive"]), "folder_id": r["folder_id"], "expires_at": None}
            for r in rows]


def move_upload(upload_id: int, folder_id: Optional[str]) -> None:
    with _db() as conn:
        if folder_id:
            _folder(conn, folder_id)
        if not conn.execute(
            "UPDATE uploads SET folder_id = ?, in_drive = 1 WHERE tenant = ? AND id = ?",
            (folder_id, _cur_tenant(), upload_id),
        ).rowcount:
            raise LibraryError(404, "upload not found")


def delete_upload(upload_id: int) -> None:
    with _db() as conn:
        row = conn.execute("SELECT file FROM uploads WHERE tenant = ? AND id = ?", (_cur_tenant(), upload_id)).fetchone()
        if not row:
            raise LibraryError(404, "upload not found")
        conn.execute("DELETE FROM uploads WHERE tenant = ? AND id = ?", (_cur_tenant(), upload_id))
    delete_file(row["file"])


def _folder(conn, folder_id: str):
    row = conn.execute("SELECT * FROM folders WHERE tenant = ? AND id = ?", (_cur_tenant(), folder_id)).fetchone()
    if not row:
        raise LibraryError(404, "That folder no longer exists.")
    return row


def list_folders() -> list[dict]:
    t = _cur_tenant()
    with _db() as conn:
        rows = conn.execute(
            "SELECT f.id, f.name, f.parent_id, f.created_at, COUNT(u.id) AS uploads FROM folders f "
            "LEFT JOIN uploads u ON u.folder_id = f.id AND u.tenant = f.tenant "
            "WHERE f.tenant = ? GROUP BY f.id, f.name, f.parent_id, f.created_at ORDER BY LOWER(f.name), f.id",
            (t,),
        ).fetchall()
    return [dict(r) for r in rows]


def _clean_name(name: Any) -> str:
    cleaned = name.strip() if isinstance(name, str) else ""
    if not cleaned or not cleaned.isprintable() or len(cleaned) > 100:
        raise LibraryError(400, "Enter a folder name of up to 100 characters.")
    return cleaned


def create_folder(name: Any, parent_id: Optional[str]) -> dict:
    folder = {"id": uuid.uuid4().hex, "tenant": _cur_tenant(), "name": _clean_name(name),
              "parent_id": parent_id or None, "created_at": now()}
    with _db() as conn:
        if parent_id:
            _folder(conn, parent_id)
        conn.execute(
            "INSERT INTO folders (id, tenant, name, parent_id, created_at) VALUES (:id, :tenant, :name, :parent_id, :created_at)",
            folder,
        )
    return {k: v for k, v in folder.items() if k != "tenant"} | {"uploads": 0}


def update_folder(folder_id: str, changes: dict) -> dict:
    with _db() as conn:
        folder = dict(_folder(conn, folder_id))
        if changes.get("name") is not None:
            folder["name"] = _clean_name(changes["name"])
        if "parent_id" in changes:
            parent = changes["parent_id"] or None
            step = parent
            while step:   # a folder cannot go inside itself or inside one of its own folders
                if step == folder_id:
                    raise LibraryError(400, "A folder cannot be moved into itself.")
                step = _folder(conn, step)["parent_id"]
            folder["parent_id"] = parent
        conn.execute(
            "UPDATE folders SET name = :name, parent_id = :parent_id WHERE tenant = :tenant AND id = :id",
            folder,
        )
    folder.pop("tenant", None)
    return folder


def delete_folder(folder_id: str) -> None:
    """Removes the folder; what was inside moves up to its parent."""
    t = _cur_tenant()
    with _db() as conn:
        parent = _folder(conn, folder_id)["parent_id"]
        conn.execute("UPDATE folders SET parent_id = ? WHERE tenant = ? AND parent_id = ?", (parent, t, folder_id))
        conn.execute("UPDATE uploads SET folder_id = ? WHERE tenant = ? AND folder_id = ?", (parent, t, folder_id))
        conn.execute("DELETE FROM folders WHERE tenant = ? AND id = ?", (t, folder_id))


# ── cloned voices ────────────────────────────────────────────────────────────────────────
def add_voice(provider: str, name: str, voice: str, model: str, sample_url: str) -> int:
    with _db() as conn:
        return db.insert_id(
            conn,
            "INSERT INTO voices (tenant, provider, name, voice, model, sample, created_at) VALUES (?,?,?,?,?,?,?)",
            (_cur_tenant(), provider, name, voice, model, sample_url.rsplit("/", 1)[-1], now()),
        )


def list_voices(provider: str) -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT * FROM voices WHERE tenant = ? AND provider = ? ORDER BY id DESC",
            (_cur_tenant(), provider),
        ).fetchall()
    return [{**{k: v for k, v in dict(r).items() if k != "tenant"}, "sample_url": f"/files/{r['sample']}"} for r in rows]


def delete_voice(voice_id: int) -> None:
    """Forgets the voice here and removes the recording."""
    with _db() as conn:
        row = conn.execute("SELECT sample FROM voices WHERE tenant = ? AND id = ?", (_cur_tenant(), voice_id)).fetchone()
        if not row:
            raise LibraryError(404, "voice not found")
        conn.execute("DELETE FROM voices WHERE tenant = ? AND id = ?", (_cur_tenant(), voice_id))
    delete_file(row["sample"])


# ── workflows: a saved chain of generation steps ──────────────
MAX_WORKFLOWS, MAX_STEPS = 200, 20


def list_workflows() -> list[dict]:
    with _db() as conn:
        rows = conn.execute("SELECT * FROM workflows WHERE tenant = ? ORDER BY updated_at DESC", (_cur_tenant(),)).fetchall()
    return [{"id": r["id"], "name": r["name"], "steps": json.loads(r["steps"]), "updated_at": r["updated_at"]} for r in rows]


def save_workflow(workflow_id: Optional[int], name: str, steps: object) -> int:
    name = str(name or "").strip()[:80]
    if not name:
        raise LibraryError(400, "Give the workflow a name.")
    if not isinstance(steps, list) or len(steps) > MAX_STEPS or not all(isinstance(s, dict) for s in steps):
        raise LibraryError(400, f"A workflow has up to {MAX_STEPS} steps.")
    text = json.dumps(steps)
    if len(text) > 200_000:
        raise LibraryError(400, "That workflow is too large.")
    t = _cur_tenant()
    with _db() as conn:
        if workflow_id:
            done = conn.execute(
                "UPDATE workflows SET name = ?, steps = ?, updated_at = ? WHERE tenant = ? AND id = ?",
                (name, text, now(), t, workflow_id),
            )
            if not done.rowcount:
                raise LibraryError(404, "That workflow is not in your library.")
            return workflow_id
        if int(conn.execute("SELECT COUNT(*) FROM workflows WHERE tenant = ?", (t,)).fetchone()[0]) >= MAX_WORKFLOWS:
            raise LibraryError(400, f"You can keep up to {MAX_WORKFLOWS} workflows: delete one first.")
        return db.insert_id(
            conn,
            "INSERT INTO workflows (tenant, name, steps, created_at, updated_at) VALUES (?,?,?,?,?)",
            (t, name, text, now(), now()),
        )


def delete_workflow(workflow_id: int) -> None:
    with _db() as conn:
        conn.execute("DELETE FROM workflows WHERE tenant = ? AND id = ?", (_cur_tenant(), workflow_id))
