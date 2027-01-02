"""Structured request logging middleware with correlation IDs."""

from __future__ import annotations

import json
import logging
import time
import uuid

logger = logging.getLogger("backend.access")

_REQUEST_ID_HEADER = "x-request-id"


def _clean_request_id(value: str | None) -> str:
    if value:
        candidate = value.strip()
        if 1 <= len(candidate) <= 64 and candidate.replace("-", "").replace(
            "_", ""
        ).isalnum():
            return candidate
    return uuid.uuid4().hex[:16]


class RequestLoggingMiddleware:
    """Attach X-Request-ID and log one line per HTTP request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        from backend.config import settings

        if not settings.access_log_enabled:
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        request_id = _clean_request_id(headers.get(_REQUEST_ID_HEADER))
        started = time.perf_counter()
        status_code = 500

        async def send_wrapper(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 0))
                raw_headers = list(message.get("headers", []))
                raw_headers.append(
                    (b"x-request-id", request_id.encode("latin-1"))
                )
                message = {**message, "headers": raw_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            status_code = 500
            raise
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            client = scope.get("client")
            client_host = client[0] if client else "-"
            record = {
                "event": "http_request",
                "request_id": request_id,
                "method": scope.get("method", "-"),
                "path": scope.get("path", "-"),
                "status": status_code,
                "duration_ms": duration_ms,
                "client": client_host,
            }
            if settings.log_json:
                logger.info(json.dumps(record, ensure_ascii=False))
            else:
                logger.info(
                    "%s %s %s %sms request_id=%s client=%s",
                    record["method"],
                    record["path"],
                    record["status"],
                    record["duration_ms"],
                    request_id,
                    client_host,
                )
