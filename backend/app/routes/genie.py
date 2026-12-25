from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.services.genie import chat_with_genie, get_genie_recommendations

router = APIRouter(prefix="/genie", tags=["Genie AI"])


class GenieRequest(BaseModel):
    craving: str = Field(default="", max_length=300)


class GenieState(BaseModel):
    dish_id: str | None = None
    quantity: int = Field(default=1, ge=1, le=50)
    stage: str = "draft"
    confirmation_id: str | None = None


class GenieChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    state: GenieState | None = None


@router.post("/recommendations")
def recommend(
    payload: GenieRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_genie_recommendations(db, current_user, payload.craving)


@router.post("/chat")
def chat(
    payload: GenieChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Natural-language, confirmation-gated ordering over the same commerce APIs."""
    return chat_with_genie(
        db=db,
        user=current_user,
        message=payload.message,
        state=payload.state.model_dump() if payload.state else None,
    )
