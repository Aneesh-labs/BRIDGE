"""Request ID middleware for request tracing and CORS-safe error responses."""

from __future__ import annotations

import logging
import uuid

from fastapi import status
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from ..schemas.common import ErrorResponse

logger = logging.getLogger("bridge.exceptions")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Attach a correlation/request ID and ensure 500 responses pass through CORSMiddleware."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request.state.request_id = req_id
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.exception("Unhandled internal error (request_id=%s)", req_id)
            settings = getattr(request.app.state, "settings", None)
            env = getattr(settings, "environment", "production")
            details = {"type": type(exc).__name__} if env == "development" else None
            payload = ErrorResponse(
                error_code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal error occurred.",
                details=details,
                request_id=req_id,
            )
            response = JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content=payload.model_dump(),
            )
        response.headers["X-Request-ID"] = req_id
        return response
