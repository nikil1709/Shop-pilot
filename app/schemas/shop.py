"""Pydantic v2 request and response schemas for shops and memberships."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ShopType = Literal["kirana", "grocery", "stationery", "clothing", "other"]
MemberRole = Literal["owner", "manager", "staff"]


class ShopCreate(BaseModel):
    """Payload for registering a new retail shop."""

    name: str = Field(min_length=1, max_length=160)
    shop_type: ShopType = "kirana"
    currency: str = Field(default="INR", min_length=3, max_length=8)
    locale: str = Field(default="en-IN", min_length=2, max_length=16)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=32)


class ShopUpdate(BaseModel):
    """Partial update payload for a shop profile."""

    name: str | None = Field(default=None, min_length=1, max_length=160)
    shop_type: ShopType | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    locale: str | None = Field(default=None, min_length=2, max_length=16)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=32)


class ShopResponse(BaseModel):
    """Shop profile returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    shop_type: str
    currency: str
    locale: str
    address: str | None
    phone: str | None
    is_active: bool
    role: str | None = None
    created_at: datetime
    updated_at: datetime


class ShopMemberUpsert(BaseModel):
    """Add or update a member's role within a shop."""

    user_id: uuid.UUID
    role: MemberRole = "staff"
    is_active: bool = True


class ShopMemberResponse(BaseModel):
    """Shop membership details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shop_id: uuid.UUID
    user_id: uuid.UUID
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
