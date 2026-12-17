---
name: video-upscale
description: "Upscale/restore an existing video's resolution and detail via videorouter.sh. Use when the user has a video and wants it higher-resolution, sharper, or cleaned up — not a new generation."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Video Upscale

A single-call utility Skill, not a multi-stage production pipeline — one video in, one
upscaled video out.

## Required input

The user must supply an existing video (attached in chat, or a URL). If none is attached yet,
ask for it before doing anything else. Optionally ask how much bigger they want it (2x is the
default; 4x is available) — don't block on this, 2x is a fine default to proceed with.

## Tool call

Use `generate_video` with:
- `input_video_url`: the source video's URL (singular field — this is a video-to-video call,
  not `input_video_urls`/reference-to-video).
- `model`: `topaz-upscale-video-precision` (default — general quality restoration) or
  `topaz-upscale-video-generative` (resolution-focused). Use the general one unless the user asks
  specifically about resolution/sharpness only.
- `scale_factor`: `2.0` unless the user asked for more (`4.0`).
- `prompt`: a short generic line is fine, e.g. "Upscale and enhance this video, preserve all
  original detail and motion." — the backend doesn't actually read this for an upscale model,
  but the field is required.

Do not set `start_image_url`, `input_image_urls`, or `input_video_urls` on this call.

## Pause point

Confirm the source video and scale factor with the user before calling the tool (it's a real,
immediately-billed generation) — then run it and report back with the result.
