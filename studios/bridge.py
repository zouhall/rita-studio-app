"""The studios' model calls, in the shape they expect (a request object in, a JSON or audio response out), made through
the API provider. Pictures and videos they make also appear in your Assets."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi.responses import JSONResponse, Response

import library
import quota
from providers import ProviderError
from saving import collect_video, keep, publish_local

_lipsync_jobs: set[str] = set()


def _error(exc: ProviderError) -> JSONResponse:
    status = exc.status if 400 <= exc.status < 600 else 502
    return JSONResponse(status_code=status, content={"error": {"message": exc.message}})


from common import PLATFORM_MISSING_MSG, is_platform_provider


async def _unpack(req) -> tuple:
    api_user = req.state.api_user
    provider, key = api_user["provider"], api_user["key"]
    if not key:
        if is_platform_provider(provider.id):
            raise ProviderError(PLATFORM_MISSING_MSG, 503)
        raise ProviderError("Add your API key first.", 401)
    return provider, key, dict(await req.json())


async def images(req, bg=None) -> JSONResponse:
    try:
        provider, key, body = await _unpack(req)
        quota.check_and_record(req, provider=provider, model=str(body.get("model") or ""), kind="image", body=body)
        creation = library.add_creation(provider=provider.id, mode="images", body=body, params=None, tool="studio",
                                        running=True)
        try:
            outputs = await provider.generate_image(key, await publish_local(provider, key, body, {}))
            urls = [await keep(o, "png") for o in outputs]
        except ProviderError as exc:
            library.finish_creation(creation, error=exc.message, status=exc.status)
            raise
        except Exception:
            library.finish_creation(creation, error="Generation failed")
            raise
        library.finish_creation(creation, media=urls)
    except ProviderError as exc:
        return _error(exc)
    return JSONResponse({"data": [{"url": u} for u in urls]})


async def video_create(req, bg=None) -> JSONResponse:
    try:
        provider, key, body = await _unpack(req)
        quota.check_and_record(req, provider=provider, model=str(body.get("model") or ""), kind="video", body=body)
        job_id = await provider.start_video(key, await publish_local(provider, key, body, {}))
    except ProviderError as exc:
        return _error(exc)
    library.add_creation(provider=provider.id, mode="video", body=body, params=None, tool="studio", job_id=job_id)
    return JSONResponse({"id": job_id, "status": "queued"})


async def video_status(job_id: str, req) -> JSONResponse:
    api_user = req.state.api_user
    provider, key = api_user["provider"], api_user["key"]
    if not key:   # the key was removed: leave the job as it is until there is one again
        return JSONResponse({"id": job_id, "status": "queued"})
    try:
        if job_id in _lipsync_jobs:
            status = await provider.lipsync_status(key, job_id)
            if status.state == "done":
                return JSONResponse({"id": job_id, "status": "completed",
                                     "data": [{"url": await keep(o, "mp4")} for o in status.outputs]})
            state = "failed" if status.state == "failed" else "queued"
            return JSONResponse({"id": job_id, "status": state, "error": status.error})
        return JSONResponse(await collect_video(provider, key, job_id))
    except ProviderError as exc:
        return _error(exc)


async def speech(req, bg=None) -> Response:
    try:
        provider, key, body = await _unpack(req)
        quota.check_and_record(req, provider=provider, model=str(body.get("model") or ""), kind="music", body=body)
        output = await provider.speech(key, body.get("model"), body.get("voice"), body.get("input"))
    except ProviderError as exc:
        return _error(exc)
    return Response(content=output.content, media_type=output.content_type)


async def chat(req, bg=None) -> JSONResponse:
    try:
        provider, key, body = await _unpack(req)
        quota.check_and_record(req, provider=provider, model=str(body.get("model") or ""), kind="chat", body=body)
        cache: dict = {}
        for message in body.get("messages") or []:
            for part in message["content"] if isinstance(message.get("content"), list) else []:
                if part.get("type") == "image_url":   # the model cannot read files on your computer
                    part["image_url"] = await publish_local(provider, key, dict(part["image_url"]), cache)
        status, data = await provider.chat(key, body)
    except ProviderError as exc:
        return _error(exc)
    return JSONResponse(status_code=status, content=data)


async def lipsync_create(req, bg=None) -> JSONResponse:
    try:
        provider, key, body = await _unpack(req)
        quota.check_and_record(req, provider=provider, model=str(body.get("model") or ""), kind="video", body=body)
        job_id = await provider.lipsync(key, await publish_local(provider, key, body, {}))
    except ProviderError as exc:
        return _error(exc)
    _lipsync_jobs.add(job_id)
    return JSONResponse({"id": job_id, "status": "queued"})


def request_for(body: dict, api_user: dict) -> SimpleNamespace:
    async def json() -> dict:
        return body

    return SimpleNamespace(state=SimpleNamespace(api_user=api_user), headers={}, json=json)
