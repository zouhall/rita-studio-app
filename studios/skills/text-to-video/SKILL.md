---
name: text-to-video
description: "Generate a new video from a text prompt alone via videorouter.sh — no source image/video/audio. Use when the user just describes a scene/action in words and wants a video of it."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Text to Video

A single-call utility Skill, not a multi-stage production pipeline — one prompt in, one video
out.

## Required input

Just a text description of the video. If it's thin (a couple of words), ask a quick follow-up
about subject/action/setting before generating — don't over-interrogate, one clarifying
question is enough for a simple request.

## Tool call

Use `generate_video` with:
- `prompt`: the scene description, rewritten as a clear, visual, present-tense description
  (subject + action + setting + camera/mood if relevant) — not a literary passage.
- `model`: `seedance-2.5-flash-text-to-video` (default, no references). If the user asks for higher
  quality or the default gets rejected, `wan3.0-text-to-video` is a fallback.
- `duration_secs`, `aspect_ratio`, `resolution`: only set these if the user specified
  something — otherwise leave them out and let the platform default.

Do not set `start_image_url`, `input_image_urls`, `input_video_urls`, `input_video_url`, or
`input_audio_urls` on this call — those turn it into a different capability (image-to-video,
reference-to-video, or an edit).

## Pause point

Confirm the rewritten prompt with the user before calling the tool (it's a real,
immediately-billed generation) — then run it and report back with the result.
