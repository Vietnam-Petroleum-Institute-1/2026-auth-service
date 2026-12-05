"""RFC 7807 Problem Details error handling — see AGENTS.md "Code Style Rules"."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from src.core.logging import logger


class DomainError(Exception):
    """A business-rule failure the client can act on (never carries internals)."""

    status_code = status.HTTP_400_BAD_REQUEST
    title = "Bad Request"

    def __init__(self, detail: str, code: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.extra = extra or {}


class NotFoundError(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    title = "Not Found"


class ForbiddenError(DomainError):
    status_code = status.HTTP_403_FORBIDDEN
    title = "Forbidden"


class UnauthorizedError(DomainError):
    status_code = status.HTTP_401_UNAUTHORIZED
    title = "Unauthorized"


class ConflictError(DomainError):
    status_code = status.HTTP_409_CONFLICT
    title = "Conflict"


class UnprocessableError(DomainError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    title = "Unprocessable Entity"


def _problem(
    status_code: int,
    title: str,
    detail: str,
    instance: str,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "type": f"https://httpstatuses.com/{status_code}",
            "title": title,
            "status": status_code,
            "detail": detail,
            "instance": instance,
            **(extra or {}),
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        logger.warning("domain.error", code=exc.code, status=exc.status_code, path=request.url.path)
        return _problem(
            exc.status_code,
            exc.title,
            exc.detail,
            request.url.path,
            {"code": exc.code, **exc.extra},
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return _problem(exc.status_code, "HTTP Error", str(exc.detail), request.url.path)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {"loc": ".".join(str(p) for p in e.get("loc", ())), "msg": e.get("msg", "")}
            for e in exc.errors()
        ]
        return _problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Validation Error",
            "Request body does not match the expected schema.",
            request.url.path,
            {"code": "SCHEMA_VALIDATION", "errors": errors},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled.exception", path=request.url.path, exc_info=exc)
        return _problem(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Internal Server Error",
            "Something went wrong while processing the request.",
            request.url.path,
        )
