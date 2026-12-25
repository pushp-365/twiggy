from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.schemas.cart import AddToCartRequest, UpdateCartRequest
from app.services.commerce import (
    add_to_cart_service,
    build_cart_response,
    clear_cart_service,
    get_or_create_cart,
    remove_cart_item_service,
    update_cart_item_service,
    view_cart_service,
)

router = APIRouter(prefix="/cart", tags=["Cart"])

# Re-export helpers for backward compatibility with existing imports.
__all__ = [
    "router",
    "get_or_create_cart",
    "build_cart_response",
    "view_cart",
    "add_to_cart",
    "update_cart_item",
    "remove_cart_item",
    "clear_cart",
]


@router.get("/")
def view_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return view_cart_service(db, current_user)


@router.post("/add")
def add_to_cart(
    request: AddToCartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return add_to_cart_service(db, current_user, request.dish_id, request.quantity)


@router.patch("/update/{dish_id}")
def update_cart_item(
    dish_id: str,
    request: UpdateCartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return update_cart_item_service(db, current_user, dish_id, request.quantity)


@router.delete("/remove/{dish_id}")
def remove_cart_item(
    dish_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return remove_cart_item_service(db, current_user, dish_id)


@router.delete("/clear")
def clear_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return clear_cart_service(db, current_user)
