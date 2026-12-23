#!/usr/bin/env bash
# Deploy RITA STUDIO to Cloudflare Production (Containers + R2 + PlanetScale Postgres).
#
# Required Worker secrets (pass via environment or set beforehand with `wrangler secret put`):
#   DATABASE_URL           PlanetScale Postgres connection URI (postgresql://...)
#   RITA_ENGINE_API_KEY    Platform RITA Engine key
#   OH_TENANT_SECRET       64-char hex secret for signing session cookies
#
# Optional secrets:
#   RITA_ADMIN_EMAIL       Bootstrap admin email
#   RITA_ADMIN_PASSWORD    Bootstrap admin password
#   RITA_ADMIN_TOKEN       Optional bearer token for legacy admin endpoints
#
# Usage:
#   ./scripts/deploy_cloudflare.sh [--domain app.yourdomain.com]
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CF_DIR="$ROOT_DIR/cloudflare"
BUCKET="${R2_BUCKET_NAME:-rita-studio-media}"
CUSTOM_DOMAIN=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --domain) CUSTOM_DOMAIN="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

cd "$CF_DIR"
export PATH="$CF_DIR/node_modules/.bin:$PATH"

echo "==> Checking Cloudflare auth..."
wrangler whoami >/dev/null

echo "==> Ensuring R2 bucket '$BUCKET' exists..."
wrangler r2 bucket create "$BUCKET" 2>/dev/null || echo "    Bucket '$BUCKET' already exists."

sync_secret() {
  local name="$1"
  local val="${!name:-}"
  if [[ -n "$val" ]]; then
    echo "==> Updating Worker secret $name..."
    printf '%s' "$val" | wrangler secret put "$name" >/dev/null
  fi
}

echo "==> Deploying Worker + Container image..."
DOCKER_WRAP=""
if ! ip link show docker0 >/dev/null 2>&1; then
  DOCKER_WRAP="$(mktemp /tmp/rita-docker-wrap.XXXXXX)"
  cat >"$DOCKER_WRAP" <<'SH'
#!/usr/bin/env bash
if [[ "${1:-}" == "build" ]]; then
  shift
  exec docker build --network=host "$@"
fi
exec docker "$@"
SH
  chmod +x "$DOCKER_WRAP"
  trap 'rm -f "$DOCKER_WRAP"' EXIT
  export WRANGLER_DOCKER_BIN="$DOCKER_WRAP"
fi

if [[ -n "$CUSTOM_DOMAIN" ]]; then
  wrangler deploy --domains "$CUSTOM_DOMAIN"
else
  wrangler deploy
fi

sync_secret DATABASE_URL
sync_secret RITA_ENGINE_API_KEY
sync_secret OH_TENANT_SECRET
sync_secret RITA_ADMIN_EMAIL
sync_secret RITA_ADMIN_PASSWORD
sync_secret RITA_ADMIN_TOKEN
sync_secret RITA_ADMIN_INVITE_CODE

echo "==> Deployment complete."
