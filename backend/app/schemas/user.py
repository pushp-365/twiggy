from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from typing import Literal

AllowedDiet = Literal["veg", "jain", "eggetarian", "nonveg"]


class SendOTPRequest(BaseModel):
    email: EmailStr


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class VerifyOTPResponse(BaseModel):
    verified: bool = True
    email: EmailStr
    verification_token: str


class UserSignup(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    city: str = Field(min_length=1, max_length=100)
    diet: AllowedDiet
    allergens: list[str] = Field(default_factory=list)
    default_budget: float = Field(default=500, gt=0)
    delivery_address: str = Field(min_length=3, max_length=1000)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)
    email_verification_token: str = Field(min_length=16, max_length=512)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class GoogleExchangeRequest(BaseModel):
    code: str = Field(min_length=16, max_length=512)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    city: str
    diet: str
    allergens: list[str]
    default_budget: float
    delivery_address: str | None = None
    delivery_lat: float | None = None
    delivery_lng: float | None = None

    @field_validator("allergens", mode="before")
    @classmethod
    def default_allergens(cls, value):
        return list(value) if value else []


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    diet: AllowedDiet | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, gt=0)
    delivery_address: str | None = Field(default=None, min_length=3, max_length=1000)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class EvalTokenRequest(BaseModel):
    diet: AllowedDiet
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    budget: float = Field(default=500, gt=0)
    delivery_lat: float | None = Field(default=None, ge=-90, le=90)
    delivery_lng: float | None = Field(default=None, ge=-180, le=180)
    delivery_address: str | None = Field(default=None, min_length=3, max_length=1000)


class EvalTokenResponse(BaseModel):
    token: str
