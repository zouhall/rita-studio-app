---
name: reference-to-video
description: "Generate a new video guided by one or more reference images/videos/audio (style, identity, or scene continuity) via videorouter.sh — not an edit of any one reference, a brand-new generation that draws on them. Use when the user has multiple references (e.g. a character sheet, a style clip) for a new shot."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Reference to Video

A single-call utility Skill, not a multi-stage production pipeline — one or more references +
one prompt in, one new video out. Different from Image to Video (single start frame) and from
Video Edit/Motion Control (those preserve a specific source's identity/motion exactly) — this
is a brand-new generation that only draws on the reference(s) for style/subject/continuity,
with no output-length or identity guarantee.

## Required input

At least one reference (image, video, and/or audio — attached in chat, or a URL), plus a
prompt describing the new shot. If nothing is attached yet, ask for it before doing anything
else.

## Tool call

Use `generate_video` with:
- `input_image_urls`: array of reference image URLs (plural).
- `input_video_urls`: array of reference video URLs (plural, continuity/reference clips).
- `input_audio_urls`: array of reference audio URLs (plural, voice/audio condition).
  Set whichever of these three the user actually provided — at least one is required.
- `prompt`: the new shot's description, referencing what each attached element should
  contribute (e.g. "the character from the reference image, performing the action described,
  in the style/setting of the reference video").
- `model`: `seedance-2-omni-reference` (default, multi-reference) or
  `seedance-2.5-text-to-video` (alternative host). `wan3.0-text-to-video` is a fallback for
  moderation rejection.

Do not set `start_image_url` or the singular `input_video_url` on this call — those are for
Image to Video and Video Edit/Upscale/Motion Control respectively.

## Pause point

Confirm the references and the prompt with the user before calling the tool (it's a real,
immediately-billed generation) — then run it and report back with the result.
