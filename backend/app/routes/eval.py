import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.security import create_access_token
from app.database import get_db
from app.models import User
from app.schemas.user import EvalTokenRequest, EvalTokenResponse
from app.services.diet import normalize_allergens
from app.services.eta import city_center_coords

router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


@router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
):
    """Create a fresh evaluation user and return exactly {"token": "<JWT>"}."""
    unique_suffix = uuid.uuid4().hex[:12]
    city = payload.city.strip()

    lat = payload.delivery_lat
    lng = payload.delivery_lng
    if lat is None or lng is None:
        default_lat, default_lng = city_center_coords(city)
        lat = default_lat if lat is None else lat
        lng = default_lng if lng is None else lng

    user = User(
        name=f"Eval User {unique_suffix[:6]}",
        email=f"eval-{unique_suffix}@twiggy.example",
        password_hash=None,
        city=city,
        diet=payload.diet,
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.budget,
        delivery_address=payload.delivery_address or f"Evaluation Address, {city}",
        delivery_lat=lat,
        delivery_lng=lng,
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return {"token": token}
