#!/bin/bash
# deploy.sh — Blue-green deployment for Aether Control Plane
# Usage: ./deploy.sh
#
# How it works:
# 1. Reads which color is currently active (blue or green)
# 2. Builds and starts the OTHER color
# 3. Waits for health check
# 4. Flips Nginx upstream to the new color
# 5. Records the new active color
# 6. Optionally stops the old stack

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(dirname "$DEPLOY_DIR")"
STATE_FILE="/etc/acp/active-color"
NGINX_CONF="/etc/nginx/sites-available/gateway.aetherpro.us"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

log() { echo -e "${BLUE}[ACP]${NC} $1"; }
ok()  { echo -e "${GREEN}[OK]${NC} $1"; }
err() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

# Ensure state directory exists
sudo mkdir -p /etc/acp
if [ ! -f "$STATE_FILE" ]; then
    echo "blue" | sudo tee "$STATE_FILE" > /dev/null
fi

CURRENT=$(cat "$STATE_FILE")
if [ "$CURRENT" = "blue" ]; then
    NEXT="green"
    NEXT_PORT=8081
    NEXT_COMPOSE="docker-compose.green.yml"
else
    NEXT="blue"
    NEXT_PORT=8080
    NEXT_COMPOSE="docker-compose.blue.yml"
fi

log "Current active: ${CURRENT}"
log "Deploying: ${NEXT} (port ${NEXT_PORT})"

# --- 1. Run migrations ---
log "Running database migrations..."
cd "$REPO_DIR"
# Migrations run against the shared Postgres, only need to run once
docker compose -f deploy/docker-compose.data.yml exec -T postgres \
    pg_isready -U ${POSTGRES_USER:-acp_admin} > /dev/null 2>&1 \
    || err "Postgres is not ready"
ok "Postgres is ready"

# Run alembic migrations from inside a temporary container
docker run --rm \
    --network acp-data \
    --env-file .env \
    -v "$REPO_DIR:/app" \
    -w /app \
    python:3.11-slim \
    bash -c "pip install -q -r requirements.txt && alembic upgrade head" \
    || err "Migration failed"
ok "Migrations complete"

# --- 2. Build and start the next stack ---
log "Building and starting ${NEXT} stack..."
cd "$DEPLOY_DIR"
docker compose -f "$NEXT_COMPOSE" up -d --build
ok "${NEXT} stack started"

# --- 3. Wait for health check ---
log "Waiting for health check on port ${NEXT_PORT}..."
MAX_WAIT=60
ELAPSED=0
until curl -sf "http://localhost:${NEXT_PORT}/health" > /dev/null 2>&1; do
    sleep 2
    ELAPSED=$((ELAPSED + 2))
    if [ $ELAPSED -ge $MAX_WAIT ]; then
        err "Health check failed after ${MAX_WAIT}s. Rolling back."
        docker compose -f "$NEXT_COMPOSE" down
        exit 1
    fi
done
ok "Health check passed on :${NEXT_PORT}"

# --- 4. Flip Nginx ---
log "Flipping Nginx to ${NEXT} (port ${NEXT_PORT})..."
if [ -f "$NGINX_CONF" ]; then
    sudo sed -i "s/server 127.0.0.1:80[0-9][0-9]/server 127.0.0.1:${NEXT_PORT}/" "$NGINX_CONF"
    sudo nginx -t || err "Nginx config test failed!"
    sudo nginx -s reload
    ok "Nginx reloaded — traffic now on ${NEXT} :${NEXT_PORT}"
else
    log "WARNING: Nginx config not found at ${NGINX_CONF}. Skipping flip."
fi

# --- 5. Record active color ---
echo "$NEXT" | sudo tee "$STATE_FILE" > /dev/null
ok "Active color: ${NEXT}"

# --- 6. Optional: stop old stack ---
log "Stopping old ${CURRENT} stack..."
if [ "$CURRENT" = "blue" ]; then
    docker compose -f docker-compose.blue.yml down 2>/dev/null || true
else
    docker compose -f docker-compose.green.yml down 2>/dev/null || true
fi
ok "Old ${CURRENT} stack stopped"

echo ""
ok "=== Deployment complete: ${NEXT} is live on :${NEXT_PORT} ==="
