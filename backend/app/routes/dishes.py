
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.services.eta import calculate_eta
from app.database import get_db
from app.models import Dish, Restaurant, User
from app.auth.dependencies import get_current_user
from app.services.diet import apply_dietary_filters

router = APIRouter(
    prefix="/dishes",
    tags=["Dishes"]
)


@router.get("/search")
def search_dishes(
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    max_price: float | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    jain_friendly: bool | None = None,
    max_prep_minutes: int | None = Query(default=None, gt=0),
    exclude_allergens: list[str] | None = Query(default=None),
    open_only: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = (
        db.query(Dish, Restaurant)
        .join(
            Restaurant,
            Dish.restaurant_id == Restaurant.id
        )
    )
    query = apply_dietary_filters(query, current_user)

    if city:
        query = query.filter(
            Restaurant.city.ilike(city)
        )

    if cuisine:
        query = query.filter(
            Restaurant.cuisine.ilike(f"%{cuisine}%")
        )

    if veg_type:
        query = query.filter(
            Dish.veg_type == veg_type.lower()
        )

    if max_price is not None:
        query = query.filter(
            Dish.price <= max_price
        )

    if min_rating is not None:
        query = query.filter(
            Dish.rating >= min_rating
        )

    if jain_friendly is not None:
        query = query.filter(
            Dish.jain_friendly == jain_friendly
        )

    if max_prep_minutes is not None:
        query = query.filter(
            Dish.prep_minutes <= max_prep_minutes
        )

    if exclude_allergens:
        for allergen in exclude_allergens:
            query = query.filter(
                ~Dish.allergens.any(allergen.lower())
            )

    if open_only:
        query = query.filter(
            Restaurant.is_open.is_(True)
        )

    results = query.order_by(
        Dish.rating.desc()
    ).limit(100).all()

    return [
        {
            "dish_id": dish.id,
            "dish_name": dish.name,
            "price": float(dish.price),
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "allergens": dish.allergens,
            "prep_minutes": dish.prep_minutes,
            "rating": float(dish.rating) if dish.rating is not None else None,
            "restaurant": {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "cuisine": restaurant.cuisine,
                "rating": float(restaurant.rating) if restaurant.rating is not None else None,
                "is_open": restaurant.is_open
            },
            "delivery_eta": calculate_eta(
                        dish.prep_minutes,
                        restaurant.id
                    )
        }
        for dish, restaurant in results
    ]
