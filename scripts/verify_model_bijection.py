#!/usr/bin/env python3
"""Verify 1-to-1 bijection between live RITA Engine catalog and app model references,
plus complete white-label scrub across all user-facing files and API payloads."""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import providers  # noqa: E402
from providers.muapi import RitaEngine  # noqa: E402


LEGACY_SLUG_PATTERNS = [
    r"\bfal/[a-z0-9._/-]+",
    r"\bwavespeed/[a-z0-9._/-]+",
    r"\bhiggsfield/[a-z0-9._/-]+",
    r"\batlascloud/[a-z0-9._/-]+",
    r"\bmachgen/[a-z0-9._/-]+",
    r"\bkie/[a-z0-9._/-]+",
    r"\bvidu/[a-z0-9._/-]+",
    r"\bsegmind/[a-z0-9._/-]+",
    r"\bnovita/[a-z0-9._/-]+",
    r"\bpika/[a-z0-9._/-]+",
    r"\brunway/[a-z0-9._/-]+",
    r"\bbotsmart/[a-z0-9._/-]+",
    r"\bgemini-nano-banana[a-z0-9._-]*",
    r"\bgemini-3-pro-image-preview\b",
    r"\blyria-3\.5\b",
    r"\bopenrouter\b",
]


def scan_user_facing_muapi() -> list[str]:
    hits: list[str] = []
    targets: list[Path] = []
    for sub in ("web",):
        for p in (ROOT / sub).rglob("*"):
            if p.is_file() and p.suffix in {".html", ".js", ".css", ".json", ".md"}:
                targets.append(p)
    for name in ("README.md", "DEPLOY.md", ".env.example", "Dockerfile", "docker-compose.prod.yml", "hosted.py"):
        p = ROOT / name
        if p.is_file():
            targets.append(p)
    for p in sorted(targets):
        txt = p.read_text(errors="ignore")
        for idx, line in enumerate(txt.splitlines(), 1):
            if "muapi" in line.lower():
                hits.append(f"{p.relative_to(ROOT)}:{idx}: {line.strip()[:140]}")
    return hits


def scan_legacy_slugs() -> list[str]:
    hits: list[str] = []
    rx = re.compile("|".join(LEGACY_SLUG_PATTERNS), re.I)
    scan_paths: list[Path] = []
    for name in ("app.py", "portrait.py", "layers.py", "songs.py", "oh.py", "audio_routes.py", "common.py"):
        p = ROOT / name
        if p.is_file():
            scan_paths.append(p)
    for sub in ("studios", "web"):
        for p in (ROOT / sub).rglob("*"):
            if p.is_file() and p.suffix in {".py", ".js", ".html", ".md"}:
                if "node_modules" in p.parts:
                    continue
                scan_paths.append(p)
    for p in sorted(scan_paths):
        txt = p.read_text(errors="ignore")
        for idx, line in enumerate(txt.splitlines(), 1):
            if p.name == "menus.js" and "/runway/i" in line:
                continue
            m = rx.search(line)
            if m:
                hits.append(f"{p.relative_to(ROOT)}:{idx}: [{m.group(0)}] {line.strip()[:120]}")
    return hits


def extract_app_hardcoded_slugs() -> dict[str, list[str]]:
    """Extract hardcoded model slugs from core backend & frontend tool modules."""
    import app as main_app
    import layers as layers_mod
    import portrait as portrait_mod
    import songs as songs_mod
    from studios.gateway.studio import ads_studio, faceless_studio, shorts_studio

    refs: dict[str, list[str]] = {}
    refs["app.UPSCALE_IMAGE_MODELS"] = sorted(main_app.UPSCALE_IMAGE_MODELS)
    refs["app.REMIX_MODELS"] = sorted(main_app.REMIX_MODELS)
    refs["app.DUBBING_MODEL"] = [main_app.DUBBING_MODEL]
    refs["portrait.PORTRAIT_MODELS"] = sorted(portrait_mod.PORTRAIT_MODELS)
    refs["portrait.DEFAULT_MODEL"] = [portrait_mod.DEFAULT_MODEL]
    refs["layers.TEXT_MODEL"] = [layers_mod.TEXT_MODEL]
    refs["layers.BACKGROUND_REMOVE_MODEL"] = [layers_mod.BACKGROUND_REMOVE_MODEL]
    refs["songs.MODEL"] = [songs_mod.MODEL]
    refs["ads_studio.PROMPT_ASSISTANTS"] = [m["id"] for m in ads_studio.PROMPT_ASSISTANTS if m["id"] != "off"]
    refs["shorts_studio.TTS_MODEL"] = [shorts_studio.TTS_MODEL]
    refs["__studio_pref_keys__"] = list(
        set(ads_studio._IMAGE_T2I_PREFS)
        | set(ads_studio._IMAGE_EDIT_PREFS)
        | set(ads_studio._VIDEO_PREFS)
        | set(faceless_studio._IMAGE_T2I_PREFS)
    )

    # Parse option values from key HTML selects
    html_checks = {
        "web/index.html": ("pheModel", "fspModel", "aiiModel"),
        "web/pages/layers.html": ("lyEditModel", "lyUpModel", "lyAiModel"),
    }
    for rel, ids in html_checks.items():
        s = (ROOT / rel).read_text()
        for sid in ids:
            m = re.search(rf'<select[^>]*id="{sid}"[^>]*>(.*?)</select>', s, re.S)
            if m:
                vals = re.findall(r'<option[^>]*value="([^"]+)"', m.group(1))
                refs[f"{rel}#{sid}"] = vals

    # Parse agent.html defaults & AG_AGENT_MODELS
    ag_txt = (ROOT / "web/pages/agent.html").read_text()
    ag_defs = re.findall(r'AG_DEFAULT_(?:AGENT|IMAGE|VIDEO)_MODEL\s*=\s*"([^"]+)"', ag_txt)
    refs["agent.html:DEFAULTS"] = ag_defs
    m_ag = re.search(r"var AG_AGENT_MODELS\s*=\s*\[(.*?)\];", ag_txt, re.S)
    if m_ag:
        refs["agent.html:AG_AGENT_MODELS"] = re.findall(r'slug:\s*"([^"]+)"', m_ag.group(1))

    return refs


def fetch_live_upstream(key: str) -> list[dict]:
    import urllib.request
    req = urllib.request.Request(
        "https://api.muapi.ai/api/v1/models",
        headers={"x-api-key": key, "Accept": "application/json", "User-Agent": "RITA-STUDIO-Audit/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if isinstance(data, dict):
        return data.get("models") or data.get("data") or []
    return data if isinstance(data, list) else []


async def main() -> int:
    assert list(providers.PROVIDERS.keys()) == ["rita"], f"Unexpected providers: {list(providers.PROVIDERS.keys())}"
    engine: RitaEngine = providers.PROVIDERS["rita"]

    key = os.environ.get("RITA_ENGINE_API_KEY") or os.environ.get("MUAPI_API_KEY") or ""
    if not key and Path("/tmp/rita-studio-muapi.key").exists():
        key = Path("/tmp/rita-studio-muapi.key").read_text().strip()
        os.environ["RITA_ENGINE_API_KEY"] = key

    live_raw = fetch_live_upstream(key)
    live_slugs = {
        str(m.get("name") or "").strip()
        for m in live_raw
        if isinstance(m, dict) and m.get("name") and m.get("is_enabled", True) and not m.get("is_coming_soon", False)
    }
    print(f"Live upstream enabled models: {len(live_slugs)}")

    engine._load()

    # Check all_models() bijection
    app_all = engine.all_models()
    app_slugs = {str(m.get("id") or "").strip() for m in app_all.get("models", [])}
    missing_in_app = sorted(live_slugs - app_slugs)
    extra_in_app = sorted(app_slugs - live_slugs)

    # Check catalog("image"), catalog("video"), catalog("text"), and tool_models(...)
    img_cat = engine.catalog("image")
    vid_cat = engine.catalog("video")
    txt_cat = engine.catalog("text")
    audio_cat = engine.audio()

    cat_slugs: set[str] = set()
    for cat in (img_cat, vid_cat, txt_cat):
        for g in cat:
            for p in g.get("providers", []):
                cat_slugs.add(p["slug"])
    for m in audio_cat.get("models", []):
        s = m.get("id") or m.get("slug")
        if s:
            cat_slugs.add(s)
    for tool in ("edit", "extend", "upscale", "upscale_image", "reframe", "motion", "remix", "lipsync", "face_swap", "layers", "3d", "lora", "audio", "text", "other"):
        tcat = engine.tool_models(tool)
        for m in tcat:
            s = m.get("id") or m.get("slug")
            if s:
                cat_slugs.add(s)

    cat_extras = sorted(cat_slugs - live_slugs)
    cat_missing = sorted(live_slugs - cat_slugs)

    # Check white-label on API payloads
    payload_blobs = {
        "all_models": json.dumps(app_all),
        "catalog_image": json.dumps(img_cat),
        "catalog_video": json.dumps(vid_cat),
        "catalog_text": json.dumps(txt_cat),
        "audio": json.dumps(audio_cat),
    }
    api_muapi_hits = [k for k, v in payload_blobs.items() if "muapi" in v.lower()]

    # Check hardcoded app slugs against live_slugs
    refs = extract_app_hardcoded_slugs()
    live_keys = {g.get("key") for g in (img_cat + vid_cat)}
    orphan_refs: list[str] = []
    total_checked = 0
    for loc, slugs in refs.items():
        for s in slugs:
            total_checked += 1
            if loc == "__studio_pref_keys__":
                if s not in live_keys:
                    orphan_refs.append(f"{loc}: {s}")
            elif s not in live_slugs:
                orphan_refs.append(f"{loc}: {s}")

    # Static scans
    muapi_hits = scan_user_facing_muapi()
    legacy_hits = scan_legacy_slugs()

    print(f"all_models() exposed:         {len(app_slugs)}")
    print(f"  missing_in_app:             {len(missing_in_app)} {missing_in_app[:10]}")
    print(f"  extra_in_app:               {len(extra_in_app)} {extra_in_app[:10]}")
    print(f"Catalog + all tools union:    {len(cat_slugs)}")
    print(f"  cat_missing_from_live:      {len(cat_missing)} {cat_missing[:10]}")
    print(f"  cat_extra_not_in_live:      {len(cat_extras)} {cat_extras[:10]}")
    print(f"Hardcoded slugs checked:      {total_checked}")
    print(f"  orphan_hardcoded_slugs:     {len(orphan_refs)}")
    for o in orphan_refs:
        print(f"    ORPHAN: {o}")
    print(f"API payload 'muapi' hits:     {len(api_muapi_hits)} {api_muapi_hits}")
    print(f"User-facing 'muapi' hits:     {len(muapi_hits)}")
    for h in muapi_hits[:20]:
        print(f"    MUAPI: {h}")
    print(f"Legacy/non-live slug hits:    {len(legacy_hits)}")
    for h in legacy_hits[:20]:
        print(f"    LEGACY: {h}")

    ok = (
        len(live_slugs) > 0
        and len(missing_in_app) == 0
        and len(extra_in_app) == 0
        and len(cat_missing) == 0
        and len(cat_extras) == 0
        and len(orphan_refs) == 0
        and len(api_muapi_hits) == 0
        and len(muapi_hits) == 0
        and len(legacy_hits) == 0
    )
    print("\nBIJECTION & WHITE-LABEL AUDIT:", "PASS ✅" if ok else "FAIL ❌")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
