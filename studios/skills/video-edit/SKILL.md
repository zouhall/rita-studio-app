---
name: video-edit
description: "Edit an existing video via videorouter.sh — change something about it (an object, a background, a style) while keeping its motion/identity, driven by a plain-language instruction. Use when the user has a video and wants a specific change made to it, not a new generation from scratch."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Video Edit

A single-call utility Skill, not a multi-stage production pipeline — one source video + one
edit instruction in, one edited video out.

## Required input

The user must supply an existing video (attached in chat, or a URL) AND a clear instruction
for what to change. If either is missing, ask for it before doing anything else — don't guess
at the edit instruction from a vague request.

## Tool call

Use `generate_video` with:
- `input_video_url`: the source video's URL (singular field — this is a video-to-video call,
  not `input_video_urls`/reference-to-video).
- `model`: `seedance-2.5-video-edit` (default, source clips up to 15 s) — other edit-capable rows exist
  (`seedance-2.5-flash-video-edit`, `wan2.7-video-edit`, `wan2.2-edit-video`,
  `kling-o1-video-edit`) if the user names one or the default rejects the request.
- `prompt`: the edit instruction itself, rewritten as a clear, specific imperative describing
  the END STATE (what the video should look like after the edit), not a diff/patch
  description — e.g. "Replace the red car with a blue motorcycle, keep everything else
  unchanged" rather than "change the car to a motorcycle."

Do not set `start_image_url`, `input_image_urls`, or `input_video_urls` on this call.

## Pause point

Confirm the source video and the rewritten edit instruction with the user before calling the
tool (it's a real, immediately-billed generation) — then run it and report back with the
result.
