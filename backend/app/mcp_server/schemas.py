"""Typed output helpers for Twiggy Genie MCP tools."""

from typing import Any

from fastapi import HTTPException


def format_http_error(exc: HTTPException) -> str:
    return f"{exc.detail}"


def ok_dict(data: Any) -> Any:
    """Ensure datetimes and Decimals are JSON-serializable in MCP responses."""
    if isinstance(data, dict):
        return {k: ok_dict(v) for k, v in data.items()}
    if isinstance(data, list):
        return [ok_dict(item) for item in data]
    if hasattr(data, "isoformat"):
        return data.isoformat()
    return data
