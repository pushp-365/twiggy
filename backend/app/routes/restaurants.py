from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.services.commerce import get_menu_service, search_restaurants_service

router = APIRouter(prefix="/restaurants", tags=["Restaurants"])


@router.get("")
def get_restaurants(
    search: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: float | None = Query(default=None, gt=0),
    max_eta: int | None = Query(default=None, gt=0),
    max_distance_km: float | None = Query(default=None, gt=0),
    is_open: bool = True,
    price_band: int | None = Query(default=None, ge=1, le=4),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return search_restaurants_service(
        db,
        current_user,
        search=search,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        max_price=max_price,
        max_eta=max_eta,
        max_distance_km=max_distance_km,
        price_band=price_band,
        open_only=is_open,
    )


@router.get("/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    search: str | None = None,
    max_price: float | None = Query(default=None, gt=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    jain_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_menu_service(
        db,
        current_user,
        restaurant_id,
        search=search,
        max_price=max_price,
        min_spice=min_spice,
        max_spice=max_spice,
        jain_only=jain_only,
    )
