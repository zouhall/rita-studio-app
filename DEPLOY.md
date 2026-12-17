# Deploying RITA STUDIO (`app.rita.studio`)

This guide deploys **RITA STUDIO** in production with **RITA Engine** as the platform-managed all-in-one AI engine, isolated per-user workspaces, persistent media storage, and public Client Review links (`/share/{token}`).

## 1. Prerequisites

- Docker + Docker Compose v2 (or Python 3.12 + `ffmpeg` for bare-metal runs)
- Your platform **RITA Engine** API key (one server-side key covers Image, Video, Audio/TTS, Music, Lip Sync, Face Swap, 3D, Layers, and AI Agent)
- Optional: a Cloudflare Named Tunnel token pointing `app.rita.studio` → `http://rita-studio:8787`

## 2. Configure `.env`

```bash
cp .env.example .env
python3 -c "import secrets; print('OH_TENANT_SECRET=' + secrets.token_hex(32))"
```

Edit `.env`:
- **Platform Engine key (`RITA_ENGINE_API_KEY`)**: configured **once at the platform/server level** in `.env`. End-users never enter an API key and never see the platform key or billing balance.
- **Hosted multi-user mode (`app.rita.studio`)**: keep `OH_HOSTED=1` and set `OH_TENANT_SECRET`. Every visitor automatically gets an isolated workspace (`DATA_DIR/tenants/<hash>/`) via an `HttpOnly` session cookie (`rita_sid`), while all AI generations run transparently through the platform `RITA_ENGINE_API_KEY`.
- **Single-user / private team studio**: set `OH_HOSTED=0`, set `RITA_ENGINE_API_KEY` in `.env`, and protect the hostname with Cloudflare Access / Basic Auth if exposed publicly.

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

# Platform engine + live catalog
curl -s https://app.rita.studio/studio/api/providers
# Quota status for current workspace
curl -s https://app.rita.studio/studio/api/quota
```

## 5. Spend Protection, Quotas & Access Codes

When `OH_HOSTED=1`, RITA STUDIO automatically protects the platform `RITA_ENGINE_API_KEY` via `quota.db` inside `DATA_DIR`:

- `RITA_DAILY_LIMIT_USD` (default `5.0`): per-workspace daily allowance in USD (resets at `00:00 UTC`).
- `RITA_GLOBAL_DAILY_LIMIT_USD` (default `50.0`): global daily circuit breaker across all visitors.
- `RITA_RPM_LIMIT` (default `20`): per-workspace generations per minute burst limit.
- `RITA_ACCESS_CODES` (optional, comma-separated): when set, visitors enter an invite code in **Settings** (`POST /studio/api/access`) before generating.
- `RITA_ADMIN_TOKEN` (optional): enables admin usage inspection and per-workspace quota overrides:

```bash
# Inspect today's global & per-workspace spend
curl -H "Authorization: Bearer $RITA_ADMIN_TOKEN" https://app.rita.studio/studio/api/admin/usage

# Raise or reset a workspace's daily cap
curl -X POST -H "Authorization: Bearer $RITA_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"tenant_id":"<id>","daily_limit_usd":25.0,"reset_today":true}' \
  https://app.rita.studio/studio/api/admin/quota
```

## 6. Backups

All creations, uploads, Brand Kits, `@Elements`, workflows, Client Review shares (`shares.db`), and quota logs (`quota.db`) live inside the `rita_data` volume (`/data`). Back up `/data` daily:

```bash
docker run --rm -v rita_data:/data -v "$PWD/backups":/backup alpine \
  tar czf "/backup/rita-data-$(date -u +%Y%m%d).tar.gz" -C /data .
```
