# SPDX-License-Identifier: BSD-3-Clause
"""Structured error responses for the OntoMonster API."""

from pydantic import BaseModel
from fastapi.responses import JSONResponse


class ErrorResponse(BaseModel):
    """Structured error response for API endpoints.

    Provides consistent error format across all endpoints.
    """
    error: str  # Human-readable error message
    detail: str = ""  # Additional detail about the error
    code: str = ""  # Machine-readable error code


def make_error_response(
    message: str,
    detail: str = "",
    code: str = "",
    status_code: int = 400
) -> JSONResponse:
    """Create a structured error response.

    Args:
        message: Human-readable error message
        detail: Additional detail about the error
        code: Machine-readable error code
        status_code: HTTP status code (default 400)

    Returns:
        JSONResponse with structured error
    """
    response = {"error": message}
    if detail:
        response["detail"] = detail
    if code:
        response["code"] = code
    return JSONResponse(response, status_code=status_code)
