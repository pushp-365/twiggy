from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    Boolean,
    Float,
    Numeric,
    ForeignKey,
    BigInteger,
    UniqueConstraint,
    DateTime,
    func
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID

from app.database import Base
class Restaurant(Base):
    __tablename__ = "restaurants"

    id = Column(String(10), primary_key=True)
    name = Column(String(150), nullable=False)
    city = Column(String(100), nullable=False)
    cuisine = Column(String(100), nullable=False)
    description = Column(Text)
    lat = Column(Float)
    lng = Column(Float)
    rating = Column(Numeric(2, 1))
    open_hours = Column(String(100))
    is_open = Column(Boolean)
    price_band = Column(Integer)


class Dish(Base):
    __tablename__ = "dishes"

    id = Column(String(10), primary_key=True)
    restaurant_id = Column(
        String(10),
        ForeignKey("restaurants.id"),
        nullable=False
    )
    name = Column(String(150), nullable=False)
    veg_type = Column(String(20), nullable=False)
    jain_friendly = Column(Boolean)
    spice_level = Column(Integer)
    allergens = Column(ARRAY(Text), nullable=False)
    price = Column(Numeric(10, 2), nullable=False)
    prep_minutes = Column(Integer, nullable=False)
    rating = Column(Numeric(2, 1))



class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, nullable=False)

    # Allow Google-authenticated users without local passwords
    password_hash = Column(String(255), nullable=True)

    # Stable Google account identifier
    google_sub = Column(String(255), unique=True, nullable=True)

    city = Column(String(100), nullable=False)
    diet = Column(String(20), nullable=False)
    allergens = Column(ARRAY(Text), nullable=False, default=list)
    default_budget = Column(Numeric(10, 2), nullable=False, default=500)
    delivery_address = Column(Text)
    delivery_lat = Column(Float, nullable=True)
    delivery_lng = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True))
class Cart(Base):
    __tablename__ = "carts"

    id = Column(BigInteger, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )
    version = Column(Integer, nullable=False, default=0)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )


class CartItem(Base):
    __tablename__ = "cart_items"

    id = Column(BigInteger, primary_key=True, index=True)
    cart_id = Column(
        BigInteger,
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False
    )
    dish_id = Column(
        String(10),
        ForeignKey("dishes.id"),
        nullable=False
    )
    quantity = Column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint(
            "cart_id",
            "dish_id",
            name="cart_items_cart_id_dish_id_key"
        ),
    )


class Order(Base):
    __tablename__ = "orders"

    id = Column(BigInteger, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )
    total_amount = Column(Numeric(10, 2), nullable=False)
    status = Column(
        String(30),
        nullable=False,
        default="PLACED"
    )
    delivery_address = Column(Text, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )
    accepted_at = Column(DateTime(timezone=True))


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(BigInteger, primary_key=True, index=True)
    order_id = Column(
        BigInteger,
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False
    )
    dish_id = Column(
        String(10),
        ForeignKey("dishes.id"),
        nullable=False
    )
    dish_name = Column(String(150), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)

class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"

    id = Column(BigInteger, primary_key=True, index=True)
    confirmation_id = Column(
        UUID(as_uuid=True),
        unique=True,
        nullable=False
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )
    cart_version = Column(Integer, nullable=False)
    cart_snapshot_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    consumed_at = Column(DateTime(timezone=True))
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
class GoogleAuthCode(Base):
    __tablename__ = "google_auth_codes"

    id = Column(Integer, primary_key=True, index=True)

    code_hash = Column(String(64), unique=True, nullable=False)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    expires_at = Column(DateTime(timezone=True), nullable=False)

    consumed_at = Column(DateTime(timezone=True))

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class EmailVerificationOTP(Base):
    __tablename__ = "email_verification_otps"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(150), index=True, nullable=False)
    otp_hash = Column(String(64), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    verification_token_hash = Column(String(64), unique=True, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )