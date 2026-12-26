import asyncio
import json

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import SessionLocal, get_db
from app.models import User
from app.schemas.order import (
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)
from app.services.commerce import (
    TERMINAL_STATUSES,
    cancel_order_service,
    clear_order_history_service,
    delete_past_order_service,
    list_orders_service,
    place_order_service,
    preview_order_service,
    simulate_order_progress,
    track_order_service,
)

router = APIRouter(prefix="/orders", tags=["Orders"])

STATUS_MESSAGES: dict[str, str] = {
    "PLACED": "Order placed — waiting for restaurant confirmation.",
    "ACCEPTED": "Kitchen accepted your order!",
    "PREPARING": "Chef is preparing your meal fresh.",
    "OUT_FOR_DELIVERY": "Your delivery partner is on the way!",
    "DELIVERED": "Order delivered — enjoy your meal!",
    "CANCELLED": "This order has been cancelled.",
}

__all__ = [
    "router",
    "simulate_order_progress",
    "preview_order",
    "place_order",
    "list_orders",
    "track_order",
    "stream_order_status",
    "cancel_order",
    "clear_order_history",
    "delete_past_order",
]


def _json_safe(data):
    return json.loads(json.dumps(data, default=lambda obj: obj.isoformat() if hasattr(obj, "isoformat") else str(obj)))


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return preview_order_service(db, current_user)


@router.post("/place", response_model=OrderResponse)
def place_order(
    request: PlaceOrderRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = place_order_service(
        db,
        current_user,
        request.confirmation_id,
        confirm_high_value=request.confirm_high_value,
    )
    background_tasks.add_task(simulate_order_progress, order["order_id"])
    return order


@router.get("")
def list_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_orders_service(db, current_user)


@router.delete("/history")
def clear_order_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return clear_order_history_service(db, current_user)


@router.get("/{order_id}")
def track_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return track_order_service(db, current_user, order_id)


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Push live order status transitions over SSE (G3) with Bearer JWT auth."""
    # Verify ownership immediately before opening stream.
    initial = track_order_service(db, current_user, order_id)
    user_id = current_user.id

    async def event_stream():
        last_status = initial["status"]
        first_payload = _json_safe({
            "type": "order_update",
            "order_id": order_id,
            "status": last_status,
            "previous_status": None,
            "message": STATUS_MESSAGES.get(last_status, f"Order status: {last_status}"),
            "order": initial,
        })
        yield f"data: {json.dumps(first_payload, ensure_ascii=False)}\n\n"

        if last_status in TERMINAL_STATUSES:
            return

        # Poll DB every 3s for status changes (safe across workers/restarts).
        for _ in range(1800):  # max 90 min stream
            if await request.is_disconnected():
                return
            await asyncio.sleep(3)
            poll_db = SessionLocal()
            try:
                user_row = poll_db.query(User).filter(User.id == user_id).first()
                if not user_row:
                    return
                current = track_order_service(poll_db, user_row, order_id)
            except Exception:
                return
            finally:
                poll_db.close()

            if current["status"] != last_status:
                payload = _json_safe({
                    "type": "order_update",
                    "order_id": order_id,
                    "status": current["status"],
                    "previous_status": last_status,
                    "message": STATUS_MESSAGES.get(
                        current["status"], f"Order status: {current['status']}"
                    ),
                    "order": current,
                })
                last_status = current["status"]
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                if last_status in TERMINAL_STATUSES:
                    return

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{order_id}/cancel")
def cancel_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return cancel_order_service(db, current_user, order_id)


@router.delete("/{order_id}")
def delete_past_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return delete_past_order_service(db, current_user, order_id)
