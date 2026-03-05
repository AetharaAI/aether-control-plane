# ACP Gateway — curl Examples

## Health Checks

```bash
# Liveness
curl https://gateway.aetherpro.us/health

# Readiness (checks DB + Redis)
curl https://gateway.aetherpro.us/ready
```

## API Key Management

```bash
# Create a key (requires your superadmin key)
curl -X POST https://gateway.aetherpro.us/v1/keys \
  -H "X-API-Key: a3_live_YOUR_SUPERADMIN_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "my-app-key",
    "org_id": "YOUR_ORG_UUID",
    "scopes": ["asr.read", "tts.read"],
    "product_code": null
  }'
# SAVE THE "key" FIELD — it will never be shown again.

# List keys (no secrets returned)
curl https://gateway.aetherpro.us/v1/keys \
  -H "X-API-Key: a3_live_YOUR_SUPERADMIN_KEY"

# Rotate a key (requires Idempotency-Key header)
curl -X POST https://gateway.aetherpro.us/v1/keys/KEY_UUID/rotate \
  -H "X-API-Key: a3_live_YOUR_SUPERADMIN_KEY" \
  -H "Idempotency-Key: $(uuidgen)"

# Revoke a key
curl -X POST https://gateway.aetherpro.us/v1/keys/KEY_UUID/revoke \
  -H "X-API-Key: a3_live_YOUR_SUPERADMIN_KEY" \
  -H "Idempotency-Key: $(uuidgen)"
```

## Route Management

```bash
# List all routes
curl https://gateway.aetherpro.us/v1/routes \
  -H "X-API-Key: a3_live_YOUR_SUPERADMIN_KEY"

# Add a new route (this is how you add a new product)
curl -X POST https://gateway.aetherpro.us/v1/routes \
  -H "X-API-Key: a3_live_YOUR_SUPERADMIN_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "product_code": "my-new-service",
    "path_prefix": "/v1/my-service",
    "upstream_base_url": "https://my-service.aetherpro.us",
    "strip_prefix": true,
    "timeout_ms": 60000,
    "enabled": true,
    "healthcheck_path": "/health"
  }'

# Disable a route (kill switch)
curl -X PATCH https://gateway.aetherpro.us/v1/routes/ROUTE_UUID \
  -H "X-API-Key: a3_live_YOUR_SUPERADMIN_KEY" \
  -H "Content-Type: application/json" \
  -d '{"enabled": false}'
```

## Proxied Requests (through the gateway to upstream services)

```bash
# Embeddings (proxies to embed.aetherpro.us)
curl -X POST https://gateway.aetherpro.us/v1/embed/v1/embeddings \
  -H "X-API-Key: a3_live_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "input": "Hello world",
    "model": "BAAI/bge-m3"
  }'

# TTS (proxies to tts.aetherpro.us)
curl -X POST https://gateway.aetherpro.us/v1/tts/generate \
  -H "X-API-Key: a3_live_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Hello from ACP",
    "voice": "default"
  }'

# LLM (proxies to api.aetherpro.tech)
curl -X POST https://gateway.aetherpro.us/v1/llm/v1/chat/completions \
  -H "X-API-Key: a3_live_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen3.5-122",
    "messages": [{"role": "user", "content": "Hello"}],
    "max_tokens": 100
  }'
```

## Checking Rate Limit Headers

Every proxied response includes:
```
X-RateLimit-Limit: 500       # Your limit per minute
X-RateLimit-Remaining: 499   # Remaining in this window
X-RateLimit-Reset: 1709568120 # Unix timestamp when window resets
X-Request-Id: abc-123-...     # Unique request ID for tracing
X-Gateway-Latency-Ms: 234.5  # Gateway overhead in ms
```
