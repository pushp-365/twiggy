
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Restaurant, Dish, User
from app.auth.dependencies import get_current_user
from app.services.diet import apply_dietary_filters
from app.services.eta import calculate_eta

router = APIRouter(
    prefix="/restaurants",
    tags=["Restaurants"]
)


@router.get("")
def get_restaurants(
    search: str | None = None,
    city: str = None,
    cuisine: str = None,
    min_rating: float = None,
    is_open: bool = True,
    price_band: int | None = Query(default=None, ge=1, le=4),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(
        Restaurant,
        func.min(Dish.price).label("minimum_price"),
        func.max(Dish.price).label("maximum_price"),
    ).join(Dish)
    query = apply_dietary_filters(query, current_user)

    if search:
        query = query.filter(Restaurant.name.ilike(f"%{search.strip()}%"))

    if city:
        query = query.filter(
            Restaurant.city.ilike(f"%{city}%")
        )

    if cuisine:
        query = query.filter(
            Restaurant.cuisine.ilike(f"%{cuisine}%")
        )

    if min_rating is not None:
        query = query.filter(
            Restaurant.rating >= min_rating
        )

    # Discovery intentionally contains only restaurants able to accept an order.
    # The argument is retained for compatibility, but discovery never exposes closed restaurants.
    query = query.filter(Restaurant.is_open.is_(True))

    if price_band is not None:
        query = query.filter(Restaurant.price_band == price_band)

    restaurants = query.group_by(Restaurant.id).order_by(
        Restaurant.rating.desc()
    ).all()

    return [
        {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": float(restaurant.rating) if restaurant.rating is not None else None,
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
            "minimum_price": float(minimum_price),
            "maximum_price": float(maximum_price),
            "estimated_delivery_minutes": calculate_eta(20, restaurant.id)["estimated_delivery_minutes"],
        }
        for restaurant, minimum_price, maximum_price in restaurants
    ]


@router.get("/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).first()

    if not restaurant:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    dishes_query = db.query(Dish).filter(Dish.restaurant_id == restaurant_id)
    dishes = apply_dietary_filters(dishes_query, current_user).all()

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "is_open": restaurant.is_open
        },
        "menu": [
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens,
                "price": float(d.price),
                "prep_minutes": d.prep_minutes,
                "rating": float(d.rating) if d.rating is not None else None
            }
            for d in dishes
        ]
    }
