"""MCP cart tools delegating to shared commerce services."""

from typing import Any

from fastapi import HTTPException

from app.mcp_server.auth import get_mcp_db, resolve_user_from_context
from app.mcp_server.schemas import ok_dict
from app.services.commerce import (
    add_to_cart_service,
    clear_cart_service,
    remove_cart_item_service,
    update_cart_item_service,
    view_cart_service,
)


def view_cart_tool() -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(view_cart_service(db, user))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def add_to_cart_tool(dish_id: str, quantity: int = 1) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(add_to_cart_service(db, user, dish_id, quantity))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def update_cart_item_tool(dish_id: str, quantity: int) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(update_cart_item_service(db, user, dish_id, quantity))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def remove_from_cart_tool(dish_id: str) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(remove_cart_item_service(db, user, dish_id))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def clear_cart_tool() -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(clear_cart_service(db, user))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()
