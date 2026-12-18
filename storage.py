"""Durable object storage adapter for RITA STUDIO media files.

Supports three modes seamlessly:
1. **Cloudflare Containers R2 Bridge** (`R2_BRIDGE_URL`, e.g. `http://rita.r2`):
   Plain HTTP PUT/GET/DELETE intercepted by the Worker's `R2Gateway` directly into
   Cloudflare R2 — zero S3 credentials needed inside the container and zero egress cost
   when the Worker serves `/files/{name}` directly from the edge.
2. **S3-compatible Cloudflare R2** (`R2_ENDPOINT` + `R2_BUCKET` + `R2_ACCESS_KEY_ID` + `R2_SECRET_ACCESS_KEY`):
   Standard AWS SigV4 requests over `httpx` (for Docker/VPS deployments using R2).
3. **Local disk only** (when neither is set): files stay in `DATA_DIR/files`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import logging
import os
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

log = logging.getLogger("rita-studio.storage")

_TIMEOUT = httpx.Timeout(connect=10.0, read=60.0, write=60.0, pool=10.0)


def _bridge_url() -> str:
    return (os.environ.get("R2_BRIDGE_URL") or "").strip().rstrip("/")


def _s3_config() -> tuple[str, str, str, str] | None:
    endpoint = (os.environ.get("R2_ENDPOINT") or "").strip().rstrip("/")
    account_id = (os.environ.get("R2_ACCOUNT_ID") or "").strip()
    if not endpoint and account_id:
        endpoint = f"https://{account_id}.r2.cloudflarestorage.com"
    bucket = (os.environ.get("R2_BUCKET") or "").strip()
    ak = (os.environ.get("R2_ACCESS_KEY_ID") or "").strip()
    sk = (os.environ.get("R2_SECRET_ACCESS_KEY") or "").strip()
    if endpoint and bucket and ak and sk:
        return endpoint, bucket, ak, sk
    return None


def enabled() -> bool:
    return bool(_bridge_url() or _s3_config())


def mode() -> str:
    if _bridge_url():
        return "r2_bridge"
    if _s3_config():
        return "r2_s3"
    return "local"


def _sign_s3(
    method: str,
    url: str,
    ak: str,
    sk: str,
    payload: bytes = b"",
    extra_headers: dict[str, str] | None = None,
) -> dict[str, str]:
    parsed = urlparse(url)
    now = dt.datetime.now(dt.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    region = "auto"
    service = "s3"

    payload_hash = hashlib.sha256(payload).hexdigest()
    headers = {
        "host": parsed.netloc,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if extra_headers:
        for k, v in extra_headers.items():
            headers[k.lower()] = v

    sorted_keys = sorted(headers.keys())
    canonical_headers = "".join(f"{k}:{headers[k].strip()}\n" for k in sorted_keys)
    signed_headers = ";".join(sorted_keys)
    canonical_uri = quote(parsed.path or "/", safe="/~-._")
    canonical_request = "\n".join(
        [method.upper(), canonical_uri, parsed.query or "", canonical_headers, signed_headers, payload_hash]
    )
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        ["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical_request.encode()).hexdigest()]
    )

    def _hmac(key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    k_date = _hmac(("AWS4" + sk).encode("utf-8"), date_stamp)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    k_signing = _hmac(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={ak}/{scope}, SignedHeaders={signed_headers}, Signature={signature}"
    )
    return headers


def put_bytes(key: str, data: bytes, content_type: str = "application/octet-stream") -> bool:
    """Persist bytes to remote R2 storage if configured. Returns True if stored remotely."""
    bridge = _bridge_url()
    if bridge:
        url = f"{bridge}/{quote(key, safe='/')}"
        r = httpx.put(url, content=data, headers={"Content-Type": content_type}, timeout=_TIMEOUT)
        r.raise_for_status()
        return True
    s3 = _s3_config()
    if s3:
        endpoint, bucket, ak, sk = s3
        url = f"{endpoint}/{bucket}/{quote(key, safe='/')}"
        hdrs = _sign_s3("PUT", url, ak, sk, data, {"content-type": content_type})
        r = httpx.put(url, content=data, headers=hdrs, timeout=_TIMEOUT)
        r.raise_for_status()
        return True
    return False


def get_bytes(key: str) -> bytes | None:
    """Fetch bytes from remote R2 storage. Returns None if not found or remote storage disabled."""
    bridge = _bridge_url()
    if bridge:
        url = f"{bridge}/{quote(key, safe='/')}"
        r = httpx.get(url, timeout=_TIMEOUT)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.content
    s3 = _s3_config()
    if s3:
        endpoint, bucket, ak, sk = s3
        url = f"{endpoint}/{bucket}/{quote(key, safe='/')}"
        hdrs = _sign_s3("GET", url, ak, sk)
        r = httpx.get(url, headers=hdrs, timeout=_TIMEOUT)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.content
    return None


def fetch_to_local(key: str, dest: Path) -> Path | None:
    """Ensure `key` exists on local disk (hydrating from R2 on cache miss)."""
    if dest.is_file():
        return dest
    if not enabled():
        return None
    try:
        data = get_bytes(key)
    except Exception as exc:
        log.warning("R2 fetch failed for %s: %s", key, exc)
        return None
    if data is None:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return dest


def delete_object(key: str) -> None:
    """Best-effort delete from remote R2 storage."""
    bridge = _bridge_url()
    if bridge:
        try:
            httpx.delete(f"{bridge}/{quote(key, safe='/')}", timeout=_TIMEOUT)
        except Exception as exc:
            log.warning("R2 bridge delete failed for %s: %s", key, exc)
        return
    s3 = _s3_config()
    if s3:
        endpoint, bucket, ak, sk = s3
        url = f"{endpoint}/{bucket}/{quote(key, safe='/')}"
        try:
            hdrs = _sign_s3("DELETE", url, ak, sk)
            httpx.delete(url, headers=hdrs, timeout=_TIMEOUT)
        except Exception as exc:
            log.warning("R2 S3 delete failed for %s: %s", key, exc)
