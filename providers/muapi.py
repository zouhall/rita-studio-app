"""RITA Engine: unified platform provider loading the complete live catalog of image, video,
audio, music, lip-sync, face-swap, layer, 3D, LoRA, and chat models via a single platform key.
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

# Flagship models surfaced first in pickers (exact / prefix priority).
_IMAGE_PRIORITY = [
    "nano-banana-3",
    "nano-banana-pro",
    "nano-banana-2-1",
    "nano-banana-2",
    "gpt-image-2.6-flare-text-to-image",
    "gpt-image-2.6-sunburst-text-to-image",
    "gpt-image-2-text-to-image",
    "bytedance-seedream-5.0-pro",
    "seedream-5.0-flash",
    "bytedance-seedream-v4.5",
    "midjourney-v8",
    "midjourney-v7",
    "ideogram-v4",
    "flux-kontext-pro",
    "flux-dev",
    "flux-pro",
    "nano-banana-3-edit",
    "nano-banana-pro-edit",
    "seedream-5.5-edit",
    "seedream-5.0-flash-edit",
]

_VIDEO_PRIORITY = [
    "seedance-2.5-flash-text-to-video",
    "seedance-2.5-text-to-video",
    "seedance-2-omni-reference",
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
    "grok-imagine-text-to-video",
]

_MUSIC_PRIORITY = [
    "suno-create-music",
    "minimax-music-3.0",
    "lyria-3-pro",
    "lyria-3",
    "lyria-2",
    "suno-generate-sounds",
    "suno-extend-music",
    "suno-remix-music",
    "suno-add-vocals",
    "suno-add-instrumental",
    "suno-generate-mashup",
    "mmaudio-v2-text-to-audio",
    "seed-audio-1.5-text-to-audio",
    "suno-convert-to-wav",
]

_MUSIC_BLURBS = {
    "suno-create-music": "Full songs with vocals or instrumental, style & structure control.",
    "minimax-music-3.0": "Studio-grade full songs from prompt + lyrics with section tags.",
    "lyria-3-pro": "Google's high-fidelity full-song music model.",
    "lyria-3": "Google Lyria 3 music generation from natural text prompts.",
    "lyria-2": "Fast instrumental and vocal music sketching with Lyria 2.",
    "suno-generate-sounds": "Sound effects, loops, stems and Foley audio.",
    "suno-extend-music": "Continue and extend an existing music track seamlessly.",
    "suno-remix-music": "Remix and re-arrange an existing song into a new style.",
    "suno-add-vocals": "Layer generated vocals onto an instrumental track.",
    "suno-add-instrumental": "Generate an instrumental arrangement around vocals.",
    "suno-generate-mashup": "Blend multiple audio tracks into a cohesive mashup.",
    "mmaudio-v2-text-to-audio": "Cinematic sound effects and ambient foley from text.",
    "seed-audio-1.5-text-to-audio": "Multi-modal audio & soundscape generation.",
    "suno-convert-to-wav": "Convert generated Suno tracks to lossless WAV.",
}

_DEFAULT_RATIOS_IMG = ["1:1", "4:5", "3:4", "2:3", "9:16", "16:9", "3:2", "4:3"]
_DEFAULT_RATIOS_VID = ["16:9", "9:16", "1:1", "4:3", "3:4"]
_DEFAULT_RESOLUTIONS_VID = ["720p", "1080p"]
_DEFAULT_DURATIONS_VID = [5.0, 8.0, 10.0]

# Verified tool-calling chat models prioritized first; all live Text-to-Text models are also supported.
_VERIFIED_TOOL_CHAT_MODELS = [
    "glm-5-3-flash-abliterated",
    "mimo-v2-6-flash-abliterated",
    "qwen-3-8-27b-abliterated",
    "gemma-4-26b-a4b-abliterated",
    "glm-5-3-abliterated",
]

_CHAT_PRIORITY = [
    "glm-5-3-flash-abliterated",
    "claude-sonnet-5-5",
    "claude-sonnet-5",
    "claude-opus-5-5",
    "claude-opus-4-8",
    "gpt-5-6-luna",
    "gpt-5-5",
    "gemini-3-8-flash",
    "gemini-3-1-pro",
    "deepseek-v4-1-flash",
    "deepseek-v4-pro",
    "qwen-3-8-27b-abliterated",
    "mimo-v2-6-flash-abliterated",
    "gemma-4-26b-a4b-abliterated",
]

# Preset voices mapped to real live TTS models (ElevenLabs, MiniMax, Seed TTS, Fish, Suno, Gemini TTS).
_PRESET_VOICES = [
    {"id": "elevenlabs-tts-turbo-2-5:Rachel", "label": "Rachel · Warm Editorial", "model": "elevenlabs-tts-turbo-2-5", "voice": "21m00Tcm4TlvDq8ikWAM"},
    {"id": "elevenlabs-tts-turbo-2-5:Adam", "label": "Adam · Deep Narrator", "model": "elevenlabs-tts-turbo-2-5", "voice": "pNInz6obpgDQGcFmaJgB"},
    {"id": "elevenlabs-tts-turbo-2-5:Bella", "label": "Bella · Soft Commercial", "model": "elevenlabs-tts-turbo-2-5", "voice": "EXAVITQu4vr4xnSDxMaL"},
    {"id": "elevenlabs-tts-turbo-2-5:Antoni", "label": "Antoni · Crisp Host", "model": "elevenlabs-tts-turbo-2-5", "voice": "ErXwobaYiN019PkySvjV"},
    {"id": "elevenlabs-tts-turbo-2-5:Elli", "label": "Elli · Energetic UGC", "model": "elevenlabs-tts-turbo-2-5", "voice": "MF3mGyEYCl7XYWbV9V6O"},
    {"id": "elevenlabs-v4:Josh", "label": "Josh · Cinema Trailer (v4)", "model": "elevenlabs-v4", "voice": "TxGEqnHWrfWFTfGW9XjX"},
    {"id": "elevenlabs-v4-turbo:Aria", "label": "Aria · Fast Studio (v4 Turbo)", "model": "elevenlabs-v4-turbo", "voice": "9BWtsMINqrJLrRacOk9x"},
    {"id": "elevenlabs-text-to-dialogue-v3:Dialogue", "label": "Multi-Speaker Dialogue (v3)", "model": "elevenlabs-text-to-dialogue-v3", "voice": "21m00Tcm4TlvDq8ikWAM"},
    {"id": "seed-tts-3.0:Studio", "label": "Seed TTS 3.0 · Natural Studio", "model": "seed-tts-3.0", "voice": "zh_female_shuangkuaisisi_moon_bigtts"},
    {"id": "fish-s2-1-pro:FishPro", "label": "Fish S2.1 Pro · Expressive", "model": "fish-s2-1-pro", "voice": "default"},
    {"id": "minimax-speech-2.6-hd:Narrator", "label": "MiniMax Speech 2.6 HD · Narrator", "model": "minimax-speech-2.6-hd", "voice": "English_CalmWoman"},
    {"id": "minimax-speech-2.6-turbo:Host", "label": "MiniMax Speech 2.6 Turbo · Host", "model": "minimax-speech-2.6-turbo", "voice": "English_Trustworthy_Man"},
    {"id": "suno-speech:SunoHost", "label": "Suno Speech · Spoken Host", "model": "suno-speech", "voice": "default"},
    {"id": "gemini-3-8-flash-tts:Kore", "label": "Gemini 3.8 Flash TTS · Kore", "model": "gemini-3-8-flash-tts", "voice": "Kore"},
    {"id": "gemini-3-8-flash-lite-tts:Puck", "label": "Gemini 3.8 Flash Lite TTS · Puck", "model": "gemini-3-8-flash-lite-tts", "voice": "Puck"},
    {"id": "gemini-3-1-flash-tts:Aoede", "label": "Gemini 3.1 Flash TTS · Aoede", "model": "gemini-3-1-flash-tts", "voice": "Aoede"},
    {"id": "gemini-2-5-pro-tts:Charon", "label": "Gemini 2.5 Pro TTS · Charon", "model": "gemini-2-5-pro-tts", "voice": "Charon"},
]

_MUSIC_SLUGS = {
    "suno-create-music",
    "minimax-music-3.0",
    "lyria-3-pro",
    "lyria-3",
    "lyria-2",
    "suno-generate-sounds",
    "suno-extend-music",
    "suno-remix-music",
    "suno-add-vocals",
    "suno-add-instrumental",
    "suno-generate-mashup",
    "mmaudio-v2-text-to-audio",
    "seed-audio-1.5-text-to-audio",
    "suno-convert-to-wav",
}

_TTS_SLUGS = {
    "elevenlabs-tts-turbo-2-5",
    "elevenlabs-v4",
    "elevenlabs-v4-turbo",
    "elevenlabs-text-to-dialogue-v3",
    "seed-tts-3.0",
    "fish-s2-1-pro",
    "minimax-speech-2.6-hd",
    "minimax-speech-2.6-turbo",
    "suno-speech",
    "gemini-3-8-flash-tts",
    "gemini-3-8-flash-lite-tts",
    "gemini-3-1-flash-tts",
    "gemini-2-5-pro-tts",
}

_VOICE_CLONE_SLUGS = {"minimax-voice-clone", "suno-voice-clone"}


def _usd(x: Optional[float]) -> Optional[str]:
    if not isinstance(x, (int, float)) or x <= 0:
        return None
    return f"${x:.4f}".rstrip("0").rstrip(".") if x < 1 else f"${x:.2f}"


def _scrub_vendor(text: str) -> str:
    """Never expose upstream vendor branding or URLs in user-facing error text."""
    s = re.sub(r"https?://(?:api\.)?muapi\.(?:ai|com)\S*", "RITA Engine", text, flags=re.I)
    s = re.sub(r"\bmuapi\b", "RITA Engine", s, flags=re.I)
    return s


def _message(data: object, status: int) -> str:
    if isinstance(data, dict):
        for k in ("detail", "message", "error"):
            v = data.get(k)
            if isinstance(v, dict):
                v = v.get("error") or v.get("message") or v.get("detail")
            if v:
                return _scrub_vendor(str(v)[:400])
    if status == 401:
        return "RITA Engine authentication failed. Please contact the platform administrator."
    if status == 402:
        return "Platform generation credits are temporarily exhausted. Please try again later."
    return f"RITA Engine returned HTTP {status}."


def _pretty_label(slug: str) -> tuple[str, str]:
    s = slug.lower()
    creator = "RITA"
    for prefix, brand in (
        ("nano-banana", "Google"), ("veo", "Google"), ("gemini", "Google"), ("lyria", "Google"),
        ("gpt-image", "OpenAI"), ("gpt-", "OpenAI"), ("openai-", "OpenAI"), ("sora", "OpenAI"),
        ("claude", "Anthropic"), ("deepseek", "DeepSeek"),
        ("kling", "Kuaishou"), ("seedance", "ByteDance"), ("bytedance-", "ByteDance"), ("seedream", "ByteDance"),
        ("seed-audio", "ByteDance"), ("seed-tts", "ByteDance"), ("seedvr", "ByteDance"), ("omnihuman", "ByteDance"),
        ("volcengine", "ByteDance"),
        ("wan", "Alibaba"), ("qwen", "Alibaba"), ("flux", "Black Forest Labs"),
        ("midjourney", "Midjourney"), ("ideogram", "Ideogram"), ("minimax", "MiniMax"),
        ("hailuo", "MiniMax"), ("suno", "Suno"), ("elevenlabs", "ElevenLabs"),
        ("heygen", "HeyGen"), ("runway", "Runway"), ("pixverse", "PixVerse"),
        ("vidu", "Vidu"), ("luma", "Luma"), ("grok", "xAI"), ("recraft", "Recraft"),
        ("topaz", "Topaz"), ("ltx", "Lightricks"), ("meshy", "Meshy"), ("tripo", "Tripo3D"),
        ("fish-", "Fish Audio"), ("sync-", "Sync"), ("veed-", "VEED"), ("creatify", "Creatify"),
        ("infinitetalk", "InfiniteTalk"), ("glm-", "Zhipu"), ("kimi-", "Moonshot"), ("mimo-", "Xiaomi"),
        ("mmaudio", "MMAudio"), ("z-image", "Z-Image"), ("sdxl", "Stability"),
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
    label = " ".join(
        w.upper() if w in ("hd", "4k", "2k", "3d", "t2v", "i2v", "r2v", "t2i", "i2i", "v2v", "gpt", "ai", "vip", "pro", "tts", "sfx", "wav", "ocr", "lora", "sdxl")
        else w.capitalize()
        for w in label.split()
    )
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
    _url_keys = (
        "url", "audio_url", "video_url", "image_url",
        "glb_url", "model_url", "mesh_url", "model_mesh", "file_url",
        "lora_url", "weights_url", "diffusers_lora_file",
    )
    raw = data.get("outputs")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item.startswith("http"):
                out.append(Output(url=item, content_type=default_ct))
            elif isinstance(item, dict):
                for uk in _url_keys:
                    u = item.get(uk)
                    if isinstance(u, dict):
                        u = u.get("url")
                    if isinstance(u, str) and u.startswith("http"):
                        out.append(Output(url=u, content_type=str(item.get("content_type") or default_ct)))
                        break
    elif isinstance(raw, dict):
        for uk in _url_keys:
            u = raw.get(uk)
            if isinstance(u, dict):
                u = u.get("url")
            if isinstance(u, str) and u.startswith("http") and not any(o.url == u for o in out):
                out.append(Output(url=u, content_type=default_ct))
    for k in ("output",) + _url_keys:
        v = data.get(k)
        if isinstance(v, dict):
            v = v.get("url")
        if isinstance(v, str) and v.startswith("http") and not any(o.url == v for o in out):
            out.append(Output(url=v, content_type=default_ct))
    return out


class RitaEngine(Provider):
    id = "rita"
    name = "RITA Engine"
    key_env = "MUAPI_API_KEY"
    key_url = ""
    key_placeholder = ""
    transcribe_models = ["openai-whisper"]
    chat_models = list(_VERIFIED_TOOL_CHAT_MODELS)

    def __init__(self) -> None:
        self._raw: list[dict] = []
        self._by_name: dict[str, dict] = {}
        self._lists: dict[str, list[dict]] = {}
        self._tools: dict[str, list[dict]] = {}
        self._audio_cache: dict = {}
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
                raise ProviderError("Could not load the RITA Engine model catalog. Try again in a moment.") from exc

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
        tools: dict[str, list[dict]] = {
            "edit": [],
            "extend": [],
            "upscale": [],
            "upscale_image": [],
            "reframe": [],
            "motion": [],
            "remix": [],
            "lipsync": [],
            "face_swap": [],
            "layers": [],
            "3d": [],
            "lora": [],
            "audio": [],
            "text": [],
            "other": [],
        }
        music_models: list[tuple[tuple[int, str], dict]] = []

        for m in raw:
            slug = m.get("name") or ""
            if not slug:
                continue
            cat = m.get("category") or "other"
            fields = set(m.get("input_fields") or [])
            cost = m.get("cost") if isinstance(m.get("cost"), (int, float)) else None
            creator, label = _pretty_label(slug)
            s = slug.lower()

            # 1) Image catalog — ALL Text to Image + ALL Image to Image + image LoRA models
            is_img_lora = cat in ("Lora Support", "Training") and (
                "image" in s or "flux" in s or "sdxl" in s or "qwen-image" in s or "z-image" in s
            ) and "trainer" not in s and "video" not in s
            if cat in ("Text to Image", "Image to Image") or is_img_lora:
                modes: list[str] = []
                if cat == "Text to Image" or (is_img_lora and "image-to-image" not in s and "edit" not in s):
                    modes.append("text_to_image")
                if (
                    cat == "Image to Image"
                    or any(f in fields for f in ("image_url", "images_list", "image_urls"))
                    or self._sibling(slug, "image")
                ):
                    modes.append("reference_to_image")
                price_str = f"from {_usd(cost)}/image" if _usd(cost) else None
                row = {
                    "key": re.sub(r"[^a-z0-9]", "", s),
                    "label": label if cat != "Image to Image" or "edit" in label.lower() or "upscal" in s else f"{label} (Edit)",
                    "creator": creator,
                    "providers": [{
                        "slug": slug,
                        "provider": "RITA Engine",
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

                # Specialized Image tools (upscale_image, layers, face_swap)
                if "upscal" in s or "skin-enhancer" in s:
                    tools["upscale_image"].append({
                        "slug": slug,
                        "family": label,
                        "label": label,
                        "creator": creator,
                        "provider": "RITA Engine",
                        "price": f"from {_usd(cost)}" if _usd(cost) else None,
                        "price_value": cost,
                        "scales": [1, 2, 4, 8] if "seedvr2" in s else [1, 2, 4],
                        "fields": sorted(fields),
                    })
                if "layer" in s or "background-remover" in s or "segment" in s:
                    tools["layers"].append({
                        "slug": slug,
                        "family": label,
                        "label": label,
                        "creator": creator,
                        "provider": "RITA Engine",
                        "price": f"from {_usd(cost)}" if _usd(cost) else None,
                        "price_value": cost,
                    })
                if "face-swap" in s:
                    tools["face_swap"].append({
                        "slug": slug,
                        "family": label,
                        "label": label,
                        "creator": creator,
                        "provider": "RITA Engine",
                        "media": "image",
                        "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    })

            # 2) Video catalog — ALL Text to Video + ALL Image to Video + video LoRA models
            is_vid_lora = cat in ("Lora Support", "Training") and ("video" in s or "wan2.1-lora" in s or "i2v" in s or "t2v" in s) and "trainer" not in s
            if cat in ("Text to Video", "Image to Video") or is_vid_lora:
                modes = []
                if cat == "Text to Video" or (is_vid_lora and "i2v" not in s):
                    modes.append("text_to_video")
                i2v_twin = self._sibling(slug, "video") if cat == "Text to Video" else None
                if cat == "Image to Video" or i2v_twin or any(f in fields for f in ("image_url", "images_list")):
                    modes.append("image_to_video")
                if "images_list" in fields or "videos_list" in fields or "reference" in s or "omni" in s:
                    modes.append("reference_to_video")
                twin_fields = set((by_name.get(i2v_twin) or {}).get("input_fields") or [])
                all_fields = fields | twin_fields
                has_end = any(f in all_fields for f in ("end_image_url", "last_image")) or "first-last" in s
                resolutions = _DEFAULT_RESOLUTIONS_VID if "resolution" in all_fields else []
                durations = _DEFAULT_DURATIONS_VID if "duration" in all_fields else [5.0]
                price_str = f"from {_usd(cost)}/clip" if _usd(cost) else None
                vid_label = label
                if cat == "Image to Video" and "i2v" not in s and not s.endswith("-image-to-video"):
                    vid_label = label
                elif cat == "Image to Video":
                    vid_label = f"{label} (I2V)" if not label.lower().endswith("i2v") else label
                row = {
                    "key": re.sub(r"[^a-z0-9]", "", s),
                    "label": vid_label,
                    "creator": creator,
                    "providers": [{
                        "slug": slug,
                        "provider": "RITA Engine",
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

            # 3) Video-to-Video tools — ALL 102 live V2V models classified into their matching tools
            if cat == "Video to Video":
                res = ["480p", "720p", "1080p"] if "resolution" in fields else []
                photos = 4 if "images_list" in fields else (1 if "image_url" in fields else 0)
                vid_refs = 2 if "videos_list" in fields else 0
                has_audio = "generate_audio" in fields or "enable_audio" in fields or "copy_audio" in fields
                base_entry = {
                    "slug": slug,
                    "family": label,
                    "label": label,
                    "creator": creator,
                    "provider": "RITA Engine",
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "price_value": cost,
                    "res": res,
                    "resolutions": res,
                    "default_res": "720p" if "720p" in res else (res[0] if res else ""),
                    "audio": has_audio,
                    "supports_audio": has_audio,
                    "supports_prompt": "prompt" in fields,
                    "uses_prompt": "prompt" in fields,
                    "photos": photos,
                    "video_refs": vid_refs,
                }
                matched_v2v = False
                if "upscal" in s:
                    is_factor = "upscale_factor" in fields
                    tools["upscale"].append({
                        **base_entry,
                        "control": "factor" if is_factor else ("resolution" if "resolution" in fields else "none"),
                        "options": ["2x", "4x"] if is_factor else (["1080p", "2k", "4k"] if "resolution" in fields else []),
                        "default": "2x" if is_factor else "1080p",
                        "factor_range": [1, 4] if is_factor else None,
                        "presets": [],
                    })
                    matched_v2v = True
                if "extend" in s:
                    tools["extend"].append({
                        **base_entry,
                        "min": 4,
                        "max": 12,
                        "meta": "4–12s",
                    })
                    matched_v2v = True
                if "reframe" in s:
                    tools["reframe"].append({
                        **base_entry,
                        "max": 15,
                        "ratios": ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"],
                        "res": res or ["720p", "1080p"],
                        "defres": "720p",
                        "positions": False,
                        "prompt": "prompt" in fields,
                    })
                    matched_v2v = True
                if "motion-control" in s or "animate" in s:
                    tools["motion"].append(base_entry)
                    matched_v2v = True
                if "remix" in s or "animate" in s or "edit" in s:
                    tools["remix"].append(base_entry)
                if "lip-sync" in s or "lipsync" in s or "infinitetalk" in s or "video-translate" in s:
                    tools["lipsync"].append({**base_entry, "mode": "video"})
                    matched_v2v = True
                if "face-swap" in s:
                    tools["face_swap"].append({**base_entry, "media": "video"})
                    matched_v2v = True
                if "background-remover" in s:
                    tools["layers"].append(base_entry)
                if not matched_v2v or "edit" in s or "restyle" in s or "remix" in s or "v2v" in s or "video-to-video" in s or "watermark" in s or "combiner" in s or "background-remover" in s:
                    tools["edit"].append(base_entry)

            # 4) Audio to Video (Lip Sync & Talking Avatars — ALL 17)
            if cat == "Audio to Video":
                is_vid = "video_url" in fields and "image_url" not in fields and "images_list" not in fields
                tools["lipsync"].append({
                    "slug": slug,
                    "family": label,
                    "label": label,
                    "creator": creator,
                    "provider": "RITA Engine",
                    "mode": "video" if is_vid else "image",
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "price_value": cost,
                    "res": ["480p", "720p", "1080p"] if ("resolution" in fields or "output_resolution" in fields) else [],
                    "fields": sorted(fields),
                })

            # 5) Audio / Music / TTS / Dubbing / Stem Separation (ALL 31)
            if cat in ("Text to Audio", "Audio to Audio", "Video to Audio"):
                tools["audio"].append({
                    "slug": slug,
                    "family": label,
                    "label": label,
                    "creator": creator,
                    "provider": "RITA Engine",
                    "category": cat,
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "price_value": cost,
                    "fields": sorted(fields),
                })
                if slug in _MUSIC_SLUGS:
                    is_suno = slug.startswith("suno-")
                    music_entry = {
                        "id": slug,
                        "label": label,
                        "creator": creator,
                        "group": creator,
                        "blurb": _MUSIC_BLURBS.get(slug, f"{label} music & audio generation."),
                        "price": f"{_usd(cost)} / track" if _usd(cost) else None,
                        "usd_per_song": cost,
                        "usd_per_minute": None,
                        "lyrics": ("lyrics" in fields) or is_suno,
                        "instrumental": ("instrumental" in fields) or ("is_instrumental" in fields),
                        "suno": is_suno,
                        "duration": [5, 180] if "duration" in fields else None,
                    }
                    music_models.append((_priority_rank(slug, _MUSIC_PRIORITY), music_entry))

            # 6) 3D Generation (ALL 10: Image to 3D + Text to 3D)
            if cat in ("Image to 3D", "Text to 3D"):
                tools["3d"].append({
                    "slug": slug,
                    "family": label,
                    "label": label,
                    "creator": creator,
                    "provider": "RITA Engine",
                    "category": cat,
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "price_value": cost,
                    "fields": sorted(fields),
                })

            # 7) LoRA & Training (ALL 30)
            if cat in ("Lora Support", "Training"):
                tools["lora"].append({
                    "slug": slug,
                    "family": label,
                    "label": label,
                    "creator": creator,
                    "provider": "RITA Engine",
                    "category": cat,
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "price_value": cost,
                    "fields": sorted(fields),
                })

            # 8) Text to Text (ALL 176 live LLMs)
            if cat == "Text to Text":
                tools["text"].append({
                    "slug": slug,
                    "family": label,
                    "label": label,
                    "creator": creator,
                    "provider": "RITA Engine",
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "price_value": cost,
                    "tool_capable": slug in _VERIFIED_TOOL_CHAT_MODELS,
                })

            # 9) Other utilities (ALL 17)
            if cat == "other":
                tools["other"].append({
                    "slug": slug,
                    "family": label,
                    "label": label,
                    "creator": creator,
                    "provider": "RITA Engine",
                    "price": f"from {_usd(cost)}" if _usd(cost) else None,
                    "price_value": cost,
                    "fields": sorted(fields),
                })

        img_rows.sort(key=lambda pair: pair[0])
        vid_rows.sort(key=lambda pair: pair[0])
        music_models.sort(key=lambda pair: pair[0])
        tools["text"].sort(key=lambda item: _priority_rank(item["slug"], _CHAT_PRIORITY))
        tools["upscale"].sort(key=lambda item: (0 if item["slug"].startswith("topaz-upscale-video-precision") else 1, item["slug"]))
        tools["upscale_image"].sort(key=lambda item: (0 if item["slug"].startswith("topaz-upscale-image-precision") else 1, item["slug"]))

        self._lists = {
            "image": [r for _, r in img_rows],
            "video": [r for _, r in vid_rows],
        }
        self._tools = tools

        live_voices = [v for v in _PRESET_VOICES if v["model"] in by_name]
        clone_cost = (by_name.get("minimax-voice-clone") or {}).get("cost")
        self._audio_cache = {
            "speech_voices": live_voices,
            "tts_models": [m["slug"] for m in tools["audio"] if m["slug"] in _TTS_SLUGS],
            "music": {
                "models": [m for _, m in music_models],
                "default": music_models[0][1]["id"] if music_models else "suno-create-music",
            },
            "clone": {"model": "minimax-voice-clone", "price_usd": clone_cost} if "minimax-voice-clone" in by_name else {},
            "dubbing": {"model": "seed-audio-1.5-video-dubbing"} if "seed-audio-1.5-video-dubbing" in by_name else {},
        }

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
                candidates += [f"{stem}-image-to-image", f"{stem}-edit", f"{stem}-i2i"]
            else:
                candidates += [f"{slug}-edit", f"{slug}-image-to-image", f"{slug}-i2i"]
        for c in candidates:
            if c in self._by_name:
                return c
        return None

    def catalog(self, kind: str) -> list[dict]:
        self._load()
        if kind == "text":
            return list(self._tools.get("text", []))
        rows = self._lists["image" if kind == "image" else "video"]
        return [{**r, "providers": [{k: v for k, v in p.items() if not k.startswith("_")} for p in r["providers"]]}
                for r in rows]

    def tool_models(self, tool: str) -> list[dict]:
        self._load()
        return list(self._tools.get(tool, []))

    def model_meta(self, slug: str) -> Optional[dict]:
        self._load()
        raw = self._by_name.get(slug)
        if not raw:
            return None
        creator, label = _pretty_label(slug)
        return {
            "id": slug,
            "slug": slug,
            "name": label,
            "creator": creator,
            "family": raw.get("family") or creator,
            "category": raw.get("category") or "other",
            "price": _usd(raw.get("cost")),
            "cost": raw.get("cost"),
            "description": _scrub_vendor(str(raw.get("description") or "").strip())[:240],
            "input_fields": sorted(raw.get("input_fields") or []),
            "required_fields": sorted(raw.get("required_fields") or []),
        }

    def all_models(self) -> dict:
        """Complete live catalog grouped by domain for bijection checks and unified pickers."""
        self._load()
        flat = []
        for slug, raw in sorted(self._by_name.items()):
            creator, label = _pretty_label(slug)
            flat.append({
                "id": slug,
                "slug": slug,
                "name": label,
                "creator": creator,
                "family": raw.get("family") or creator,
                "category": raw.get("category") or "other",
                "price": _usd(raw.get("cost")),
                "cost": raw.get("cost"),
                "description": _scrub_vendor(str(raw.get("description") or "").strip())[:240],
                "input_fields": sorted(raw.get("input_fields") or []),
                "required_fields": sorted(raw.get("required_fields") or []),
            })
        return {
            "total": len(flat),
            "models": flat,
            "image": self.catalog("image"),
            "video": self.catalog("video"),
            "text": self.catalog("text"),
            "tools": self._tools,
            "audio": self._audio_cache,
        }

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
            raise ProviderError("Could not reach RITA Engine.") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data

    async def _submit(self, key: str, slug: str, payload: dict) -> dict:
        self._load()
        meta = self._by_name.get(slug) or {}
        ep_url = str(meta.get("endpoint_url") or "").strip().lstrip("/")
        if ep_url.startswith("api/v1/"):
            ep_url = ep_url[len("api/v1/"):]
        target = ep_url or slug
        endpoint = f"/api/v1/{quote(target, safe='/')}"
        status, data = await self._call(key, "POST", endpoint, json=payload)
        if status == 404 and target != slug:
            status, data = await self._call(key, "POST", f"/api/v1/{quote(slug, safe='/')}", json=payload)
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
        raise ProviderError("Generation timed out.", 504)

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
            raise ProviderError("File upload did not return a URL.", 502)
        return str(url)

    # ── image generation / editing / upscaling / layers / bg-removal ──────────
    async def generate_image(self, key: str, body: dict) -> list[Output]:
        self._load()
        slug = str(body.get("model") or "nano-banana-3")
        refs = [
            r["image_url"]["url"]
            for r in (body.get("input_references") or [])
            if isinstance(r, dict) and (r.get("image_url") or {}).get("url")
        ]
        if body.get("image_url") and body["image_url"] not in refs:
            refs.insert(0, body["image_url"])

        # Route to edit/I2I sibling when references are provided and current slug doesn't accept images
        meta = self._by_name.get(slug) or {}
        fields = set(meta.get("input_fields") or [])
        if refs and not (fields & {"image_url", "images_list", "image_urls"}):
            twin = self._sibling(slug, "image")
            if twin:
                slug = twin
                meta = self._by_name.get(slug) or {}
                fields = set(meta.get("input_fields") or [])

        payload: dict = {}
        if body.get("prompt") or "prompt" in (meta.get("required_fields") or []):
            if "prompt" in fields or not fields:
                payload["prompt"] = body.get("prompt") or ""

        if body.get("aspect_ratio") not in (None, "", "auto"):
            ar = str(body["aspect_ratio"])
            if "aspect_ratio" in fields or not fields:
                payload["aspect_ratio"] = ar
            elif "size" in fields:
                payload["size"] = ar
            elif "width" in fields and "height" in fields:
                w, h = {
                    "1:1": (1024, 1024),
                    "16:9": (1344, 768),
                    "9:16": (768, 1344),
                    "4:3": (1152, 896),
                    "3:4": (896, 1152),
                    "3:2": (1216, 832),
                    "2:3": (832, 1216),
                    "21:9": (1536, 640),
                }.get(ar, (1024, 1024))
                payload["width"], payload["height"] = w, h
        if body.get("size") and "size" in fields:
            payload["size"] = body["size"]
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
        if body.get("n") and "num_layers" in fields:
            payload["num_layers"] = int(body["n"])
        if body.get("n") and "max_images" in fields:
            payload["max_images"] = int(body["n"])
        if body.get("seed") is not None and "seed" in fields:
            payload["seed"] = body["seed"]

        # Upscaler & enhancer controls mapped directly to live fields
        sf = body.get("scale_factor") or body.get("upscale_factor") or body.get("scale")
        if sf is not None:
            if "upscale_factor" in fields:
                payload["upscale_factor"] = int(round(float(sf))) if isinstance(sf, (int, float, str)) and str(sf).replace(".", "", 1).isdigit() else sf
            elif "resolution" in fields and "resolution" not in payload:
                sfi = int(round(float(sf))) if str(sf).replace(".", "", 1).isdigit() else 2
                payload["resolution"] = "4k" if sfi >= 4 else "2k"
        for opt_key in (
            "face_enhancement", "face_enhancement_strength", "face_enhancement_creativity",
            "sharpen", "denoise", "fix_compression", "strength", "creativity", "texture",
            "detail", "enhancement_strength", "color_preservation", "crop_to_fill",
            "subject_detection", "autoprompt", "mask_url",
        ):
            if body.get(opt_key) is not None and opt_key in fields:
                payload[opt_key] = body[opt_key]

        if refs:
            if "images_list" in fields:
                payload["images_list"] = refs
            elif "image_urls" in fields:
                payload["image_urls"] = refs
            else:
                payload["image_url"] = refs[0]

        n_runs = 1 if ("num_images" in payload or "num_layers" in payload or "max_images" in payload) else max(1, min(4, int(body.get("n") or 1)))
        outputs: list[Output] = []
        for _ in range(n_runs):
            sub = await self._submit(key, slug, payload)
            direct = _extract_outputs(sub)
            if direct:
                outputs.extend(direct)
                continue
            req_id = sub.get("request_id") or sub.get("id")
            if not req_id:
                raise ProviderError("RITA Engine did not return a request_id for the image.", 502)
            done = await self._poll(key, str(req_id))
            outputs.extend(_extract_outputs(done))
        if not outputs:
            raise ProviderError("RITA Engine finished without returning an image.", 502)
        return outputs

    # ── video generation / editing / upscaling / motion / remix / reframe ────
    async def start_video(self, key: str, body: dict) -> str:
        self._load()
        slug = str(body.get("model") or "seedance-2.5-flash-text-to-video")
        start_img = body.get("start_image_url") or body.get("image_url")
        end_img = body.get("end_image_url") or body.get("last_image")
        in_video = body.get("input_video_url") or body.get("video_url")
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
        aud_refs = [
            r["audio_url"]["url"]
            for r in (body.get("input_references") or [])
            if isinstance(r, dict) and r.get("type") == "audio_url" and (r.get("audio_url") or {}).get("url")
        ]

        meta = self._by_name.get(slug) or {}
        fields = set(meta.get("input_fields") or [])
        if (start_img or img_refs) and not in_video and not (fields & {"image_url", "images_list"}):
            twin = self._sibling(slug, "video")
            if twin:
                slug = twin
                meta = self._by_name.get(slug) or {}
                fields = set(meta.get("input_fields") or [])

        payload: dict = {}
        if body.get("prompt") and ("prompt" in fields or not fields):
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
        if body.get("character_orientation") and "character_orientation" in fields:
            payload["character_orientation"] = body["character_orientation"]

        # Video upscaler parameters
        sf = body.get("scale_factor") or body.get("upscale_factor")
        if sf is None and isinstance(body.get("resolution"), str) and body["resolution"].lower().endswith("x"):
            sf = body["resolution"].lower().rstrip("x")
        if sf is not None and "upscale_factor" in fields:
            payload["upscale_factor"] = int(round(float(sf))) if str(sf).replace(".", "", 1).isdigit() else sf
        for opt_key in ("target_fps", "compression", "noise", "halo", "grain", "recover_detail", "creativity", "realism", "sharp", "softness", "H264_output", "mode"):
            if body.get(opt_key) is not None and opt_key in fields:
                payload[opt_key] = body[opt_key]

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
        if aud_refs:
            if "audios_list" in fields:
                payload["audios_list"] = aud_refs
            elif "audio_url" in fields:
                payload["audio_url"] = aud_refs[0]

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
                return VideoStatus("failed", error="Generation completed without output URLs.")
            return VideoStatus("done", outputs=outputs)
        if state in ("failed", "cancelled", "error"):
            return VideoStatus("failed", error=_message(data, 502))
        return VideoStatus("pending")

    # ── audio (TTS, Voice Clone, Music, Dubbing) ──────────────────────────────
    def audio(self) -> dict:
        self._load()
        return self._audio_cache

    async def speech(self, key: str, model: str, voice: str, text: str) -> Output:
        self._load()
        slug = model if model in self._by_name else "elevenlabs-tts-turbo-2-5"
        fields = set((self._by_name.get(slug) or {}).get("input_fields") or [])
        payload: dict = {}
        if "dialogue" in fields and "prompt" not in fields:
            payload["dialogue"] = [{"text": text, "voice_id": voice}]
        elif "dialogue_turns" in fields:
            payload["speakers"] = [{"name": "Speaker", "voice": voice or "Kore"}]
            payload["dialogue_turns"] = [{"speaker": "Speaker", "text": text}]
        elif "script" in fields and "voice_id" not in fields:
            payload["script"] = text
            payload["prompt"] = text
        else:
            payload["prompt"] = text
            if "voice_id" in fields or not fields:
                payload["voice_id"] = voice
        sub = await self._submit(key, slug, payload)
        direct = _extract_outputs(sub, default_ct="audio/mpeg")
        if direct:
            return direct[0]
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError("RITA Engine did not return a speech request_id.", 502)
        done = await self._poll(key, str(req_id))
        outs = _extract_outputs(done, default_ct="audio/mpeg")
        if not outs:
            raise ProviderError("RITA Engine returned no audio.", 502)
        return outs[0]

    async def clone_voice(self, key: str, path: Path, content_type: str, name: str) -> tuple[str, str]:
        self._load()
        audio_url = await self.publish_file(key, path, content_type)
        slug = "minimax-voice-clone" if "minimax-voice-clone" in self._by_name else "suno-voice-clone"
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", name.lower())[:32] or f"rita_voice_{int(time.time())}"
        if slug == "minimax-voice-clone":
            payload = {"audio_url": audio_url, "custom_voice_id": f"rita_{safe_id}_{int(time.time()) % 10000}"}
        else:
            payload = {"audio_url": audio_url, "voice_name": name[:60]}
        sub = await self._submit(key, slug, payload)
        req_id = sub.get("request_id") or sub.get("id")
        done = await self._poll(key, str(req_id)) if req_id else sub
        voice_id = (
            done.get("voice_id")
            or done.get("custom_voice_id")
            or payload.get("custom_voice_id")
            or safe_id
        )
        tts_model = "minimax-speech-2.6-hd" if slug == "minimax-voice-clone" else "suno-speech"
        return str(voice_id), tts_model

    async def music(self, key: str, body: dict) -> tuple[Output, Optional[float]]:
        self._load()
        slug = str(body.get("model") or "suno-create-music")
        if slug not in self._by_name:
            slug = "suno-create-music"
        fields = set((self._by_name.get(slug) or {}).get("input_fields") or [])
        payload: dict = {}
        if slug == "minimax-music-3.0":
            payload = {
                "prompt": body.get("prompt") or body.get("style") or "Modern upbeat electronic pop",
                "lyrics": body.get("lyrics") or "[Instrumental]",
                "is_instrumental": bool(body.get("instrumental")),
            }
        elif slug.startswith("suno-"):
            payload = {
                "prompt": body.get("lyrics") or body.get("prompt") or "",
            }
            if "style" in fields:
                payload["style"] = body.get("style") or body.get("prompt") or "cinematic pop"
            if "title" in fields:
                payload["title"] = body.get("title") or "RITA Track"
            if "instrumental" in fields:
                payload["instrumental"] = bool(body.get("instrumental"))
            if body.get("negative_tags") and "negative_tags" in fields:
                payload["negative_tags"] = body["negative_tags"]
            if body.get("vocal_gender") in ("m", "f") and "vocal_gender" in fields:
                payload["vocal_gender"] = body["vocal_gender"]
            if body.get("duration") and "duration" in fields:
                payload["duration"] = int(body["duration"])
            if body.get("audio_url") and "audio_url" in fields:
                payload["audio_url"] = body["audio_url"]
        else:
            payload["prompt"] = body.get("prompt") or body.get("style") or "Cinematic modern music"
            if body.get("duration") and "duration" in fields:
                payload["duration"] = int(body["duration"])
            if body.get("audio_url") and "audio_urls" in fields:
                payload["audio_urls"] = [body["audio_url"]]

        sub = await self._submit(key, slug, payload)
        cost = (sub.get("cost") or {}).get("amount_usd") if isinstance(sub.get("cost"), dict) else None
        direct = _extract_outputs(sub, default_ct="audio/mpeg")
        if direct:
            return direct[0], cost
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError("RITA Engine did not return a music request_id.", 502)
        done = await self._poll(key, str(req_id), max_wait=420.0)
        if cost is None and isinstance(done.get("cost"), dict):
            cost = done["cost"].get("amount_usd")
        outs = _extract_outputs(done, default_ct="audio/mpeg")
        if not outs:
            raise ProviderError("RITA Engine returned no music track.", 502)
        return outs[0], cost

    async def dub(self, key: str, body: dict) -> dict:
        self._load()
        slug = str(body.get("model") or "seed-audio-1.5-video-dubbing")
        if slug not in self._by_name:
            slug = "seed-audio-1.5-video-dubbing"
        lang = body.get("language") or "en"
        payload = {
            "video_url": body.get("video_url"),
            "prompt": f"Dub the speech naturally into language code '{lang}' preserving speaker tone and timing.",
        }
        sub = await self._submit(key, slug, payload)
        direct = _extract_outputs(sub, default_ct="video/mp4")
        if direct:
            return {"url": direct[0].url, "video_url": direct[0].url}
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError(_message(sub, 502), 502)
        done = await self._poll(key, str(req_id), max_wait=420.0)
        outs = _extract_outputs(done, default_ct="video/mp4")
        if not outs:
            raise ProviderError("Dubbing finished without output media.", 502)
        return {"url": outs[0].url, "video_url": outs[0].url}

    # ── lip sync & face swap ──────────────────────────────────────────────────
    async def lipsync(self, key: str, body: dict) -> str:
        self._load()
        slug = str(body.get("model") or "")
        vid = body.get("video_url") or body.get("input_video_url")
        img = body.get("image_url") or body.get("start_image_url")
        aud = body.get("audio_url") or body.get("input_audio_url")
        if not slug or slug not in self._by_name:
            slug = "sync-lipsync" if vid else "omnihuman-2-0"
        fields = set((self._by_name.get(slug) or {}).get("input_fields") or [])
        payload: dict = {}
        if aud and ("audio_url" in fields or not fields):
            payload["audio_url"] = aud
        if vid and ("video_url" in fields or not fields):
            payload["video_url"] = vid
        if img:
            if "images_list" in fields and "image_url" not in fields:
                payload["images_list"] = [img]
            elif "image_url" in fields or not fields:
                payload["image_url"] = img
        if body.get("prompt") and ("prompt" in fields or not fields):
            payload["prompt"] = body["prompt"]
        if body.get("resolution"):
            if "output_resolution" in fields:
                payload["output_resolution"] = body["resolution"]
            elif "resolution" in fields:
                payload["resolution"] = body["resolution"]
        if body.get("seed") is not None and "seed" in fields:
            payload["seed"] = body["seed"]
        sub = await self._submit(key, slug, payload)
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError(_message(sub, 502), 502)
        return str(req_id)

    async def lipsync_status(self, key: str, job_id: str) -> VideoStatus:
        return await self.video_status(key, job_id)

    async def face_swap(self, key: str, body: dict) -> str:
        self._load()
        is_video = bool(body.get("video_url") or body.get("input_video_url"))
        slug = str(body.get("model") or ("ai-video-face-swap" if is_video else "ai-image-face-swap"))
        if slug not in self._by_name:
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
        valid_text = self._text_models or {m["slug"] for m in self._tools.get("text", [])}
        if not model or (valid_text and model not in valid_text):
            req["model"] = self.chat_models[0]
        elif wants_tools and model not in self.chat_models:
            # Use verified tool-capable model when OpenAI function/tool calling is requested.
            req["model"] = self.chat_models[0]
        status, data = await self._call(key, "POST", "/v1/chat/completions", bearer=True, json=req)
        if status == 400 and wants_tools and req["model"] != self.chat_models[0]:
            msg = _message(data, status).lower()
            if "tool" in msg:
                req["model"] = self.chat_models[0]
                status, data = await self._call(key, "POST", "/v1/chat/completions", bearer=True, json=req)
        return status, data

    # ── generic runner for all 920 live models (3D, LoRA, Audio, Utility, etc.) ──
    async def run_model(self, key: str, slug: str, inputs: dict) -> dict:
        self._load()
        meta = self._by_name.get(slug)
        if not meta:
            raise ProviderError(f"Unknown model '{slug}'.", 404)
        category = str(meta.get("category") or "")
        if category == "Text-to-Text" or slug in self._text_models:
            prompt = str(inputs.get("prompt") or inputs.get("text") or "").strip()
            if not prompt:
                raise ProviderError("Prompt is required.", 400)
            status, data = await self.chat(key, {"model": slug, "messages": [{"role": "user", "content": prompt}]})
            if status >= 400:
                raise ProviderError(_message(data, status), status)
            msg = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            return {"status": "completed", "text": str(msg)}

        fields = set(meta.get("input_fields") or [])
        required = list(meta.get("required_fields") or [])
        payload: dict = {}
        for k, v in (inputs or {}).items():
            if v is None or v == "" or k == "model":
                continue
            if not fields or k in fields:
                payload[k] = v

        # Map common media aliases when the model expects a list/singular counterpart
        img_u = inputs.get("image_url")
        if img_u:
            if "images_list" in fields and "images_list" not in payload:
                payload["images_list"] = [img_u] if isinstance(img_u, str) else img_u
            elif "image_urls" in fields and "image_urls" not in payload:
                payload["image_urls"] = [img_u] if isinstance(img_u, str) else img_u
            elif "image_url" in fields and "image_url" not in payload:
                payload["image_url"] = img_u
        vid_u = inputs.get("video_url")
        if vid_u:
            if "videos_list" in fields and "videos_list" not in payload:
                payload["videos_list"] = [vid_u] if isinstance(vid_u, str) else vid_u
            elif "video_url" in fields and "video_url" not in payload:
                payload["video_url"] = vid_u
        aud_u = inputs.get("audio_url")
        if aud_u:
            if "audios_list" in fields and "audios_list" not in payload:
                payload["audios_list"] = [aud_u] if isinstance(aud_u, str) else aud_u
            elif "audio_urls" in fields and "audio_urls" not in payload:
                payload["audio_urls"] = [aud_u] if isinstance(aud_u, str) else aud_u
            elif "audio_url" in fields and "audio_url" not in payload:
                payload["audio_url"] = aud_u

        missing = [r for r in required if r not in payload or payload[r] in (None, "", [])]
        if missing:
            raise ProviderError(f"Missing required input(s): {', '.join(missing)}.", 400)

        sub = await self._submit(key, slug, payload)
        direct = _extract_outputs(sub)
        if direct:
            return {"status": "completed", "outputs": direct}
        req_id = sub.get("request_id") or sub.get("id")
        if not req_id:
            raise ProviderError(_message(sub, 502), 502)
        return {"status": "queued", "job_id": str(req_id)}

    async def model_status(self, key: str, job_id: str) -> VideoStatus:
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
            outputs = _extract_outputs(data)
            if not outputs:
                return VideoStatus("failed", error="Generation completed without output URLs.")
            return VideoStatus("done", outputs=outputs)
        if state in ("failed", "cancelled", "error"):
            return VideoStatus("failed", error=_message(data, 502))
        return VideoStatus("pending")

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


MuAPI = RitaEngine
provider = RitaEngine()
