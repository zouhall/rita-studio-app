from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import BackgroundTasks, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, Response

from auth import store as auth_store
from gateway import ads_store, asset_quota, r2_uploads, shorts_store
from gateway.server._shared import _extract_media_urls
from gateway.server.audio import audio_speech
from gateway.server.chat import chat_completions
from gateway.server.pricing import estimate_media, with_platform_fee
from gateway.server.video import _supports_task_pin, _video_caps, videos_create, videos_status

from ._router import router
from .ads_studio import LLM_MODEL, LLM_TIMEOUT_S, _VIDEO_PREFS, _closest, _err, _err_message, _resp_json
from .core import _ShimRequest, _auth_err, _catalog, _current_org_id, _gate, _json_body, _unverified_err
from .elements import _AUDIO_EXT_TYPES, _element_media_ref_url, _valid_element_key

log = logging.getLogger(__name__)

PENDING_GRACE_S = 15 * 60
MAX_SCRIPT_LEN = 2500
MAX_IDEA_LEN = 1500
ASPECTS = ("9:16", "1:1", "4:5", "16:9")
DURATIONS = (5, 8, 10, 15)
WORDS_PER_SEC = 2.5
UPLOAD_KINDS = {"reference": "video/", "source": "video/", "character": "image/", "voice": "audio/"}

_SEEDANCE_25 = re.compile(r"seedance-2[.-]5", re.I)

_SITE_BASE = "https://videorouter.sh"
TTS_MODEL = "elevenlabs-tts-turbo-2-5"
VOICES = [
    {"id": "21m00Tcm4TlvDq8ikWAM", "label": "Rachel", "blurb": "Warm, editorial"},
    {"id": "EXAVITQu4vr4xnSDxMaL", "label": "Bella", "blurb": "Soft, commercial"},
    {"id": "ErXwobaYiN019PkySvjV", "label": "Antoni", "blurb": "Crisp, clear host"},
    {"id": "MF3mGyEYCl7XYWbV9V6O", "label": "Elli", "blurb": "Energetic UGC"},
    {"id": "TxGEqnHWrfWFTfGW9XjX", "label": "Josh", "blurb": "Cinema storyteller"},
    {"id": "pNInz6obpgDQGcFmaJgB", "label": "Adam", "blurb": "Deep, confident"},
]
_VOICE_IDS = {v["id"] for v in VOICES}

SAMPLES_URL = "/samples"


def _p(n: int, title: str, desc: str, tags: list[str], aspect: str, prompt: str, script: str) -> dict:
    sentences = re.split(r"(?<=[.!?])\s+", script.strip())
    start: list[str] = []
    for sen in sentences:
        if start and len(" ".join(start + [sen]).split()) > 38:
            break
        start.append(sen)
    return {"ref": f"o-{n}", "builtin": True, "official": True, "title": title, "description": desc, "tags": tags,
            "aspect_ratio": aspect, "prompt": prompt, "script": script, "script_start": " ".join(start),
            "video_url": f"{SAMPLES_URL}/shorts-preset-{n}.mp4", "poster_url": f"{SAMPLES_URL}/shorts-preset-{n}.jpg",
            "ref_path": f"{SAMPLES_URL}/shorts-preset-{n}-ref.mp4"}


BUILTIN_PRESETS: list[dict] = [
    _p(1, "Money, quietly", "A calm money-habits story told lying on the grass, with doodle-style captions.",
       ["finance", "storytime"], "9:16",
       "A vertical confessional story: a young woman talks to her phone like a voice note, first lying on a lawn "
       "among scattered apples shot top-down, then sitting cross-legged in a garden. Soft overcast pastel light, "
       "handheld and intimate, a gentle sing-song cadence, with white hand-drawn doodle captions and loopy "
       "underline scribbles appearing word by word beside her.",
       "Every money guru online had a secret to sell me. A course, a signal group, a rented sports car in the "
       "background. And I was still broke by the 20th of every month. Then it clicked. The only one getting rich "
       "from those courses was the person selling them. So now I keep my money on four quiet pillars. Cushion, "
       "autopilot, boring, and patient. Cushion: three months of bills, untouched. Autopilot: savings leave on "
       "payday. Boring: broad, dull funds, no hot tips. Patient: let the years work. Together, money finally got "
       "quiet. I check it once a month and sleep just fine. So I put all four on one page, and it beat every course "
       "I almost bought. No secret made me calm — boring habits did."),
    _p(2, "What nobody tells you", "A founder's honest lessons to camera, with bold stat cards between points.",
       ["business", "lessons"], "9:16",
       "A vertical founder talking-head: a young man in tinted sunglasses and a heavy jacket sits at a wooden desk "
       "against a moody blue-grey wall, holding a small mic and gesturing as he talks. Opens on a blurred shot with a "
       "huge bold sans-serif stat card ('MORE THAN 100'), then sharpens into a medium shot with slow push-ins. "
       "Numbered lessons, confident conversational pacing, subtle desk-lamp glow.",
       "I put $9,400 into my clothing brand and made a total profit of $1,284. Ouch. Here's what nobody tells you "
       "about starting a clothing brand. Number one: show the process before you drop. I only started posting the "
       "process this year and I've already sold more than 100 hoodies, which is wild. But to get people to a product "
       "page, you need an audience. And for them to actually buy, they have to trust you. Number two: your first "
       "sample will be bad. Really bad. That's fine. The first orders are just feedback. Use the returns and DMs to "
       "fix the fit instead of pretending you nailed it on day one. I switched to a heavier fabric after the first "
       "returns, and that instantly made the hoodie feel premium. And last, momentum takes longer than you might "
       "think. Everyone expects their first drop to sell out in an hour, right? But those overnight brands are "
       "usually four years in the making. Two years since I sketched the first logo, and we've shipped more than 300 "
       "orders. And the crazy part is, I almost quit before any of that happened. So trust the process and keep "
       "shipping."),
    _p(3, "Five lessons, one great party", "A warm lifestyle explainer with candle-lit cutaways and italic serif captions.",
       ["events", "lifestyle"], "9:16",
       "A vertical lifestyle explainer: a woman in a cardigan sits at a bright table with an open notebook, "
       "speaking warmly to camera, intercut with soft cinematic B-roll — a hand lighting a candle at golden hour, a "
       "top-down shot of her in a sunlit living room, a long wedding table under string lights. Elegant italic "
       "serif captions where the key word is set in a contrasting italic. Airy natural light, calm pacing.",
       "This is your reminder that your party is not boring. It probably just needs a little direction to feel "
       "unforgettable. Five lessons of throwing an unforgettable party. Lesson one. I spent eight years planning "
       "weddings and parties people still talk about, and I learned it's never the budget that makes the night. It's "
       "the parts nobody plans. So I split it into five: the music, the light, the timing, the food, and the "
       "details. Each one needs the same attention. Without music, people won't dance, no matter how good the "
       "playlist looks on paper. Without light, the room has no mood. Without timing, the energy drops halfway "
       "through the night. And the food? Hungry guests leave early. I put all of it into one guide for your next "
       "event. Comment \"party\" below, and I'll send it to you. And one more thing, it's completely free."),
    _p(4, "Did you know? Colosseum", "A history explainer: the host sits low in frame while CG scenes play behind.",
       ["history", "explainer"], "9:16",
       "A vertical history explainer: a young woman in a tan jacket sits at the bottom of the frame speaking "
       "straight to camera while the upper two-thirds shows cinematic illustrations and CG reconstructions of the "
       "subject — a cutaway 3D model of the building, then photoreal period scenes. Deep navy backdrop, warm "
       "golden serif captions with the current phrase highlighted, steady locked-off host, quick purposeful "
       "cutaways every few seconds.",
       "The Colosseum had elevators almost 2,000 years ago, and honestly, that's not even the wildest part. It "
       "opened in the year 80, and the opening games ran for 100 days. Around 50,000 people poured in through 80 "
       "arches, and 76 of them had numbers carved above, like gates at a stadium. Where you sat depended on who you "
       "were. Senators down by the sand, ordinary citizens higher up, women and the poor at the very top. On hot "
       "days, sailors from the imperial fleet worked ropes and winches to pull a giant canvas awning over the crowd. "
       "And the word arena? It comes from the Latin for sand, spread across the floor to soak up the blood. Under "
       "that sand was the hypogeum, a maze of tunnels, cages, and machinery. Workers turned capstones to raise "
       "wooden lifts, 28 at first, later 60, and animals burst up through trap doors like magic. The last recorded "
       "show was in the year 523, and in 847, an earthquake brought down the south side. So be honest, would you "
       "have bought a ticket, or just come for the elevators?"),
    _p(5, "Warm film in one move", "An editing how-to with a mic'd host and screen-recording cutaways.",
       ["tutorial", "editing"], "4:3",
       "A tutorial clip: a young woman with braided pigtails and round glasses, in a plaid shirt at a cluttered "
       "wood-panelled desk, holds a mic and explains while gesturing. Big bold sans-serif captions slam in on key "
       "words ('MULTIPLE ADJUSTMENTS', '1 LOOK', 'WATCH'), and the edit cuts to crisp screen recordings of "
       "editing software showing each step, then back to the host. Warm tungsten room light, brisk upbeat pacing.",
       "This look is called warm film. Start with one preset in your editor. Building one look by hand means "
       "contrast, highlights, curves, color. Then repeat those adjustments across the rest of your edits. Or save a "
       "starting point. Watch. Find warm film in your presets. Drag it onto your clip and the whole grade lands in "
       "one move. And that's not all. You can also dial the strength up or down until the warmth feels exactly "
       "right for your footage. And if you want it, comment \"film\" and I'll send it to you. Bye."),
    _p(6, "Two drawing tricks", "A creative how-to: a host with a sketchbook and app screens between steps.",
       ["drawing", "tutorial"], "9:16",
       "A vertical creative how-to: a man in a hoodie stands in a dim loft holding a sketchbook, speaking to "
       "camera with relaxed hand gestures, cutting to clean dark-mode app screen recordings and to a still-life "
       "photo (a mug, a pitcher with pears) as each step is explained. Minimal white sans-serif captions, moody "
       "warm practical light, unhurried tutorial pacing.",
       "If you draw by yourself, you keep drawing one pose from your desk, but we can fix that. Here are two "
       "creative tricks for way better drawings you can try today. First one, the grid. Take two pictures, your "
       "subject, like this mug, and your blank page. Import both into a grid app as reference and canvas, turn on "
       "a 4x4 grid, copy square by square, and the proportions just land, like this. The second trick is "
       "two-tone. Take one photo and flatten it to pure black and white. Upload it, set the filter to two tones, "
       "and draw only those shapes, and you get crazy depth like this."),
    _p(7, "Mosaics and Stained Glass", "Two pictures made from pieces, transformed by the way they interact with light.",
       ["mosaicart", "stainedglass"], "9:16",
       "A vertical art explainer: a red-haired young woman in a green-and-orange striped sweater sits on a cream "
       "boucle sofa speaking to camera with a lavalier mic, cutting to sunlit macro shots — a stone floor mosaic "
       "of red and white tiles, then a vivid red stained-glass lotus with light pouring through. White bold "
       "captions with the key word highlighted in golden yellow, calm contemplative tone, gentle slow push-ins.",
       "Two pictures made from pieces, and the whole difference is what happens to the light. Look at this stone "
       "mosaic. Every piece is set flat, so daylight bounces off its surface and back at your eyes. Up close, it's "
       "all edges. Step back and it becomes one picture on a surface. Mosaics reflect. Now the window. Same "
       "pieces, opposite direction. Light passes through the colored glass, and the dark lead lines hold the shapes "
       "together. And the colors don't stay in the glass. Daylight carries them into the room across the floor, and "
       "they change as the day moves. That's transmitted light: light passing through and taking the picture with "
       "it. One keeps the image on a surface. The other lets it become part of the room you're standing in. "
       "Honestly, I'd stay in front of the window longer. The picture keeps changing with the light."),
    _p(8, "Don't get the cheapest tattoo", "Hard-won advice from a tattoo collector, with sketch cutaways.",
       ["tattoo", "advice"], "9:16",
       "A vertical advice talking-head: a man in a green cap, tinted green glasses and a mustard tee sits in a dim "
       "studio with warm practical lamps, hands clasped, speaking directly to camera. Cuts to overhead shots of a "
       "pencil sketch being drawn on a notebook, big bold stat text ('$50') and a numbered list overlay appearing "
       "as he makes each point. Conversational, punchy, slightly cinematic grade.",
       "The cheapest tattoo you'll ever get is usually the most expensive one. What's up? My name is Mateo and I've "
       "been collecting tattoos since I was barely 17. Most good artists charge around $200 an hour. But there's "
       "always some guy down the street who'll do it for like 50 bucks. And that's how cover-ups get made. So here's "
       "what you actually need to do instead. First, choose the artist for their style, not the shop that's closest "
       "to your house. If their work doesn't excite you, keep looking. And second, stop bringing in a screenshot "
       "and start bringing in an idea. Tell the artist what the piece should mean to you and let them design "
       "something that's actually yours. Before you book, look at their healed work, not just fresh photos. Make "
       "sure the studio is spotless and licensed. Check how clean the line work is and pay attention to how they "
       "actually talk to you in the consultation. That's how you end up with a tattoo you'll still be proud of "
       "when you're 70 years old."),
]
_BUILTIN_BY_REF = {p["ref"]: p for p in BUILTIN_PRESETS}


def _public_url(path: str) -> str:
    return _SITE_BASE + path


def _media_url(key: Optional[str]) -> Optional[str]:
    return f"/studio/api/shorts/media/{key}" if key else None


def _is_platform_admin(user: dict) -> bool:
    return (user.get("role") or "") == "admin"


def _creator_name(user: dict) -> str:
    return (str(user.get("name") or "").strip() or "Creator")[:32]


def _key_usable(org_id: int, key: Any) -> bool:
    return _valid_element_key(key) and (shorts_store.org_owns_key(org_id, key) or shorts_store.preset_shares_key(key))


def _preset_api(p: dict, *, user_id: int, liked: bool = False) -> dict:
    if p.get("builtin"):
        return {"ref": p["ref"], "builtin": True, "official": True, "title": p["title"], "description": p["description"],
                "tags": p["tags"], "prompt": p["prompt"], "script": p["script"], "script_start": p["script_start"],
                "aspect_ratio": p["aspect_ratio"], "video_url": p["video_url"], "poster_url": p["poster_url"],
                "reference_url": p["video_url"], "character_url": None, "creator": "VideoRouter", "views": 0,
                "likes": 0, "recreates": 0, "liked": False, "mine": False}
    return {"ref": str(p["id"]), "builtin": False, "official": bool(p["official"]), "title": p["title"],
            "description": p["description"], "tags": p["tags"], "prompt": p["prompt"], "script": p["script"],
            "script_start": p["script"], "aspect_ratio": p["aspect_ratio"], "video_url": p["video_url"],
            "poster_url": "", "reference_url": _media_url(p["reference_key"]),
            "character_url": _media_url(p["character_key"]),
            "creator": "VideoRouter" if p["official"] else (p["creator_name"] or "Creator"),
            "views": p["views"], "likes": p["likes"], "recreates": p["recreates"], "liked": liked,
            "mine": p["user_id"] == user_id}


def _gen_api(g: dict) -> dict:
    return {"id": g["id"], "use_case": g["use_case"], "preset_title": g["preset_title"], "script": g["script"],
            "prompt": g["prompt"], "model": g["model"], "aspect_ratio": g["aspect_ratio"], "duration": g["duration"],
            "status": g["status"], "media_urls": g["media_urls"], "error": g["error"], "created_at": g["created_at"],
            "reference_url": _media_url(g["reference_key"]), "character_url": _media_url(g["character_key"])}


def _est_duration(script: str) -> int:
    words = len(re.findall(r"\S+", script or ""))
    return int(min(15, max(5, math.ceil(words / WORDS_PER_SEC)))) if words else 8


def _video_providers() -> list[dict]:
    catalog = _catalog("video")
    by_key = {g["key"]: g for g in catalog}
    out: list[dict] = []
    for key in _VIDEO_PREFS:
        out += [p for p in (by_key.get(key) or {}).get("providers", [])]
    return out


def _pick_new(*, video_ref: bool, audio_ref: bool, image_ref: bool) -> tuple[Optional[dict], bool]:
    cands = [p for p in _video_providers() if "reference_to_video" in p["modes"]]
    for need_audio in ((True, False) if audio_ref else (False,)):
        for p in cands:
            lim = _video_caps(p["slug"]).refs or {}
            if video_ref and int(lim.get("videos") or 0) < 1:
                continue
            if need_audio and int(lim.get("audio") or 0) < 1:
                continue
            if image_ref and int(lim.get("images") or 0) < 1:
                continue
            return p, need_audio
    if not (video_ref or audio_ref):
        txt = [p for p in _video_providers() if "text_to_video" in p["modes"]]
        return (txt[0] if txt else None), False
    return None, False


def _pick_edit() -> Optional[dict]:
    from .edit_video import _edit_video_rows
    for r in _edit_video_rows():
        if _SEEDANCE_25.search(r["slug"]) and _supports_task_pin(r["slug"], "edit"):
            return r
    return None


def _resolution(provider: dict) -> Optional[str]:
    opts = provider.get("resolutions") or []
    return "720p" if "720p" in opts else (provider.get("default_resolution") or (opts[0] if opts else None))


def _secs_for(provider: dict, want: float) -> int:
    durs = provider.get("durations")
    return int(_closest(durs, want)) if durs else int(want)


@router.get("/studio/api/shorts/options")
def shorts_options(request: Request):
    if not _gate(request):
        return _auth_err()
    return {"voices": VOICES, "aspects": list(ASPECTS), "durations": list(DURATIONS)}


@router.post("/studio/api/shorts/upload")
async def shorts_upload(request: Request, file: UploadFile, kind: str = "reference"):
    user = _gate(request)
    if not user:
        return _auth_err()
    prefix = UPLOAD_KINDS.get(kind)
    if not prefix:
        return _err(400, "unknown upload kind")
    ctype = file.content_type or "application/octet-stream"
    if prefix == "audio/" and not ctype.startswith("audio/"):
        ctype = _AUDIO_EXT_TYPES.get(os.path.splitext(file.filename or "")[1].lower(), ctype)
        if ctype.startswith("video/webm") or ctype == "application/octet-stream":
            ctype = "audio/webm" if (file.filename or "").endswith(".webm") else ctype
    if not ctype.startswith(prefix):
        return _err(400, f"unsupported file type '{ctype}' — expected {prefix.rstrip('/')}")
    content = await file.read()
    limit = r2_uploads.MAX_UPLOAD_BYTES_BY_PREFIX[prefix]
    if len(content) > limit:
        return _err(400, f"file exceeds the {limit // (1024 * 1024)} MB upload limit")
    if await asyncio.to_thread(asset_quota.over_quota, user["id"], len(content)):
        return await asyncio.to_thread(asset_quota.quota_error, user["id"])
    key = await asyncio.to_thread(r2_uploads.upload_element_asset, content, file.filename or kind, ctype)
    await asyncio.to_thread(asset_quota.record, user["id"], key, len(content))
    row = await asyncio.to_thread(shorts_store.add_upload, org_id=_current_org_id(user), user_id=user["id"],
                                  kind=kind, key=key, filename=file.filename or kind)
    return {"key": key, "kind": kind, "url": _media_url(key), "id": row["id"]}


@router.get("/studio/api/shorts/uploads")
async def shorts_list_uploads(request: Request, kind: str = "reference"):
    user = _gate(request)
    if not user:
        return _auth_err()
    if kind not in UPLOAD_KINDS:
        return _err(400, "unknown upload kind")
    rows = await asyncio.to_thread(shorts_store.list_uploads, _current_org_id(user), kind)
    return {"uploads": [{"key": r["key"], "url": _media_url(r["key"]), "filename": r["filename"],
                         "created_at": r["created_at"]} for r in rows]}


@router.get("/studio/api/shorts/media/{key:path}")
async def shorts_media(key: str, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if not _valid_element_key(key):
        return _err(404, "not found")
    org_id = _current_org_id(user)
    ok = await asyncio.to_thread(_key_usable, org_id, key)
    if not ok:
        avatars = await asyncio.to_thread(ads_store.list_avatars, org_id)
        ok = any(key == a["image_key"] for a in avatars)
    if not ok:
        return _err(404, "not found")
    return RedirectResponse(url=r2_uploads.presigned_url_for_key(key, expires_in=300), status_code=302)


_VOICE_PREVIEW: dict[tuple[int, str], bytes] = {}


@router.get("/studio/api/shorts/voice-preview")
async def shorts_voice_preview(request: Request, voice: str = "nova"):
    user = _gate(request)
    if not user:
        return _auth_err()
    if voice not in _VOICE_IDS:
        return _err(400, "unknown voice")
    org_id = _current_org_id(user)
    audio = _VOICE_PREVIEW.get((org_id, voice))
    if audio is None:
        api_user = auth_store.get_or_create_studio_key(user["id"], org_id)
        audio, error = await _tts(api_user, voice, "Hi! This is how your short will sound.")
        if not audio:
            return _err(502, error or "preview failed", "upstream_error")
        _VOICE_PREVIEW[(org_id, voice)] = audio
    return Response(content=audio, media_type="audio/mpeg")


async def _tts(api_user: dict, voice: str, text: str) -> tuple[Optional[bytes], Optional[str]]:
    bg = BackgroundTasks()
    try:
        resp = await audio_speech(_ShimRequest({"model": TTS_MODEL, "voice": voice, "input": text}, api_user), bg)
    finally:
        await bg()
    if resp.status_code >= 400:
        _, data = _resp_json(resp)
        return None, _err_message(data, "voice generation failed")
    audio = bytes(resp.body)
    return (audio, None) if audio else (None, "the voice model returned no audio")


@router.get("/studio/api/shorts/presets")
async def shorts_list_presets(request: Request, shelf: str = "official"):
    user = _gate(request)
    if not user:
        return _auth_err()
    if shelf == "mine":
        rows = await asyncio.to_thread(shorts_store.list_presets, official=False, user_id=user["id"])
    elif shelf == "community":
        rows = await asyncio.to_thread(shorts_store.list_presets, official=False)
    else:
        rows = await asyncio.to_thread(shorts_store.list_presets, official=True)
    liked = await asyncio.to_thread(shorts_store.liked_ids, user["id"], [r["id"] for r in rows])
    out = [_preset_api(r, user_id=user["id"], liked=r["id"] in liked) for r in rows]
    if shelf == "official":
        out = [_preset_api(p, user_id=user["id"]) for p in BUILTIN_PRESETS] + out
    return {"presets": out}


@router.get("/studio/api/shorts/presets/{ref}")
async def shorts_get_preset(ref: str, request: Request, view: int = 0):
    user = _gate(request)
    if not user:
        return _auth_err()
    if ref in _BUILTIN_BY_REF:
        return _preset_api(_BUILTIN_BY_REF[ref], user_id=user["id"])
    if not ref.isdigit():
        return _err(404, "preset not found")
    p = await asyncio.to_thread(shorts_store.get_preset, int(ref))
    if not p:
        return _err(404, "preset not found")
    if view:
        await asyncio.to_thread(shorts_store.bump, p["id"], "views")
        p["views"] += 1
    liked = await asyncio.to_thread(shorts_store.liked_ids, user["id"], [p["id"]])
    return _preset_api(p, user_id=user["id"], liked=p["id"] in liked)


@router.post("/studio/api/shorts/presets/{preset_id}/like")
async def shorts_like_preset(preset_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    res = await asyncio.to_thread(shorts_store.toggle_like, preset_id, user["id"])
    if res is None:
        return _err(404, "preset not found")
    return {"liked": res[0], "likes": res[1]}


def _clean_tags(raw: Any) -> list[str]:
    items = raw if isinstance(raw, list) else re.split(r"[,\s]+", str(raw or ""))
    out: list[str] = []
    for t in items:
        t = re.sub(r"[^0-9A-Za-z_À-￿]", "", str(t).lstrip("#"))[:24].lower()
        if t and t not in out:
            out.append(t)
    return out[:shorts_store.MAX_TAGS]


@router.post("/studio/api/shorts/presets")
async def shorts_publish_preset(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    org_id = _current_org_id(user)
    try:
        gid = int(body.get("generation_id"))
    except (TypeError, ValueError):
        return _err(400, "pick one of your finished shorts to publish")
    g = await asyncio.to_thread(shorts_store.get_generation, org_id, gid)
    if not g or g["status"] != "completed" or not g["media_urls"]:
        return _err(400, "only a finished short can be published")
    title = str(body.get("title") or "").strip()[:shorts_store.MAX_TITLE_LEN] or g["preset_title"] or "Untitled short"
    p = await asyncio.to_thread(
        shorts_store.create_preset, org_id=org_id, user_id=user["id"], creator_name=_creator_name(user),
        official=_is_platform_admin(user), title=title,
        description=str(body.get("description") or "").strip()[:shorts_store.MAX_DESC_LEN],
        tags=_clean_tags(body.get("tags")), aspect_ratio=g["aspect_ratio"], video_url=g["media_urls"][0],
        reference_key=g["reference_key"] or g["source_key"], character_key=g["character_key"],
        prompt=g["prompt"], script=g["script"])
    return _preset_api(p, user_id=user["id"])


@router.delete("/studio/api/shorts/presets/{preset_id}")
async def shorts_delete_preset(preset_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    p = await asyncio.to_thread(shorts_store.get_preset, preset_id)
    if not p:
        return _err(404, "preset not found")
    if p["user_id"] != user["id"] and not _is_platform_admin(user):
        return _err(403, "only the creator can remove a preset", "forbidden")
    await asyncio.to_thread(shorts_store.delete_preset, preset_id)
    return {"ok": True}


@router.post("/studio/api/shorts/script")
async def shorts_script(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if auth_store.is_unverified_blocked(user):
        return _unverified_err()
    body, err = await _json_body(request)
    if err:
        return err
    idea = str(body.get("idea") or "").strip()[:MAX_IDEA_LEN]
    if len(idea) < 3:
        return _err(400, "write a few words about your idea first")
    try:
        secs = max(5, min(15, int(body.get("duration") or 10)))
    except (TypeError, ValueError):
        secs = 10
    ref = str(body.get("preset_ref") or "")
    template = _BUILTIN_BY_REF.get(ref)
    if not template and ref.isdigit():
        template = await asyncio.to_thread(shorts_store.get_preset, int(ref))
    words = int(secs * WORDS_PER_SEC)
    system = (f"You write spoken scripts for vertical short-form videos (TikTok/Reels/Shorts). Write ONLY what the "
              f"on-camera person says, about {words} words (about {secs} seconds read aloud), in a natural, "
              f"conversational voice. Open with a hook in the first sentence. No stage directions, no hashtags, no "
              f"emojis, no quotation marks around the script, no invented statistics or claims.")
    if template:
        system += f" Match the energy of this video style: {template['title']} — {template['description']}"
    api_user = auth_store.get_or_create_studio_key(user["id"], _current_org_id(user))
    chat_body = {"model": LLM_MODEL, "stream": False, "max_tokens": 600,
                 "messages": [{"role": "system", "content": system},
                              {"role": "user", "content": f"Idea: {idea}"}]}
    bg = BackgroundTasks()
    try:
        resp = await asyncio.wait_for(chat_completions(_ShimRequest(chat_body, api_user), bg), LLM_TIMEOUT_S)
        status, data = _resp_json(resp)
        if status >= 400:
            return _err(502, _err_message(data, "script generation failed"), "upstream_error")
        text = (data["choices"][0]["message"].get("content") or "").strip().strip('"')
    except Exception as exc:
        log.warning("shorts script writer failed", exc_info=True)
        return _err(502, f"script generation failed: {exc}", "upstream_error")
    finally:
        try:
            await bg()
        except Exception:
            pass
    if not text:
        return _err(502, "the model returned an empty script", "upstream_error")
    return {"script": text[:MAX_SCRIPT_LEN]}


def _plan(use_case: str, *, script: str, voice_mode: str, voice_secs: float, source_secs: float,
          has_ref_video: bool, has_character: bool) -> dict:
    if use_case == "edit":
        row = _pick_edit()
        if not row:
            return {"provider": None}
        want = min(15.0, max(2.0, math.ceil(source_secs or 8)))
        return {"provider": row, "duration": int(want), "audio_ref": False, "resolution": None,
                "ref_videos": 1, "ref_images": 0}
    want = voice_secs if (voice_mode == "upload" and voice_secs) else _est_duration(script)
    audio_ref = voice_mode in ("preset", "upload")
    provider, audio_ok = _pick_new(video_ref=has_ref_video, audio_ref=audio_ref, image_ref=has_character)
    if not provider:
        return {"provider": None}
    return {"provider": provider, "duration": _secs_for(provider, max(4, min(15, math.ceil(want)))),
            "audio_ref": audio_ok, "resolution": _resolution(provider),
            "ref_videos": 1 if has_ref_video else 0, "ref_images": 1 if has_character else 0}


@router.get("/studio/api/shorts/estimate")
def shorts_estimate(request: Request, use_case: str = "new", aspect_ratio: str = "9:16", words: int = 25,
                    voice_mode: str = "auto", voice_secs: float = 0, source_secs: float = 0,
                    ref_video: int = 0, character: int = 0):
    user = _gate(request)
    if not user:
        return _auth_err()
    use_case = "edit" if use_case == "edit" else "new"
    script = " ".join(["w"] * max(0, min(words, 500)))
    plan = _plan(use_case, script=script, voice_mode=voice_mode, voice_secs=voice_secs, source_secs=source_secs,
                 has_ref_video=bool(ref_video), has_character=bool(character))
    provider = plan.get("provider")
    if not provider:
        return {"available": False}
    slug = provider["slug"]
    dur = plan["duration"]
    if use_case == "edit":
        est = estimate_media("video", slug, aspect_ratio, 1, dur, plan["resolution"] or "720p", task_type="edit",
                             ref_videos=1, ref_video_secs=dur)
    else:
        est = estimate_media("video", slug, aspect_ratio, 1, dur, plan["resolution"] or "720p",
                             ref_images=plan["ref_images"], ref_videos=plan["ref_videos"],
                             ref_video_secs=dur if plan["ref_videos"] else 0)
    est = with_platform_fee(est, "video", slug, _current_org_id(user))
    if not est.get("available"):
        return {"available": False}
    total = est["total"]
    if voice_mode == "preset":
        total += 0.003
    return {"available": True, "total": round(total, 4), "model": slug, "duration": dur}


_TASKS: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


def _fallback_prompt(direction: str, script: str, has_ref: bool, has_char: bool, audio_ref: bool, dur: int,
                     aspect: str) -> str:
    parts = [f"A {dur}-second {aspect} vertical short-form video. {direction}"]
    if has_char:
        parts.append("The on-camera person is the person in the reference image — keep their face, hair and "
                     "outfit consistent throughout.")
    if has_ref:
        parts.append("Recreate the camera movement, shot pacing, editing rhythm and on-screen caption style of the "
                     "reference video, but with new content.")
    if script:
        parts.append("They speak the script lip-synced to the supplied voice track, exactly as written."
                     if audio_ref else f'They say, verbatim: "{script}"')
    return " ".join(parts)[:3800]


async def _write_prompt(api_user: dict, *, direction: str, script: str, has_ref: bool, has_char: bool,
                        audio_ref: bool, dur: int, aspect: str) -> str:
    fallback = _fallback_prompt(direction, script, has_ref, has_char, audio_ref, dur, aspect)
    system = (f"You write production-ready prompts for an AI video model that renders a {dur}-second {aspect} "
              f"vertical short. Structure it beat by beat with rough timestamps; specify framing, camera movement, "
              f"lighting, setting, on-screen caption style and the person's performance. Style to follow: {direction} "
              + ("The person is 'the person in the reference image'; keep them consistent. " if has_char else "")
              + ("Mirror the camera moves, pacing and caption style of 'the reference video' without copying its "
                 "content. " if has_ref else "")
              + ("The person lip-syncs to the supplied reference audio, which contains the script; do not invent "
                 "other dialogue. " if audio_ref else
                 "Include the spoken script verbatim in quotes, spoken by the person. " if script else "")
              + "Reply with JSON only: {\"prompt\": \"<the prompt>\"}")
    chat_body = {"model": LLM_MODEL, "stream": False, "max_tokens": 1200,
                 "messages": [{"role": "system", "content": system},
                              {"role": "user", "content": f"Script: {script or '(none)'}"}]}
    bg = BackgroundTasks()
    try:
        resp = await asyncio.wait_for(chat_completions(_ShimRequest(chat_body, api_user), bg), LLM_TIMEOUT_S)
        status, data = _resp_json(resp)
        if status < 400:
            raw = (data["choices"][0]["message"].get("content") or "").strip()
            m = re.search(r"\{.*\}", raw, re.S)
            prompt = str(json.loads(m.group(0)).get("prompt") or "").strip() if m else ""
            if len(prompt) > 20:
                return prompt[:3800]
    except Exception:
        log.warning("shorts prompt writer failed", exc_info=True)
    finally:
        try:
            await bg()
        except Exception:
            pass
    return fallback


async def _run(gen_id: int, api_user: dict, ctx: dict) -> None:
    try:
        provider = ctx["provider"]
        audio_url: Optional[str] = ctx["voice_url"]
        if ctx["voice_mode"] == "preset" and ctx["audio_ref"]:
            audio, error = await _tts(api_user, ctx["voice_ref"], ctx["script"])
            if not audio:
                await asyncio.to_thread(shorts_store.update_generation, gen_id, status="failed", error=error)
                return
            key = await asyncio.to_thread(r2_uploads.upload_element_asset, audio, "voice.mp3", "audio/mpeg")
            audio_url = _element_media_ref_url(key)
        body: dict[str, Any] = {"model": provider["slug"], "aspect_ratio": ctx["aspect"],
                                "duration_secs": ctx["duration"]}
        if ctx["resolution"]:
            body["resolution"] = ctx["resolution"]
        if ctx["use_case"] == "edit":
            prompt = ctx["direction"].strip() + (f" Additional instructions: {ctx['script']}" if ctx["script"] else "")
            prompt = ("Restyle the supplied video in the following way, keeping the speaker, the words they say, "
                      "their voice and the timing exactly as in the original. " + prompt)[:3800]
            body["prompt"] = prompt
            body["input_references"] = [{"type": "video_url", "video_url": {"url": ctx["source_url"]}}]
            body["task_type"] = "edit"
        else:
            prompt = await _write_prompt(api_user, direction=ctx["direction"], script=ctx["script"],
                                         has_ref=bool(ctx["ref_url"]), has_char=bool(ctx["char_url"]),
                                         audio_ref=bool(audio_url), dur=ctx["duration"], aspect=ctx["aspect"])
            body["prompt"] = prompt
            if ctx["char_url"]:
                body.setdefault("input_references", []).append(
                    {"type": "image_url", "image_url": {"url": ctx["char_url"]}})
            if ctx["ref_url"]:
                body.setdefault("input_references", []).append(
                    {"type": "video_url", "video_url": {"url": ctx["ref_url"]}})
                if _supports_task_pin(provider["slug"], "reference"):
                    body["task_type"] = "reference"
            if audio_url:
                body.setdefault("input_references", []).append({"type": "audio_url", "audio_url": {"url": audio_url}})
        await asyncio.to_thread(shorts_store.update_generation, gen_id, prompt=prompt)
        bg = BackgroundTasks()
        try:
            status, data = _resp_json(await videos_create(_ShimRequest(body, api_user), bg))
        finally:
            await bg()
        if status >= 400 or not data.get("id"):
            await asyncio.to_thread(shorts_store.update_generation, gen_id, status="failed",
                                    error=_err_message(data, "video generation failed"))
            return
        await asyncio.to_thread(shorts_store.update_generation, gen_id, video_id=str(data["id"]))
    except Exception as exc:
        log.exception("shorts generation %s crashed", gen_id)
        await asyncio.to_thread(shorts_store.update_generation, gen_id, status="failed",
                                error=f"generation failed: {exc}")


@router.post("/studio/api/shorts/generate")
async def shorts_generate(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if auth_store.is_unverified_blocked(user):
        return _unverified_err()
    body, err = await _json_body(request)
    if err:
        return err
    org_id = _current_org_id(user)
    use_case = "edit" if body.get("use_case") == "edit" else "new"
    aspect = str(body.get("aspect_ratio") or "9:16")
    aspect = aspect if aspect in ASPECTS else "9:16"
    script = str(body.get("script") or "").strip()[:MAX_SCRIPT_LEN]

    ref = str(body.get("preset_ref") or "")
    direction, preset_title, preset_ref_key, builtin_ref_url = "", "", "", ""
    if ref in _BUILTIN_BY_REF:
        direction, preset_title = _BUILTIN_BY_REF[ref]["prompt"], _BUILTIN_BY_REF[ref]["title"]
        builtin_ref_url = _public_url(_BUILTIN_BY_REF[ref]["ref_path"])
    elif ref.isdigit():
        p = await asyncio.to_thread(shorts_store.get_preset, int(ref))
        if not p:
            return _err(400, "that preset no longer exists")
        direction, preset_title, preset_ref_key = p["prompt"], p["title"], p["reference_key"]
    elif ref:
        return _err(400, "unknown preset")
    if not direction:
        direction = ("A vertical short-form video with a clean modern look: a person speaking to camera, natural "
                     "light, bold readable captions, snappy pacing.")

    if use_case == "edit":
        source_key = str(body.get("source_key") or "")
        if not _key_usable(org_id, source_key):
            return _err(400, "upload the video you want edited first")
        source_secs = float(body.get("source_secs") or 0)
        if source_secs and source_secs > 30:
            return _err(400, "the video to edit can be at most 30 seconds long")
        plan = _plan("edit", script=script, voice_mode="auto", voice_secs=0, source_secs=source_secs,
                     has_ref_video=False, has_character=False)
        reference_key = character_key = ""
        voice_mode, voice_ref, voice_url = "auto", "", None
    else:
        source_key, source_secs = "", 0.0
        if not script:
            return _err(400, "write or generate a script first")
        reference_key = str(body.get("reference_key") or "") or preset_ref_key
        if reference_key and not _key_usable(org_id, reference_key):
            return _err(400, "that reference video isn't available — upload it again")
        character_key = ""
        if body.get("avatar_id") is not None:
            avatar = await asyncio.to_thread(ads_store.get_avatar, org_id, int(body["avatar_id"]))
            if not avatar:
                return _err(400, "that avatar no longer exists")
            character_key = avatar["image_key"]
        elif body.get("character_key"):
            character_key = str(body["character_key"])
            if not _key_usable(org_id, character_key):
                return _err(400, "that character image isn't available — upload it again")
        v = body.get("voice") if isinstance(body.get("voice"), dict) else {}
        voice_mode = v.get("mode") if v.get("mode") in ("auto", "preset", "upload") else "auto"
        voice_ref, voice_url, voice_secs = "", None, 0.0
        if voice_mode == "preset":
            voice_ref = str(v.get("voice") or "")
            if voice_ref not in _VOICE_IDS:
                return _err(400, "pick a voice")
        elif voice_mode == "upload":
            voice_ref = str(v.get("key") or "")
            if not _key_usable(org_id, voice_ref):
                return _err(400, "that voice recording isn't available — upload it again")
            voice_url = _element_media_ref_url(voice_ref)
            try:
                voice_secs = max(0.0, min(60.0, float(v.get("secs") or 0)))
            except (TypeError, ValueError):
                voice_secs = 0.0
        plan = _plan("new", script=script, voice_mode=voice_mode, voice_secs=voice_secs, source_secs=0,
                     has_ref_video=bool(reference_key or builtin_ref_url), has_character=bool(character_key))
        if reference_key and voice_secs and voice_secs > 15:
            return _err(400, "the voice track can be at most 15 seconds long")
    provider = plan.get("provider")
    if not provider:
        return _err(503, "no video model that supports this combination is available right now",
                    "service_unavailable")
    if use_case == "new" and voice_mode == "upload" and not plan["audio_ref"]:
        voice_url = None

    row = await asyncio.to_thread(
        shorts_store.create_generation, org_id=org_id, user_id=user["id"], use_case=use_case, preset_ref=ref,
        preset_title=preset_title, reference_key=reference_key, character_key=character_key,
        voice_mode=voice_mode, voice_ref=voice_ref, source_key=source_key, script=script, model=provider["slug"],
        aspect_ratio=aspect, duration=plan["duration"])
    if ref.isdigit():
        await asyncio.to_thread(shorts_store.bump, int(ref), "recreates")
    api_user = auth_store.get_or_create_studio_key(user["id"], org_id)
    ctx = {"use_case": use_case, "provider": provider, "direction": direction, "script": script, "aspect": aspect,
           "duration": plan["duration"], "resolution": plan["resolution"], "audio_ref": plan["audio_ref"],
           "voice_mode": voice_mode, "voice_ref": voice_ref, "voice_url": voice_url,
           "ref_url": (_element_media_ref_url(reference_key) if reference_key else (builtin_ref_url or None)),
           "char_url": _element_media_ref_url(character_key) if character_key else None,
           "source_url": _element_media_ref_url(source_key) if source_key else None}
    _spawn(_run(row["id"], api_user, ctx))
    return {"generation": _gen_api(row)}


async def _advance_video(g: dict, api_user: dict) -> dict:
    status, data = _resp_json(await videos_status(g["video_id"], _ShimRequest({}, api_user)))
    if status >= 400:
        return g
    st = data.get("status")
    if st in ("completed", "succeeded"):
        urls = _extract_media_urls(data)
        if urls:
            await asyncio.to_thread(shorts_store.update_generation, g["id"], status="completed", media_urls=urls)
            return {**g, "status": "completed", "media_urls": urls}
    elif st == "failed":
        msg = _err_message(data, "video generation failed")
        await asyncio.to_thread(shorts_store.update_generation, g["id"], status="failed", error=msg)
        return {**g, "status": "failed", "error": msg}
    return g


@router.get("/studio/api/shorts/generations")
async def shorts_list_generations(request: Request, limit: int = 40, offset: int = 0):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    rows = await asyncio.to_thread(shorts_store.list_generations, org_id, max(1, min(limit, 80)), max(0, offset))
    api_user = None
    now = datetime.now(timezone.utc)
    out = []
    for g in rows:
        if g["status"] == "pending":
            if g.get("video_id"):
                api_user = api_user or auth_store.get_or_create_studio_key(user["id"], org_id)
                try:
                    g = await _advance_video(g, api_user)
                except Exception:
                    log.warning("shorts video poll failed", exc_info=True)
            else:
                try:
                    age = (now - datetime.fromisoformat(g["created_at"])).total_seconds()
                except ValueError:
                    age = 0
                if age > PENDING_GRACE_S and not any(not t.done() for t in _TASKS):
                    msg = "generation was interrupted — please try again"
                    await asyncio.to_thread(shorts_store.update_generation, g["id"], status="failed", error=msg)
                    g = {**g, "status": "failed", "error": msg}
        out.append(_gen_api(g))
    return {"generations": out}


@router.delete("/studio/api/shorts/generations/{gen_id}")
async def shorts_delete_generation(gen_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    ok = await asyncio.to_thread(shorts_store.delete_generation, _current_org_id(user), gen_id)
    return {"ok": True} if ok else _err(404, "not found")
