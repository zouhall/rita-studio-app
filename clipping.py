"""AI Clipping: find the best moments in a long video and cut them into short clips.

Two steps, each a background job the page polls:
  find: pull the sound out with ffmpeg, turn it into text with timestamps, ask a chat model for the best moments.
  cut:  cut the moments you kept (optionally to a 9:16 vertical frame) and save them like any other creation.
Both steps are billed to the user's key (speech to text is a fraction of a cent a minute; the chat call is tiny).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request

import library
from common import json_body, need_key
from providers import ProviderError

router = APIRouter()
log = logging.getLogger("rita-studio")

MAX_VIDEO_SECS = 120 * 60        # longer than this and the sound no longer fits one transcription upload
MIN_CLIP, MAX_CLIP = 8.0, 180.0
MAX_CLIPS = 8
JOB_KEEP_SECS = 3600

_jobs: dict[str, dict] = {}
_busy = asyncio.Semaphore(2)     # ffmpeg is heavy: two jobs at a time on the whole server


# ── ffmpeg ──────────────────────────────────────────────────────────────────────────────
def _need_ffmpeg() -> None:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise ProviderError("Install ffmpeg to use AI Clipping.", 400)


async def _run(*cmd: str, timeout: float = 900) -> bytes:
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        raise ProviderError("This video took too long to process.", 504)
    if proc.returncode:
        log.warning("ffmpeg failed: %s", err.decode("utf-8", "replace")[-300:])
        raise ProviderError("This video could not be read. Try an MP4.", 400)
    return out


async def duration_of(path: Path) -> float:
    out = await _run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nk=1:nw=1", str(path),
                     timeout=60)
    try:
        return float(out.decode().strip())
    except ValueError:
        raise ProviderError("This video could not be read. Try an MP4.", 400)


async def sound_of(path: Path) -> bytes:
    """Mono 16 kHz MP3 at 32 kbit/s: about 15 MB an hour."""
    return await _run("ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                      "-b:a", "32k", "-f", "mp3", "pipe:1")


async def cut(path: Path, start: float, end: float, vertical: bool) -> bytes:
    filters = ["-vf", "crop=ih*9/16:ih,scale=1080:1920,setsar=1"] if vertical else []
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "clip.mp4"
        await _run("ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{start:.2f}", "-i", str(path),
                   "-t", f"{end - start:.2f}", *filters, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                   "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out))
        return out.read_bytes()


# ── text ────────────────────────────────────────────────────────────────────────────────
def stamp(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 else f"{seconds // 60}:{seconds % 60:02d}"


def transcript_lines(result: dict) -> list[dict]:
    lines = []
    for seg in result.get("segments") or []:
        text = str(seg.get("text") or "").strip()
        try:
            start, end = float(seg["start"]), float(seg["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if text:
            lines.append({"start": start, "end": end, "text": text})
    return lines


def ask_for_moments(lines: list[dict], count: int, longest: int, total: float) -> str:
    text = "\n".join(f"[{l['start']:.1f}s] {l['text']}" for l in lines)
    return (
        f"Below is the transcript of a {stamp(total)} video, one line per spoken phrase, each with its start time in seconds.\n"
        f"Pick the {count} best moments to post as short clips: a clear hook at the start, one complete idea, a natural "
        f"end. Each clip must be between {int(MIN_CLIP)} and {longest} seconds long, and clips must not overlap.\n"
        'Answer with JSON only, in this shape: {"clips":[{"start":12.0,"end":47.5,"title":"a short title","why":"one '
        'sentence on why it works"}]}. start and end are seconds from the start of the video. Write title and why in '
        "the language of the transcript.\n\nTranscript:\n" + text)


def parse_moments(reply: str) -> list[dict]:
    match = re.search(r"\{.*\}", reply or "", re.S)
    try:
        items = json.loads(match.group(0)).get("clips") if match else None
    except ValueError:
        items = None
    return items if isinstance(items, list) else []


def tidy(items: list[dict], lines: list[dict], total: float, count: int, longest: int) -> list[dict]:
    """Keep what the model said that makes sense: inside the video, long enough, not overlapping; best first."""
    starts = [l["start"] for l in lines]
    ends = [l["end"] for l in lines]
    kept: list[dict] = []
    for item in items:
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            continue
        # a clip that starts or ends in the middle of a sentence is cut off: move to the nearest phrase edge
        start = min(starts, key=lambda s: abs(s - start), default=start)
        end = min(ends, key=lambda e: abs(e - end), default=end)
        start, end = max(0.0, start), min(total, end)
        if end - start > longest:
            end = start + longest
        if end - start < MIN_CLIP or any(start < k["end"] and end > k["start"] for k in kept):
            continue
        kept.append({"start": round(start, 2), "end": round(end, 2),
                     "title": str(item.get("title") or "").strip()[:80] or f"Clip {len(kept) + 1}",
                     "why": str(item.get("why") or "").strip()[:200]})
        if len(kept) == count:
            break
    return kept


# ── jobs ────────────────────────────────────────────────────────────────────────────────
def owner_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _sweep() -> None:
    for job_id in [j for j, v in _jobs.items() if time.time() - v["at"] > JOB_KEEP_SECS and v["status"] != "working"]:
        _jobs.pop(job_id, None)


def _start(owner: str, work) -> dict:
    _sweep()
    if any(j["owner"] == owner and j["status"] == "working" for j in _jobs.values()):
        raise ProviderError("One clipping job is already running. Wait for it to finish.", 429)
    job = {"id": uuid.uuid4().hex, "owner": owner, "status": "working", "step": "Starting…", "at": time.time()}
    _jobs[job["id"]] = job

    async def go():
        try:
            async with _busy:
                job["result"] = await work(job)
            job["status"] = "done"
        except (ProviderError, library.LibraryError) as exc:
            job["status"], job["error"] = "error", exc.message
        except Exception:
            log.exception("clipping job failed")
            job["status"], job["error"] = "error", "Something went wrong. Try again."
        job["at"] = time.time()

    job["task"] = asyncio.create_task(go())
    return job


def _source(url: str) -> Path:
    path = library.file_path(str(url or ""))
    if not path:
        raise ProviderError("Pick a video you uploaded.", 400)
    return path


async def _transcribe(provider, key: str, audio: bytes) -> dict:
    last: Optional[ProviderError] = None
    for model in provider.transcribe_models:
        try:
            return await provider.transcribe(key, model, audio, "sound.mp3")
        except ProviderError as exc:
            if exc.status in (401, 402, 403, 429):
                raise
            last = exc
    raise last or ProviderError("Could not turn the speech into text.", 502)


async def _choose(provider, key: str, prompt: str) -> str:
    last: Optional[ProviderError] = None
    for model in provider.chat_models:
        status, data = await provider.chat(key, {"model": model, "temperature": 0.3,
                                                 "messages": [{"role": "user", "content": prompt}]})
        if status < 400:
            try:
                return data["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, TypeError):
                last = ProviderError("The model gave no answer.", 502)
                continue
        message = (data.get("error") or {}).get("message") if isinstance(data.get("error"), dict) else None
        last = ProviderError(message or "The model could not pick moments.", status)
        if status in (401, 402, 403, 429):
            raise last
    raise last or ProviderError("The model could not pick moments.", 502)


@router.post("/studio/api/clipping/find")
async def find(request: Request):
    provider, key = need_key(request)
    if not (provider.transcribe_models and provider.chat_models):
        raise ProviderError(f"AI Clipping is not available with {provider.name}. Switch to another provider in Settings.", 400)
    body = await json_body(request)
    path = _source(body.get("url"))
    count = max(1, min(int(body.get("count") or 4), MAX_CLIPS))
    longest = max(int(MIN_CLIP) + 2, min(int(body.get("longest") or 45), int(MAX_CLIP)))
    _need_ffmpeg()

    async def work(job: dict) -> dict:
        job["step"] = "Reading the video…"
        total = await duration_of(path)
        if total > MAX_VIDEO_SECS:
            raise ProviderError("Videos can be at most 2 hours long.", 400)
        job["step"] = "Listening…"
        lines = transcript_lines(await _transcribe(provider, key, await sound_of(path)))
        if not lines:
            raise ProviderError("No speech found in this video. AI Clipping picks moments from what is said.", 400)
        job["step"] = "Picking the best moments…"
        clips = tidy(parse_moments(await _choose(provider, key, ask_for_moments(lines, count, longest, total))),
                     lines, total, count, longest)
        if not clips:
            raise ProviderError("No good moments found. Try a longer video or a different clip length.", 422)
        return {"clips": clips, "duration": round(total, 1)}

    return {"id": _start(owner_of(key), work)["id"]}


@router.post("/studio/api/clipping/cut")
async def cut_clips(request: Request):
    provider, key = need_key(request)
    body = await json_body(request)
    path = _source(body.get("url"))
    wanted = []
    for item in (body.get("clips") or [])[:MAX_CLIPS]:
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if MIN_CLIP <= end - start <= MAX_CLIP and start >= 0:
            wanted.append({"start": start, "end": end, "title": str(item.get("title") or "").strip()[:80]})
    if not wanted:
        raise ProviderError("Keep at least one clip, between 8 seconds and 3 minutes long.", 400)
    vertical = body.get("vertical") is True
    _need_ffmpeg()

    async def work(job: dict) -> dict:
        made = []
        for i, clip in enumerate(wanted, 1):
            job["step"] = f"Cutting clip {i} of {len(wanted)}…"
            url = library.save_file(await cut(path, clip["start"], clip["end"], vertical), "video/mp4")
            title = clip["title"] or f"Clip {i}"
            creation = library.add_creation(provider=provider.id, mode="video", body={"model": "ai-clipping", "prompt": title},
                                            params={"start": clip["start"], "end": clip["end"], "vertical": vertical},
                                            tool="clipping", running=True)
            library.finish_creation(creation, media=[url])
            made.append({**clip, "title": title, "url": url})
        return {"clips": made}

    return {"id": _start(owner_of(key), work)["id"]}


@router.get("/studio/api/clipping/jobs/{job_id}")
async def job_status(request: Request, job_id: str):
    _, key = need_key(request)
    job = _jobs.get(job_id)
    if not job or job["owner"] != owner_of(key):
        raise ProviderError("This job is gone. Start again.", 404)
    return {"status": job["status"], "step": job["step"], "error": job.get("error"), **(job.get("result") or {})}
