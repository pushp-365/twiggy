"""MCP order tools delegating to shared commerce services."""

import asyncio
import threading
from typing import Any

from fastapi import HTTPException

from app.mcp_server.auth import get_mcp_db, resolve_user_from_context
from app.mcp_server.schemas import ok_dict
from app.services.commerce import (
    cancel_order_service,
    list_orders_service,
    place_order_service,
    preview_order_service,
    simulate_order_progress,
    track_order_service,
)


def _launch_simulator(order_id: int) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(simulate_order_progress(order_id))
    except RuntimeError:
        threading.Thread(
            target=lambda: asyncio.run(simulate_order_progress(order_id)),
            daemon=True,
        ).start()


def preview_order_tool() -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(preview_order_service(db, user))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def place_order_tool(
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        order = place_order_service(
            db,
            user,
            confirmation_id,
            confirm_high_value=confirm_high_value,
        )
        _launch_simulator(order["order_id"])
        return ok_dict(order)
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def track_order_tool(order_id: int) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(track_order_service(db, user, order_id))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def cancel_order_tool(order_id: int) -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        return ok_dict(cancel_order_service(db, user, order_id))
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()


def list_orders_tool() -> dict[str, Any]:
    db = get_mcp_db()
    try:
        user = resolve_user_from_context(db)
        orders = list_orders_service(db, user)
        return ok_dict({"count": len(orders), "orders": orders})
    except HTTPException as exc:
        raise ValueError(str(exc.detail)) from exc
    finally:
        db.close()
