"""Production Remote MCP Server (Streamable HTTP `2025-03-26` + `2024-11-05`) for RITA STUDIO.

Mounted directly at `/mcp` (`POST`, `GET`, `DELETE`) with discovery at `/.well-known/mcp.json`.
Authenticated via personal Bearer API keys (`Authorization: Bearer rita_sk_...`) or session cookie,
enforcing full per-user workspace isolation, R2/library persistence, and daily spend quotas.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

import accounts as auth
import hosted
import library
import quota
from common import provider_and_key
from providers import ProviderError
from saving import collect_video, keep, publish_local

router = APIRouter()

SERVER_INFO = {"name": "rita-studio", "version": "2.0.0"}
SUPPORTED_PROTOCOLS = ("2025-03-26", "2024-11-05")
_SESSIONS: dict[str, dict[str, Any]] = {}


def _base_url(request: Request) -> str:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
    return f"{proto}://{host}{hosted.BASE}"


def _abs_url(request: Request, path: str) -> str:
    if not path or path.startswith(("http://", "https://")):
        return path
    return _base_url(request) + (path if path.startswith("/") else "/" + path)


def _cat_bucket(m: dict[str, Any]) -> str:
    cat = (m.get("category") or "").lower()
    slug = (m.get("slug") or "").lower()
    if "3d" in cat:
        return "3d"
    if "lora" in cat or "train" in cat:
        return "lora"
    if "lip" in slug or "lipsync" in slug or "audio to video" in cat:
        return "lipsync"
    if "audio" in cat:
        return "audio"
    if "text to text" in cat:
        return "text"
    if "video to video" in cat:
        return "v2v"
    if "video" in cat:
        return "video"
    if "image to image" in cat:
        return "i2i"
    if "image" in cat:
        return "image"
    return "other"


TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_models",
        "description": "Search and filter all 920 live RITA Engine models (image, video, 3D, audio/music, lip sync, LoRA, text/agent) with prices and input schemas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keyword, creator, or model slug fragment (e.g. 'kling', 'flux', 'meshy', 'veo', 'suno')"},
                "category": {
                    "type": "string",
                    "enum": ["all", "image", "i2i", "video", "v2v", "audio", "lipsync", "3d", "lora", "text", "other"],
                    "default": "all",
                },
                "limit": {"type": "integer", "default": 25, "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "get_model_schema",
        "description": "Get exact input_fields, required_fields, pricing, creator, and description for any of the 920 live models by slug.",
        "inputSchema": {
            "type": "object",
            "required": ["model"],
            "properties": {"model": {"type": "string", "description": "Exact live model slug from search_models"}},
        },
    },
    {
        "name": "generate_image",
        "description": "Generate one or more images via RITA Engine, save them to your RITA STUDIO library, and return public URLs.",
        "inputSchema": {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "prompt": {"type": "string", "description": "Detailed visual prompt"},
                "model": {"type": "string", "description": "Live image model slug (default: flux-schnell)", "default": "flux-schnell"},
                "aspect_ratio": {"type": "string", "enum": ["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3"], "default": "1:1"},
                "n": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
                "image_url": {"type": "string", "description": "Optional reference image URL for image-to-image/editing models"},
            },
        },
    },
    {
        "name": "generate_video",
        "description": "Generate a video (text-to-video or image-to-video) via RITA Engine. Waits up to wait_secs or returns a job_id to poll with check_job.",
        "inputSchema": {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "prompt": {"type": "string", "description": "Shot description, motion, lighting, and camera direction"},
                "model": {"type": "string", "description": "Live video model slug (default: kling-v2.1-standard-t2v)", "default": "kling-v2.1-standard-t2v"},
                "duration": {"type": "integer", "description": "Clip length in seconds (e.g. 5 or 10)", "default": 5},
                "aspect_ratio": {"type": "string", "enum": ["16:9", "9:16", "1:1", "4:3", "3:4"], "default": "16:9"},
                "resolution": {"type": "string", "enum": ["480p", "720p", "1080p"], "default": "720p"},
                "start_image_url": {"type": "string", "description": "Optional starting frame image URL for image-to-video models"},
                "wait_secs": {"type": "number", "description": "Seconds to wait before returning job_id (default 25, max 120)", "default": 25},
            },
        },
    },
    {
        "name": "run_model",
        "description": "Run ANY of the 920 live RITA Engine models (3D Meshy/Tripo, LoRA training, audio/music, lip sync, upscalers, background removal, LLMs) with custom inputs.",
        "inputSchema": {
            "type": "object",
            "required": ["model", "inputs"],
            "properties": {
                "model": {"type": "string", "description": "Exact live model slug"},
                "inputs": {"type": "object", "description": "Input payload matching the model's input_fields"},
                "wait_secs": {"type": "number", "description": "Seconds to wait for async jobs (default 30, max 120)", "default": 30},
            },
        },
    },
    {
        "name": "check_job",
        "description": "Check the status of an async video, 3D, audio, or generic model job by job_id and collect finished URLs.",
        "inputSchema": {
            "type": "object",
            "required": ["job_id"],
            "properties": {"job_id": {"type": "string", "description": "Job ID returned by generate_video or run_model"}},
        },
    },
    {
        "name": "list_creations",
        "description": "List or search your recent creations (images, videos, audio, 3D assets) in RITA STUDIO.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["all", "image", "video", "audio", "model"], "default": "all"},
                "query": {"type": "string", "description": "Optional search terms matching prompt or model"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15},
            },
        },
    },
    {
        "name": "list_brand_kits",
        "description": "List your Brand Kits (palette, fonts, tone of voice, logo, and products) so creatives stay strictly on-brand.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "create_share_link",
        "description": "Create a public client review & approval link (/share/<token>) for any generated image or video.",
        "inputSchema": {
            "type": "object",
            "required": ["media_url"],
            "properties": {
                "media_url": {"type": "string", "description": "Asset URL (e.g. /files/... or full URL from generate_image/generate_video)"},
                "title": {"type": "string", "default": "Campaign Deliverable"},
                "client_name": {"type": "string", "default": ""},
                "note": {"type": "string", "default": ""},
                "media_type": {"type": "string", "enum": ["image", "video"], "default": "image"},
                "watermark": {"type": "boolean", "default": True},
                "allow_download": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "get_quota",
        "description": "Check your daily workspace USD allowance, remaining budget, and burst rate limit.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]

RESOURCES: list[dict[str, Any]] = [
    {"uri": "rita://models/catalog", "name": "RITA Engine Model Catalog Summary", "mimeType": "application/json",
     "description": "Live counts and featured slugs across all 920 models by category."},
    {"uri": "rita://library/recent", "name": "Recent RITA STUDIO Creations", "mimeType": "application/json",
     "description": "Your 20 most recent generated images, videos, and assets."},
    {"uri": "rita://brand-kits", "name": "Workspace Brand Kits & Products", "mimeType": "application/json",
     "description": "Saved brand identities, color palettes, typography, and product catalogs."},
    {"uri": "rita://quota", "name": "Workspace Daily Allowance", "mimeType": "application/json",
     "description": "Today's spend, remaining allowance, and RPM limits."},
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "brand-campaign-brief",
        "description": "Structure an on-brand visual campaign prompt using your active RITA Brand Kit.",
        "arguments": [
            {"name": "goal", "description": "Campaign goal or product launch angle", "required": True},
            {"name": "format", "description": "Target format (e.g. 9:16 Reels, 16:9 Hero, 1:1 Carousel)", "required": False},
        ],
    },
    {
        "name": "product-ad-concept",
        "description": "Build a 3-shot image-to-video product commercial workflow ready to execute with generate_image + generate_video.",
        "arguments": [
            {"name": "product", "description": "Product name and key selling point", "required": True},
            {"name": "style", "description": "Visual style (e.g. luxury studio, UGC handheld, neon editorial)", "required": False},
        ],
    },
]


def _classify_url(u: str) -> str:
    low = u.lower().split("?", 1)[0]
    if low.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif")):
        return "image"
    if low.endswith((".mp4", ".webm", ".mov")):
        return "video"
    if low.endswith((".mp3", ".wav", ".ogg", ".m4a", ".flac")):
        return "audio"
    if low.endswith((".glb", ".gltf", ".obj", ".usdz")):
        return "3d"
    return "file"


async def _store_outputs(urls: list[str]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for u in urls:
        kind = _classify_url(u)
        try:
            saved = await keep(u, "png" if kind == "image" else ("mp4" if kind == "video" else ("mp3" if kind == "audio" else "glb")))
            out.append({"url": saved, "kind": _classify_url(saved) if kind == "file" else kind})
        except Exception:
            out.append({"url": u, "kind": kind})
    return out


def _get_brand_kits_sync() -> list[dict[str, Any]]:
    import sys
    from pathlib import Path
    root = Path(__file__).parent
    for sub in (str(root / "studios"), str(root / "studios" / "gateway")):
        if sub not in sys.path:
            sys.path.insert(0, sub)
    import brand_store
    brand_store.init_db()
    return brand_store.list_brands(auth.org_id_for_context())


async def _call_tool(request: Request, name: str, args: dict[str, Any]) -> dict[str, Any]:
    provider, key = provider_and_key(request.cookies)
    if not key and name in ("generate_image", "generate_video", "run_model", "check_job"):
        raise ProviderError("Platform engine key is not configured on this server.", 503)

    if name == "search_models":
        data = provider.all_models()
        q = str(args.get("query") or "").strip().lower()
        cat = str(args.get("category") or "all").strip().lower()
        limit = max(1, min(int(args.get("limit") or 25), 100))
        matches = []
        for m in data.get("models", []):
            bucket = _cat_bucket(m)
            if cat != "all" and bucket != cat:
                continue
            hay = f"{m.get('slug','')} {m.get('name','')} {m.get('creator','')} {m.get('category','')} {m.get('description','')}".lower()
            if q and not all(tok in hay for tok in q.split()):
                continue
            matches.append({
                "slug": m.get("slug"),
                "name": m.get("name"),
                "category": m.get("category"),
                "bucket": bucket,
                "creator": m.get("creator"),
                "price_usd": m.get("price"),
                "required_fields": m.get("required_fields", []),
                "input_fields": m.get("input_fields", [])[:12],
            })
        return {"total_catalog": data.get("total", len(data.get("models", []))), "matched": len(matches), "models": matches[:limit]}

    if name == "get_model_schema":
        slug = str(args.get("model") or "").strip()
        if not slug:
            raise ValueError("model is required")
        meta = provider.model_meta(slug) if hasattr(provider, "model_meta") else None
        if not meta:
            raise ValueError(f"Unknown model '{slug}'. Use search_models to find valid slugs.")
        all_m = {m["slug"]: m for m in provider.all_models().get("models", [])}
        return all_m.get(slug) or {"slug": slug, **meta}

    if name == "generate_image":
        prompt = str(args.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required")
        model = str(args.get("model") or "flux-schnell").strip()
        body: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "aspect_ratio": str(args.get("aspect_ratio") or "1:1"),
            "n": max(1, min(int(args.get("n") or 1), 4)),
        }
        if args.get("image_url"):
            body["input_references"] = [{"image_url": {"url": str(args["image_url"]).strip()}}]
        quota.check_and_record(request, provider=provider, model=model, kind="image", body=body)
        published = await publish_local(provider, key, body, {})
        cid = library.add_creation(provider=provider.id, mode="images", body=body, params=body, tool="mcp", running=True)
        try:
            urls = await provider.generate_image(key, published)
            saved = [await keep(u, "png") for u in urls]
            library.finish_creation(cid, media=saved)
        except Exception as exc:
            library.finish_creation(cid, error=str(exc), status=502)
            raise
        return {
            "creation_id": cid,
            "model": model,
            "images": [{"path": u, "url": _abs_url(request, u)} for u in saved],
        }

    if name == "generate_video":
        prompt = str(args.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required")
        model = str(args.get("model") or "kling-v2.1-standard-t2v").strip()
        body = {
            "model": model,
            "prompt": prompt,
            "duration": int(args.get("duration") or 5),
            "aspect_ratio": str(args.get("aspect_ratio") or "16:9"),
            "resolution": str(args.get("resolution") or "720p"),
        }
        if args.get("start_image_url"):
            body["start_image_url"] = str(args["start_image_url"]).strip()
        quota.check_and_record(request, provider=provider, model=model, kind="video", body=body)
        published = await publish_local(provider, key, body, {})
        job_id = await provider.start_video(key, published)
        cid = library.add_creation(provider=provider.id, mode="video", body=body, params=body, tool="mcp", job_id=job_id)
        wait_secs = max(0.0, min(float(args.get("wait_secs") if args.get("wait_secs") is not None else 25), 120.0))
        deadline = time.monotonic() + wait_secs
        while time.monotonic() < deadline:
            await asyncio.sleep(3)
            st = await provider.video_status(key, job_id)
            if st.state == "done":
                urls = await collect_video(provider, key, st)
                library.finish_creation(cid, media=urls)
                return {
                    "status": "completed",
                    "creation_id": cid,
                    "job_id": job_id,
                    "videos": [{"path": u, "url": _abs_url(request, u)} for u in urls],
                }
            if st.state == "failed":
                library.finish_creation(cid, error=st.error or "Video generation failed", status=502)
                raise ProviderError(st.error or "Video generation failed", 502)
        return {
            "status": "queued",
            "creation_id": cid,
            "job_id": job_id,
            "next_step": f"Call check_job(job_id='{job_id}') in ~15 seconds to collect the finished video.",
        }

    if name == "run_model":
        slug = str(args.get("model") or "").strip()
        inputs = args.get("inputs") if isinstance(args.get("inputs"), dict) else {}
        if not slug:
            raise ValueError("model is required")
        meta = provider.model_meta(slug) if hasattr(provider, "model_meta") else None
        if not meta:
            raise ValueError(f"Unknown model '{slug}'.")
        cat = (meta.get("category") or "").lower()
        kind = "video" if "video" in cat else ("3d" if "3d" in cat else ("music" if "audio" in cat else ("chat" if "text to text" in cat else "image")))
        quota.check_and_record(request, provider=provider, model=slug, kind=kind, body=inputs)
        published = await publish_local(provider, key, inputs, {})
        res = await provider.run_model(key, slug, published)
        if res.get("status") == "completed":
            if res.get("text") is not None:
                return {"status": "completed", "model": slug, "text": res["text"]}
            items = await _store_outputs(res.get("outputs") or [])
            mode = "images" if any(i["kind"] == "image" for i in items) else ("video" if any(i["kind"] == "video" for i in items) else "model")
            cid = library.add_creation(provider=provider.id, mode=mode, body={"model": slug, "prompt": str(inputs.get("prompt") or slug)}, params=None, tool="mcp")
            library.finish_creation(cid, media=[i["url"] for i in items])
            return {"status": "completed", "creation_id": cid, "model": slug,
                    "outputs": [{**i, "full_url": _abs_url(request, i["url"])} for i in items]}
        job_id = str(res.get("id") or "")
        cid = library.add_creation(provider=provider.id, mode="video" if kind == "video" else "model",
                                   body={"model": slug, "prompt": str(inputs.get("prompt") or slug)},
                                   params=None, tool="mcp", job_id=job_id)
        wait_secs = max(0.0, min(float(args.get("wait_secs") if args.get("wait_secs") is not None else 30), 120.0))
        deadline = time.monotonic() + wait_secs
        while job_id and time.monotonic() < deadline:
            await asyncio.sleep(2.5)
            st = await provider.model_status(key, job_id)
            if st.state == "done":
                items = await _store_outputs(st.outputs or [])
                library.finish_creation(cid, media=[i["url"] for i in items])
                return {"status": "completed", "creation_id": cid, "job_id": job_id, "model": slug,
                        "outputs": [{**i, "full_url": _abs_url(request, i["url"])} for i in items]}
            if st.state == "failed":
                library.finish_creation(cid, error=st.error or "Generation failed", status=502)
                raise ProviderError(st.error or "Generation failed", 502)
        return {"status": "queued", "creation_id": cid, "job_id": job_id, "model": slug,
                "next_step": f"Call check_job(job_id='{job_id}') to collect the output."}

    if name == "check_job":
        job_id = str(args.get("job_id") or "").strip()
        if not job_id:
            raise ValueError("job_id is required")
        creation = library.creation_by_job(provider.id, job_id)
        if not creation:
            raise ValueError("Job not found in your library.")
        if creation["media"]:
            return {"status": "completed", "job_id": job_id, "creation_id": creation["id"],
                    "outputs": [{"path": u, "url": _abs_url(request, u), "kind": _classify_url(u)} for u in creation["media"]]}
        if creation["status"] >= 400:
            return {"status": "failed", "job_id": job_id, "error": creation["error"]}
        st = await provider.model_status(key, job_id) if hasattr(provider, "model_status") else await provider.video_status(key, job_id)
        if st.state == "done":
            items = await _store_outputs(st.outputs or [])
            library.finish_creation(creation["id"], media=[i["url"] for i in items])
            return {"status": "completed", "job_id": job_id, "creation_id": creation["id"],
                    "outputs": [{"path": i["url"], "url": _abs_url(request, i["url"]), "kind": i["kind"]} for i in items]}
        if st.state == "failed":
            library.finish_creation(creation["id"], error=st.error or "Generation failed", status=502)
            return {"status": "failed", "job_id": job_id, "error": st.error or "Generation failed"}
        return {"status": "queued", "job_id": job_id, "creation_id": creation["id"]}

    if name == "list_creations":
        kind = str(args.get("kind") or "all").strip().lower()
        query = str(args.get("query") or "").strip()
        limit = max(1, min(int(args.get("limit") or 15), 50))
        modes = ("images", "video", "audio", "music", "model") if kind == "all" else (
            ("images",) if kind == "image" else (kind,)
        )
        rows = library.list_creations(limit=limit, offset=0, query=query, modes=modes)
        return {
            "count": len(rows),
            "creations": [
                {
                    "id": r["id"],
                    "ts": r["ts"],
                    "mode": r["mode"],
                    "model": r["model"],
                    "prompt": r["prompt"],
                    "status": r["status"],
                    "job_id": r["job_id"],
                    "media": [{"path": u, "url": _abs_url(request, u)} for u in (r.get("media") or [])],
                }
                for r in rows
            ],
        }

    if name == "list_brand_kits":
        kits = await asyncio.to_thread(_get_brand_kits_sync)
        return {"count": len(kits), "brand_kits": kits}

    if name == "create_share_link":
        import sys
        from pathlib import Path
        root = Path(__file__).parent
        for sub in (str(root / "studios"), str(root / "studios" / "gateway")):
            if sub not in sys.path:
                sys.path.insert(0, sub)
        import share_store
        media_url = str(args.get("media_url") or "").strip()
        if not media_url:
            raise ValueError("media_url is required")
        # Normalize full URL pointing to our own /files/... back to relative /files/...
        if "/files/" in media_url and not media_url.startswith("/files/"):
            media_url = "/files/" + media_url.split("/files/", 1)[1]
        share = await asyncio.to_thread(
            share_store.create_share,
            tenant=library.tenant.get() or "",
            org_id=str(auth.org_id_for_context()),
            media_url=media_url,
            media_type=str(args.get("media_type") or "image"),
            title=str(args.get("title") or "Campaign Deliverable"),
            client_name=str(args.get("client_name") or ""),
            note=str(args.get("note") or ""),
            watermark=bool(args.get("watermark", True)),
            allow_download=bool(args.get("allow_download", True)),
        )
        share["full_share_url"] = _abs_url(request, share["share_url"])
        return share

    if name == "get_quota":
        return quota.status_for(request)

    raise ValueError(f"Unknown tool: {name}")


async def _read_resource(request: Request, uri: str) -> str:
    provider, _ = provider_and_key(request.cookies)
    if uri == "rita://models/catalog":
        data = provider.all_models()
        counts: dict[str, int] = {}
        for m in data.get("models", []):
            b = _cat_bucket(m)
            counts[b] = counts.get(b, 0) + 1
        return json.dumps({"total": data.get("total"), "by_category": counts}, indent=2)
    if uri == "rita://library/recent":
        res = await _call_tool(request, "list_creations", {"limit": 20})
        return json.dumps(res, indent=2)
    if uri == "rita://brand-kits":
        kits = await asyncio.to_thread(_get_brand_kits_sync)
        return json.dumps({"brand_kits": kits}, indent=2)
    if uri == "rita://quota":
        return json.dumps(quota.status_for(request), indent=2)
    raise ValueError(f"Unknown resource URI: {uri}")


async def _get_prompt(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "brand-campaign-brief":
        goal = str(args.get("goal") or "product campaign").strip()
        fmt = str(args.get("format") or "9:16 vertical + 1:1 feed").strip()
        kits = await asyncio.to_thread(_get_brand_kits_sync)
        active = next((k for k in kits if k.get("is_active")), kits[0] if kits else None)
        brand_ctx = json.dumps(active, indent=2) if active else "No saved Brand Kit yet."
        return {
            "description": "Brand-aligned campaign brief using active RITA Brand Kit",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": (
                            f"Create a visual campaign brief for: {goal}\n"
                            f"Target format: {fmt}\n\n"
                            f"Active Brand Kit:\n{brand_ctx}\n\n"
                            "Propose 3 concrete visual prompts ready for RITA STUDIO's generate_image and generate_video tools."
                        ),
                    },
                }
            ],
        }
    if name == "product-ad-concept":
        product = str(args.get("product") or "featured product").strip()
        style = str(args.get("style") or "cinematic studio editorial").strip()
        return {
            "description": "3-shot product ad storyboard",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": (
                            f"Design a 3-shot commercial storyboard for '{product}' in '{style}' style.\n"
                            "For each shot provide:\n"
                            "1. Hero keyframe prompt (for generate_image)\n"
                            "2. Camera motion prompt (for generate_video with start_image_url)\n"
                            "3. On-screen caption + voiceover line."
                        ),
                    },
                }
            ],
        }
    raise ValueError(f"Unknown prompt: {name}")


async def _handle_rpc(request: Request, msg: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    method = msg.get("method")
    ident = msg.get("id")
    params = msg.get("params") or {}
    new_sid: str | None = None

    if ident is None:
        return None, None

    if method == "initialize":
        req_proto = str(params.get("protocolVersion") or SUPPORTED_PROTOCOLS[0])
        proto = req_proto if req_proto in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        new_sid = secrets.token_urlsafe(24)
        _SESSIONS[new_sid] = {"created_at": time.time(), "user_id": (auth.current_user() or {}).get("id")}
        return {
            "jsonrpc": "2.0",
            "id": ident,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False}, "prompts": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        }, new_sid

    if method == "ping":
        return {"jsonrpc": "2.0", "id": ident, "result": {}}, None

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS}}, None

    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        try:
            data = await _call_tool(request, tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "result": {"content": [{"type": "text", "text": json.dumps(data, indent=2, ensure_ascii=False)}]},
            }, None
        except (ProviderError, ValueError, PermissionError, KeyError, TypeError) as exc:
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            }, None
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "result": {"content": [{"type": "text", "text": f"Tool error: {exc}"}], "isError": True},
            }, None

    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"resources": RESOURCES}}, None

    if method == "resources/read":
        uri = str(params.get("uri") or "")
        try:
            text = await _read_resource(request, uri)
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": text}]},
            }, None
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32602, "message": str(exc)}}, None

    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": ident, "result": {"prompts": PROMPTS}}, None

    if method == "prompts/get":
        pname = str(params.get("name") or "")
        pargs = params.get("arguments") or {}
        try:
            res = await _get_prompt(pname, pargs)
            return {"jsonrpc": "2.0", "id": ident, "result": res}, None
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32602, "message": str(exc)}}, None

    return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Method not found: {method}"}}, None


def _require_mcp_auth(request: Request) -> JSONResponse | None:
    user = auth.current_user()
    if user is not None:
        return None
    if auth.require_auth() or hosted.HOSTED:
        return JSONResponse(
            status_code=401,
            headers={"WWW-Authenticate": 'Bearer realm="rita-studio-mcp"'},
            content={
                "jsonrpc": "2.0",
                "id": None,
                "error": {
                    "code": -32001,
                    "message": "Authentication required. Create a personal API key (rita_sk_...) in Settings and pass 'Authorization: Bearer <key>'.",
                },
            },
        )
    return None


@router.get("/.well-known/mcp.json")
async def mcp_discovery(request: Request):
    base = _base_url(request)
    return {
        "name": SERVER_INFO["name"],
        "version": SERVER_INFO["version"],
        "transport": "streamable-http",
        "endpoint": f"{base}/mcp",
        "protocolVersions": list(SUPPORTED_PROTOCOLS),
        "authentication": {"type": "bearer", "header": "Authorization", "prefix": "rita_sk_"},
        "capabilities": {"tools": len(TOOLS), "resources": len(RESOURCES), "prompts": len(PROMPTS)},
    }


@router.get("/mcp")
async def mcp_get(request: Request):
    err = _require_mcp_auth(request)
    if err:
        return err
    return JSONResponse(
        {
            "ok": True,
            "server": SERVER_INFO,
            "transport": "streamable-http",
            "endpoint": f"{_base_url(request)}/mcp",
            "tools": [t["name"] for t in TOOLS],
            "resources": [r["uri"] for r in RESOURCES],
            "prompts": [p["name"] for p in PROMPTS],
        }
    )


@router.delete("/mcp")
async def mcp_delete(request: Request):
    sid = (request.headers.get("mcp-session-id") or "").strip()
    if sid:
        _SESSIONS.pop(sid, None)
    return Response(status_code=204)


@router.post("/mcp")
async def mcp_post(request: Request):
    err = _require_mcp_auth(request)
    if err:
        return err
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse(
            status_code=400,
            content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Invalid JSON"}},
        )

    headers: dict[str, str] = {}
    if isinstance(payload, list):
        replies = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            reply, sid = await _handle_rpc(request, item)
            if sid:
                headers["Mcp-Session-Id"] = sid
            if reply is not None:
                replies.append(reply)
        if not replies:
            return Response(status_code=202, headers=headers)
        return JSONResponse(replies, headers=headers)

    if not isinstance(payload, dict):
        return JSONResponse(
            status_code=400,
            content={"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}},
        )
    reply, sid = await _handle_rpc(request, payload)
    if sid:
        headers["Mcp-Session-Id"] = sid
    if reply is None:
        return Response(status_code=202, headers=headers)
    return JSONResponse(reply, headers=headers)
