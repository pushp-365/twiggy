from pydantic import BaseModel
from typing import List
from datetime import datetime


class OrderItemPreview(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: float
    subtotal: float


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    items: List[OrderItemPreview]
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    subtotal: float
    preparation_minutes: int
    travel_minutes: int | None = None
    estimated_delivery_minutes: int | None = None
    distance_km: float | None = None
    eta_status: str = "unavailable"
    high_value_confirmation_required: bool = False
    message: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


class OrderResponse(BaseModel):
    order_id: int
    status: str
    total_amount: float
    delivery_address: str
    created_at: datetime
    message: str
