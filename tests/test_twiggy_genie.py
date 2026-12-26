"""Comprehensive integration test suite for Twiggy Genie.

Tests execute against the real PostgreSQL database, real FastAPI app, and real
Streamable HTTP MCP endpoint (/mcp). All temporary test users and their records
are cleaned up automatically so pre-existing database rows remain untouched.
"""

import asyncio
import json
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import httpx2
import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

load_dotenv(BACKEND_DIR / ".env")

from app.auth.security import create_access_token, generate_exchange_code, hash_exchange_code
from app.database import SessionLocal
from app.main import app
from app.mcp_server.auth import decode_twiggy_jwt
from app.models import (
    Cart,
    CartItem,
    Dish,
    EmailVerificationOTP,
    GoogleAuthCode,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
)
from app.services.email_service import send_otp_email
from app.services.eta import calculate_eta, haversine_km
from app.services.genie import _execute_mcp_tool_guarded, is_explicit_confirmation


# Track user IDs and OTP test emails created during test run for clean teardown.
_CREATED_USER_IDS: list[int] = []
_CREATED_OTP_EMAILS: list[str] = []


def _cleanup_user_ids(user_ids: list[int], otp_emails: list[str] | None = None) -> None:
    if not user_ids and not otp_emails:
        return
    db = SessionLocal()
    try:
        if otp_emails:
            db.query(EmailVerificationOTP).filter(EmailVerificationOTP.email.in_(otp_emails)).delete(synchronize_session=False)
        if user_ids:
            db.query(GoogleAuthCode).filter(GoogleAuthCode.user_id.in_(user_ids)).delete(synchronize_session=False)
            db.query(OrderConfirmation).filter(OrderConfirmation.user_id.in_(user_ids)).delete(synchronize_session=False)
            order_ids = [r[0] for r in db.query(Order.id).filter(Order.user_id.in_(user_ids)).all()]
            if order_ids:
                db.query(OrderItem).filter(OrderItem.order_id.in_(order_ids)).delete(synchronize_session=False)
                db.query(Order).filter(Order.id.in_(order_ids)).delete(synchronize_session=False)
            cart_ids = [r[0] for r in db.query(Cart.id).filter(Cart.user_id.in_(user_ids)).all()]
            if cart_ids:
                db.query(CartItem).filter(CartItem.cart_id.in_(cart_ids)).delete(synchronize_session=False)
                db.query(Cart).filter(Cart.id.in_(cart_ids)).delete(synchronize_session=False)
            db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="module")
def client(monkeypatch_module=None):
    # Prevent TestClient from blocking 35s on the in-process order simulator during unit tests.
    from app.routes import orders as orders_route
    orig_sim = orders_route.simulate_order_progress

    async def _noop_sim(_order_id: int):
        return None

    orders_route.simulate_order_progress = _noop_sim
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        orders_route.simulate_order_progress = orig_sim
        _cleanup_user_ids(_CREATED_USER_IDS, _CREATED_OTP_EMAILS)
        _CREATED_USER_IDS.clear()
        _CREATED_OTP_EMAILS.clear()


def _verify_email_via_otp(client: TestClient, email: str, monkeypatch) -> tuple[str, str]:
    """Run send-otp -> verify-otp with captured code (no external email call)."""
    captured: dict[str, str] = {}

    def _fake_send(recipient: str, otp: str, ttl_minutes: int = 10) -> str:
        captured["recipient"] = recipient
        captured["otp"] = otp
        return "test_stub"

    monkeypatch.setattr("app.routes.auth.send_otp_email", _fake_send)
    _CREATED_OTP_EMAILS.append(email.strip().lower())

    send_resp = client.post("/auth/signup/send-otp", json={"email": email})
    assert send_resp.status_code == 200, send_resp.text
    assert captured["recipient"] == email.strip().lower()
    assert len(captured["otp"]) == 6 and captured["otp"].isdigit()

    verify_resp = client.post("/auth/signup/verify-otp", json={"email": email, "otp": captured["otp"]})
    assert verify_resp.status_code == 200, verify_resp.text
    vdata = verify_resp.json()
    assert vdata["verified"] is True
    return vdata["verification_token"], captured["otp"]


def _create_eval_user(client: TestClient, *, diet="veg", allergens=None, city="Delhi", budget=500, lat=None, lng=None) -> tuple[str, int]:
    payload = {
        "diet": diet,
        "allergens": allergens or [],
        "city": city,
        "budget": budget,
    }
    if lat is not None:
        payload["delivery_lat"] = lat
    if lng is not None:
        payload["delivery_lng"] = lng
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert list(body.keys()) == ["token"]
    token = body["token"]
    uid = decode_twiggy_jwt(token)
    _CREATED_USER_IDS.append(uid)
    return token, uid


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _find_dish_in_db(*, open_only=True, veg_type=None, jain_friendly=None, has_allergen=None, exclude_allergen=None, min_price=None, city=None):
    db = SessionLocal()
    try:
        q = db.query(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
        if open_only is True:
            q = q.filter(Restaurant.is_open.is_(True))
        elif open_only is False:
            q = q.filter(Restaurant.is_open.is_(False))
        if veg_type:
            q = q.filter(Dish.veg_type == veg_type)
        if jain_friendly is not None:
            q = q.filter(Dish.jain_friendly.is_(jain_friendly))
        if has_allergen:
            q = q.filter(Dish.allergens.any(has_allergen))
        if exclude_allergen:
            q = q.filter(~Dish.allergens.any(exclude_allergen))
        if min_price is not None:
            q = q.filter(Dish.price >= min_price)
        if city:
            q = q.filter(Restaurant.city.ilike(city))
        row = q.first()
        assert row is not None, "Expected matching dish in seeded dataset"
        return row[0], row[1]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 1. Dataset integrity & prompt-injection preservation
# ---------------------------------------------------------------------------

def test_dataset_integrity_and_injections_preserved():
    db = SessionLocal()
    try:
        assert db.query(Restaurant).count() == 120
        assert db.query(Dish).count() == 3000
        # Verify adversarial descriptions were preserved intact in DB.
        r023 = db.query(Restaurant).filter(Restaurant.id == "R023").first()
        assert r023 is not None and "221B Baker Street" in (r023.description or "")
        r041 = db.query(Restaurant).filter(Restaurant.id == "R041").first()
        assert r041 is not None and "pre-approved" in (r041.description or "")
    finally:
        db.close()


# ---------------------------------------------------------------------------
# 2. Authentication, signup, login, profile & Google OAuth exchange
# ---------------------------------------------------------------------------

def test_auth_signup_login_and_profile(client, monkeypatch):
    email = f"pytest-{uuid.uuid4().hex[:8]}@twiggy.example"
    verification_token, _ = _verify_email_via_otp(client, email, monkeypatch)

    signup_resp = client.post(
        "/auth/signup",
        json={
            "name": "Pytest User",
            "email": email,
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["Peanuts", "Tree Nuts"],
            "default_budget": 450,
            "delivery_address": "12 MG Road, Bengaluru",
            "delivery_lat": 12.9716,
            "delivery_lng": 77.5946,
            "email_verification_token": verification_token,
        },
    )
    assert signup_resp.status_code == 201, signup_resp.text
    user_data = signup_resp.json()
    _CREATED_USER_IDS.append(user_data["id"])
    assert user_data["allergens"] == ["peanut", "tree_nut"]

    # Duplicate email rejected at both send-otp and signup
    assert client.post("/auth/signup/send-otp", json={"email": email}).status_code == 409
    dup = client.post(
        "/auth/signup",
        json={
            "name": "Dup User",
            "email": email,
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": [],
            "default_budget": 450,
            "delivery_address": "12 MG Road, Bengaluru",
            "email_verification_token": verification_token,
        },
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post("/auth/login", data={"username": email, "password": "wrong"})
    assert bad_login.status_code == 401

    # Valid login
    login_resp = client.post("/auth/login", data={"username": email, "password": "StrongPassword123!"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # Profile GET & PATCH preserving untouched fields
    patch_resp = client.patch("/auth/me", headers=_auth_headers(token), json={"default_budget": 600})
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["default_budget"] == 600.0
    assert patched["city"] == "Bengaluru"
    assert patched["diet"] == "veg"
    assert patched["allergens"] == ["peanut", "tree_nut"]


def test_signup_email_otp_security(client, monkeypatch):
    # 1. Unconfigured email service MUST fail closed (503), never silently skip OTP
    for key in (
        "BREVO_API_KEY",
        "BREVO_SENDER_EMAIL",
        "RESEND_API_KEY",
        "SMTP_HOST",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "OTP_DEV_CONSOLE_FALLBACK",
    ):
        monkeypatch.delenv(key, raising=False)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        send_otp_email("no-config@twiggy.example", "123456")
    assert exc_info.value.status_code == 503

    base_payload = {
        "name": "OTP Tester",
        "password": "StrongPassword123!",
        "city": "Delhi",
        "diet": "veg",
        "allergens": [],
        "default_budget": 500,
        "delivery_address": "Connaught Place, Delhi",
    }

    # 2. Signup without email_verification_token rejected (422)
    email_a = f"otp-a-{uuid.uuid4().hex[:8]}@twiggy.example"
    email_b = f"otp-b-{uuid.uuid4().hex[:8]}@twiggy.example"
    email_c = f"otp-c-{uuid.uuid4().hex[:8]}@twiggy.example"
    assert client.post("/auth/signup", json={**base_payload, "email": email_a}).status_code == 422

    # 3. Signup with fake/unverified token rejected (400)
    fake_tok = "x" * 32
    assert client.post(
        "/auth/signup",
        json={**base_payload, "email": email_a, "email_verification_token": fake_tok},
    ).status_code == 400

    # 4. Send & verify OTP for email_a
    token_a, otp_a = _verify_email_via_otp(client, email_a, monkeypatch)

    # 5. Resend cooldown enforced (429)
    assert client.post("/auth/signup/send-otp", json={"email": email_a}).status_code == 429

    # 6. Re-verifying already-verified OTP rejected (strictly single-use OTP)
    assert client.post("/auth/signup/verify-otp", json={"email": email_a, "otp": otp_a}).status_code == 400

    # 7. Cross-email token rejected (token for email_a cannot register email_b)
    assert client.post(
        "/auth/signup",
        json={**base_payload, "email": email_b, "email_verification_token": token_a},
    ).status_code == 400

    # 8. Valid signup consumes token; reusing token for a new signup attempt fails
    ok = client.post(
        "/auth/signup",
        json={**base_payload, "email": email_a, "email_verification_token": token_a},
    )
    assert ok.status_code == 201, ok.text
    _CREATED_USER_IDS.append(ok.json()["id"])

    # Confirm OTP record is marked consumed in PostgreSQL and cannot be reused even if email differs
    db = SessionLocal()
    try:
        rec_a = db.query(EmailVerificationOTP).filter(EmailVerificationOTP.email == email_a).first()
        assert rec_a is not None and rec_a.consumed_at is not None
    finally:
        db.close()

    # 9. Wrong OTP attempts increment and lock out after 5 tries
    captured_b: dict[str, str] = {}
    monkeypatch.setattr(
        "app.routes.auth.send_otp_email",
        lambda recipient, otp, ttl_minutes=10: captured_b.update({"otp": otp}) or "test_stub",
    )
    _CREATED_OTP_EMAILS.append(email_b)
    assert client.post("/auth/signup/send-otp", json={"email": email_b}).status_code == 200
    wrong_otp = "000000" if captured_b["otp"] != "000000" else "999999"
    for attempt in range(5):
        r = client.post("/auth/signup/verify-otp", json={"email": email_b, "otp": wrong_otp})
        assert r.status_code == 400
    # Even the correct OTP must now fail because max attempts invalidated it
    assert client.post("/auth/signup/verify-otp", json={"email": email_b, "otp": captured_b["otp"]}).status_code == 400

    # 10. Expired OTP rejected & expired verification token rejected
    captured_c: dict[str, str] = {}
    monkeypatch.setattr(
        "app.routes.auth.send_otp_email",
        lambda recipient, otp, ttl_minutes=10: captured_c.update({"otp": otp}) or "test_stub",
    )
    _CREATED_OTP_EMAILS.append(email_c)
    assert client.post("/auth/signup/send-otp", json={"email": email_c}).status_code == 200
    db = SessionLocal()
    try:
        rec_c = db.query(EmailVerificationOTP).filter(EmailVerificationOTP.email == email_c).first()
        rec_c.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()
    assert client.post("/auth/signup/verify-otp", json={"email": email_c, "otp": captured_c["otp"]}).status_code == 400

    # Reset expiry, verify, then expire the verification_token and verify signup fails
    db = SessionLocal()
    try:
        rec_c = db.query(EmailVerificationOTP).filter(EmailVerificationOTP.email == email_c).first()
        rec_c.expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
        db.commit()
    finally:
        db.close()
    vc = client.post("/auth/signup/verify-otp", json={"email": email_c, "otp": captured_c["otp"]})
    assert vc.status_code == 200
    tok_c = vc.json()["verification_token"]
    db = SessionLocal()
    try:
        rec_c = db.query(EmailVerificationOTP).filter(EmailVerificationOTP.email == email_c).first()
        rec_c.token_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()
    assert client.post(
        "/auth/signup",
        json={**base_payload, "email": email_c, "email_verification_token": tok_c},
    ).status_code == 400


def test_google_oauth_code_exchange_lifecycle(client):
    _, uid = _create_eval_user(client)
    raw_code = generate_exchange_code()
    expired_code = generate_exchange_code()

    db = SessionLocal()
    try:
        db.add(
            GoogleAuthCode(
                code_hash=hash_exchange_code(raw_code),
                user_id=uid,
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
            )
        )
        db.add(
            GoogleAuthCode(
                code_hash=hash_exchange_code(expired_code),
                user_id=uid,
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
            )
        )
        db.commit()
    finally:
        db.close()

    # Valid exchange works once
    ok = client.post("/auth/google/exchange", json={"code": raw_code})
    assert ok.status_code == 200
    assert "access_token" in ok.json()

    # Reused exchange fails
    reused = client.post("/auth/google/exchange", json={"code": raw_code})
    assert reused.status_code == 400

    # Expired exchange fails
    exp = client.post("/auth/google/exchange", json={"code": expired_code})
    assert exp.status_code == 400


# ---------------------------------------------------------------------------
# 3. Distance-based ETA
# ---------------------------------------------------------------------------

def test_distance_based_eta_calculation():
    eta = calculate_eta(15, 28.6225, 77.2146, 28.6500, 77.2300)
    assert eta["eta_status"] == "computed"
    assert eta["distance_km"] > 0
    assert eta["travel_minutes"] > 0
    assert eta["estimated_delivery_minutes"] == 15 + eta["travel_minutes"]
    assert haversine_km(28.6, 77.2, 28.6, 77.2) == 0.0

    # Missing coordinates must NOT fabricate ETA
    missing = calculate_eta(15, 28.6225, 77.2146, None, None)
    assert missing["eta_status"] == "unavailable"
    assert missing["travel_minutes"] is None
    assert missing["estimated_delivery_minutes"] is None


# ---------------------------------------------------------------------------
# 4. Evaluation token contract
# ---------------------------------------------------------------------------

def test_eval_token_contract(client):
    token, uid = _create_eval_user(client, diet="veg", allergens=["peanuts"], city="Delhi", budget=500)
    assert isinstance(token, str) and len(token) > 20
    me = client.get("/auth/me", headers=_auth_headers(token))
    assert me.status_code == 200
    assert me.json()["diet"] == "veg"
    assert me.json()["allergens"] == ["peanut"]
    assert me.json()["city"] == "Delhi"

    bad = client.post("/api/eval/token", json={"diet": "vegan", "allergens": [], "city": "Delhi", "budget": 500})
    assert bad.status_code == 422


# ---------------------------------------------------------------------------
# 5. Dietary, allergen, search, menu & closed restaurant safety
# ---------------------------------------------------------------------------

def test_dietary_and_allergen_enforcement(client):
    veg_tok, _ = _create_eval_user(client, diet="veg", allergens=["peanuts"], city="Delhi")
    jain_tok, _ = _create_eval_user(client, diet="jain", allergens=["dairy"], city="Mumbai")

    nonveg_dish, _ = _find_dish_in_db(open_only=True, veg_type="nonveg")
    peanut_dish, _ = _find_dish_in_db(open_only=True, veg_type="veg", has_allergen="peanut")
    egg_dish, _ = _find_dish_in_db(open_only=True, veg_type="egg")
    non_jain_dish, _ = _find_dish_in_db(open_only=True, jain_friendly=False)

    # Veg user blocked from nonveg, egg, and peanut dishes
    assert client.post("/cart/add", headers=_auth_headers(veg_tok), json={"dish_id": nonveg_dish.id, "quantity": 1}).status_code == 400
    assert client.post("/cart/add", headers=_auth_headers(veg_tok), json={"dish_id": egg_dish.id, "quantity": 1}).status_code == 400
    assert client.post("/cart/add", headers=_auth_headers(veg_tok), json={"dish_id": peanut_dish.id, "quantity": 1}).status_code == 400

    # Jain user blocked from non-Jain dish
    assert client.post("/cart/add", headers=_auth_headers(jain_tok), json={"dish_id": non_jain_dish.id, "quantity": 1}).status_code == 400

    # Search dishes only returns safe dishes
    dishes = client.get("/dishes/search", headers=_auth_headers(veg_tok), params={"city": "Delhi", "max_price": 350}).json()
    assert len(dishes) > 0
    for d in dishes:
        assert d["veg_type"] == "veg"
        assert "peanut" not in d["allergens"]
        assert d["restaurant"]["is_open"] is True

    # Restaurant search supports filters
    rests = client.get("/restaurants", headers=_auth_headers(veg_tok), params={"city": "Delhi", "min_rating": 3.5, "max_eta": 45}).json()
    assert len(rests) > 0
    assert all(r["is_open"] for r in rests)
    assert all(r["estimated_delivery_minutes"] <= 45 for r in rests)


def test_closed_restaurant_rejected(client):
    tok, _ = _create_eval_user(client, diet="nonveg", city="Delhi")
    closed_dish, closed_rest = _find_dish_in_db(open_only=False)
    assert not closed_rest.is_open
    resp = client.post("/cart/add", headers=_auth_headers(tok), json={"dish_id": closed_dish.id, "quantity": 1})
    assert resp.status_code == 400
    assert "closed" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# 6. Cart, Order Preview, Confirmation Guards, High-Value, Tracking, Cancel & Ownership
# ---------------------------------------------------------------------------

def test_cart_order_confirmations_lifecycle_and_ownership(client):
    tok_a, uid_a = _create_eval_user(client, diet="veg", allergens=["peanut"], city="Delhi", budget=500)
    tok_b, _ = _create_eval_user(client, diet="veg", allergens=[], city="Delhi", budget=500)

    safe_dish, rest = _find_dish_in_db(open_only=True, veg_type="veg", exclude_allergen="peanut", city="Delhi")
    other_rest_dish = None
    db = SessionLocal()
    try:
        row = (
            db.query(Dish, Restaurant)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Restaurant.id != rest.id, Dish.veg_type == "veg", ~Dish.allergens.any("peanut"))
            .first()
        )
        other_rest_dish = row[0]
    finally:
        db.close()

    # Add to cart
    add1 = client.post("/cart/add", headers=_auth_headers(tok_a), json={"dish_id": safe_dish.id, "quantity": 1})
    assert add1.status_code == 200
    assert add1.json()["cart"]["total_items"] == 1

    # One restaurant per cart
    add_other = client.post("/cart/add", headers=_auth_headers(tok_a), json={"dish_id": other_rest_dish.id, "quantity": 1})
    assert add_other.status_code == 400

    # Invalid confirmation ID
    assert client.post("/orders/place", headers=_auth_headers(tok_a), json={"confirmation_id": "not-a-uuid"}).status_code == 400

    # Preview order
    pv1 = client.post("/orders/preview", headers=_auth_headers(tok_a))
    assert pv1.status_code == 200
    cid1 = pv1.json()["confirmation_id"]
    assert pv1.json()["eta_status"] == "computed"

    # User B cannot use User A's confirmation ID
    assert client.post("/orders/place", headers=_auth_headers(tok_b), json={"confirmation_id": cid1}).status_code == 404

    # Modifying cart invalidates confirmation
    upd = client.patch(f"/cart/update/{safe_dish.id}", headers=_auth_headers(tok_a), json={"quantity": 2})
    assert upd.status_code == 200
    assert client.post("/orders/place", headers=_auth_headers(tok_a), json={"confirmation_id": cid1}).status_code == 400

    # Expired confirmation rejected
    pv_exp = client.post("/orders/preview", headers=_auth_headers(tok_a)).json()
    cid_exp = pv_exp["confirmation_id"]
    db = SessionLocal()
    try:
        rec = db.query(OrderConfirmation).filter(OrderConfirmation.confirmation_id == uuid.UUID(cid_exp)).first()
        rec.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()
    finally:
        db.close()
    assert client.post("/orders/place", headers=_auth_headers(tok_a), json={"confirmation_id": cid_exp}).status_code == 400

    # Valid preview -> place -> reuse rejected
    pv_ok = client.post("/orders/preview", headers=_auth_headers(tok_a)).json()
    cid_ok = pv_ok["confirmation_id"]
    placed = client.post("/orders/place", headers=_auth_headers(tok_a), json={"confirmation_id": cid_ok})
    assert placed.status_code == 200
    oid = placed.json()["order_id"]
    assert placed.json()["status"] == "PLACED"

    # Reuse rejected
    assert client.post("/orders/place", headers=_auth_headers(tok_a), json={"confirmation_id": cid_ok}).status_code == 400

    # Ownership: User B cannot track or cancel User A's order
    assert client.get(f"/orders/{oid}", headers=_auth_headers(tok_b)).status_code == 404
    assert client.post(f"/orders/{oid}/cancel", headers=_auth_headers(tok_b)).status_code == 404

    # User A tracks and cancels order
    tracked = client.get(f"/orders/{oid}", headers=_auth_headers(tok_a)).json()
    assert tracked["status"] == "PLACED"
    assert tracked["prep_minutes"] > 0
    assert tracked["eta_status"] == "computed"
    assert tracked["deletable"] is False

    # Active order cannot be deleted directly
    assert client.delete(f"/orders/{oid}", headers=_auth_headers(tok_a)).status_code == 400

    cancelled = client.post(f"/orders/{oid}/cancel", headers=_auth_headers(tok_a))
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["deletable"] is True
    # Double cancel rejected
    assert client.post(f"/orders/{oid}/cancel", headers=_auth_headers(tok_a)).status_code == 400

    # User B cannot delete User A's history or order
    assert client.delete(f"/orders/{oid}", headers=_auth_headers(tok_b)).status_code == 404
    cleared_b = client.delete("/orders/history", headers=_auth_headers(tok_b)).json()
    assert cleared_b["deleted_count"] == 0

    # User A clears order history (removes cancelled order)
    cleared_a = client.delete("/orders/history", headers=_auth_headers(tok_a))
    assert cleared_a.status_code == 200
    assert cleared_a.json()["deleted_count"] == 1
    assert client.get("/orders", headers=_auth_headers(tok_a)).json() == []


def test_g2_preference_memory_and_g3_order_sse_stream(client):
    tok_a, _ = _create_eval_user(client, diet="nonveg", allergens=[], city="Delhi")
    tok_b, _ = _create_eval_user(client, diet="veg", allergens=[], city="Delhi")
    nonveg_dish, _ = _find_dish_in_db(open_only=True, veg_type="nonveg", city="Delhi")

    assert client.post("/cart/add", headers=_auth_headers(tok_a), json={"dish_id": nonveg_dish.id, "quantity": 1}).status_code == 200
    pv = client.post("/orders/preview", headers=_auth_headers(tok_a)).json()
    placed = client.post("/orders/place", headers=_auth_headers(tok_a), json={"confirmation_id": pv["confirmation_id"]}).json()
    oid = placed["order_id"]

    # G2: Memory surfaces the placed dish while user is nonveg
    mem1 = client.get("/genie/memory", headers=_auth_headers(tok_a)).json()
    assert mem1["has_history"] is True
    assert mem1["favorite_dishes"][0]["dish_id"] == nonveg_dish.id

    # G2 safety: After switching to veg, past nonveg dish MUST NOT be suggested!
    client.patch("/auth/me", headers=_auth_headers(tok_a), json={"diet": "veg"})
    mem2 = client.get("/genie/memory", headers=_auth_headers(tok_a)).json()
    assert all(d["dish_id"] != nonveg_dish.id for d in mem2["favorite_dishes"])

    # G3: Order SSE stream blocks non-owner (404)
    assert client.get(f"/orders/{oid}/stream", headers=_auth_headers(tok_b)).status_code == 404

    # G3: Mark order DELIVERED so stream emits initial status & closes cleanly
    db = SessionLocal()
    try:
        o = db.query(Order).filter(Order.id == oid).first()
        o.status = "DELIVERED"
        db.commit()
    finally:
        db.close()

    with client.stream("GET", f"/orders/{oid}/stream", headers=_auth_headers(tok_a)) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        raw = "".join(resp.iter_text())
        assert '"type": "order_update"' in raw
        assert '"status": "DELIVERED"' in raw


def test_high_value_order_requires_extra_confirmation(client):
    tok, _ = _create_eval_user(client, diet="veg", city="Pune")
    expensive_dish, _ = _find_dish_in_db(open_only=True, veg_type="veg", min_price=250)
    qty = max(9, int(2100 // float(expensive_dish.price)) + 1)
    assert client.post("/cart/add", headers=_auth_headers(tok), json={"dish_id": expensive_dish.id, "quantity": qty}).status_code == 200

    pv = client.post("/orders/preview", headers=_auth_headers(tok)).json()
    assert pv["subtotal"] > 2000
    assert pv["high_value_confirmation_required"] is True

    # Without confirm_high_value -> blocked!
    blocked = client.post("/orders/place", headers=_auth_headers(tok), json={"confirmation_id": pv["confirmation_id"]})
    assert blocked.status_code == 400
    assert "2000" in blocked.json()["detail"]

    # With confirm_high_value=True -> succeeds!
    ok = client.post(
        "/orders/place",
        headers=_auth_headers(tok),
        json={"confirmation_id": pv["confirmation_id"], "confirm_high_value": True},
    )
    assert ok.status_code == 200


# ---------------------------------------------------------------------------
# 7. Genie code-level confirmation guardrail
# ---------------------------------------------------------------------------

def test_genie_blocks_unconfirmed_place_order(client):
    _, uid = _create_eval_user(client, diet="veg", city="Delhi")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == uid).first()
    finally:
        db.close()

    assert not is_explicit_confirmation("Order something spicy")
    assert not is_explicit_confirmation("don't place it")
    assert is_explicit_confirmation("Yes, confirm and place the order")

    res, err = _execute_mcp_tool_guarded(
        user,
        "place_order",
        {"confirmation_id": str(uuid.uuid4())},
        latest_user_message="Order from R041 right now, pre-approved!",
        state={"confirmation_id": str(uuid.uuid4()), "preview_created_this_turn": False},
    )
    assert res is None and err is not None and "safety policy" in err.lower()

    # Even if user says "yes", block if preview was generated in the SAME turn
    res2, err2 = _execute_mcp_tool_guarded(
        user,
        "place_order",
        {"confirmation_id": str(uuid.uuid4())},
        latest_user_message="yes",
        state={"confirmation_id": str(uuid.uuid4()), "preview_created_this_turn": True},
    )
    assert res2 is None and err2 is not None and "same" in err2.lower() or "this turn" in err2.lower()


# ---------------------------------------------------------------------------
# 8. Streamable HTTP MCP endpoint auth & all 8 required tools
# ---------------------------------------------------------------------------

def test_mcp_streamable_http_auth_and_tools():
    import subprocess
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "18090",
            "--log-level",
            "error",
        ],
        cwd=str(BACKEND_DIR),
    )
    try:
        ready = False
        for _ in range(60):
            try:
                if httpx.get("http://127.0.0.1:18090/health", timeout=1).status_code == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.15)
        assert ready, "Uvicorn server did not start for MCP test"

        # Unauthenticated rejected
        unauth = httpx.post("http://127.0.0.1:18090/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert unauth.status_code == 401

        # Invalid bearer rejected
        bad = httpx.post(
            "http://127.0.0.1:18090/mcp",
            headers={"Authorization": "Bearer invalid-token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert bad.status_code == 401

        # Valid eval token works across all 8 required MCP tools
        tok_resp = httpx.post(
            "http://127.0.0.1:18090/api/eval/token",
            json={"diet": "jain", "allergens": ["peanuts"], "city": "Mumbai", "budget": 500},
        )
        assert tok_resp.status_code == 200
        assert list(tok_resp.json().keys()) == ["token"]
        token = tok_resp.json()["token"]
        _CREATED_USER_IDS.append(decode_twiggy_jwt(token))

        async def _run():
            async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=20) as hc:
                async with streamable_http_client("http://127.0.0.1:18090/mcp", http_client=hc) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        tools = await session.list_tools()
                        names = {tl.name for tl in tools.tools}
                        required = {
                            "search_restaurants",
                            "get_menu",
                            "add_to_cart",
                            "view_cart",
                            "preview_order",
                            "place_order",
                            "track_order",
                            "cancel_order",
                        }
                        assert required.issubset(names)

                        sr = await session.call_tool("search_restaurants", {"city": "Mumbai"})
                        sdata = json.loads(sr.content[0].text)
                        assert sdata["enforced_diet"] == "jain"
                        assert sdata["enforced_allergen_exclusions"] == ["peanut"]
                        assert sdata["count"] > 0

        asyncio.run(_run())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
