<div align="center">

<img src="web/assets/rita-logo.svg" width="72" height="72" alt="">

# RITA STUDIO

**An AI studio for images, video and audio. One app, 240+ models, your own key.**

[rita.studio](https://rita.studio) &nbsp;·&nbsp; [Quick start](#quick-start) &nbsp;·&nbsp; [Docker](#docker) &nbsp;·&nbsp; [CLI & MCP](#cli-and-mcp) &nbsp;·&nbsp; [По-русски](#по-русски)

</div>

RITA STUDIO makes pictures, videos, voices, music and finished clips from one place. It runs on your computer or on
your server. You bring an API key from VideoRouter, OpenRouter or Vercel AI Gateway and pay that provider only for what
you generate. There is no subscription, and the app adds no content filter of its own. Some models can also run on your
own GPU, with no key at all.

RITA STUDIO is a fork of Open Higgsfield, released under the MIT License. Source:
[zouhall/rita-studio-app](https://github.com/zouhall/rita-studio-app). Docs: `/docs` in the running app. See [Credits and license](#credits-and-license).

<p align="center"><img src="docs/screenshots/video.jpg" width="760" alt="The RITA STUDIO video page"></p>

## What it does

| | |
|---|---|
| **240+ models** | GPT Image, FLUX.3, Seedream 5.5, Nano Banana, Qwen-Image, Ideogram for pictures. Seedance 2.5, Kling 4.0, Veo 3.1, Wan 2.5, MiniMax H3, Hailuo, Vidu, PixVerse for video |
| **Image** | Text to image, edit with reference pictures, upscale, AI Influencer character sheets, photo face swap, camera and lens controls |
| **Video** | Text, image (start and end frame) and reference to video. Edit, extend, upscale, motion control, remix, lip sync, face swap |
| **Audio** | Text to speech (82 voices), voice cloning, voice changer (a recording or live), music |
| **AI Agent** | Describe what you want. It plans, asks you to confirm, then generates. It can also inspect and edit video |
| **Studios** | Ads, Marketing, Shorts, Faceless, Layers, Workflows, Vibe Motion and AI Clipping |
| **Languages** | Full English and Russian interface, plus 简体中文, 日本語, 한국어, Español, Português, Français and Deutsch |
| **Themes** | RITA STUDIO Dark and Light |
| **For developers** | A CLI and an MCP server in one file (`oh.py`), an HTTP API, and providers or local models in a few lines |
| **On your own GPU** | 19 models (Z-Image, SDXL, SD 1.5, FLUX, Qwen-Image, MiniMax H3, Wan 2.1 and 2.2, LTX, HunyuanVideo) through [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp) or [Wan2GP](https://github.com/deepbeepmeep/Wan2GP) |

### The studios

- **Ads:** product and presenter ads.
- **Marketing:** ready-to-post content for social channels.
- **Shorts:** short vertical videos from presets.
- **Faceless:** narrated, illustrated channel videos.
- **Layers:** a layered picture editor with AI tools (edit text, enhance, relight, new angles, AI expand).
- **Workflows:** save a chain of steps (picture, edit, video) and run it again with new inputs such as `{{idea}}`.
- **Vibe Motion:** describe an animated graphic (kinetic type, a chart, a logo reveal) and get an MP4.
- **AI Clipping:** add a long talking video and get the best moments as short clips, optionally cropped to 9:16.

Faceless, AI Clipping and Vibe Motion need [ffmpeg](https://ffmpeg.org) on your PATH.

## Quick start

Python 3.9 or newer. From a checkout of this repository:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && python3 app.py
```

Open http://localhost:8787. There is no sign-in. The first time you generate with a cloud model, the app opens
**Settings** for your key: [VideoRouter](https://videorouter.sh/api-keys) (covers everything),
[OpenRouter](https://openrouter.ai/keys) (pictures, video, AI Clipping) or
[Vercel AI Gateway](https://vercel.com/docs/ai-gateway/authentication-and-byok) (pictures, video). Keys stay in your
browser and go only to that provider.

Pick the language and the Dark or Light theme from the menu at the bottom left. Both are remembered in your browser.

To run it as a desktop window instead of a browser tab: `python3 desktop.py`. Its library is kept in your user folder
under `RITA STUDIO`.

### Docker

```bash
docker compose up -d
```

Open http://localhost:8787. Your library is kept in `./data`, so removing the container keeps your work. The compose file
publishes the port on this computer only (`127.0.0.1`), because the app has no sign-in. Update with
`git pull && docker compose up -d --build`. Models on your own GPU need the app on your computer, not in a container.

## CLI and MCP

`oh.py` is a command line tool and an [MCP](https://modelcontextprotocol.io) server in one file. It talks to the
RITA STUDIO that is running, so everything it makes lands in the same library, with the same key and provider. It needs
only Python 3.9+, no extra packages.

```bash
python3 oh.py models --kind video --search kling          # models and prices, cheapest first
python3 oh.py image "a red panda in a teacup" -n 2 --out ./pictures
python3 oh.py image "put it on a beach" --ref photo.png
python3 oh.py video "a red panda surfing" --duration 5 --out ./clips
python3 oh.py video "the panda waves" --image panda.png    # image to video
python3 oh.py edit-video clip.mp4 "make it rain"
python3 oh.py speech "Hello there" --voice nova
python3 oh.py music "calm piano, rain" --instrumental
python3 oh.py status <id>                                 # a job that was still running
python3 oh.py history --limit 5
```

Run `python3 oh.py --help` for the full list (upscale, extend, motion control, remix, lip sync, face swap, voice
changer, voice cloning). Add `--json` to any command for output a script can read. A job quoted above
`OH_MAX_COST_USD` (default 5) is refused.

**From an AI assistant.** Register `oh.py mcp` as a stdio MCP server:

```bash
# Claude Code
claude mcp add rita-studio -- python3 /path/to/rita-studio/oh.py mcp
```

```toml
# Codex: ~/.codex/config.toml
[mcp_servers.rita-studio]
command = "python3"
args = ["/path/to/rita-studio/oh.py", "mcp"]
```

```json
// Cursor (.cursor/mcp.json) and other clients that use mcpServers
{ "mcpServers": { "rita-studio": { "command": "python3", "args": ["/path/to/rita-studio/oh.py", "mcp"] } } }
```

The assistant can list models, make pictures, video and audio, and read your recent creations. The same price limit
applies, so it cannot start a job above it. `face_swap` and `clone_voice` need `i_have_the_rights`: use only a face or
a voice you may use.

| Setting | Meaning |
|---|---|
| `RITA_URL` | Where the app runs (default `http://127.0.0.1:8787`). `OH_URL` still works |
| `RITA_API_KEY` | A key to send with each request. By default the app uses its own. `OH_API_KEY` still works |
| `OH_PROVIDER` | `videorouter`, `openrouter` or `vercel` (default: the app's) |
| `OH_MAX_COST_USD` | Refuse a job quoted above this price (default 5) |

## Configuration

Environment variables, all optional (see `.env.example`):

| Variable | Default | |
|---|---|---|
| `VIDEOROUTER_API_KEY` | | Use this key instead of asking in the browser |
| `VIDEOROUTER_BASE_URL` | `https://videorouter.sh` | API server |
| `PORT` | `8787` | |
| `HOST` | `127.0.0.1` | Address to listen on |
| `DATA_DIR` | `./data` | Where your library is kept |
| `MODELS_DIR` | `./models` | Where local model files are kept |
| `SD_CLI` | `./engine/build/bin/sd-cli` | The program that runs local video models |
| `OH_HOSTED`, `OH_TENANT_SECRET`, `OH_BASE_PATH`, `HOSTED_QUOTA_MB` | | Hosted mode, see below |

**Your data.** Everything is in `DATA_DIR`: a SQLite index and the files. Results are downloaded as soon as they are
ready, so they do not expire. Back up or move your library by copying that folder.

**Safety.** The app is made for one person on their own computer. It has no user accounts: anyone who can reach it can
see the library, and can spend your credits if `VIDEOROUTER_API_KEY` is set. Do not put it on a public address without
your own sign-in in front of it.

**Hosted mode.** One copy can serve many people. Each visitor pastes their own key, and that key decides which library
they see (a separate database per visitor, found by a keyed hash of the key). Local models are off and each visitor has
a storage limit.

```bash
docker build -t rita-studio-hosted .
docker run -p 8787:8787 -v rita-data:/data -e OH_TENANT_SECRET="$(openssl rand -hex 24)" rita-studio-hosted
```

To serve it under a path, set `OH_BASE_PATH` (for example `/rita-studio`) and have your proxy strip that prefix. Keep
`OH_TENANT_SECRET` stable: changing it makes every visitor's library look empty.

## Extending it

- **An API provider:** add one module to `providers/` that defines `provider = YourProvider()`. `providers/base.py`
  lists what it must do, and `providers/videorouter.py` is a full example.
- **A local model:** add a row to `MODELS` in `localgen/__init__.py` under `local/<name>`, with its files, pinned
  revisions, sizes and hashes. Take the arguments from the model's
  [stable-diffusion.cpp guide](https://github.com/leejet/stable-diffusion.cpp/tree/master/docs/models).
- **A language:** add it to `NAMES` in `web/js/i18n.js` and put its table in `web/js/i18n-<code>.js`.
  `python3 scripts/i18n_strings.py` lists the English text the app shows.

## По-русски

RITA STUDIO — студия ИИ для изображений, видео и звука: более 240 моделей в одном приложении. Работает на вашем
компьютере или сервере, оплата идёт напрямую провайдеру по вашему ключу (VideoRouter, OpenRouter или Vercel AI Gateway),
без подписки. Интерфейс полностью на русском и английском, есть тёмная и светлая темы.

Внутри: изображения, видео, озвучка и музыка, ИИ-агент, студии Ads, Marketing, Shorts, Faceless, Layers, Workflows,
Vibe Motion и AI Clipping, CLI и MCP-сервер для ИИ-ассистентов, а также локальные модели на вашей видеокарте.

Запуск: `pip install -r requirements.txt && python3 app.py`, затем откройте http://localhost:8787. Через Docker:
`docker compose up -d`. Язык и тема выбираются в меню слева внизу.

## Credits and license

RITA STUDIO is built on Open Higgsfield by Synvia Corp, used under
the [MIT License](LICENSE). The original copyright notice is kept in `LICENSE`, as the license requires.

RITA STUDIO is an independent project. It is not affiliated with, endorsed by or connected to Higgsfield.
