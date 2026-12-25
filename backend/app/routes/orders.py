from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.schemas.order import (
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)
from app.services.commerce import (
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

__all__ = [
    "router",
    "simulate_order_progress",
    "preview_order",
    "place_order",
    "list_orders",
    "track_order",
    "cancel_order",
    "clear_order_history",
    "delete_past_order",
]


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
