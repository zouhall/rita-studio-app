"""MuAPI (https://muapi.ai / https://muapi.com): unified access to 500+ image, video, audio,
lip-sync, face-swap and chat models with a single `MUAPI_API_KEY`.

The catalog is loaded live from MuAPI's public `GET /api/v1/models` endpoint (cached 6 hours),
with flagship RITA STUDIO models (Nano Banana, GPT Image, Seedream, Midjourney, Ideogram, FLUX,
Seedance, Kling, Veo, Sora, Wan) prioritized at the top of each picker.
"""

from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import httpx

from .base import Output, Provider, ProviderError, VideoStatus

BASE = os.environ.get("MUAPI_BASE_URL", "https://api.muapi.ai").rstrip("/")
TIMEOUT = httpx.Timeout(300.0, connect=15.0)
CATALOG_TTL = 6 * 3600

# Flagship models surfaced first in pickers (prefix/exact match priority).
_IMAGE_PRIORITY = [
    "nano-banana-3",
    "nano-banana-pro",
    "nano-banana-2-1",
    "nano-banana-2",
    "gpt-image-2.6-flare-text-to-image",
    "gpt-image-2.6-sunburst-text-to-image",
    "gpt-image-2-text-to-image",
    "bytedance-seedream-5.0-pro",
    "bytedance-seedream-v4.5",
    "midjourney-v8",
    "midjourney-v7",
    "ideogram-v4",
    "flux-dev",
    "flux-kontext-pro",
    "flux-pro",
]

_VIDEO_PRIORITY = [
    "seedance-2.5-flash-text-to-video",
    "seedance-2.5-text-to-video",
    "kling-v3.0-pro-text-to-video",
    "kling-v3.0-omni-pro-text-to-video",
    "veo3.1-fast-text-to-video",
    "veo3.1-text-to-video",
    "veo3.1-lite-text-to-video",
    "wan3.0-text-to-video",
    "openai-sora-2-text-to-video",
    "openai-sora-2-pro-text-to-video",
    "flux-3-text-to-video",
    "seedance-2-text-to-video-fast",
    "seedance-2-i2v",
    "kling-v3.0-pro-image-to-video",
    "veo3.1-image-to-video",
]

_DEFAULT_RATIOS_IMG = ["1:1", "4:5", "3:4", "2:3", "9:16", "16:9", "3:2", "4:3"]
_DEFAULT_RATIOS_VID = ["16:9", "9:16", "1:1", "4:3", "3:4"]
_DEFAULT_RESOLUTIONS_VID = ["720p", "1080p"]
_DEFAULT_DURATIONS_VID = [5.0, 8.0, 10.0]

# Preset ElevenLabs voices supported by MuAPI's ElevenLabs TTS endpoints.
_ELEVENLABS_VOICES = [
    {"id": "elevenlabs-tts-turbo-2-5:Rachel", "label": "Rachel · Warm Editorial", "model": "elevenlabs-tts-turbo-2-5", "voice": "21m00Tcm4TlvDq8ikWAM"},
    {"id": "elevenlabs-tts-turbo-2-5:Adam", "label": "Adam · Deep Narrator", "model": "elevenlabs-tts-turbo-2-5", "voice": "pNInz6obpgDQGcFmaJgB"},
    {"id": "elevenlabs-tts-turbo-2-5:Bella", "label": "Bella · Soft Commercial", "model": "elevenlabs-tts-turbo-2-5", "voice": "EXAVITQu4vr4xnSDxMaL"},
    {"id": "elevenlabs-tts-turbo-2-5:Antoni", "label": "Antoni · Crisp Host", "model": "elevenlabs-tts-turbo-2-5", "voice": "ErXwobaYiN019PkySvjV"},
    {"id": "elevenlabs-tts-turbo-2-5:Elli", "label": "Elli · Energetic UGC", "model": "elevenlabs-tts-turbo-2-5", "voice": "MF3mGyEYCl7XYWbV9V6O"},
    {"id": "elevenlabs-v4:Josh", "label": "Josh · Cinema Trailer (v4)", "model": "elevenlabs-v4", "voice": "TxGEqnHWrfWFTfGW9XjX"},
]

_MUSIC_MODELS = [
    {"id": "suno-create-music", "label": "Suno Music (MuAPI)", "creator": "Suno", "group": "Suno",
     "blurb": "Full songs with vocals or instrumental via MuAPI.", "price": "$0.09 / song",
     "usd_per_song": 0.09, "usd_per_minute": None, "lyrics": True, "instrumental": True, "suno": True},
    {"id": "minimax-music-3.0", "label": "MiniMax Music 3.0 (MuAPI)", "creator": "MiniMax", "group": "MiniMax",
     "blurb": "Studio-grade songs from prompt + lyrics.", "price": "$0.20 / song",
     "usd_per_song": 0.20, "usd_per_minute": None, "lyrics": True, "instrumental": True, "suno": False},
]


def _usd(x: Optional[float]) -> Optional[str]:
    if not isinstance(x, (int, float)) or x <= 0:
        return None
    return f"${x:.4f}".rstrip("0").rstrip(".") if x < 1 else f"${x:.2f}"


def _message(data: object, status: int) -> str:
    if isinstance(data, dict):
        for k in ("detail", "message", "error"):
            v = data.get(k)
            if isinstance(v, dict):
                v = v.get("error") or v.get("message") or v.get("detail")
            if v:
                return str(v)[:400]
    if status == 401:
        return "MuAPI did not accept this API key. Check your key at muapi.ai/dashboard/keys."
    if status == 402:
        return "Your MuAPI balance is too low for this generation. Top up at muapi.ai."
    return f"MuAPI returned HTTP {status}."


def _pretty_label(slug: str) -> tuple[str, str]:
    s = slug.lower()
    creator = "MuAPI"
    for prefix, brand in (
        ("nano-banana", "Google"), ("veo", "Google"), ("gemini", "Google"),
        ("gpt-image", "OpenAI"), ("openai-", "OpenAI"), ("sora", "OpenAI"),
        ("kling", "Kuaishou"), ("seedance", "ByteDance"), ("bytedance-", "ByteDance"), ("seedream", "ByteDance"),
        ("wan", "Alibaba"), ("qwen", "Alibaba"), ("flux", "Black Forest Labs"),
        ("midjourney", "Midjourney"), ("ideogram", "Ideogram"), ("minimax", "MiniMax"),
        ("hailuo", "MiniMax"), ("suno", "Suno"), ("elevenlabs", "ElevenLabs"),
        ("heygen", "HeyGen"), ("runway", "Runway"), ("pixverse", "PixVerse"),
        ("vidu", "Vidu"), ("luma", "Luma"), ("grok", "xAI"), ("recraft", "Recraft"),
    ):
        if s.startswith(prefix) or prefix in s:
            creator = brand
            break
    label = slug
    for strip in ("-text-to-video", "-text-to-image", "-image-to-video", "-image-to-image", "bytedance-", "openai-"):
        if label.endswith(strip):
            label = label[: -len(strip)]
        elif label.startswith(strip):
            label = label[len(strip) :]
    label = re.sub(r"[-_]+", " ", label).strip()
    label = " ".join(w.upper() if w in ("hd", "4k", "2k", "t2v", "i2v", "r2v", "t2i", "i2i", "v2v", "gpt", "ai", "vip", "pro") else w.capitalize()
                     for w in label.split())
    return creator, label or slug


def _priority_rank(slug: str, order: list[str]) -> tuple[int, str]:
    try:
        return (order.index(slug), slug)
    except ValueError:
        for i, pref in enumerate(order):
            if slug.startswith(pref):
                return (len(order) + i, slug)
        return (len(order) * 3, slug)


def _extract_outputs(data: dict, default_ct: str = "") -> list[Output]:
    out: list[Output] = []
    raw = data.get("outputs")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item.startswith("http"):
                out.append(Output(url=item, content_type=default_ct))
            elif isinstance(item, dict):
                u = item.get("url") or item.get("audio_url") or item.get("video_url") or item.get("image_url")
                if u:
                    out.append(Output(url=str(u), content_type=str(item.get("content_type") or default_ct)))
    for k in ("output", "url", "image_url", "video_url", "audio_url"):
        v = data.get(k)
        if isinstance(v, str) and v.startswith("http") and not any(o.url == v for o in out):
            out.append(Output(url=v, content_type=default_ct))
    return out


class MuAPI(Provider):
    id = "muapi"
    name = "MuAPI"
    key_env = "MUAPI_API_KEY"
    key_url = "https://muapi.ai/dashboard/keys"
    key_placeholder = "mu_..."
    transcribe_models = ["whisper-1"]
    chat_models = [
        "glm-5-3-flash-abliterated",
        "qwen-4-35b-a3b-abliterated",
        "mimo-v2-6-flash-abliterated",
        "kimi-k3-1-pro-abliterated",
    ]

    def __init__(self) -> None:
        self._raw: list[dict] = []
        self._by_name: dict[str, dict] = {}
        self._lists: dict[str, list[dict]] = {}
        self._tools: dict[str, list[dict]] = {}
        self._text_models: set[str] = set()
        self._at = 0.0
        self._lock = threading.Lock()

    # ── live catalog ──────────────────────────────────────────────────────────
    def _load(self) -> None:
        with self._lock:
            if self._lists and time.time() - self._at < CATALOG_TTL:
                return
            try:
                resp = httpx.get(f"{BASE}/api/v1/models", timeout=20.0)
                resp.raise_for_status()
                raw = [m for m in (resp.json().get("models") or []) if m.get("is_enabled") and not m.get("is_coming_soon")]
            except (httpx.HTTPError, ValueError) as exc:
                if self._lists:
                    return
                raise ProviderError("Could not load the MuAPI model catalog. Try again in a moment.") from exc

            try:
                tresp = httpx.get(f"{BASE}/v1/models?type=text", timeout=10.0)
                if tresp.status_code == 200:
                    self._text_models = {m["id"] for m in (tresp.json().get("data") or []) if m.get("id")}
            except (httpx.HTTPError, ValueError):
                pass

            self._raw = raw
            self._by_name = {m["name"]: m for m in raw if m.get("name")}
            self._build_catalogs(raw)
            self._at = time.time()

    def _build_catalogs(self, raw: list[dict]) -> None:
        by_name = self._by_name
        img_rows: list[tuple[tuple[int, str], dict]] = []
        vid_rows: list[tuple[tuple[int, str], dict]] = []
        tools: dict[str, list[dict]] = {"edit": [], "extend": [], "upscale": []}

        for m in raw:
            slug = m.get("name") or ""
            cat = m.get("category") or ""
            fields = set(m.get("input_fields") or [])
            cost = m.get("cost") if isinstance(m.get("cost"), (int, float)) else None
            creator, label = _pretty_label(slug)

            # Image catalog (Text to Image + notable edit/upscale models)
            if cat == "Text to Image" or (cat == "Image to Image" and any(k in slug for k in ("upscal", "kontext", "nano-banana", "gpt-image", "seedream", "face-swap"))):
                modes: list[str] = []
                if cat == "Text to Image":
                    modes.append("text_to_image")
                if any(f in fields for f in ("image_url", "images_list", "image_urls")) or self._sibling(slug, "image"):
                    modes.append("reference_to_image")
                price_str = f"from {_usd(cost)}/image" if _usd(cost) else None
                row = {
                    "key": re.sub(r"[^a-z0-9]", "", slug.lower()),
                    "label": label,
                    "creator": creator,
                    "providers": [{
                        "slug": slug,
                        "provider": "MuAPI",
                        "modes": modes or ["text_to_image"],
                        "price": price_str,
                        "price_value": cost,
                        "end_image": False,
                        "ratios": _DEFAULT_RATIOS_IMG if ("aspect_ratio" in fields or "size" in fields or "image_size" in fields) else None,
                        "img_tiers": ["1K", "2K", "4K"] if "resolution" in fields else [],
                        "img_qualities": ["low", "medium", "high"] if "quality" in fields else [],
                        "custom_size": "",
                        "durations": None,
                        "ref_max_total_secs": None,
                        "resolutions": [],
                        "res_prices": None,
                        "ref_video_billed": False,
                        "default_resolution": None,
                        "img_formats": ["png", "jpg", "webp"] if "output_format" in fields else [],
                        "img_backgrounds": ["auto", "opaque", "transparent"] if "background" in fields else [],
                        "img_format_text_only": False,
                    }],
                }
                img_rows.append((_priority_rank(slug, _IMAGE_PRIORITY), row))

            # Video catalog (Text to Video + standalone I2V models without a T2V twin)
            elif cat == "Text to Video" or (cat == "Image to Video" and not slug.endswith("-image-to-video") and "effects" not in (m.get("family") or "")):
                if any(bad in slug for bad in ("-extend", "4k-video", "watermark")):
                    continue
                modes = []
                if cat == "Text to Video":
                    modes.append("text_to_video")
                i2v_twin = self._sibling(slug, "video")
                if cat == "Image to Video" or i2v_twin or any(f in fields for f in ("image_url", "images_list")):
                    modes.append("image_to_video")
                if "images_list" in fields or "videos_list" in fields or "reference" in slug:
                    modes.append("reference_to_video")
                twin_fields = set((by_name.get(i2v_twin) or {}).get("input_fields") or [])
                all_fields = fields | twin_fields
                has_end = any(f in all_fields for f in ("end_image_url", "last_image")) or "first-last" in slug
                resolutions = _DEFAULT_RESOLUTIONS_VID if "resolution" in all_fields else []
                durations = _DEFAULT_DURATIONS_VID if "duration" in all_fields else [5.0]
                price_str = f"from {_usd(cost)}/clip" if _usd(cost) else None
                row = {
                    "key": re.sub(r"[^a-z0-9]", "", slug.lower()),
                    "label": label,
                    "creator": creator,
                    "providers": [{
                        "slug": slug,
                        "provider": "MuAPI",
                        "modes": modes or ["text_to_video"],
                        "price": price_str,
                        "price_value": cost,
                        "end_image": has_end,
                        "ratios": _DEFAULT_RATIOS_VID if "aspect_ratio" in all_fields else None,
                        "img_tiers": [],
                        "img_qualities": [],
                        "custom_size": "",
                        "durations": durations,
                        "ref_max_total_secs": None,
                        "resolutions": resolutions,
                        "res_prices": None,
                        "ref_video_billed": False,
                        "default_resolution": "720p" if "720p" in resolutions else (resolutions[0] if resolutions else None),
                        "_audio": ("generate_audio" in all_fields or "enable_audio" in all_fields),
                        "_seed": "seed" in all_fields,
                        "_draft": "draft" in all_fields,
                    }],
                }
                vid_rows.append((_priority_rank(slug, _VIDEO_PRIORITY), row))

            # Video tools (edit, extend, upscale)
            if cat == "Video to Video" and "video_url" in fields:
                tool_entry = {
                    "slug": slug,
                    "label": f"{label} · MuAPI",
                    "creator": creator,
                    "provider": "MuAPI",
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "resolutions": ["720p", "1080p", "4k"] if "resolution" in fields else [],
                    "supports_audio": "generate_audio" in fields or "copy_audio" in fields,
                    "supports_prompt": "prompt" in fields,
                }
                if "upscal" in slug:
                    tools["upscale"].append(tool_entry)
                elif "extend" in slug:
                    tools["extend"].append(tool_entry)
                elif "edit" in slug or "restyle" in slug:
                    tools["edit"].append(tool_entry)

        img_rows.sort(key=lambda pair: pair[0])
        vid_rows.sort(key=lambda pair: pair[0])
        self._lists = {
            "image": [r for _, r in img_rows[:120]],
            "video": [r for _, r in vid_rows[:120]],
        }
        self._tools = {k: v[:20] for k, v in tools.items()}

    def _sibling(self, slug: str, kind: str) -> Optional[str]:
        """Find paired I2V / I2I / edit endpoint for a T2V / T2I slug when references are attached."""
        candidates: list[str] = []
        if kind == "video":
            if slug.endswith("-text-to-video"):
                stem = slug[: -len("-text-to-video")]
                candidates += [f"{stem}-image-to-video", f"{stem}-i2v"]
            elif slug.endswith("-t2v"):
                stem = slug[: -len("-t2v")]
                candidates += [f"{stem}-i2v", f"{stem}-image-to-video"]
        else:
            if slug.endswith("-text-to-image"):
                stem = slug[: -len("-text-to-image")]
                candidates += [f"{stem}-edit", f"{stem}-image-to-image", f"{stem}-i2i"]
            else:
                candidates += [f"{slug}-edit", f"{slug}-image-to-image"]
        for c in candidates:
            if c in self._by_name:
                return c
        return None

    def catalog(self, kind: str) -> list[dict]:
        self._load()
        rows = self._lists["image" if kind == "image" else "video"]
        return [{**r, "providers": [{k: v for k, v in p.items() if not k.startswith("_")} for p in r["providers"]]}
                for r in rows]

    def tool_models(self, tool: str) -> list[dict]:
        self._load()
        return self._tools.get(tool, [])

    def options(self) -> dict:
        self._load()
        hosts = [p for r in self._lists["video"] for p in r["providers"]]
        return {
            "caps": {},
            "auto_locks_duration": [],
            "auto_upscale": [],
            "draft": [p["slug"] for p in hosts if p.get("_draft")],
            "ultrawide": [],
            "seed": [p["slug"] for p in hosts if p.get("_seed")],
            "no_auto": [],
            "no_ref_video": [],
            "pinned": False,
            "prompt_extend": [],
            "audio": [p["slug"] for p in hosts if p.get("_audio")],
        }

    def video_caps(self, slug: str) -> dict:
        self._load()
        meta = self._by_name.get(slug) or {}
        twin = self._by_name.get(self._sibling(slug, "video") or "") or {}
        fields = set(meta.get("input_fields") or []) | set(twin.get("input_fields") or [])
        return {
            "image": bool(twin) or ("image_url" in fields) or ("images_list" in fields),
            "refs": "images_list" in fields or "videos_list" in fields,
            "durations": _DEFAULT_DURATIONS_VID if "duration" in fields else [5.0],
        }

    # ── HTTP helpers ──────────────────────────────────────────────────────────
    async def _call(self, key: str, method: str, path: str, *, bearer: bool = False, **kwargs) -> tuple[int, dict]:
        headers = {"Authorization": f"Bearer {key}"} if bearer else {"x-api-key": key}
        extra_headers = kwargs.pop("headers", None)
        if extra_headers:
            headers.update(extra_headers)
        url = path if path.startswith("http") else BASE + path
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError("Could not reach MuAPI (api.muapi.ai).") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data

    async def _submit(self, key: str, slug: str, payload: dict) -> dict:
        endpoint = f"/api/v1/{quote(slug, safe='')}"
        status, data = await self._call(key, "POST", endpoint, json=payload)
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        return data

    async def _poll(self, key: str, request_id: str, *, max_wait: float = 360.0, interval: float = 2.0) -> dict:
        deadline = time.monotonic() + max_wait
        while time.monotonic() < deadline:
            status, data = await self._call(key, "GET", f"/api/v1/predictions/{quote(request_id, safe='')}/result")
            if status >= 400:
                raise ProviderError(_message(data, status), status)
            state = str(data.get("status") or "").lower()
            if state in ("completed", "succeeded", "done"):
                return data
            if state in ("failed", "cancelled", "error"):
                raise ProviderError(_message(data, 502), 502)
            await asyncio.sleep(interval)
        raise ProviderError("MuAPI generation timed out.", 504)

    async def check_key(self, key: str) -> None:
        status, data = await self._call(key, "GET", "/api/v1/account/balance")
        if status in (401, 403):
            raise ProviderError(_message(data, 401), 401)
        if status >= 400:
            raise ProviderError(_message(data, status), status)

    async def get_balance(self, key: str) -> dict:
        status, data = await self._call(key, "GET", "/api/v1/account/balance")
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        return data

    async def publish_file(self, key: str, path: Path, content_type: str) -> str:
        status, data = await self._call(
            key,
            "POST",
            "/api/v1/upload_file",
            files={"file": (path.name, path.read_bytes(), content_type or "application/octet-stream")},
        )
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        url = data.get("url") or data.get("file_url") or (data.get("data") or {}).get("url")
        if not url:
            raise ProviderError("MuAPI file upload did not return a URL.", 502)
        return str(url)

    # ── image generation ──────────────────────────────────────────────────────
    async def generate_image(self, key: str, body: dict) -> list[Output]:
        self._load()
        slug = str(body.get("model") or "nano-banana-3")
        refs = [
            r["image_url"]["url"]
            for r in (body.get("input_references") or [])
            if isinstance(r, dict) and r.get("type") == "image_url" and (r.get("image_url") or {}).get("url")
        ]
        # Route to edit/I2I sibling when references are provided and current slug doesn't accept images
        meta = self._by_name.get(slug) or {}
        fields = set(meta.get("input_fields") or [])
        if refs and not (fields & {"image_url", "images_list", "image_urls"}):
            twin = self._sibling(slug, "image")
            if twin:
                slug = twin
                meta = self._by_name.get(slug) or {}
                fields = set(meta.get("input_fields") or [])

        payload: dict = {"prompt": body.get("prompt") or ""}
        if body.get("aspect_ratio") not in (None, "", "auto"):
            if "aspect_ratio" in fields or not fields:
                payload["aspect_ratio"] = body["aspect_ratio"]
            elif "size" in fields:
                payload["size"] = body["aspect_ratio"]
        if body.get("resolution") and ("resolution" in fields or not fields):
            payload["resolution"] = body["resolution"]
        if body.get("quality") and "quality" in fields:
            payload["quality"] = body["quality"]
        if body.get("output_format") and "output_format" in fields:
            payload["output_format"] = body["output_format"]
        if body.get("background") and "background" in fields:
            payload["background"] = body["background"]
        if body.get("n") and "num_images" in fields:
            payload["num_images"] = int(body["n"])
        if body.get("seed") is not None and "seed" in fields:
            payload["seed"] = body["seed"]
        if refs:
            if "images_list" in fields:
                payload["images_list"] = refs
            elif "image_urls" in fields:
                payload["image_urls"] = refs
            else:
                payload["image_url"] = refs[0]

        n_runs = 1 if "num_images" in payload else max(1, min(4, int(body.get("n") or 1)))
        outputs: list[Output] = []
        for _ in range(n_runs):
            sub = await self._submit(key, slug, payload)
            direct = _extract_outputs(sub)
            if direct:
                outputs.extend(direct)
                continue
            req_id = sub.get("request_id") or sub.get("id")
            if not req_id:
                raise ProviderError("MuAPI did not return a request_id for the image.", 502)
            done = await self._poll(key, str(req_id))
            outputs.extend(_extract_outputs(done))
        if not outputs:
            raise ProviderError("MuAPI finished without returning an image.", 502)
        return outputs

    # ── video generation ──────────────────────────────────────────────────────
    async def start_video(self, key: str, body: dict) -> str:
        self._load()
        slug = str(body.get("model") or "seedance-2.5-flash-text-to-video")
        start_img = body.get("start_image_url")
        end_img = body.get("end_image_url")
        in_video = body.get("input_video_url")
        img_refs = [
            r["image_url"]["url"]
            for r in (body.get("input_references") or [])
            if isinstance(r, dict) and r.get("type") == "image_url" and (r.get("image_url") or {}).get("url")
        ]
        vid_refs = [
            r["video_url"]["url"]
            for r in (body.get("input_references") or [])
            if isinstance(r, dict) and r.get("type") == "video_url" and (r.get("video_url") or {}).get("url")
        ]

        meta = self._by_name.get(slug) or {}
        fields = set(meta.get("input_fields") or [])
        if (start_img or img_refs) and not (fields & {"image_url", "images_list"}):
            twin = self._sibling(slug, "video")
            if twin:
                slug = twin
                meta = self._by_name.get(slug) or {}
                fields = set(meta.get("input_fields") or [])

        payload: dict = {}
        if body.get("prompt"):
            payload["prompt"] = body["prompt"]
        elif "prompt" in (meta.get("required_fields") or []):
            payload["prompt"] = "Smooth natural cinematic motion"

        if body.get("aspect_ratio") not in (None, "", "auto") and ("aspect_ratio" in fields or not fields):
            payload["aspect_ratio"] = body["aspect_ratio"]
        if body.get("duration_secs") and ("duration" in fields or not fields):
            dur = int(round(float(body["duration_secs"])))
            if "grok-imagine" in slug and dur < 6:
                dur = 6
            payload["duration"] = dur
        if body.get("resolution") and "resolution" in fields:
            payload["resolution"] = body["resolution"]
        if body.get("seed") is not None and "seed" in fields:
            payload["seed"] = body["seed"]
        if "generate_audio" in body:
            if "generate_audio" in fields:
                payload["generate_audio"] = bool(body["generate_audio"])
            elif "enable_audio" in fields:
                payload["enable_audio"] = bool(body["generate_audio"])

        all_imgs = ([start_img] if start_img else []) + [u for u in img_refs if u != start_img]
        if end_img and "images_list" in fields and "last_image" not in fields and "end_image_url" not in fields:
            all_imgs.append(end_img)
        if all_imgs:
            if "images_list" in fields:
                payload["images_list"] = all_imgs
            elif "image_url" in fields:
                payload["image_url"] = all_imgs[0]
        if end_img:
            if "last_image" in fields:
                payload["last_image"] = end_img
            elif "end_image_url" in fields:
                payload["end_image_url"] = end_img
        if in_video and ("video_url" in fields or not fields):
            payload["video_url"] = in_video
        elif vid_refs:
            if "videos_list" in fields:
                payload["videos_list"] = vid_refs
            elif "video_url" in fields:
                payload["video_url"] = vid_refs[0]

        sub = await self._submit(key, slug, payload)
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError(_message(sub, 502), 502)
        return str(req_id)

    async def video_status(self, key: str, job_id: str) -> VideoStatus:
        status, data = await self._call(key, "GET", f"/api/v1/predictions/{quote(job_id, safe='')}/result")
        detail = data.get("detail") if isinstance(data, dict) else None
        if status in (404, 410) or (
            status == 400 and isinstance(detail, dict) and str(detail.get("status") or "").lower() in ("failed", "cancelled", "error")
        ):
            return VideoStatus("failed", error=_message(data, status))
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        state = str(data.get("status") or "").lower()
        if state in ("completed", "succeeded", "done"):
            outputs = _extract_outputs(data, default_ct="video/mp4")
            if not outputs:
                return VideoStatus("failed", error="MuAPI completed the job without output URLs.")
            return VideoStatus("done", outputs=outputs)
        if state in ("failed", "cancelled", "error"):
            return VideoStatus("failed", error=_message(data, 502))
        return VideoStatus("pending")

    # ── audio (TTS + Music) ───────────────────────────────────────────────────
    def audio(self) -> dict:
        return {
            "speech_voices": list(_ELEVENLABS_VOICES),
            "music": {"models": list(_MUSIC_MODELS), "default": "suno-create-music"},
        }

    async def speech(self, key: str, model: str, voice: str, text: str) -> Output:
        slug = model if model.startswith(("elevenlabs-", "fish-", "minimax-speech")) else "elevenlabs-tts-turbo-2-5"
        payload = {"prompt": text, "voice_id": voice}
        sub = await self._submit(key, slug, payload)
        direct = _extract_outputs(sub, default_ct="audio/mpeg")
        if direct:
            return direct[0]
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError("MuAPI did not return a speech request_id.", 502)
        done = await self._poll(key, str(req_id))
        outs = _extract_outputs(done, default_ct="audio/mpeg")
        if not outs:
            raise ProviderError("MuAPI returned no audio.", 502)
        return outs[0]

    async def music(self, key: str, body: dict) -> tuple[Output, Optional[float]]:
        slug = str(body.get("model") or "suno-create-music")
        if slug not in ("suno-create-music", "minimax-music-3.0"):
            slug = "suno-create-music"
        if slug == "minimax-music-3.0":
            payload = {
                "prompt": body.get("prompt") or body.get("style") or "Modern upbeat electronic pop",
                "lyrics": body.get("lyrics") or "[Instrumental]",
                "is_instrumental": bool(body.get("instrumental")),
            }
        else:
            payload = {
                "prompt": body.get("lyrics") or body.get("prompt") or "",
                "style": body.get("style") or body.get("prompt") or "cinematic pop",
                "title": body.get("title") or "RITA Track",
                "instrumental": bool(body.get("instrumental")),
            }
            if body.get("negative_tags"):
                payload["negative_tags"] = body["negative_tags"]
            if body.get("vocal_gender") in ("m", "f"):
                payload["vocal_gender"] = body["vocal_gender"]
        sub = await self._submit(key, slug, payload)
        cost = (sub.get("cost") or {}).get("amount_usd") if isinstance(sub.get("cost"), dict) else None
        direct = _extract_outputs(sub, default_ct="audio/mpeg")
        if direct:
            return direct[0], cost
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError("MuAPI did not return a music request_id.", 502)
        done = await self._poll(key, str(req_id), max_wait=420.0)
        if cost is None and isinstance(done.get("cost"), dict):
            cost = done["cost"].get("amount_usd")
        outs = _extract_outputs(done, default_ct="audio/mpeg")
        if not outs:
            raise ProviderError("MuAPI returned no music track.", 502)
        return outs[0], cost

    # ── lip sync & face swap ──────────────────────────────────────────────────
    async def lipsync(self, key: str, body: dict) -> str:
        slug = str(body.get("model") or "")
        if slug not in ("creatify-lipsync", "heygen-avatar-6", "heygen-avatar-6-turbo", "infinitetalk-image-to-video"):
            slug = "creatify-lipsync" if body.get("video_url") or body.get("input_video_url") else "infinitetalk-image-to-video"
        payload = {
            "audio_url": body.get("audio_url") or body.get("input_audio_url"),
            "video_url": body.get("video_url") or body.get("input_video_url"),
            "image_url": body.get("image_url") or body.get("start_image_url"),
            "prompt": body.get("prompt"),
        }
        payload = {k: v for k, v in payload.items() if v}
        sub = await self._submit(key, slug, payload)
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError(_message(sub, 502), 502)
        return str(req_id)

    async def lipsync_status(self, key: str, job_id: str) -> VideoStatus:
        return await self.video_status(key, job_id)

    async def face_swap(self, key: str, body: dict) -> str:
        is_video = bool(body.get("video_url") or body.get("input_video_url"))
        slug = "ai-video-face-swap" if is_video else "ai-image-face-swap"
        if is_video:
            payload = {
                "video_url": body.get("video_url") or body.get("input_video_url"),
                "image_url": body.get("face_image_url") or body.get("swap_url") or body.get("image_url"),
            }
        else:
            payload = {
                "image_url": body.get("target_image_url") or body.get("image_url"),
                "swap_url": body.get("face_image_url") or body.get("swap_url"),
            }
        sub = await self._submit(key, slug, payload)
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError(_message(sub, 502), 502)
        return str(req_id)

    async def face_swap_status(self, key: str, job_id: str) -> VideoStatus:
        return await self.video_status(key, job_id)

    # ── OpenAI-compatible chat (AI Agent & studios) ───────────────────────────
    async def chat(self, key: str, body: dict) -> tuple[int, dict]:
        self._load()
        req = dict(body)
        model = str(req.get("model") or "")
        wants_tools = bool(req.get("tools"))
        if not model or (self._text_models and model not in self._text_models):
            req["model"] = self.chat_models[0]
        elif wants_tools and model not in self.chat_models:
            # Several MuAPI text endpoints reject OpenAI function/tool calling; use verified tool-capable models.
            req["model"] = self.chat_models[0]
        status, data = await self._call(key, "POST", "/v1/chat/completions", bearer=True, json=req)
        if status == 400 and wants_tools and req["model"] != self.chat_models[0]:
            msg = _message(data, status).lower()
            if "tool" in msg:
                req["model"] = self.chat_models[0]
                status, data = await self._call(key, "POST", "/v1/chat/completions", bearer=True, json=req)
        return status, data

    # ── cost estimates ────────────────────────────────────────────────────────
    def _quote(self, query: dict) -> dict:
        try:
            self._load()
            slug = str(query.get("model") or "")
            meta = self._by_name.get(slug)
            if not meta:
                return {"available": False}
            cost = meta.get("cost")
            if not isinstance(cost, (int, float)) or cost <= 0:
                return {"available": False}
            n = max(1, int(float(query.get("n") or 1))) if query.get("kind") == "image" else 1
            total = round(float(cost) * n, 6)
            return {"available": True, "total": total, "max_total": total}
        except (ValueError, ProviderError):
            return {"available": False}

    def estimate_now(self, key: str, query: dict) -> dict:
        return self._quote(query)

    async def estimate(self, key: str, query: dict) -> dict:
        return await asyncio.to_thread(self._quote, query)


provider = MuAPI()
