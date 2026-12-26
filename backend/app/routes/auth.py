import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.security import (
    SECRET_KEY,
    create_access_token,
    generate_exchange_code,
    hash_exchange_code,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.models import EmailVerificationOTP, GoogleAuthCode, User
from app.schemas.user import (
    GoogleExchangeRequest,
    SendOTPRequest,
    TokenResponse,
    UserResponse,
    UserSignup,
    UserUpdate,
    VerifyOTPRequest,
    VerifyOTPResponse,
)
from app.services.diet import normalize_allergens
from app.services.email_service import send_otp_email

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv(
    "GOOGLE_REDIRECT_URI",
    "http://127.0.0.1:8000/auth/google/callback",
)
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")
EXCHANGE_CODE_TTL_SECONDS = int(os.getenv("GOOGLE_EXCHANGE_CODE_TTL_SECONDS", "120"))

oauth = OAuth()
oauth.register(
    name="google",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)


def _frontend_error_redirect(error_code: str) -> RedirectResponse:
    query = urlencode({"auth_error": error_code})
    return RedirectResponse(
        url=f"{FRONTEND_URL}/auth/callback?{query}",
        status_code=status.HTTP_302_FOUND,
    )


OTP_TTL_MINUTES = int(os.getenv("OTP_TTL_MINUTES", "10"))
OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
OTP_VERIFICATION_TOKEN_TTL_MINUTES = int(os.getenv("OTP_VERIFICATION_TOKEN_TTL_MINUTES", "15"))


def _hash_otp(email: str, otp: str) -> str:
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        f"{email}:{otp}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


@router.post("/signup/send-otp")
def send_signup_otp(payload: SendOTPRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    if db.query(User.id).filter(User.email == normalized_email).first():
        raise HTTPException(status_code=409, detail="Email already registered")

    now = datetime.now(timezone.utc)
    recent = (
        db.query(EmailVerificationOTP)
        .filter(EmailVerificationOTP.email == normalized_email)
        .order_by(EmailVerificationOTP.created_at.desc())
        .first()
    )
    if recent and recent.created_at is not None:
        created = recent.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        elapsed = (now - created).total_seconds()
        if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
            wait = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Please wait {wait} seconds before requesting another OTP.",
            )

    otp = f"{secrets.randbelow(900000) + 100000}"

    # Invalidate older unconsumed OTPs for this email before issuing a fresh one.
    db.query(EmailVerificationOTP).filter(
        EmailVerificationOTP.email == normalized_email,
        EmailVerificationOTP.consumed_at.is_(None),
    ).update({"expires_at": now}, synchronize_session=False)

    record = EmailVerificationOTP(
        email=normalized_email,
        otp_hash=_hash_otp(normalized_email, otp),
        attempts=0,
        expires_at=now + timedelta(minutes=OTP_TTL_MINUTES),
        created_at=now,
    )
    db.add(record)
    db.flush()

    try:
        send_otp_email(normalized_email, otp, ttl_minutes=OTP_TTL_MINUTES)
    except HTTPException:
        db.rollback()
        raise

    db.commit()
    return {
        "message": f"Verification code sent to {normalized_email}. Valid for {OTP_TTL_MINUTES} minutes.",
        "expires_in_seconds": OTP_TTL_MINUTES * 60,
        "resend_after_seconds": OTP_RESEND_COOLDOWN_SECONDS,
    }


@router.post("/signup/verify-otp", response_model=VerifyOTPResponse)
def verify_signup_otp(payload: VerifyOTPRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    now = datetime.now(timezone.utc)

    record = (
        db.query(EmailVerificationOTP)
        .filter(
            EmailVerificationOTP.email == normalized_email,
            EmailVerificationOTP.verified_at.is_(None),
            EmailVerificationOTP.consumed_at.is_(None),
        )
        .order_by(EmailVerificationOTP.created_at.desc())
        .with_for_update()
        .first()
    )
    if not record:
        raise HTTPException(status_code=400, detail="No active OTP found. Request a new verification code.")

    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=400, detail="OTP has expired. Request a new verification code.")

    if record.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=400,
            detail="Too many invalid attempts. Request a new verification code.",
        )

    expected_hash = _hash_otp(normalized_email, payload.otp.strip())
    if not hmac.compare_digest(record.otp_hash, expected_hash):
        record.attempts += 1
        remaining = max(0, OTP_MAX_ATTEMPTS - record.attempts)
        if remaining == 0:
            record.expires_at = now
        db.commit()
        if remaining == 0:
            raise HTTPException(
                status_code=400,
                detail="Too many invalid attempts. This OTP is now invalid; request a new one.",
            )
        raise HTTPException(
            status_code=400,
            detail=f"Incorrect OTP. {remaining} attempt(s) remaining.",
        )

    raw_token = generate_exchange_code()
    record.verified_at = now
    record.verification_token_hash = hash_exchange_code(raw_token)
    record.token_expires_at = now + timedelta(minutes=OTP_VERIFICATION_TOKEN_TTL_MINUTES)
    db.commit()

    return {
        "verified": True,
        "email": normalized_email,
        "verification_token": raw_token,
    }


@router.post(
    "/signup",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup(data: UserSignup, db: Session = Depends(get_db)):
    normalized_email = data.email.strip().lower()
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        raise HTTPException(status_code=409, detail="Email already registered")

    # Enforce single-use, unexpired OTP verification token bound to this exact email.
    now = datetime.now(timezone.utc)
    token_hash = hash_exchange_code(data.email_verification_token)
    otp_record = (
        db.query(EmailVerificationOTP)
        .filter(
            EmailVerificationOTP.email == normalized_email,
            EmailVerificationOTP.verification_token_hash == token_hash,
            EmailVerificationOTP.verified_at.isnot(None),
            EmailVerificationOTP.consumed_at.is_(None),
        )
        .with_for_update()
        .first()
    )
    if not otp_record or otp_record.token_expires_at is None:
        raise HTTPException(
            status_code=400,
            detail="Email verification required. Please verify your email with the OTP first.",
        )

    token_exp = otp_record.token_expires_at
    if token_exp.tzinfo is None:
        token_exp = token_exp.replace(tzinfo=timezone.utc)
    if token_exp <= now:
        raise HTTPException(
            status_code=400,
            detail="Email verification expired. Please request and verify a new OTP.",
        )

    user = User(
        name=data.name.strip(),
        email=normalized_email,
        password_hash=hash_password(data.password),
        city=data.city.strip(),
        diet=data.diet,
        allergens=normalize_allergens(data.allergens),
        default_budget=data.default_budget,
        delivery_address=data.delivery_address.strip(),
        delivery_lat=data.delivery_lat,
        delivery_lng=data.delivery_lng,
        created_at=now,
    )

    otp_record.consumed_at = now
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    normalized_email = form_data.username.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()

    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_profile(
    changes: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    values = changes.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=400, detail="Provide at least one profile field to update")

    if "allergens" in values:
        values["allergens"] = normalize_allergens(values["allergens"])

    for field in ("name", "city", "delivery_address"):
        if field in values and isinstance(values[field], str):
            values[field] = values[field].strip()

    for field, value in values.items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/google")
async def google_login(request: Request):
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=500, detail="Google OAuth is not configured")
    return await oauth.google.authorize_redirect(request, GOOGLE_REDIRECT_URI)


@router.get("/google/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError:
        return _frontend_error_redirect("oauth_state_or_token_invalid")

    userinfo = token.get("userinfo")
    if not userinfo:
        try:
            userinfo = await oauth.google.userinfo(token=token)
        except Exception:
            return _frontend_error_redirect("userinfo_failed")

    google_sub = userinfo.get("sub")
    email = (userinfo.get("email") or "").strip().lower()
    email_verified = bool(userinfo.get("email_verified"))
    aud = userinfo.get("aud")
    name = (userinfo.get("name") or email.split("@")[0] or "Twiggy User")[:100]

    if not google_sub or not email or not email_verified:
        return _frontend_error_redirect("email_not_verified")

    if aud is not None:
        valid_aud = (aud == GOOGLE_CLIENT_ID) or (
            isinstance(aud, (list, tuple)) and GOOGLE_CLIENT_ID in aud
        )
        if not valid_aud:
            return _frontend_error_redirect("invalid_audience")

    user = db.query(User).filter(User.google_sub == google_sub).first()

    if user is None:
        existing_email_user = db.query(User).filter(User.email == email).first()
        if existing_email_user is not None:
            return _frontend_error_redirect("account_exists_link_required")

        # Defaults satisfy non-nullable User columns until onboarding updates them
        user = User(
            name=name,
            email=email,
            password_hash=None,
            google_sub=google_sub,
            city=os.getenv("DEFAULT_USER_CITY", "Karnal"),
            diet=os.getenv("DEFAULT_USER_DIET", "veg"),
            allergens=[],
            default_budget=500,
            delivery_address=None,
            created_at=datetime.now(timezone.utc),
        )
        db.add(user)
        try:
            db.commit()
            db.refresh(user)
        except IntegrityError:
            db.rollback()
            user = db.query(User).filter(User.google_sub == google_sub).first()
            if user is None:
                return _frontend_error_redirect("account_conflict")

    raw_code = generate_exchange_code()
    record = GoogleAuthCode(
        code_hash=hash_exchange_code(raw_code),
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=EXCHANGE_CODE_TTL_SECONDS),
        consumed_at=None,
    )
    db.add(record)
    db.commit()

    query = urlencode({"code": raw_code})
    return RedirectResponse(
        url=f"{FRONTEND_URL}/auth/callback?{query}",
        status_code=status.HTTP_302_FOUND,
    )


@router.post("/google/exchange", response_model=TokenResponse)
def exchange_google_code(
    payload: GoogleExchangeRequest,
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    code_hash = hash_exchange_code(payload.code)

    record = (
        db.query(GoogleAuthCode)
        .filter(
            GoogleAuthCode.code_hash == code_hash,
            GoogleAuthCode.consumed_at.is_(None),
            GoogleAuthCode.expires_at > now,
        )
        .with_for_update()
        .first()
    )

    if record is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid, expired, or already used authorization code",
        )

    record.consumed_at = now
    user_id = record.user_id
    db.commit()

    return {"access_token": create_access_token(user_id), "token_type": "bearer"}
