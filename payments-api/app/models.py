"""Models for the payments API.

PaymentRequest comes from the shop and has the card data, we only use it to decide.
PaymentResponse is what we answer, and TransactionLog is what we save in Firestore
(ISO 8583 style, card masked). Amounts are in grosze (499900 = 4999.00 zł) so we
don't get float rounding errors, same as in the catalog.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

Currency = Literal["PLN"]
# ISO 4217 numeric code, used in field 49
CURRENCY_NUMERIC: dict[str, str] = {"PLN": "985"}

# 0.01 to 100 000.00 zł
Amount = Annotated[int, Field(gt=0, le=10_000_000)]

# order ids from the shop are 16 hex characters, "ORD-..." is only for the tests
OrderId = Annotated[str, Field(pattern=r"^([0-9a-f]{16}|ORD-[A-Z0-9]{6,20})$")]


class Strict(BaseModel):
    """Unknown fields are errors and the objects can't be changed."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class PaymentRequest(Strict):
    """Payment request from the shop."""

    orderId: OrderId
    amount: Amount
    currency: Currency
    # SecretStr hides the card and CVV if the object is printed or logged by mistake
    cardNumber: SecretStr
    expiryMonth: int = Field(ge=1, le=12)
    expiryYear: int = Field(ge=2000, le=2099)
    cvv: SecretStr

    @field_validator("cardNumber")
    @classmethod
    def _check_card_number(cls, value: SecretStr) -> SecretStr:
        digits = value.get_secret_value().replace(" ", "")
        # not isdigit(), because it also accepts things like "²"
        if not re.fullmatch(r"[0-9]{13,19}", digits):
            raise ValueError("card number must have 13 to 19 digits")
        return SecretStr(digits)

    @field_validator("cvv")
    @classmethod
    def _check_cvv(cls, value: SecretStr) -> SecretStr:
        if not re.fullmatch(r"[0-9]{3,4}", value.get_secret_value()):
            raise ValueError("cvv must have 3 or 4 digits")
        return value

    def masked_pan(self) -> str:
        """Only the first 6 and last 4 digits are visible (like PCI DSS asks)."""
        pan = self.cardNumber.get_secret_value()
        return pan[:6] + "*" * (len(pan) - 10) + pan[-4:]


class PaymentResponse(Strict):
    """Result of the payment that we send back to the shop."""

    transactionId: str
    approved: bool
    responseCode: str  # ISO 8583 field 39: "00" approved, "51" insufficient funds...
    message: str
    authCode: str | None = None  # only when approved
    panMasked: str
    amount: Amount
    currency: Currency
    transmittedAt: datetime


class TransactionLog(Strict):
    """One entry of the log, based on an ISO 8583 authorization response.

    entryHash is made from this entry plus prevHash (the hash of the entry before),
    so if someone changes or deletes an old entry the chain breaks.
    """

    mti: Literal["0110"]  # message type: authorization response
    stan: str = Field(pattern=r"^[0-9]{6}$")  # field 11: system trace audit number
    transmittedAt: datetime  # field 7: date and time, always UTC
    panMasked: str = Field(pattern=r"^[0-9]{6}\*{3,9}[0-9]{4}$")  # field 2, masked
    processingCode: Literal["000000"]  # field 3: purchase
    amount: Amount  # field 4
    currency: Literal["985"]  # field 49: ISO 4217 numeric code for PLN
    responseCode: str = Field(pattern=r"^[0-9A-Z]{2}$")  # field 39
    authCode: str | None = Field(default=None, pattern=r"^[0-9A-Z]{6}$")  # field 38
    orderId: OrderId
    prevHash: str = Field(pattern=r"^[0-9a-f]{64}$")
    entryHash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("transmittedAt")
    @classmethod
    def _must_be_utc(cls, value: datetime) -> datetime:
        if value.utcoffset() is None or value.utcoffset().total_seconds() != 0:
            raise ValueError("transmittedAt must be a UTC datetime")
        return value