"""
Proxy Service — reverse proxy requests to upstream services.
Handles streaming, timeout, error capture, and X-Aether-Usage parsing.
"""

import time
import json
from typing import AsyncIterator

import httpx
from starlette.requests import Request
from starlette.responses import StreamingResponse, Response

from apps.gateway.services.routing_service import ResolvedRoute, build_upstream_url

import structlog

logger = structlog.get_logger()

# Shared HTTP client — connection pooling across requests
_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            follow_redirects=True,
            limits=httpx.Limits(
                max_connections=200,
                max_keepalive_connections=50,
                keepalive_expiry=30,
            ),
        )
    return _client


async def close_client():
    global _client
    if _client:
        await _client.aclose()
        _client = None


async def proxy_request(
    request: Request,
    route: ResolvedRoute,
    request_id: str,
) -> tuple[Response, dict, float]:
    """
    Proxy a request to the upstream service.

    Returns:
        (response, usage_units, latency_ms)
        - response: Starlette Response to send back to client
        - usage_units: Parsed X-Aether-Usage from downstream (empty dict if not present)
        - latency_ms: Round-trip time in milliseconds
    """
    client = get_client()
    upstream_url = build_upstream_url(route, request.url.path)

    # Include query string
    if request.url.query:
        upstream_url += f"?{request.url.query}"

    # Read request body
    body = await request.body()

    # Build upstream headers — forward most, add request_id
    headers = dict(request.headers)
    headers.pop("host", None)
    headers.pop("transfer-encoding", None)
    headers["x-request-id"] = request_id
    headers["x-forwarded-host"] = request.headers.get("host", "")

    timeout = httpx.Timeout(
        connect=5.0,
        read=route.timeout_ms / 1000.0,
        write=30.0,
        pool=10.0,
    )

    start = time.perf_counter()

    try:
        upstream_resp = await client.request(
            method=request.method,
            url=upstream_url,
            headers=headers,
            content=body,
            timeout=timeout,
        )
    except httpx.TimeoutException:
        latency_ms = (time.perf_counter() - start) * 1000
        logger.error("proxy_timeout", upstream=upstream_url, latency_ms=latency_ms)
        return (
            Response(
                content=json.dumps({
                    "error": "upstream_timeout",
                    "message": f"Upstream did not respond within {route.timeout_ms}ms",
                    "request_id": request_id,
                }),
                status_code=504,
                media_type="application/json",
            ),
            {},
            latency_ms,
        )
    except httpx.ConnectError as e:
        latency_ms = (time.perf_counter() - start) * 1000
        logger.error("proxy_connect_error", upstream=upstream_url, error=str(e))
        return (
            Response(
                content=json.dumps({
                    "error": "upstream_unavailable",
                    "message": "Upstream service is unreachable",
                    "request_id": request_id,
                }),
                status_code=502,
                media_type="application/json",
            ),
            {},
            latency_ms,
        )

    latency_ms = (time.perf_counter() - start) * 1000

    # Parse X-Aether-Usage from downstream
    usage_units = {}
    usage_header = upstream_resp.headers.get("x-aether-usage")
    if usage_header:
        try:
            usage_units = json.loads(usage_header)
        except json.JSONDecodeError:
            logger.warning("invalid_usage_header", upstream=upstream_url, header=usage_header)

    # Build response headers — forward most, add gateway headers
    resp_headers = {}
    for key, value in upstream_resp.headers.items():
        key_lower = key.lower()
        if key_lower not in ("transfer-encoding", "connection", "content-encoding", "content-length"):
            resp_headers[key] = value
    resp_headers["x-request-id"] = request_id
    resp_headers["x-gateway-latency-ms"] = str(round(latency_ms, 1))

    return (
        Response(
            content=upstream_resp.content,
            status_code=upstream_resp.status_code,
            headers=resp_headers,
            media_type=upstream_resp.headers.get("content-type"),
        ),
        usage_units,
        latency_ms,
    )
