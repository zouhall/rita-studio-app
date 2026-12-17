"""OpenRouter (https://openrouter.ai): pictures and videos from its own models, with your OpenRouter key.

The model lists are read live from OpenRouter's public model endpoints (cached for six hours), so new models show up
without a release. What the pickers know about a model (sizes, lengths, resolutions, reference pictures) comes from
what OpenRouter says that model accepts. Prices are shown only where OpenRouter gives a plain per-picture or
per-second price; otherwise the picker shows none and the real cost is whatever OpenRouter bills.

Not offered here: voices, music, voice changer, lip sync, face swap (OpenRouter has no such endpoints)."""

from __future__ import annotations

import asyncio
import base64
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import httpx

from .base import Output, Provider, ProviderError, VideoStatus

API = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
ORIGIN = re.match(r"https?://[^/]+", API).group(0)
IDENTIFY = {"HTTP-Referer": "https://rita.studio", "X-Title": "RITA STUDIO"}
TIMEOUT = httpx.Timeout(320.0, connect=15.0)
CATALOG_TTL = 6 * 3600
MAX_IMAGE_MB = 20             # a picture sent inline as base64 (OpenRouter accepts data URLs)


def _message(data: object, status: int) -> str:
    """The error text OpenRouter sent, or a plain one for the status."""
    err = data.get("error") if isinstance(data, dict) else None
    text = err.get("message") if isinstance(err, dict) else err if isinstance(err, str) else ""
    if status == 401:
        return "OpenRouter did not accept this key."
    if status == 402:
        return "Your OpenRouter credits are too low for this. Add credits at openrouter.ai/credits."
    return str(text or f"OpenRouter returned an error ({status}).")[:400]


def _creator_and_label(model: dict) -> tuple[str, str]:
    name = str(model.get("name") or model["id"])
    if ":" in name:
        creator, label = name.split(":", 1)
        return creator.strip(), label.strip()
    return model["id"].split("/")[0].replace("-", " ").title(), name


def _enum(params: Optional[dict], name: str) -> list:
    p = (params or {}).get(name) or {}
    return list(p.get("values") or []) if p.get("type") == "enum" else []


def _usd(x: float) -> str:
    return f"${x:.4f}".rstrip("0").rstrip(".") if x < 1 else f"${x:.2f}"


# ── model lists ──────────────────────────────────────────────────────────────
def _get(url: str):
    response = httpx.get(url if url.startswith("http") else API + url, headers=IDENTIFY, timeout=30)
    response.raise_for_status()
    return response.json()


def _image_price(model: dict) -> Optional[float]:
    """The lowest plain per-picture price across the hosts of a model; None when it is billed some other way."""
    try:
        endpoints = _get(ORIGIN + model["endpoints"]).get("endpoints") or []
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    prices = [p["cost_usd"] for e in endpoints for p in e.get("pricing") or []
              if p.get("billable") == "output_image" and p.get("unit") == "image" and p.get("cost_usd")]
    return min(prices) if prices else None


def _image_row(model: dict, price: Optional[float]) -> dict:
    params = model.get("supported_parameters") or {}
    refs = params.get("input_references") or {}
    modes = []
    if not refs.get("min"):
        modes.append("text_to_image")
    if refs.get("max"):
        modes.append("reference_to_image")
    creator, label = _creator_and_label(model)
    return {"key": re.sub(r"[^a-z0-9]", "", model["id"].lower()), "label": label, "creator": creator, "providers": [{
        "slug": model["id"], "provider": "OpenRouter", "modes": modes or ["text_to_image"],
        "price": f"from {_usd(price)}/image" if price else None, "price_value": price, "end_image": False,
        "ratios": [r for r in _enum(params, "aspect_ratio") if r != "auto"] or None,
        "img_tiers": _enum(params, "resolution"), "img_qualities": _enum(params, "quality"), "custom_size": "",
        "durations": None, "ref_max_total_secs": None, "resolutions": [], "res_prices": None,
        "ref_video_billed": False, "default_resolution": None,
        "img_formats": _enum(params, "output_format"), "img_backgrounds": _enum(params, "background"),
        "img_format_text_only": False}]}


def _video_prices(skus: dict, resolutions: list) -> dict:
    """{resolution: USD per second} from the plain per-second prices; token or per-megapixel prices are left out."""
    found: dict[str, float] = {}
    flat: Optional[float] = None
    for name, raw in (skus or {}).items():
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if name in ("duration_seconds",):
            flat = value
        elif name == "cents_per_second_output":
            flat = value / 100
        elif (m := re.fullmatch(r"duration_seconds_(\d+p|\dk)", name)):
            found[m.group(1).lower()] = value
        elif (m := re.fullmatch(r"cents_per_(?:video_output_second|second_output)_(\d+p|\dk)", name)):
            found[m.group(1).lower()] = value / 100
    if not found and flat is not None:
        return {r: flat for r in resolutions} or {"": flat}
    return {r: found[r.lower()] for r in resolutions if r.lower() in found}


def _video_row(model: dict) -> dict:
    kinds = {m.get("type") for m in model.get("input_modalities") or []}
    frames = model.get("supported_frame_images") or []
    modes = []
    if "text" in kinds:
        modes.append("text_to_video")
    if frames:
        modes.append("image_to_video")
    if "video" in kinds or "audio" in kinds or ("image" in kinds and not frames):
        modes.append("reference_to_video")
    resolutions = list(model.get("supported_resolutions") or [])
    prices = _video_prices(model.get("pricing_skus"), resolutions)
    cheapest = min(prices.values()) if prices else None
    creator, label = _creator_and_label(model)
    durations = [float(d) for d in model.get("supported_durations") or [] if d and d > 0]
    return {"key": re.sub(r"[^a-z0-9]", "", model["id"].lower()), "label": label, "creator": creator, "providers": [{
        "slug": model["id"], "provider": "OpenRouter", "modes": modes or ["text_to_video"],
        "price": f"from {_usd(cheapest)}/s" if cheapest else None, "price_value": cheapest,
        "end_image": "last_frame" in frames, "ratios": list(model.get("supported_aspect_ratios") or []) or None,
        "img_tiers": [], "img_qualities": [], "custom_size": "", "durations": durations or None,
        "ref_max_total_secs": None, "resolutions": resolutions,
        "res_prices": {r: prices[r] for r in resolutions if r in prices} or None, "ref_video_billed": False,
        "default_resolution": min(prices, key=prices.get) if prices else (resolutions[0] if resolutions else None),
        "_audio": bool(model.get("generate_audio")), "_seed": bool(model.get("seed"))}]}


class OpenRouter(Provider):
    id = "openrouter"
    name = "OpenRouter"
    key_env = "OPENROUTER_API_KEY"
    key_url = "https://openrouter.ai/keys"
    key_placeholder = "sk-or-..."
    transcribe_models = ["openai/whisper-large-v3-turbo", "openai/whisper-large-v3", "openai/whisper-1"]
    chat_models = ["google/gemini-3.8-flash", "z-ai/glm-5.3-flash"]

    def __init__(self) -> None:
        self._lists: dict[str, list] = {}
        self._at = 0.0
        self._lock = threading.Lock()

    # ── models ────────────────────────────────────────────────────────────────
    def _load(self) -> None:
        with self._lock:
            if self._lists and time.time() - self._at < CATALOG_TTL:
                return
            try:
                images = _get("/images/models").get("data") or []
                videos = _get("/videos/models").get("data") or []
                with ThreadPoolExecutor(8) as pool:
                    prices = list(pool.map(_image_price, images))
            except (httpx.HTTPError, ValueError) as exc:
                if self._lists:
                    return           # keep the last good list
                raise ProviderError("Could not load the OpenRouter model list. Try again in a moment.") from exc
            self._lists = {"image": [_image_row(m, p) for m, p in zip(images, prices)],
                           "video": [_video_row(m) for m in videos]}
            self._at = time.time()

    def catalog(self, kind: str) -> list[dict]:
        self._load()
        rows = self._lists["image" if kind == "image" else "video"]
        return [{**r, "providers": [{k: v for k, v in p.items() if not k.startswith("_")} for p in r["providers"]]}
                for r in rows]

    def _provider_of(self, kind: str, slug: str) -> dict:
        self._load()
        for row in self._lists[kind]:
            for p in row["providers"]:
                if p["slug"] == slug:
                    return p
        return {}

    def options(self) -> dict:
        self._load()
        hosts = [p for r in self._lists["video"] for p in r["providers"]]
        return {"caps": {}, "auto_locks_duration": [], "auto_upscale": [], "draft": [],
                "ultrawide": [p["slug"] for p in hosts if "21:9" in (p.get("ratios") or [])],
                "seed": [p["slug"] for p in hosts if p.get("_seed")], "no_auto": [], "no_ref_video": [],
                "pinned": False, "prompt_extend": [], "audio": [p["slug"] for p in hosts if p.get("_audio")]}

    def video_caps(self, slug: str) -> dict:
        return {}

    # ── calls ─────────────────────────────────────────────────────────────────
    async def _call(self, key: str, method: str, path: str, **kwargs) -> tuple[int, dict, httpx.Response]:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.request(method, path if path.startswith("http") else API + path,
                                                headers={"Authorization": f"Bearer {key}", **IDENTIFY}, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError("Could not reach OpenRouter") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data, response

    async def check_key(self, key: str) -> None:
        status, data, _ = await self._call(key, "GET", "/key")
        if status >= 400:
            raise ProviderError(_message(data, status), status)

    async def publish_file(self, key: str, path: Path, content_type: str) -> str:
        """OpenRouter reads a picture sent inline, so there is nothing to upload."""
        if path.stat().st_size > MAX_IMAGE_MB * 2**20:
            raise ProviderError(f"A reference file can be at most {MAX_IMAGE_MB} MB with OpenRouter.", 400)
        return f"data:{content_type};base64,{base64.b64encode(path.read_bytes()).decode()}"

    async def generate_image(self, key: str, body: dict) -> list[Output]:
        request = {k: body[k] for k in ("model", "prompt", "n", "resolution", "quality", "output_format", "background",
                                        "output_compression", "seed", "input_references") if body.get(k) not in (None, "")}
        if body.get("aspect_ratio") not in (None, "", "auto"):
            request["aspect_ratio"] = body["aspect_ratio"]
        request["response_format"] = "url"
        status, data, _ = await self._call(key, "POST", "/images", json=request)
        if status == 404 and "model" not in str(data).lower():       # the docs name this path two ways
            status, data, _ = await self._call(key, "POST", "/images/generations", json=request)
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        outputs = []
        for item in data.get("data") or []:
            if item.get("url"):
                outputs.append(Output(url=item["url"], content_type=item.get("media_type") or ""))
            elif item.get("b64_json"):
                outputs.append(Output(content=base64.b64decode(item["b64_json"]), content_type=item.get("media_type") or "image/png"))
        if not outputs:
            raise ProviderError("No image was returned")
        return outputs

    async def start_video(self, key: str, body: dict) -> str:
        request: dict = {"model": body["model"], "prompt": body.get("prompt") or ""}
        if body.get("aspect_ratio") not in (None, "", "auto"):
            request["aspect_ratio"] = body["aspect_ratio"]
        if body.get("duration_secs"):
            request["duration"] = int(round(float(body["duration_secs"])))
        for k in ("resolution", "seed"):
            if body.get(k) not in (None, ""):
                request[k] = body[k]
        if "generate_audio" in body:
            request["generate_audio"] = bool(body["generate_audio"])
        frames = [{"type": "image_url", "image_url": {"url": body[field]}, "frame_type": frame}
                  for field, frame in (("start_image_url", "first_frame"), ("end_image_url", "last_frame")) if body.get(field)]
        if frames:
            request["frame_images"] = frames
        if body.get("input_references"):
            request["input_references"] = body["input_references"]
        status, data, _ = await self._call(key, "POST", "/videos", json=request)
        if status >= 400 or not data.get("id"):
            raise ProviderError(_message(data, status if status >= 400 else 502), status if status >= 400 else 502)
        return data["id"]

    async def video_status(self, key: str, job_id: str) -> VideoStatus:
        status, data, _ = await self._call(key, "GET", f"/videos/{quote(job_id, safe='')}")
        if status >= 400:
            return VideoStatus("failed", error=_message(data, status))
        state = data.get("status")
        if state in ("failed", "cancelled", "expired"):
            return VideoStatus("failed", error=_message(data, 502) if data.get("error") else f"The video was {state}.")
        if state != "completed":
            return VideoStatus("pending")
        outputs = []
        for url in data.get("unsigned_urls") or []:          # downloaded with the key, then kept in your library
            code, _, response = await self._call(key, "GET", url)
            if code < 400 and response.content:
                outputs.append(Output(content=response.content, content_type=response.headers.get("content-type") or "video/mp4"))
        if not outputs:
            return VideoStatus("failed", error="The video finished but could not be downloaded. Try again.")
        return VideoStatus("done", outputs=outputs)

    # ── what the pages ask before a run ──────────────────────────────────────
    def _quote(self, query: dict) -> dict:
        try:
            if query.get("kind") == "image":
                price = self._provider_of("image", query.get("model", "")).get("price_value")
                total = price * max(1, int(float(query.get("n") or 1))) if price else None
            else:
                host = self._provider_of("video", query.get("model", ""))
                res_prices = host.get("res_prices") or {}
                rate = res_prices.get(query.get("resolution") or "") or host.get("price_value")
                total = rate * float(query.get("duration_secs") or 0) if rate and query.get("duration_secs") else None
        except (ValueError, ProviderError):
            total = None
        return {"available": True, "total": round(total, 6), "max_total": round(total, 6)} if total else {"available": False}

    def estimate_now(self, key: str, query: dict) -> dict:
        return self._quote(query)

    async def estimate(self, key: str, query: dict) -> dict:
        return await asyncio.to_thread(self._quote, query)

    # ── chat and speech to text (AI Clipping, the AI Agent) ──────────────────
    async def chat(self, key: str, body: dict) -> tuple[int, dict]:
        status, data, _ = await self._call(key, "POST", "/chat/completions", json=body)
        return status, data

    async def transcribe(self, key: str, model: str, audio: bytes, filename: str) -> dict:
        status, data, _ = await self._call(key, "POST", "/audio/transcriptions", files={"file": (filename, audio, "audio/mpeg")},
                                           data={"model": model, "response_format": "verbose_json",
                                                 "timestamp_granularities[]": "segment"})
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        return data


provider = OpenRouter()
