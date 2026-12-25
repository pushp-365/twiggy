
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import Cart, CartItem, Dish, Restaurant, User
from app.schemas.cart import AddToCartRequest, UpdateCartRequest
from app.auth.dependencies import get_current_user
from app.services.diet import dish_is_allowed

router = APIRouter(prefix="/cart", tags=["Cart"])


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
        .all()
    )

    items = []
    subtotal = 0
    total_items = 0
    restaurant_id = None
    restaurant_name = None

    for cart_item, dish, restaurant in rows:
        line_total = float(dish.price) * cart_item.quantity

        items.append({
            "dish_id": dish.id,
            "dish_name": dish.name,
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "quantity": cart_item.quantity,
            "unit_price": float(dish.price),
            "subtotal": line_total
        })

        subtotal += line_total
        total_items += cart_item.quantity
        restaurant_id = restaurant.id
        restaurant_name = restaurant.name

    return {
        "items": items,
        "total_items": total_items,
        "subtotal": round(subtotal, 2),
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant_name
    }


@router.get("/")
def view_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    cart = get_or_create_cart(db, current_user.id)
    return build_cart_response(db, cart)


@router.post("/add")
def add_to_cart(
    request: AddToCartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    dish = db.query(Dish).filter(Dish.id == request.dish_id).first()

    if not dish:
        raise HTTPException(status_code=404, detail="Dish not found")

    restaurant = (
        db.query(Restaurant)
        .filter(Restaurant.id == dish.restaurant_id)
        .first()
    )

    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    if not restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed"
        )

    if not dish_is_allowed(dish, current_user):
        raise HTTPException(
            status_code=400,
            detail="This dish does not match your dietary preference or allergen exclusions",
        )

    cart = get_or_create_cart(db, current_user.id)

    existing_items = (
        db.query(CartItem, Dish)
        .join(Dish, CartItem.dish_id == Dish.id)
        .filter(CartItem.cart_id == cart.id)
        .all()
    )

    # One restaurant per cart.
    if existing_items:
        existing_restaurant_id = existing_items[0][1].restaurant_id

        if existing_restaurant_id != restaurant.id:
            raise HTTPException(
                status_code=400,
                detail="Your cart already contains items from another restaurant. Clear it first."
            )

    cart_item = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish.id
        )
        .first()
    )

    if cart_item:
        new_quantity = cart_item.quantity + request.quantity

        if new_quantity > 50:
            raise HTTPException(
                status_code=400,
                detail="Maximum quantity for a dish is 50"
            )

        cart_item.quantity = new_quantity
    else:
        cart_item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=request.quantity
        )
        db.add(cart_item)

    cart.version += 1

    db.commit()
    db.refresh(cart)

    return {
        "message": "Item added to cart",
        "cart": build_cart_response(db, cart)
    }


@router.patch("/update/{dish_id}")
def update_cart_item(
    dish_id: str,
    request: UpdateCartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    cart = get_or_create_cart(db, current_user.id)

    cart_item = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish_id
        )
        .first()
    )

    if not cart_item:
        raise HTTPException(
            status_code=404,
            detail="Dish not found in cart"
        )

    cart_item.quantity = request.quantity
    cart.version += 1

    db.commit()
    db.refresh(cart)

    return {
        "message": "Cart item updated",
        "cart": build_cart_response(db, cart)
    }


@router.delete("/remove/{dish_id}")
def remove_cart_item(
    dish_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    cart = get_or_create_cart(db, current_user.id)

    cart_item = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish_id
        )
        .first()
    )

    if not cart_item:
        raise HTTPException(
            status_code=404,
            detail="Dish not found in cart"
        )

    db.delete(cart_item)
    cart.version += 1

    db.commit()
    db.refresh(cart)

    return {
        "message": "Item removed from cart",
        "cart": build_cart_response(db, cart)
    }


@router.delete("/clear")
def clear_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    cart = get_or_create_cart(db, current_user.id)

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
        "cart": build_cart_response(db, cart)
    }
