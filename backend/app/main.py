import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from app.auth.security import SECRET_KEY
from app.database import engine
from app.routes.auth import router as auth_router
from app.routes.cart import router as cart_router
from app.routes.dishes import router as dish_router
from app.routes.orders import router as orders_router
from app.routes.genie import router as genie_router
from app.routes.restaurants import router as restaurant_router

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")
SESSION_SECRET = os.getenv("SESSION_SECRET_KEY", SECRET_KEY)
COOKIE_HTTPS = os.getenv("COOKIE_HTTPS", "false").lower() == "true"

app = FastAPI(
    title="Twiggy Genie API",
    description="Backend API for AI-powered food ordering",
    version="1.0.0",
)

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    same_site="lax",
    https_only=COOKIE_HTTPS,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL, "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "Welcome to Twiggy Genie API"}


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected"}
    except Exception:
        return {"status": "unhealthy", "database": "disconnected"}


app.include_router(auth_router)
app.include_router(dish_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(genie_router)
app.include_router(restaurant_router)
