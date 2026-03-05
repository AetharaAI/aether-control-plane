#!/bin/bash
# migrate.sh — Run Alembic migrations
# Usage: ./scripts/migrate.sh

set -euo pipefail

cd "$(dirname "$0")/.."

echo "[ACP] Running migrations..."
alembic upgrade head
echo "[ACP] Migrations complete."
