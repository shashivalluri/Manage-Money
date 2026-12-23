import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings


class SlidingWindowRateLimiter(BaseHTTPMiddleware):
    """Lightweight in-memory sliding-window rate limiter with secure headers."""

    def __init__(self, app):
        super().__init__(app)
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def _client_key(self, request: Request, bucket: str) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
        return f"{bucket}:{ip}"

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in ("/api/health", "/docs", "/openapi.json", "/redoc") or path.startswith("/uploads/"):
            response = await call_next(request)
            return self._add_security_headers(response)

        if settings.APP_ENV != "test":
            is_auth = path.startswith("/api/auth/") and request.method == "POST"
            bucket = "auth" if is_auth else "api"
            limit = settings.AUTH_RATE_LIMIT_PER_MINUTE if is_auth else settings.RATE_LIMIT_PER_MINUTE
            now = time.monotonic()
            window = 60.0
            key = self._client_key(request, bucket)

            with self._lock:
                dq = self._hits[key]
                while dq and now - dq[0] > window:
                    dq.popleft()
                if len(dq) >= limit:
                    resp = JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please slow down and try again shortly."},
                    )
                    resp.headers["Retry-After"] = "60"
                    return self._add_security_headers(resp)
                dq.append(now)

        response = await call_next(request)
        return self._add_security_headers(response)

    @staticmethod
    def _add_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-XSS-Protection", "1; mode=block")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        return response
