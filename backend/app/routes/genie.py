import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import User
from app.services.commerce import get_user_preference_memory
from app.services.genie import chat_with_genie, get_genie_recommendations, stream_genie_chat

router = APIRouter(prefix="/genie", tags=["Genie AI"])


class GenieRequest(BaseModel):
    craving: str = Field(default="", max_length=300)


class GenieHistoryItem(BaseModel):
    role: str
    content: str


class GenieState(BaseModel):
    dish_id: str | None = None
    quantity: int = Field(default=1, ge=1, le=50)
    stage: str = "draft"
    confirmation_id: str | None = None
    preview_subtotal: float | None = None
    high_value_required: bool = False
    high_value_confirmed: bool = False


class GenieChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    state: GenieState | None = None
    history: list[GenieHistoryItem] = Field(default_factory=list)


@router.get("/memory")
def memory(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return safe preference memory derived from the user's past orders (G2)."""
    return get_user_preference_memory(db, current_user)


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
    """Natural-language, Groq tool-calling ordering over Twiggy's MCP tools."""
    return chat_with_genie(
        db=db,
        user=current_user,
        message=payload.message,
        state=payload.state.model_dump() if payload.state else None,
        history=[h.model_dump() for h in payload.history],
    )


@router.post("/chat/stream")
def chat_stream(
    payload: GenieChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stream Groq Genie responses and live MCP tool execution traces via SSE."""
    state = payload.state.model_dump() if payload.state else None
    history = [h.model_dump() for h in payload.history]

    def event_stream():
        for event in stream_genie_chat(
            db=db,
            user=current_user,
            message=payload.message,
            state=state,
            history=history,
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
