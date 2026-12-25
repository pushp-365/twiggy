from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.services.commerce import search_dishes_service

router = APIRouter(prefix="/dishes", tags=["Dishes"])


@router.get("/search")
def search_dishes(
    search: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    max_price: float | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    jain_friendly: bool | None = None,
    max_prep_minutes: int | None = Query(default=None, gt=0),
    max_eta: int | None = Query(default=None, gt=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    exclude_allergens: list[str] | None = Query(default=None),
    open_only: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return search_dishes_service(
        db,
        current_user,
        search=search,
        city=city,
        cuisine=cuisine,
        veg_type=veg_type,
        max_price=max_price,
        min_rating=min_rating,
        jain_friendly=jain_friendly,
        max_prep_minutes=max_prep_minutes,
        max_eta=max_eta,
        min_spice=min_spice,
        max_spice=max_spice,
        exclude_allergens=exclude_allergens,
        open_only=open_only,
    )
