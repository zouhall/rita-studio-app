---
name: image-to-video
description: "Animate a single still image into a video via videorouter.sh — the image is the start frame, a text prompt describes the motion. Use when the user has one image and wants it brought to life/animated."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Image to Video

A single-call utility Skill, not a multi-stage production pipeline — one start-frame image +
one motion prompt in, one video out.

## Required input

The user must supply a single image (attached in chat, or a URL) to use as the start frame. If
none is attached yet, ask for it before doing anything else. A motion/action description helps
but isn't strictly required — if absent, write a reasonable one from what's visible in the
image and confirm it with the user.

## Tool call

Use `generate_video` with:
- `start_image_url`: the image's URL (singular — this is the start-frame field, not
  `input_image_urls`).
- `prompt`: the motion/action description — what should happen/move in the shot, written as a
  clear, visual instruction.
- `model`: `seedance-2.5-flash-text-to-video` (default). `wan3.0-text-to-video` is a fallback for higher
  quality or if the default rejects the request.

Do not set `input_image_urls`, `input_video_urls`, `input_video_url`, or `input_audio_urls` on
this call — a single start frame only needs `start_image_url`.

## Pause point

Confirm the image and the motion prompt with the user before calling the tool (it's a real,
immediately-billed generation) — then run it and report back with the result.
