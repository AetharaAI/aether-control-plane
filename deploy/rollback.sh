#!/bin/bash
# rollback.sh — Instant rollback to the previous deployment
# Usage: ./rollback.sh

set -euo pipefail

STATE_FILE="/etc/acp/active-color"
NGINX_CONF="/etc/nginx/sites-available/gateway.aetherpro.us"

RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

log() { echo -e "${BLUE}[ACP]${NC} $1"; }
ok()  { echo -e "${GREEN}[OK]${NC} $1"; }
err() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

CURRENT=$(cat "$STATE_FILE")
if [ "$CURRENT" = "blue" ]; then
    PREV="green"
    PREV_PORT=8081
else
    PREV="blue"
    PREV_PORT=8080
fi

log "Current: ${CURRENT}. Rolling back to: ${PREV} (:${PREV_PORT})"

# Check if previous stack is still running
if ! curl -sf "http://localhost:${PREV_PORT}/health" > /dev/null 2>&1; then
    err "Previous stack (${PREV}) is not running. Cannot rollback."
fi

# Flip Nginx
sudo sed -i "s/server 127.0.0.1:80[0-9][0-9]/server 127.0.0.1:${PREV_PORT}/" "$NGINX_CONF"
sudo nginx -t || err "Nginx config test failed!"
sudo nginx -s reload

echo "$PREV" | sudo tee "$STATE_FILE" > /dev/null
ok "Rolled back to ${PREV} on :${PREV_PORT}"
