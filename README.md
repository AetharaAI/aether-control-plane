# Aether Control Plane (ACP) v1.0

**Passport-native API Control Plane for AetherPro Technologies**

One front door for all services. Auth, keys, rate limits, metering, billing, routing — all in one place. Downstream services stay dumb.

## Architecture

```
Internet → Nginx (TLS) → ACP Gateway → [Upstream Services via Tailscale]
                                ↕
                    Postgres + Valkey (local)
```

## Quick Start (First Deploy)

### 1. Clone and configure

```bash
git clone <repo> aether-control-plane
cd aether-control-plane
cp .env.example .env
# Edit .env — fill in all CHANGEME values
```

### 2. Start data layer

```bash
cd deploy
docker compose -f docker-compose.data.yml up -d
```

### 3. Run migrations

```bash
# From repo root
docker run --rm \
    --network acp-data \
    --env-file .env \
    -v "$(pwd):/app" \
    -w /app \
    python:3.11-slim \
    bash -c "pip install -q -r requirements.txt && alembic upgrade head"
```

### 4. Seed initial data

```bash
docker run --rm \
    --network acp-data \
    --env-file .env \
    -v "$(pwd):/app" \
    -w /app \
    python:3.11-slim \
    bash -c "pip install -q -r requirements.txt && python scripts/seed.py"
```

**SAVE THE API KEY IT PRINTS.** You will never see it again.

### 5. Start gateway (blue)

```bash
cd deploy
docker compose -f docker-compose.blue.yml up -d --build
```

### 6. Verify

```bash
curl http://localhost:8080/health
curl http://localhost:8080/ready
```

## Deploying Updates (Blue-Green)

```bash
cd deploy
chmod +x deploy.sh rollback.sh
./deploy.sh        # Deploys to the inactive stack, flips nginx
./rollback.sh      # Instant rollback to the previous stack
```

## API Reference

### Health
- `GET /health` — liveness
- `GET /ready` — readiness (checks DB + Redis)

### Keys (require `gateway.admin` scope)
- `POST /v1/keys` — create key (plaintext returned ONCE)
- `GET /v1/keys` — list keys (no secrets)
- `POST /v1/keys/{id}/rotate` — rotate (requires `Idempotency-Key` header)
- `POST /v1/keys/{id}/revoke` — revoke immediately

### Routes (require `gateway.admin` scope)
- `GET /v1/routes` — list all routes
- `POST /v1/routes` — add a route
- `PATCH /v1/routes/{id}` — update a route
- `DELETE /v1/routes/{id}` — delete a route

### Proxy (authenticated)
- `ANY /v1/{product}/*` — proxied to upstream based on route config

## Adding a New Product

1. Insert a route: `POST /v1/routes`
2. Add a policy for rate limits (optional — defaults to free tier)
3. That's it. No Stripe. No auth code. No rate limit logic in the service.

## Environment Variables

See `.env.example` for the complete list.

## Domains

- `gateway.aetherpro.us` — API backend
- `platform.aetherpro.us` — Admin dashboard (future)
