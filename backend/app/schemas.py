"""Request schemas for the public API.

Money is always integer paise and quantities are integer milli-units, exactly
like the domain model. The UI converts rupees/kilos at the edge.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Language = Literal["hi", "te", "en"]
Method = Literal["cash", "upi"]
SellingUnit = Literal["kg", "litre", "packet", "piece"]
BaseUnit = Literal["kg", "litre", "count"]


class ConversationCreate(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    language: Language = "hi"


class ConversationUpdate(BaseModel):
    language: Language


class TextTurn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)

    @field_validator("text")
    @classmethod
    def _trim(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("text cannot be blank")
        return value


class ConfirmRequest(BaseModel):
    version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=80)


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2400)
    language: Language = "hi"


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    brand: str | None = Field(default=None, max_length=80)
    pack_label: str = Field(default="", max_length=40)
    selling_unit: SellingUnit
    base_unit: BaseUnit = "count"
    pack_size_milli: int | None = Field(default=None, ge=1)
    price_paise: int = Field(ge=0, le=10_000_000)
    stock_milli: int = Field(default=0, ge=0)
    low_stock_threshold_milli: int = Field(default=0, ge=0)
    is_loose: bool = False
    aliases: list[str] = Field(default_factory=list)

    @field_validator("aliases")
    @classmethod
    def _clean_aliases(cls, value: list[str]) -> list[str]:
        return [alias.strip() for alias in value if alias and alias.strip()][:30]


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    brand: str | None = Field(default=None, max_length=80)
    pack_label: str | None = Field(default=None, max_length=40)
    selling_unit: SellingUnit | None = None
    base_unit: BaseUnit | None = None
    pack_size_milli: int | None = Field(default=None, ge=1)
    price_paise: int | None = Field(default=None, ge=0, le=10_000_000)
    low_stock_threshold_milli: int | None = Field(default=None, ge=0)
    is_loose: bool | None = None
    is_active: bool | None = None
    aliases: list[str] | None = None

    @field_validator("aliases")
    @classmethod
    def _clean_aliases(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return [alias.strip() for alias in value if alias and alias.strip()][:30]


class StockChange(BaseModel):
    qty_milli: int = Field(ge=0)
    mode: Literal["receive", "set"] = "receive"
    note: str | None = Field(default=None, max_length=240)


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    detail: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    opening_balance_paise: int = Field(default=0, ge=0)
    aliases: list[str] = Field(default_factory=list)

    @field_validator("aliases")
    @classmethod
    def _clean_aliases(cls, value: list[str]) -> list[str]:
        return [alias.strip() for alias in value if alias and alias.strip()][:20]


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    detail: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    opening_balance_paise: int | None = Field(default=None, ge=0)
    aliases: list[str] | None = None


class ManualPayment(BaseModel):
    amount_paise: int = Field(ge=1, le=10_000_000)
    method: Method = "cash"
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=80)
    note: str | None = Field(default=None, max_length=240)


class ShopUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=240)
    phone: str | None = Field(default=None, max_length=32)
    default_language: Language | None = None
