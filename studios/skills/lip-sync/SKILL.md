---
name: lip-sync
description: "Lip-sync a face to new audio via videorouter.sh — animate a still photo speaking driving audio, or re-dub an existing video's mouth to new audio. Use when the user wants a talking face/avatar or wants to replace a video's dialogue while keeping the visuals."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Lip Sync

A single-call utility Skill, not a multi-stage production pipeline — one face source
(image OR video) + one driving audio track in, one lip-synced video out. This is a genuinely
separate tool (`generate_lipsync`) from video generation, not a `generate_video` call.

## Required input

The user must supply driving audio (attached, a URL, or generate it first via
`generate_speech` if they only gave you a script/text to say) AND exactly one of:
- a still face photo (`image_url` mode — animates the photo into a talking video), or
- an existing video (`video_url` mode — keeps the original video, re-times its mouth to the
  new audio).

Ask which one applies if it isn't obvious from what they've attached. Never set both
`image_url` and `video_url` on the same call.

## Tool call

Use `generate_lipsync` with:
- `audio_url`: the driving audio (from the user, or a `generate_speech` result).
- `image_url` OR `video_url` (never both — see above).
- `model`: for `image_url` mode, `omnihuman-2-0` (default); for `video_url` mode,
  `sync-lipsync` (default, best quality-per-cost) — `veed-lipsync` and the
  `heygen-avatar-6` rows are alternatives if the user names one.

Output duration always matches the driving audio's real length (image mode) or the
video/audio's longer length (video mode) — don't try to set a duration.

## Pause point

Confirm the face source and the driving audio with the user before calling the tool (it's a
real, immediately-billed generation) — then run it and report back with the result.
