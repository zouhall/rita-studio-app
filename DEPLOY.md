# Deploying RITA STUDIO in Production

RITA STUDIO runs in production with **RITA Engine** as the platform-managed all-in-one AI engine, **full user accounts & Admin Console**, **per-user personal API keys (`rita_sk_...`)**, a **native Streamable HTTP Remote MCP Server (`/mcp`)**, durable **PlanetScale Postgres**, and durable **Cloudflare R2** media storage.

---

## Option A: Cloudflare Production (Recommended — Zero VPS / Zero SKHQ)

Runs 100% on Cloudflare's global edge:
- **Cloudflare Worker + Cloudflare Containers** (`cloudflare/`) runs the stateless RITA STUDIO Python container on demand with automatic scale-to-zero and WebSocket/HTTP streaming.
- **Cloudflare R2** (`rita-studio-media`) stores every generated image, video, audio track, upload, Brand Kit asset, and `@Element`. The Worker serves `GET /files/<name>` directly from R2 at the edge with `Range` + `ETag` + `1y immutable` caching (**zero container wake-up, zero egress fee**).
- **PlanetScale Postgres** (`DATABASE_URL`) stores users, sessions, personal API keys, invite codes, creations, Brand Kits, `@Elements`, Client Review shares, and quotas durably across container restarts.

### 1. Create the R2 bucket & deploy

```bash
chmod +x scripts/deploy_cloudflare.sh

# Create bucket + build/push Docker image + deploy Worker + attach custom domain
./scripts/deploy_cloudflare.sh --domain app.yourdomain.com
```

### 2. Set Worker secrets

```bash
cd cloudflare
wrangler secret put DATABASE_URL          # PlanetScale Postgres URI (postgresql://...?sslmode=require)
wrangler secret put RITA_ENGINE_API_KEY   # Platform RITA Engine key
wrangler secret put OH_TENANT_SECRET      # python3 -c "import secrets; print(secrets.token_hex(32))"
# Optional bootstrap admin (otherwise the first user who registers at /register becomes admin):
wrangler secret put RITA_ADMIN_EMAIL
wrangler secret put RITA_ADMIN_PASSWORD
```

### 3. Verify live production endpoints

```bash
# Health check (confirms db_mode: "postgres", storage_mode: "r2_bridge", mcp_endpoint: "/mcp")
curl -s https://app.yourdomain.com/health

# MCP discovery metadata
curl -s https://app.yourdomain.com/.well-known/mcp.json
```

### 4. Connect Claude Code / Cursor / Codex to the Remote MCP Server

Sign in at `https://app.yourdomain.com/login`, open **Settings → Personal API Keys**, create a `rita_sk_...` key, and connect any MCP client:

```bash
claude mcp add --transport http rita-studio https://app.yourdomain.com/mcp \
  --header "Authorization: Bearer rita_sk_YOUR_KEY"
```

---

## Option B: Docker Compose (Self-Hosted VPS / On-Prem)

1. Configure `.env` from `.env.example` (set `RITA_ENGINE_API_KEY`, `OH_TENANT_SECRET`, and optionally `DATABASE_URL` + `R2_*` or use local SQLite + `/data` volume).
2. Start the stack:

```bash
docker compose -f docker-compose.prod.yml up -d --build
curl -fsS http://127.0.0.1:8787/health
```

Point Caddy/Nginx (or a Cloudflare Named Tunnel via `--profile tunnel`) to `http://127.0.0.1:8787` with `X-Forwarded-Proto: https` and `client_max_body_size 200M`.

---

## User Management, Roles & Quotas

- **Sign Up & First Admin**: When `RITA_REQUIRE_AUTH=1`, visitors sign in at `/login` or register at `/register`. The very first registered account automatically receives `role = admin` (or pre-seed one via `RITA_ADMIN_EMAIL` + `RITA_ADMIN_PASSWORD`).
- **Signup Modes** (`RITA_SIGNUP_MODE`):
  - `open`: anyone can create an account.
  - `invite`: new accounts require an invite code created in `/admin`.
  - `closed`: only admins can create/invite users.
- **Admin Console (`/admin`)**: manage users, roles (`admin` / `member`), active/disabled status, per-user daily USD caps, per-user RPM limits, invite codes, and live spend breakdown by model.
- **Spend Protection**: `RITA_DAILY_LIMIT_USD` (default `$5/user/day`), `RITA_GLOBAL_DAILY_LIMIT_USD` (default `$100/day`), and `RITA_RPM_LIMIT` (default `30 req/min`).
