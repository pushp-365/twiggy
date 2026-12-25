from pydantic import BaseModel, ConfigDict, EmailStr, Field
from typing import Literal


class UserSignup(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    city: str
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    default_budget: float = Field(default=500, gt=0)
    delivery_address: str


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
    delivery_address: str | None


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, gt=0)
    delivery_address: str | None = Field(default=None, min_length=3, max_length=1000)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
