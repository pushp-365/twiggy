
import hashlib
import json
import uuid

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import asyncio

from fastapi import BackgroundTasks
from app.database import SessionLocal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Cart,
    CartItem,
    Dish,
    Restaurant,
    User,
    Order,
    OrderItem,
    OrderConfirmation,
)
from app.auth.dependencies import get_current_user
from app.schemas.order import (
    PlaceOrderRequest,
    OrderPreviewResponse,
    OrderResponse,
)
from app.services.diet import dish_is_allowed

router = APIRouter(prefix="/orders", tags=["Orders"])



async def simulate_order_progress(order_id: int):
    db = SessionLocal()

    try:
        # Wait before restaurant acceptance
        await asyncio.sleep(5)

        order = (
            db.query(Order)
            .filter(Order.id == order_id)
            .first()
        )

        if not order or order.status != "PLACED":
            return

        restaurant = (
            db.query(Restaurant)
            .join(Dish, Dish.restaurant_id == Restaurant.id)
            .join(OrderItem, OrderItem.dish_id == Dish.id)
            .filter(OrderItem.order_id == order.id)
            .first()
        )

        if not restaurant or not restaurant.is_open:
            order.status = "CANCELLED"
            order.updated_at = datetime.now(timezone.utc)
            db.commit()
            return

        order.status = "ACCEPTED"
        order.accepted_at = datetime.now(timezone.utc)
        order.updated_at = datetime.now(timezone.utc)
        db.commit()

        # Accepted -> Preparing
        await asyncio.sleep(5)

        db.refresh(order)

        if order.status != "ACCEPTED":
            return

        order.status = "PREPARING"
        order.updated_at = datetime.now(timezone.utc)
        db.commit()

        # Preparing -> Out for delivery
        await asyncio.sleep(10)

        db.refresh(order)

        if order.status != "PREPARING":
            return

        order.status = "OUT_FOR_DELIVERY"
        order.updated_at = datetime.now(timezone.utc)
        db.commit()

        # Out for delivery -> Delivered
        await asyncio.sleep(15)

        db.refresh(order)

        if order.status != "OUT_FOR_DELIVERY":
            return

        order.status = "DELIVERED"
        order.updated_at = datetime.now(timezone.utc)
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def get_cart(db: Session, user_id: int):
    cart = db.query(Cart).filter(Cart.user_id == user_id).first()

    if not cart:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    rows = (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(CartItem.cart_id == cart.id)
        .all()
    )

    if not rows:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    return cart, rows


def create_cart_hash(cart, rows, delivery_address: str) -> str:
    snapshot = {
        "cart_version": cart.version,
        "delivery_address": delivery_address,
        "items": [
            {
                "dish_id": dish.id,
                "quantity": cart_item.quantity,
                "price": str(dish.price),
            }
            for cart_item, dish, restaurant in rows
        ],
    }

    serialized = json.dumps(snapshot, sort_keys=True)
    return hashlib.sha256(serialized.encode()).hexdigest()


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not current_user.delivery_address:
        raise HTTPException(
            status_code=400,
            detail="Please add a delivery address to your profile first",
        )

    cart, rows = get_cart(db, current_user.id)

    restaurant_ids = {restaurant.id for _, _, restaurant in rows}

    if len(restaurant_ids) != 1:
        raise HTTPException(
            status_code=400,
            detail="Your cart must contain items from one restaurant",
        )

    restaurant = rows[0][2]

    if not restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed",
        )

    items = []
    subtotal = Decimal("0")
    max_prep_minutes = 0

    for cart_item, dish, _ in rows:
        if not dish_is_allowed(dish, current_user):
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} no longer matches your dietary preference or allergen exclusions. Update your cart.",
            )
        line_total = Decimal(str(dish.price)) * cart_item.quantity
        subtotal += line_total
        max_prep_minutes = max(max_prep_minutes, dish.prep_minutes)

        items.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "quantity": cart_item.quantity,
            "unit_price": float(dish.price),
            "subtotal": float(line_total),
        })

    confirmation_id = uuid.uuid4()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

    snapshot_hash = create_cart_hash(
        cart,
        rows,
        current_user.delivery_address,
    )

    confirmation = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=current_user.id,
        cart_version=cart.version,
        cart_snapshot_hash=snapshot_hash,
        expires_at=expires_at,
    )

    db.add(confirmation)
    db.commit()

    # Current ETA service uses its existing simulated travel-time calculation.
    from app.services.eta import calculate_eta

    eta = calculate_eta(max_prep_minutes, restaurant.id)

    return {
        "confirmation_id": str(confirmation_id),
        "expires_at": expires_at,
        "items": items,
        "restaurant_name": restaurant.name,
        "delivery_address": current_user.delivery_address,
        "subtotal": float(subtotal),
        "preparation_minutes": eta["prep_minutes"],
        "travel_minutes": eta["travel_minutes"],
        "estimated_delivery_minutes": eta[
            "estimated_delivery_minutes"
        ],
        "message": (
            "Review your order. Use this confirmation ID to place it "
            "within 5 minutes."
        ),
    }

@router.post("/place", response_model=OrderResponse)
def place_order(
    request: PlaceOrderRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        confirmation_uuid = uuid.UUID(request.confirmation_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid confirmation ID",
        )

    # Lock the confirmation row to prevent simultaneous reuse.
    confirmation = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.confirmation_id == confirmation_uuid,
            OrderConfirmation.user_id == current_user.id,
        )
        .with_for_update()
        .first()
    )

    if not confirmation:
        raise HTTPException(
            status_code=404,
            detail="Confirmation not found",
        )

    if confirmation.consumed_at is not None:
        raise HTTPException(
            status_code=400,
            detail="This confirmation has already been used",
        )

    now = datetime.now(timezone.utc)

    if confirmation.expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail="Confirmation has expired. Preview your order again.",
        )

    # Lock the user's cart while validating and placing the order.
    cart = (
        db.query(Cart)
        .filter(Cart.user_id == current_user.id)
        .with_for_update()
        .first()
    )

    if not cart:
        raise HTTPException(status_code=400, detail="Cart not found")

    rows = (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(CartItem.cart_id == cart.id)
        .all()
    )

    if not rows:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    if cart.version != confirmation.cart_version:
        raise HTTPException(
            status_code=400,
            detail="Cart changed after preview. Preview your order again.",
        )

    snapshot_hash = create_cart_hash(
        cart,
        rows,
        current_user.delivery_address,
    )

    if snapshot_hash != confirmation.cart_snapshot_hash:
        raise HTTPException(
            status_code=400,
            detail="Cart details changed. Preview your order again.",
        )

    restaurant_ids = {restaurant.id for _, _, restaurant in rows}

    if len(restaurant_ids) != 1:
        raise HTTPException(
            status_code=400,
            detail="Your cart must contain items from one restaurant",
        )

    restaurant = rows[0][2]

    if not restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed",
        )

    for _, dish, _ in rows:
        if not dish_is_allowed(dish, current_user):
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} no longer matches your dietary preference or allergen exclusions.",
            )

    total_amount = sum(
        Decimal(str(dish.price)) * cart_item.quantity
        for cart_item, dish, restaurant in rows
    )

    order = Order(
        user_id=current_user.id,
        total_amount=total_amount,
        status="PLACED",
        delivery_address=current_user.delivery_address,
    )

    db.add(order)
    db.flush()

    for cart_item, dish, restaurant in rows:
        order_item = OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            dish_name=dish.name,
            quantity=cart_item.quantity,
            unit_price=dish.price,
        )
        db.add(order_item)

    confirmation.consumed_at = now

    # Empty the cart after successful order creation.
    db.query(CartItem).filter(
        CartItem.cart_id == cart.id
    ).delete(synchronize_session=False)

    cart.version += 1

    db.commit()
    db.refresh(order)   

    background_tasks.add_task(
    simulate_order_progress,
    order.id

)
    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "delivery_address": order.delivery_address,
        "created_at": order.created_at,
        "message": "Order placed successfully",
    }


@router.get("")
def list_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    orders = (
        db.query(Order)
        .filter(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    results = []
    for order in orders:
        items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        results.append({
            "order_id": order.id,
            "status": order.status,
            "total_amount": float(order.total_amount),
            "delivery_address": order.delivery_address,
            "created_at": order.created_at,
            "accepted_at": order.accepted_at,
            "items": [{
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price),
            } for item in items],
        })
    return results

@router.get("/{order_id}")
def track_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = (
        db.query(Order)
        .filter(
            Order.id == order_id,
            Order.user_id == current_user.id
        )
        .first()
    )

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    items = (
        db.query(OrderItem)
        .filter(OrderItem.order_id == order.id)
        .all()
    )

    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "delivery_address": order.delivery_address,
        "created_at": order.created_at,
        "accepted_at": order.accepted_at,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price)
            }
            for item in items
        ]
    }
