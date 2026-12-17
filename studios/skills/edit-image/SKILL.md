---
name: edit-image
description: "Edit an existing image via videorouter.sh — change something about it (an object, background, style) driven by a plain-language instruction, keeping the rest intact. Use when the user has an image and wants a specific change made to it, not a new generation from scratch."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Edit Image

A single-call utility Skill, not a multi-stage production pipeline — one source image + one
edit instruction in, one edited image out.

## Required input

The user must supply an existing image (attached in chat, or a URL) AND a clear instruction
for what to change. If either is missing, ask for it before doing anything else — don't guess
at the edit instruction from a vague request.

## Tool call

Use `generate_image` with:
- `input_image_urls`: array containing the source image's URL (pass every reference this edit
  needs, not just one, if the user attached more than one — e.g. a style reference alongside
  the base image).
- `model`: `nano-banana-3-edit` (default). `nano-banana-pro-edit` for higher fidelity
  if the user asks for it.
- `prompt`: the edit instruction, rewritten as a clear, specific imperative describing the END
  STATE (what the image should look like after the edit), not a diff/patch description — e.g.
  "Replace the red car with a blue motorcycle, keep everything else unchanged" rather than
  "change the car to a motorcycle."

## Pause point

Confirm the source image and the rewritten edit instruction with the user before calling the
tool (it's a real, immediately-billed generation) — then run it and report back with the
result.
