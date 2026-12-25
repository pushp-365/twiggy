"""Per-user Bearer JWT authentication for the Twiggy Genie MCP server."""

import contextvars
import json
import os
from typing import Any

from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.auth.security import ALGORITHM, SECRET_KEY
from app.database import SessionLocal
from app.models import User

# Holds the authenticated Twiggy user ID for the active MCP HTTP request.
current_mcp_user_id: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "current_mcp_user_id",
    default=None,
)


def decode_twiggy_jwt(token: str) -> int:
    """Validate a Twiggy JWT and return its integer user ID."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError) as exc:
        raise PermissionError("Invalid or expired authentication token") from exc
    return user_id


def resolve_user_from_context(db: Session) -> User:
    """Resolve the active authenticated User for an MCP tool call.

    In Streamable HTTP mode, `BearerAuthASGIMiddleware` populates
    `current_mcp_user_id`. In standalone stdio mode, `TWIGGY_MCP_TOKEN` is
    validated directly.
    """
    user_id = current_mcp_user_id.get()
    if user_id is None:
        env_token = os.getenv("TWIGGY_MCP_TOKEN", "").strip()
        if not env_token:
            raise PermissionError(
                "Authentication required. Pass a valid Twiggy JWT as 'Authorization: Bearer <token>' "
                "or set TWIGGY_MCP_TOKEN for stdio mode."
            )
        user_id = decode_twiggy_jwt(env_token)

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise PermissionError("Authenticated user no longer exists")
    return user


def get_mcp_db() -> Session:
    return SessionLocal()


async def _send_json_error(send, status_code: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode("utf-8")
    headers = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    if status_code == 401:
        headers.append((b"www-authenticate", b'Bearer realm="twiggy-mcp"'))
    await send({"type": "http.response.start", "status": status_code, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class BearerAuthASGIMiddleware:
    """ASGI middleware protecting the Streamable HTTP /mcp endpoint."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Allow CORS preflight requests through cleanly.
        if scope.get("method") == "OPTIONS":
            await send({
                "type": "http.response.start",
                "status": 204,
                "headers": [
                    (b"access-control-allow-origin", b"*"),
                    (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
                    (b"access-control-allow-headers", b"Authorization, Content-Type, Mcp-Session-Id, MCP-Protocol-Version"),
                ],
            })
            await send({"type": "http.response.body", "body": b""})
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_header = headers.get(b"authorization", b"").decode("latin-1").strip()
        if not auth_header.lower().startswith("bearer "):
            await _send_json_error(send, 401, "Missing Bearer token in Authorization header")
            return

        token = auth_header[7:].strip()
        if not token:
            await _send_json_error(send, 401, "Empty Bearer token")
            return

        try:
            user_id = decode_twiggy_jwt(token)
        except PermissionError as exc:
            await _send_json_error(send, 401, str(exc))
            return

        db = SessionLocal()
        try:
            exists = db.query(User.id).filter(User.id == user_id).first()
            if not exists:
                await _send_json_error(send, 401, "Authenticated user not found")
                return
        finally:
            db.close()

        ctx_token = current_mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_mcp_user_id.reset(ctx_token)
