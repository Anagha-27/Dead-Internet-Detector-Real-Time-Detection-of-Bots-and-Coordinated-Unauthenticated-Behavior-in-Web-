import time
import logging
from typing import Dict, Tuple
from fastapi import status
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("rate_limiter")


class TokenBucketRateLimiter:
    """
    In-memory sliding window rate limiter.
    Configurable request quota per IP or Client ID with automatic expiry cleanup.
    """
    def __init__(self, requests_per_minute: int = 600):
        self.rpm = requests_per_minute
        self.window_seconds = 60.0
        self.requests: Dict[str, list] = {}

    def is_allowed(self, client_id: str) -> Tuple[bool, int, int]:
        now = time.time()
        window_start = now - self.window_seconds

        history = self.requests.get(client_id, [])
        valid_history = [t for t in history if t > window_start]

        if len(valid_history) >= self.rpm:
            earliest = valid_history[0]
            retry_after = max(1, int(earliest + self.window_seconds - now))
            self.requests[client_id] = valid_history
            return False, 0, retry_after

        valid_history.append(now)
        self.requests[client_id] = valid_history
        remaining = max(0, self.rpm - len(valid_history))
        return True, remaining, 0

    def cleanup(self):
        now = time.time()
        stale_threshold = now - (self.window_seconds * 2)
        clients_to_remove = []
        for cid, history in self.requests.items():
            active = [t for t in history if t > stale_threshold]
            if not active:
                clients_to_remove.append(cid)
            else:
                self.requests[cid] = active
        for cid in clients_to_remove:
            self.requests.pop(cid, None)


# Default global limiter instance (600 rpm supports progressive parallel chunking across tabs)
rate_limiter = TokenBucketRateLimiter(requests_per_minute=600)


class RateLimitMiddleware:
    """Pure ASGI rate-limit middleware avoiding Starlette BaseHTTPMiddleware buffering/stalls."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if (
            path in ("/api/v1/health", "/v1/health", "/v1/ping", "/docs", "/openapi.json")
            or path.startswith("/dashboard")
        ):
            await self.app(scope, receive, send)
            return

        headers_dict = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        client_host = scope["client"][0] if scope.get("client") else "unknown"
        client_id = (
            headers_dict.get("x-client-id")
            or headers_dict.get("origin")
            or client_host
        )

        allowed, remaining, retry_after = rate_limiter.is_allowed(client_id)

        if not allowed:
            logger.warning(f"[RateLimit] Rate limit exceeded for client: {client_id}")
            response = JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "status": "error",
                    "error": "RateLimitExceeded",
                    "detail": f"Rate limit exceeded. Maximum {rate_limiter.rpm} requests per minute allowed.",
                    "retry_after": retry_after,
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(rate_limiter.rpm),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(retry_after),
                },
            )
            await response(scope, receive, send)
            return

        async def send_with_rate_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-RateLimit-Limit"] = str(rate_limiter.rpm)
                headers["X-RateLimit-Remaining"] = str(remaining)
            await send(message)

        await self.app(scope, receive, send_with_rate_headers)
