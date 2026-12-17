# Deploying RITA STUDIO (`app.rita.studio`)

This guide deploys **RITA STUDIO** in production with **MuAPI** (`muapi.ai`) as the default all-in-one AI provider, isolated per-user workspaces, persistent media storage, and public Client Review links (`/share/{token}`).

## 1. Prerequisites

- Docker + Docker Compose v2 (or Python 3.12 + `ffmpeg` for bare-metal runs)
- A **MuAPI** API key from [muapi.ai/dashboard/keys](https://muapi.ai/dashboard/keys) (one key covers Image, Video, Audio/TTS, Suno & MiniMax Music, Lip Sync, Face Swap, and AI Agent Chat)
- Optional: a Cloudflare Named Tunnel token pointing `app.rita.studio` → `http://rita-studio:8787`

## 2. Configure `.env`

```bash
cp .env.example .env
python3 -c "import secrets; print('OH_TENANT_SECRET=' + secrets.token_hex(32))"
```

Edit `.env`:
- **Platform MuAPI key (`MUAPI_API_KEY`)**: configured **once at the platform/server level** in `.env`. End-users never enter a MuAPI API key and never see the platform key or billing balance.
- **Hosted multi-user mode (`app.rita.studio`)**: keep `OH_HOSTED=1` and set `OH_TENANT_SECRET`. Every visitor automatically gets an isolated workspace (`DATA_DIR/tenants/<hash>/`) via an `HttpOnly` session cookie (`rita_sid`), while all AI generations run transparently through the platform `MUAPI_API_KEY`.
- **Single-user / private team studio**: set `OH_HOSTED=0`, set `MUAPI_API_KEY` in `.env`, and protect the hostname with Cloudflare Access / Basic Auth if exposed publicly.

## 3. Launch with Docker Compose

### Option A: Behind Caddy / Nginx / Reverse Proxy

```bash
docker compose -f docker-compose.prod.yml up -d --build
curl -fsS http://127.0.0.1:8787/health
```

Point your reverse proxy for `app.rita.studio` to `http://127.0.0.1:8787` with:
- WebSocket / long-running upload support (`client_max_body_size 200M`)
- `X-Forwarded-Proto https` so `Secure` cookies work cleanly.

### Option B: Zero-Port Cloudflare Named Tunnel (Recommended)

1. In Cloudflare Zero Trust → **Networks → Tunnels**, create a tunnel named `rita-studio`.
2. Add a Public Hostname: `app.rita.studio` → Service `HTTP` → URL `rita-studio:8787`.
3. Paste the tunnel token into `.env` as `CLOUDFLARE_TUNNEL_TOKEN=...`.
4. Start both services:

```bash
docker compose -f docker-compose.prod.yml --profile tunnel up -d --build
```

## 4. Verify Production Readiness

```bash
# Health check
curl -s https://app.rita.studio/health

# Default provider + live MuAPI catalog
curl -s https://app.rita.studio/studio/api/providers
curl -s "https://app.rita.studio/studio/api/catalog?kind=image" | head -c 400
```

## 5. Backups

All creations, uploads, Brand Kits, `@Elements`, workflows, and Client Review shares (`shares.db`) live inside the `rita_data` volume (`/data`). Back up `/data` daily with `docker run --rm -v rita_data:/data ...`.
