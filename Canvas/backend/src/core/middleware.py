"""CORS, request-ID and a small in-memory rate limiter for the agent endpoint."""

import re
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware

from src.core.config import get_settings
from src.core.logging import logger

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]{8,64}$")
_RATE_LIMITED_PREFIX = "/api/v1/agent-runs"
_hits: dict[str, deque[float]] = defaultdict(deque)


def _resolve_request_id(request: Request) -> str:
    candidate = request.headers.get("x-request-id", "")
    # A client-supplied ID is only echoed if it is a harmless token (no log injection).
    return candidate if _REQUEST_ID_PATTERN.match(candidate) else str(uuid.uuid4())


async def _request_context_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = _resolve_request_id(request)
    request.state.request_id = request_id
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["referrer-policy"] = "no-referrer"
    if request.url.path.startswith(("/api/v1/auth", "/api/v1/access", "/api/v1/canvases")):
        response.headers["Cache-Control"] = "no-store"
    logger.info(
        "http.request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
    )
    return response


async def _rate_limit_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    public_path = request.url.path.startswith("/api/v1/auth/launch") or request.url.path in {
        "/health",
        "/api/v1/apps",
        "/api/v1/mock-users",
        "/api/v1/context-tokens",
        "/api/v1/auth/config",
        "/api/v1/auth/login",
        "/api/v1/auth/callback",
        "/api/v1/auth/demo-session",
    }
    agent_request = request.method == "POST" and request.url.path.startswith(_RATE_LIMITED_PREFIX)
    if request.method != "OPTIONS" and (agent_request or public_path):
        limit = (
            get_settings().agent_rate_limit_per_minute
            if agent_request
            else get_settings().public_rate_limit_per_minute
        )
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window = _hits[f"{'agent' if agent_request else 'public'}:{client}"]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= limit:
            logger.warning("rate_limit.exceeded", path=request.url.path)
            return JSONResponse(
                status_code=429,
                content={
                    "type": "https://httpstatuses.com/429",
                    "title": "Too Many Requests",
                    "status": 429,
                    "detail": "Too many analysis requests. Please wait a moment.",
                    "instance": request.url.path,
                },
            )
        window.append(now)
    return await call_next(request)


def register_middleware(app: FastAPI) -> None:
    # Starlette runs the last-added middleware first: CORS → request context → rate limit.
    app.middleware("http")(_rate_limit_middleware)
    app.middleware("http")(_request_context_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_credentials=True,
        allow_headers=["authorization", "content-type", "x-request-id"],
        expose_headers=["x-request-id", "location"],
    )
