---
name: text-to-image
description: "Generate a new image from a text prompt alone via videorouter.sh — no reference image. Use when the user just describes what they want to see and wants a fresh image of it."
metadata:
  author: videorouter
  version: "0.1.0"
---

# Text to Image

A single-call utility Skill, not a multi-stage production pipeline — one prompt in, one image
(or a few, if the user wants variations) out.

## Required input

Just a text description. If it's thin (a couple of words), ask one quick follow-up about
subject/style/composition before generating — don't over-interrogate for a simple request.

## Tool call

Use `generate_image` with:
- `prompt`: the description, rewritten as a clear visual brief — subject, setting, style/mood,
  composition — not a literary passage, only what should actually be visible.
- `model`: `nano-banana-3` (default). If the user asks for higher fidelity, offer
  `nano-banana-pro`; for strong photorealism/product-shot style, `bytedance-seedream-5.0-pro`;
  `gpt-image-1` is also available if they ask for it by name.
- `aspect_ratio`, `resolution`, `n`: only set these if the user specified something.

Do not set `input_image_urls` on this call — that turns it into Edit Image instead.

## Pause point

Confirm the rewritten prompt with the user before calling the tool (it's a real,
immediately-billed generation) — then run it and report back with the result.
