import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from app.auth.security import SECRET_KEY
from app.database import engine
from app.models import Base
from app.mcp_server.server import build_streamable_http_app, mcp as mcp_server
from app.routes.auth import router as auth_router
from app.routes.cart import router as cart_router
from app.routes.dishes import router as dish_router
from app.routes.eval import router as eval_router
from app.routes.genie import router as genie_router
from app.routes.orders import router as orders_router
from app.routes.restaurants import router as restaurant_router

logger = logging.getLogger(__name__)

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
SESSION_SECRET = os.getenv("SESSION_SECRET_KEY", SECRET_KEY)
COOKIE_HTTPS = os.getenv("COOKIE_HTTPS", "false").lower() == "true"

# Build the authenticated stateless Streamable HTTP MCP ASGI app.
mcp_http_app = build_streamable_http_app(streamable_http_path="/")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure newly added tables (e.g. email_verification_otps) exist automatically.
    try:
        Base.metadata.create_all(bind=engine)
    except Exception:
        logger.warning("Could not auto-create database tables at startup; check DATABASE_URL.")
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    description="Backend API and Streamable HTTP MCP server for AI-powered food ordering",
    version="2.0.0",
    lifespan=lifespan,
)

# Normalize exact `/mcp` requests (no trailing slash) so Starlette's mount does
# not issue a 307 redirect that can break strict MCP HTTP clients.
@app.middleware("http")
async def mcp_path_normalizer(request, call_next):
    if request.scope.get("path") == "/mcp":
        request.scope["path"] = "/mcp/"
    return await call_next(request)


app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    same_site="lax",
    https_only=COOKIE_HTTPS,
)

allowed_origins = sorted({
    FRONTEND_URL.rstrip("/"),
    "http://localhost:5173",
    "http://127.0.0.1:5173",
})

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "message": "Welcome to Twiggy Genie API",
        "mcp_endpoint": "/mcp",
        "eval_token_endpoint": "/api/eval/token",
        "genie_provider": "groq",
    }


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {
            "status": "healthy",
            "database": "connected",
            "genie_provider": "groq",
            "groq_configured": bool(os.getenv("GROQ_API_KEY", "").strip()),
            "groq_model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            "mcp_endpoint": "/mcp",
        }
    except Exception:
        return {"status": "unhealthy", "database": "disconnected"}


app.include_router(auth_router)
app.include_router(eval_router)
app.include_router(dish_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(genie_router)
app.include_router(restaurant_router)

# Mount the authenticated Streamable HTTP MCP server at /mcp.
app.mount("/mcp", mcp_http_app)
