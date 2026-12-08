"""API routes and shared utilities."""

from ontomonster.api.errors import ErrorResponse, make_error_response
from ontomonster.api.state import STATE, ROOTS, _current

__all__ = ["ErrorResponse", "make_error_response", "STATE", "ROOTS"]
