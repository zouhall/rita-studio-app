---
name: motion-control
description: "Animate a still character image with the motion from a driving video, via videorouter.sh. Use when the user has a character/avatar photo and a motion-reference clip and wants the character to perform that motion."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Motion Control

A single-call utility Skill, not a multi-stage production pipeline — one character image +
one motion-reference video in, one animated video out.

## Required input

The user must supply a still character image AND a driving/motion-reference video. If either
is missing, ask for it before doing anything else.

## Tool call — two orientations, pick based on what the user actually wants

**"Swap Avatar" (short clip, the character performs a fixed short motion — this is the
default; use it unless the user specifically wants the FULL length of the driving video)**:
use `generate_video` with `start_image_url` (the character image) and `input_video_urls`
(plural — a one-item array containing the motion clip's URL). Output is a fixed ~4s clip.

**"Act Mimic" (the character performs the driving video's motion for its FULL length, up to
30s — use this when the user explicitly wants the whole clip mimicked)**: use `generate_video`
with `start_image_url` (the character image) and `input_video_url` (singular — the motion
clip's URL). Output length matches the source motion video.

Both orientations: `model` is `kling-v3.0-std-motion-control` (default) or
`kling-v3.0-pro-motion-control` (higher quality, costs more — offer it if the user asks for
better quality). `prompt`: a short description of the character and the motion, e.g. "The
person in the reference image performs the dance/gesture shown in the motion video."

## Pause point

Confirm the character image, the motion clip, and which orientation (short fixed clip vs. full
length) with the user before calling the tool (it's a real, immediately-billed generation) —
then run it and report back with the result.
