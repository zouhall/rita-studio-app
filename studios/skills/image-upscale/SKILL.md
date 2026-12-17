---
name: image-upscale
description: "Upscale/enhance an existing image's resolution and detail via videorouter.sh. Use when the user has an image and wants it higher-resolution or sharper — not a new generation."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Image Upscale

A single-call utility Skill, not a multi-stage production pipeline — one image in, one
upscaled image out.

## Required input

The user must supply an existing image (attached in chat, or a URL). If none is attached yet,
ask for it before doing anything else.

## Tool call

Use `generate_image` with:
- `input_image_urls`: a one-item array containing the source image's URL.
- `model`: `topaz-upscale-image-precision` (the only upscale-capable model on this platform today).
- `prompt`: a short generic line is fine, e.g. "Upscale and enhance this image, preserve all
  original detail." — the backend doesn't actually need a real prompt for this model, but the
  field is required.

## Pause point

Confirm the source image with the user before calling the tool (it's a real, immediately-
billed generation) — then run it and report back with the result.
