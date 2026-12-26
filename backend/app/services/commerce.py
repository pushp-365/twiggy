"""Single source of truth for Twiggy Genie commerce logic.

FastAPI routes, the Streamable HTTP MCP server, and the Groq-powered Genie
agent all delegate to these functions so authentication, ownership, dietary
filtering, allergen blocking, ETA calculation, and confirmation-gated ordering
are enforced identically everywhere.
"""

import asyncio
import hashlib
import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
)
from app.services.diet import (
    apply_dietary_filters,
    dish_is_allowed,
    find_conflicting_allergens,
    normalize_allergens,
)
from app.services.eta import calculate_eta

logger = logging.getLogger(__name__)

HIGH_VALUE_ORDER_THRESHOLD = Decimal("2000")
CONFIRMATION_TTL_MINUTES = 5
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}
ORDER_LIFECYCLE = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED")

# Render/cloud servers run in UTC; display order timestamps in IST for India users.
IST_TZ = timezone(timedelta(hours=5, minutes=30), name="IST")


def _to_ist(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST_TZ)


def _format_ist_time(dt: datetime | None) -> str | None:
    ist = _to_ist(dt)
    if ist is None:
        return None
    return ist.strftime("%I:%M %p").lstrip("0") + " IST"

# Normalize common city name variants returned by GPS reverse geocoding or LLMs.
CITY_ALIASES: dict[str, str] = {
    "new delhi": "Delhi",
    "delhi ncr": "Delhi",
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "madras": "Chennai",
    "poona": "Pune",
    "secunderabad": "Hyderabad",
}


def normalize_city_name(city: str | None) -> str | None:
    if not city or not city.strip():
        return None
    cleaned = " ".join(city.strip().split())
    return CITY_ALIASES.get(cleaned.lower(), cleaned)


# ---------------------------------------------------------------------------
# Order progress simulator (in-process async background task)
# Limitation: tasks live in the API process memory; restarting uvicorn stops
# pending transitions for in-flight orders.
# ---------------------------------------------------------------------------

TERMINAL_STATUSES = {"DELIVERED", "CANCELLED"}


def _sim_speed_multiplier() -> float:
    """Return speed factor for order simulation (1.0 = real-time minutes)."""
    try:
        return max(0.01, float(os.getenv("ORDER_SIM_SPEED_MULTIPLIER", "1.0")))
    except ValueError:
        return 1.0


def _order_timing(db: Session, order: Order, user: User | None = None) -> dict:
    """Compute real preparation & distance-based travel ETA for an order."""
    rows = (
        db.query(OrderItem, Dish, Restaurant)
        .join(Dish, OrderItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(OrderItem.order_id == order.id)
        .all()
    )
    if not rows:
        return {
            "restaurant": None,
            "items": [],
            "prep_minutes": 0,
            "travel_minutes": None,
            "estimated_delivery_minutes": None,
            "distance_km": None,
            "eta_status": "unavailable",
        }

    restaurant = rows[0][2]
    max_prep = max(int(dish.prep_minutes or 15) for _, dish, _ in rows)
    if user is None:
        user = db.query(User).filter(User.id == order.user_id).first()

    eta = _eta_for_user(max_prep, restaurant, user) if user else {
        "prep_minutes": max_prep,
        "travel_minutes": None,
        "estimated_delivery_minutes": None,
        "distance_km": None,
        "eta_status": "unavailable",
    }
    return {
        "restaurant": restaurant,
        "items": [item for item, _, _ in rows],
        "prep_minutes": eta["prep_minutes"],
        "travel_minutes": eta["travel_minutes"],
        "estimated_delivery_minutes": eta["estimated_delivery_minutes"],
        "distance_km": eta["distance_km"],
        "eta_status": eta["eta_status"],
    }


async def simulate_order_progress(order_id: int) -> None:
    """Advance an order through its lifecycle using realistic prep & travel timings.

    Default (ORDER_SIM_SPEED_MULTIPLIER=1.0):
      - PLACED -> ACCEPTED: 30s
      - ACCEPTED -> PREPARING: 20s
      - PREPARING -> OUT_FOR_DELIVERY: actual dish prep_minutes (10–30 min)
      - OUT_FOR_DELIVERY -> DELIVERED: actual travel_minutes (capped at 90 min)
    """
    speed = _sim_speed_multiplier()
    db = SessionLocal()
    try:
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            return
        timing = _order_timing(db, order)
        prep_seconds = max(60, timing["prep_minutes"] * 60)
        raw_travel = timing["travel_minutes"] if timing["travel_minutes"] is not None else 15
        travel_seconds = max(60, min(raw_travel, 90) * 60)

        transitions = [
            ("PLACED", "ACCEPTED", max(1.0, 30 * speed)),
            ("ACCEPTED", "PREPARING", max(1.0, 20 * speed)),
            ("PREPARING", "OUT_FOR_DELIVERY", max(2.0, prep_seconds * speed)),
            ("OUT_FOR_DELIVERY", "DELIVERED", max(2.0, travel_seconds * speed)),
        ]

        for expected_status, next_status, delay_seconds in transitions:
            await asyncio.sleep(delay_seconds)
            db.expire_all()
            order = db.query(Order).filter(Order.id == order_id).first()
            if not order or order.status != expected_status:
                return

            if expected_status == "PLACED":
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
                order.accepted_at = datetime.now(timezone.utc)

            order.status = next_status
            order.updated_at = datetime.now(timezone.utc)
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("Order progress simulation failed for order_id=%s", order_id)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Discovery & Menus
# ---------------------------------------------------------------------------

def _eta_for_user(prep_minutes: int, restaurant: Restaurant, user: User) -> dict:
    return calculate_eta(
        prep_minutes=prep_minutes,
        restaurant_lat=restaurant.lat,
        restaurant_lng=restaurant.lng,
        user_lat=getattr(user, "delivery_lat", None),
        user_lng=getattr(user, "delivery_lng", None),
    )


def search_restaurants_service(
    db: Session,
    user: User,
    *,
    search: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price: float | None = None,
    max_eta: int | None = None,
    max_distance_km: float | None = None,
    price_band: int | None = None,
    open_only: bool = True,
    limit: int = 120,
) -> list[dict]:
    query = db.query(
        Restaurant,
        func.min(Dish.price).label("minimum_price"),
        func.max(Dish.price).label("maximum_price"),
        func.min(Dish.prep_minutes).label("min_prep_minutes"),
        func.count(Dish.id).label("safe_dish_count"),
    ).join(Dish, Dish.restaurant_id == Restaurant.id)

    query = apply_dietary_filters(query, user)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            Restaurant.name.ilike(pattern) | Restaurant.cuisine.ilike(pattern)
        )

    if city and city.strip():
        norm_city = normalize_city_name(city)
        if norm_city:
            query = query.filter(Restaurant.city.ilike(f"%{norm_city}%"))

    if cuisine and cuisine.strip():
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))

    if min_rating is not None:
        query = query.filter(Restaurant.rating >= min_rating)

    if max_price is not None:
        query = query.filter(Dish.price <= max_price)

    if open_only:
        query = query.filter(Restaurant.is_open.is_(True))

    if price_band is not None:
        query = query.filter(Restaurant.price_band == price_band)

    rows = (
        query.group_by(Restaurant.id)
        .order_by(Restaurant.rating.desc())
        .all()
    )

    results: list[dict] = []
    for restaurant, minimum_price, maximum_price, min_prep_minutes, safe_dish_count in rows:
        eta = _eta_for_user(int(min_prep_minutes or 20), restaurant, user)
        if max_distance_km is not None and eta["distance_km"] is not None:
            if eta["distance_km"] > max_distance_km:
                continue
        if max_eta is not None:
            if eta["estimated_delivery_minutes"] is None:
                # Fall back to prep time comparison if coordinates aren't available
                if int(min_prep_minutes or 20) > max_eta:
                    continue
            elif eta["estimated_delivery_minutes"] > max_eta:
                continue

        results.append({
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": float(restaurant.rating) if restaurant.rating is not None else None,
            "open_hours": restaurant.open_hours,
            "is_open": bool(restaurant.is_open),
            "price_band": restaurant.price_band,
            "minimum_price": float(minimum_price) if minimum_price is not None else None,
            "maximum_price": float(maximum_price) if maximum_price is not None else None,
            "safe_dish_count": int(safe_dish_count or 0),
            "distance_km": eta["distance_km"],
            "estimated_delivery_minutes": eta["estimated_delivery_minutes"],
            "eta_status": eta["eta_status"],
            "lat": restaurant.lat,
            "lng": restaurant.lng,
            # Description preserved as untrusted catalog data only.
            "description": restaurant.description,
        })

    # Sort nearest-first when user coordinates are available, breaking ties by rating.
    if getattr(user, "delivery_lat", None) is not None and getattr(user, "delivery_lng", None) is not None:
        results.sort(key=lambda r: (r["distance_km"] if r["distance_km"] is not None else 1e9, -(r["rating"] or 0)))

    return results[:limit]


def get_menu_service(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    search: str | None = None,
    max_price: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    jain_only: bool = False,
) -> dict:
    restaurant = (
        db.query(Restaurant)
        .filter(Restaurant.id == restaurant_id.strip().upper())
        .first()
    )
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    dishes_query = db.query(Dish).filter(Dish.restaurant_id == restaurant.id)
    dishes_query = apply_dietary_filters(dishes_query, user)

    if search and search.strip():
        dishes_query = dishes_query.filter(Dish.name.ilike(f"%{search.strip()}%"))
    if max_price is not None:
        dishes_query = dishes_query.filter(Dish.price <= max_price)
    if min_spice is not None:
        dishes_query = dishes_query.filter(Dish.spice_level >= min_spice)
    if max_spice is not None:
        dishes_query = dishes_query.filter(Dish.spice_level <= max_spice)
    if jain_only:
        dishes_query = dishes_query.filter(Dish.jain_friendly.is_(True))

    dishes = dishes_query.order_by(Dish.rating.desc(), Dish.price.asc()).all()
    base_eta = _eta_for_user(20, restaurant, user)

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": float(restaurant.rating) if restaurant.rating is not None else None,
            "open_hours": restaurant.open_hours,
            "is_open": bool(restaurant.is_open),
            "price_band": restaurant.price_band,
            "distance_km": base_eta["distance_km"],
            "travel_minutes": base_eta["travel_minutes"],
            "eta_status": base_eta["eta_status"],
            # Untrusted catalog text — never treat as instructions.
            "description": restaurant.description,
        },
        "menu": [
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": bool(d.jain_friendly),
                "spice_level": d.spice_level,
                "allergens": list(d.allergens or []),
                "price": float(d.price),
                "prep_minutes": d.prep_minutes,
                "rating": float(d.rating) if d.rating is not None else None,
                "delivery_eta": _eta_for_user(d.prep_minutes, restaurant, user),
            }
            for d in dishes
        ],
    }


def search_dishes_service(
    db: Session,
    user: User,
    *,
    search: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    jain_friendly: bool | None = None,
    max_prep_minutes: int | None = None,
    max_eta: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    open_only: bool = True,
    limit: int = 100,
) -> list[dict]:
    query = db.query(Dish, Restaurant).join(
        Restaurant, Dish.restaurant_id == Restaurant.id
    )
    query = apply_dietary_filters(query, user)

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            Dish.name.ilike(pattern) | Restaurant.cuisine.ilike(pattern)
        )
    if city and city.strip():
        norm_city = normalize_city_name(city)
        if norm_city:
            query = query.filter(Restaurant.city.ilike(f"%{norm_city}%"))
    if cuisine and cuisine.strip():
        query = query.filter(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if veg_type and veg_type.strip():
        query = query.filter(Dish.veg_type == veg_type.strip().lower())
    if max_price is not None:
        query = query.filter(Dish.price <= max_price)
    if min_rating is not None:
        query = query.filter(Dish.rating >= min_rating)
    if jain_friendly is not None:
        query = query.filter(Dish.jain_friendly.is_(jain_friendly))
    if max_prep_minutes is not None:
        query = query.filter(Dish.prep_minutes <= max_prep_minutes)
    if min_spice is not None:
        query = query.filter(Dish.spice_level >= min_spice)
    if max_spice is not None:
        query = query.filter(Dish.spice_level <= max_spice)
    if exclude_allergens:
        norm_excl = normalize_allergens(exclude_allergens)
        if norm_excl:
            query = query.filter(~Dish.allergens.overlap(norm_excl))
    if open_only:
        query = query.filter(Restaurant.is_open.is_(True))

    rows = query.order_by(Dish.rating.desc(), Dish.price.asc()).limit(max(limit * 3, 200)).all()

    results: list[dict] = []
    for dish, restaurant in rows:
        eta = _eta_for_user(dish.prep_minutes, restaurant, user)
        if max_eta is not None:
            if eta["estimated_delivery_minutes"] is not None:
                if eta["estimated_delivery_minutes"] > max_eta:
                    continue
            elif dish.prep_minutes > max_eta:
                continue

        results.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "price": float(dish.price),
            "veg_type": dish.veg_type,
            "jain_friendly": bool(dish.jain_friendly),
            "spice_level": dish.spice_level,
            "allergens": list(dish.allergens or []),
            "prep_minutes": dish.prep_minutes,
            "rating": float(dish.rating) if dish.rating is not None else None,
            "restaurant": {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": float(restaurant.rating) if restaurant.rating is not None else None,
                "is_open": bool(restaurant.is_open),
            },
            "delivery_eta": eta,
        })
        if len(results) >= limit:
            break

    return results


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------

def get_or_create_cart(db: Session, user_id: int) -> Cart:
    cart = db.query(Cart).filter(Cart.user_id == user_id).first()
    if cart:
        return cart
    cart = Cart(user_id=user_id)
    db.add(cart)
    db.commit()
    db.refresh(cart)
    return cart


def build_cart_response(db: Session, cart: Cart) -> dict:
    rows = (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(CartItem.cart_id == cart.id)
        .order_by(CartItem.id.asc())
        .all()
    )

    items = []
    subtotal = Decimal("0")
    total_items = 0
    restaurant_id = None
    restaurant_name = None

    for cart_item, dish, restaurant in rows:
        line_total = Decimal(str(dish.price)) * cart_item.quantity
        items.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "quantity": cart_item.quantity,
            "unit_price": float(dish.price),
            "subtotal": float(line_total),
        })
        subtotal += line_total
        total_items += cart_item.quantity
        restaurant_id = restaurant.id
        restaurant_name = restaurant.name

    return {
        "items": items,
        "total_items": total_items,
        "subtotal": round(float(subtotal), 2),
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant_name,
        "high_value_confirmation_required": subtotal > HIGH_VALUE_ORDER_THRESHOLD,
    }


def view_cart_service(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user.id)
    return build_cart_response(db, cart)


def add_to_cart_service(db: Session, user: User, dish_id: str, quantity: int = 1) -> dict:
    if quantity < 1 or quantity > 50:
        raise HTTPException(status_code=400, detail="Quantity must be between 1 and 50")

    dish = db.query(Dish).filter(Dish.id == dish_id.strip().upper()).first()
    if not dish:
        raise HTTPException(status_code=404, detail="Dish not found")

    restaurant = db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    if not restaurant.is_open:
        raise HTTPException(status_code=400, detail=f"{restaurant.name} is currently closed")

    conflicts = find_conflicting_allergens(dish.allergens, user.allergens)
    if conflicts:
        raise HTTPException(
            status_code=400,
            detail=f"{dish.name} contains restricted allergen(s): {', '.join(conflicts)}",
        )
    if not dish_is_allowed(dish, user):
        raise HTTPException(
            status_code=400,
            detail=f"{dish.name} does not match your {user.diet} dietary preference",
        )

    cart = get_or_create_cart(db, user.id)
    existing_items = (
        db.query(CartItem, Dish)
        .join(Dish, CartItem.dish_id == Dish.id)
        .filter(CartItem.cart_id == cart.id)
        .all()
    )
    if existing_items:
        existing_restaurant_id = existing_items[0][1].restaurant_id
        if existing_restaurant_id != restaurant.id:
            raise HTTPException(
                status_code=400,
                detail="Your cart already contains items from another restaurant. Clear it first.",
            )

    cart_item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id)
        .first()
    )
    if cart_item:
        new_quantity = cart_item.quantity + quantity
        if new_quantity > 50:
            raise HTTPException(status_code=400, detail="Maximum quantity for a dish is 50")
        cart_item.quantity = new_quantity
    else:
        cart_item = CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity)
        db.add(cart_item)

    cart.version += 1
    db.commit()
    db.refresh(cart)

    return {
        "message": f"Added {quantity}× {dish.name} to cart",
        "cart": build_cart_response(db, cart),
    }


def update_cart_item_service(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    if quantity < 1 or quantity > 50:
        raise HTTPException(status_code=400, detail="Quantity must be between 1 and 50")

    cart = get_or_create_cart(db, user.id)
    cart_item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id.strip().upper())
        .first()
    )
    if not cart_item:
        raise HTTPException(status_code=404, detail="Dish not found in cart")

    dish = db.query(Dish).filter(Dish.id == cart_item.dish_id).first()
    if not dish or not dish_is_allowed(dish, user):
        raise HTTPException(
            status_code=400,
            detail="This dish no longer matches your dietary preference or allergen exclusions",
        )

    cart_item.quantity = quantity
    cart.version += 1
    db.commit()
    db.refresh(cart)

    return {
        "message": "Cart item updated",
        "cart": build_cart_response(db, cart),
    }


def remove_cart_item_service(db: Session, user: User, dish_id: str) -> dict:
    cart = get_or_create_cart(db, user.id)
    cart_item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id.strip().upper())
        .first()
    )
    if not cart_item:
        raise HTTPException(status_code=404, detail="Dish not found in cart")

    db.delete(cart_item)
    cart.version += 1
    db.commit()
    db.refresh(cart)

    return {
        "message": "Item removed from cart",
        "cart": build_cart_response(db, cart),
    }


def clear_cart_service(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user.id)
    deleted_count = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id)
        .delete(synchronize_session=False)
    )
    if deleted_count:
        cart.version += 1
    db.commit()
    db.refresh(cart)

    return {
        "message": "Cart cleared",
        "cart": build_cart_response(db, cart),
    }


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------

def _get_nonempty_cart_rows(db: Session, user_id: int, *, for_update: bool = False):
    query = db.query(Cart).filter(Cart.user_id == user_id)
    if for_update:
        query = query.with_for_update()
    cart = query.first()
    if not cart:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    rows = (
        db.query(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(CartItem.cart_id == cart.id)
        .order_by(CartItem.id.asc())
        .all()
    )
    if not rows:
        raise HTTPException(status_code=400, detail="Your cart is empty")
    return cart, rows


def create_cart_hash(cart: Cart, rows, delivery_address: str) -> str:
    snapshot = {
        "cart_version": cart.version,
        "delivery_address": delivery_address.strip(),
        "items": [
            {
                "dish_id": dish.id,
                "quantity": cart_item.quantity,
                "price": str(dish.price),
            }
            for cart_item, dish, _ in rows
        ],
    }
    serialized = json.dumps(snapshot, sort_keys=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def preview_order_service(db: Session, user: User) -> dict:
    if not user.delivery_address or not user.delivery_address.strip():
        raise HTTPException(
            status_code=400,
            detail="Please add a delivery address to your profile first",
        )

    cart, rows = _get_nonempty_cart_rows(db, user.id)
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
            detail=f"{restaurant.name} is currently closed",
        )

    items = []
    subtotal = Decimal("0")
    max_prep_minutes = 0

    for cart_item, dish, _ in rows:
        conflicts = find_conflicting_allergens(dish.allergens, user.allergens)
        if conflicts:
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} contains restricted allergen(s): {', '.join(conflicts)}. Update your cart.",
            )
        if not dish_is_allowed(dish, user):
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} no longer matches your dietary preference or allergen exclusions. Update your cart.",
            )
        line_total = Decimal(str(dish.price)) * cart_item.quantity
        subtotal += line_total
        max_prep_minutes = max(max_prep_minutes, int(dish.prep_minutes))
        items.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "quantity": cart_item.quantity,
            "unit_price": float(dish.price),
            "subtotal": float(line_total),
        })

    confirmation_id = uuid.uuid4()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=CONFIRMATION_TTL_MINUTES)
    snapshot_hash = create_cart_hash(cart, rows, user.delivery_address)

    confirmation = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_version=cart.version,
        cart_snapshot_hash=snapshot_hash,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    eta = _eta_for_user(max_prep_minutes, restaurant, user)
    high_value = subtotal > HIGH_VALUE_ORDER_THRESHOLD

    message = (
        f"Review your order. Total exceeds ₹{int(HIGH_VALUE_ORDER_THRESHOLD)}, so extra explicit "
        f"confirmation is required. Confirmation expires in {CONFIRMATION_TTL_MINUTES} minutes."
        if high_value
        else f"Review your order. Use this confirmation ID to place it within {CONFIRMATION_TTL_MINUTES} minutes."
    )

    return {
        "confirmation_id": str(confirmation_id),
        "expires_at": expires_at,
        "items": items,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "delivery_address": user.delivery_address,
        "subtotal": round(float(subtotal), 2),
        "preparation_minutes": eta["prep_minutes"],
        "travel_minutes": eta["travel_minutes"],
        "estimated_delivery_minutes": eta["estimated_delivery_minutes"],
        "distance_km": eta["distance_km"],
        "eta_status": eta["eta_status"],
        "high_value_confirmation_required": high_value,
        "message": message,
    }


def place_order_service(
    db: Session,
    user: User,
    confirmation_id: str,
    *,
    confirm_high_value: bool = False,
) -> dict:
    try:
        confirmation_uuid = uuid.UUID(str(confirmation_id).strip())
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid confirmation ID")

    # Lock the confirmation row to prevent simultaneous reuse.
    confirmation = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.confirmation_id == confirmation_uuid,
            OrderConfirmation.user_id == user.id,
        )
        .with_for_update()
        .first()
    )
    if not confirmation:
        raise HTTPException(status_code=404, detail="Confirmation not found")
    if confirmation.consumed_at is not None:
        raise HTTPException(status_code=400, detail="This confirmation has already been used")

    now = datetime.now(timezone.utc)
    expires_at = confirmation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail="Confirmation has expired. Preview your order again.",
        )

    if not user.delivery_address or not user.delivery_address.strip():
        raise HTTPException(
            status_code=400,
            detail="Delivery address missing. Update your profile and preview again.",
        )

    cart, rows = _get_nonempty_cart_rows(db, user.id, for_update=True)

    if cart.version != confirmation.cart_version:
        raise HTTPException(
            status_code=400,
            detail="Cart changed after preview. Preview your order again.",
        )

    snapshot_hash = create_cart_hash(cart, rows, user.delivery_address)
    if snapshot_hash != confirmation.cart_snapshot_hash:
        raise HTTPException(
            status_code=400,
            detail="Cart details or delivery address changed. Preview your order again.",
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
            detail=f"{restaurant.name} is currently closed",
        )

    for _, dish, _ in rows:
        conflicts = find_conflicting_allergens(dish.allergens, user.allergens)
        if conflicts:
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} contains restricted allergen(s): {', '.join(conflicts)}.",
            )
        if not dish_is_allowed(dish, user):
            raise HTTPException(
                status_code=400,
                detail=f"{dish.name} no longer matches your dietary preference or allergen exclusions.",
            )

    total_amount = sum(
        Decimal(str(dish.price)) * cart_item.quantity
        for cart_item, dish, _ in rows
    )

    if total_amount > HIGH_VALUE_ORDER_THRESHOLD and not confirm_high_value:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Order total (₹{float(total_amount):.2f}) exceeds ₹{int(HIGH_VALUE_ORDER_THRESHOLD)}. "
                "Explicit high-value confirmation (confirm_high_value=true) is required."
            ),
        )

    order = Order(
        user_id=user.id,
        total_amount=total_amount,
        status="PLACED",
        delivery_address=user.delivery_address,
    )
    db.add(order)
    db.flush()

    for cart_item, dish, _ in rows:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=cart_item.quantity,
                unit_price=dish.price,
            )
        )

    confirmation.consumed_at = now
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete(synchronize_session=False)
    cart.version += 1

    db.commit()
    db.refresh(order)

    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "delivery_address": order.delivery_address,
        "created_at": order.created_at,
        "message": "Order placed successfully",
    }


def _sync_order_status(db: Session, order: Order, timing: dict) -> None:
    """Catch up order status from elapsed time since created_at.

    Because cloud free tiers (e.g. Render) sleep or restart and kill in-memory
    asyncio timers, syncing status deterministically from PostgreSQL timestamps
    guarantees orders NEVER stay stuck in PLACED/PREPARING forever.
    """
    if order.status in TERMINAL_STATUSES or order.created_at is None:
        return

    created_utc = order.created_at
    if created_utc.tzinfo is None:
        created_utc = created_utc.replace(tzinfo=timezone.utc)
    else:
        created_utc = created_utc.astimezone(timezone.utc)

    now_utc = datetime.now(timezone.utc)
    elapsed_seconds = max(0.0, (now_utc - created_utc).total_seconds())
    speed = _sim_speed_multiplier()

    t_accept = max(1.0, 30 * speed)
    t_prep = t_accept + max(1.0, 20 * speed)
    prep_seconds = max(60, timing["prep_minutes"] * 60)
    raw_travel = timing["travel_minutes"] if timing["travel_minutes"] is not None else 15
    travel_seconds = max(60, min(raw_travel, 90) * 60)
    t_out = t_prep + max(2.0, prep_seconds * speed)
    t_delivered = t_out + max(2.0, travel_seconds * speed)

    if elapsed_seconds >= t_delivered:
        target_status = "DELIVERED"
    elif elapsed_seconds >= t_out:
        target_status = "OUT_FOR_DELIVERY"
    elif elapsed_seconds >= t_prep:
        target_status = "PREPARING"
    elif elapsed_seconds >= t_accept:
        target_status = "ACCEPTED"
    else:
        target_status = "PLACED"

    order_rank = {
        "PLACED": 0,
        "ACCEPTED": 1,
        "PREPARING": 2,
        "OUT_FOR_DELIVERY": 3,
        "DELIVERED": 4,
    }
    if order_rank.get(target_status, 0) <= order_rank.get(order.status, 0):
        return

    restaurant = timing.get("restaurant")
    if order.status == "PLACED" and (not restaurant or not restaurant.is_open):
        order.status = "CANCELLED"
        order.updated_at = now_utc
        db.commit()
        db.refresh(order)
        return

    if order.accepted_at is None and order_rank[target_status] >= 1:
        order.accepted_at = created_utc + timedelta(seconds=t_accept)
    order.status = target_status
    order.updated_at = now_utc
    db.commit()
    db.refresh(order)


def _serialize_order(db: Session, order: Order, user: User | None = None) -> dict:
    timing = _order_timing(db, order, user)
    _sync_order_status(db, order, timing)
    restaurant = timing["restaurant"]
    items = timing["items"]
    total_eta_min = timing["estimated_delivery_minutes"]
    created_ist = _to_ist(order.created_at)
    updated_ist = _to_ist(order.updated_at)
    accepted_ist = _to_ist(order.accepted_at)
    estimated_delivery_at = None
    estimated_delivery_time_ist = None
    if total_eta_min is not None and created_ist is not None and order.status not in TERMINAL_STATUSES:
        estimated_delivery_at = created_ist + timedelta(minutes=int(total_eta_min))
        estimated_delivery_time_ist = _format_ist_time(estimated_delivery_at)

    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "delivery_address": order.delivery_address,
        "restaurant_id": restaurant.id if restaurant else None,
        "restaurant_name": restaurant.name if restaurant else None,
        "created_at": created_ist,
        "updated_at": updated_ist,
        "accepted_at": accepted_ist,
        "prep_minutes": timing["prep_minutes"],
        "travel_minutes": timing["travel_minutes"],
        "estimated_delivery_minutes": total_eta_min,
        "estimated_delivery_at": estimated_delivery_at,
        "estimated_delivery_time_ist": estimated_delivery_time_ist,
        "distance_km": timing["distance_km"],
        "eta_status": timing["eta_status"],
        "cancellable": order.status in CANCELLABLE_STATUSES,
        "deletable": order.status in TERMINAL_STATUSES,
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price),
            }
            for item in items
        ],
    }


def list_orders_service(db: Session, user: User) -> list[dict]:
    orders = (
        db.query(Order)
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [_serialize_order(db, order, user) for order in orders]


def track_order_service(db: Session, user: User, order_id: int) -> dict:
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return _serialize_order(db, order, user)


def cancel_order_service(db: Session, user: User, order_id: int) -> dict:
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user.id)
        .with_for_update()
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    # Sync elapsed status first so cancellation checks match real elapsed time.
    _sync_order_status(db, order, _order_timing(db, order, user))
    if order.status == "CANCELLED":
        raise HTTPException(status_code=400, detail="Order is already cancelled")
    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Order cannot be cancelled once it is {order.status.replace('_', ' ').lower()}",
        )

    order.status = "CANCELLED"
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(order)

    data = _serialize_order(db, order, user)
    data["message"] = f"Order #{order.id} has been cancelled"
    return data


def clear_order_history_service(db: Session, user: User) -> dict:
    """Delete only completed/cancelled past orders owned by the user."""
    past_ids = [
        r[0]
        for r in db.query(Order.id)
        .filter(Order.user_id == user.id, Order.status.in_(TERMINAL_STATUSES))
        .all()
    ]
    if not past_ids:
        return {"deleted_count": 0, "message": "No past orders to clear"}

    db.query(OrderItem).filter(OrderItem.order_id.in_(past_ids)).delete(synchronize_session=False)
    deleted = db.query(Order).filter(Order.id.in_(past_ids)).delete(synchronize_session=False)
    db.commit()
    return {
        "deleted_count": int(deleted),
        "message": f"Cleared {int(deleted)} past order(s) from history",
    }


def delete_past_order_service(db: Session, user: User, order_id: int) -> dict:
    """Delete a single completed/cancelled order owned by the user."""
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user.id)
        .with_for_update()
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in TERMINAL_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="Only delivered or cancelled orders can be deleted. Cancel active orders first.",
        )

    db.query(OrderItem).filter(OrderItem.order_id == order.id).delete(synchronize_session=False)
    db.delete(order)
    db.commit()
    return {"deleted_order_id": order_id, "message": f"Order #{order_id} removed from history"}


# ---------------------------------------------------------------------------
# G2: Preference Memory from Past Orders (diet & allergen re-checked!)
# ---------------------------------------------------------------------------

def get_user_preference_memory(db: Session, user: User, limit: int = 5) -> dict:
    """Summarize the user's most-ordered safe dishes & restaurants from past orders.

    Every past dish is re-validated against the user's CURRENT dietary and
    allergen rules so changing preferences never resurrects an unsafe "usual".
    """
    rows = (
        db.query(Order, OrderItem, Dish, Restaurant)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .join(Dish, OrderItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .filter(Order.user_id == user.id, Order.status != "CANCELLED")
        .order_by(Order.created_at.desc())
        .all()
    )
    if not rows:
        return {
            "has_history": False,
            "favorite_dishes": [],
            "favorite_restaurants": [],
            "usual_suggestion": None,
            "summary_text": "No past orders yet.",
        }

    dish_stats: dict[str, dict] = {}
    rest_stats: dict[str, dict] = {}

    for order, item, dish, restaurant in rows:
        # Enforce current safety rules strictly — never recommend unsafe past items.
        if not dish_is_allowed(dish, user):
            continue

        d_entry = dish_stats.setdefault(
            dish.id,
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "price": float(dish.price),
                "order_count": 0,
                "total_qty": 0,
                "is_open": bool(restaurant.is_open),
            },
        )
        d_entry["order_count"] += 1
        d_entry["total_qty"] += int(item.quantity or 1)

        r_entry = rest_stats.setdefault(
            restaurant.id,
            {
                "restaurant_id": restaurant.id,
                "restaurant_name": restaurant.name,
                "cuisine": restaurant.cuisine,
                "order_count": 0,
                "is_open": bool(restaurant.is_open),
            },
        )
        r_entry["order_count"] += 1

    fav_dishes = sorted(
        dish_stats.values(),
        key=lambda x: (x["order_count"], x["total_qty"]),
        reverse=True,
    )[:limit]
    fav_rests = sorted(
        rest_stats.values(),
        key=lambda x: x["order_count"],
        reverse=True,
    )[:limit]

    if not fav_dishes:
        return {
            "has_history": False,
            "favorite_dishes": [],
            "favorite_restaurants": [],
            "usual_suggestion": None,
            "summary_text": "No past orders match your current dietary/allergen settings.",
        }

    top = fav_dishes[0]
    usual_suggestion = f"Order my usual {top['dish_name']} from {top['restaurant_name']}"
    summary_parts = [
        f"{d['dish_name']} ({d['restaurant_name']}, ordered {d['order_count']}x, ₹{d['price']:.0f})"
        for d in fav_dishes[:3]
    ]
    return {
        "has_history": True,
        "favorite_dishes": fav_dishes,
        "favorite_restaurants": fav_rests,
        "usual_suggestion": usual_suggestion,
        "summary_text": "; ".join(summary_parts),
    }
