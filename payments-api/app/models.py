"""Data models for the payments API.

PaymentRequest   what the store sends us. Contains card data: it is used to decide
                 the payment and then thrown away. It is NEVER saved or logged.
PaymentResponse  what we answer to the store.
TransactionLog   what we save in Firestore, in ISO 8583 style, with the card masked.

Amounts are integers in minor units (grosze / cents): 499900 means 4,999.00.
This avoids the rounding errors of float, the same rule as in the product catalog.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

# ---------------------------------------------------------------------------
# Reusable types
# ---------------------------------------------------------------------------

Currency = Literal["PLN"]
# ISO 4217 numeric currency codes, used in ISO 8583 field 49.
CURRENCY_NUMERIC: dict[str, str] = {"PLN": "985"}

# Between 0.01 and 100,000.00
Amount = Annotated[int, Field(gt=0, le=10_000_000)]

# Order ids created by the store: 16 hex characters, e.g. "a3f09c1b2d4e5f67"
# (the format of site/src/app/orders.py). "ORD-..." ids are still accepted for tests.
OrderId = Annotated[str, Field(pattern=r"^([0-9a-f]{16}|ORD-[A-Z0-9]{6,20})$")]


class Strict(BaseModel):
    """Base for every model: unknown fields are errors and objects can't be changed."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------------------
# What the store sends
# ---------------------------------------------------------------------------


class PaymentRequest(Strict):
    """A card payment request coming from the store's backend."""

    orderId: OrderId
    amount: Amount
    currency: Currency
    # SecretStr hides the value if the object is printed or logged by mistake:
    # print(payment) shows cardNumber=SecretStr('**********') instead of the number.
    cardNumber: SecretStr
    expiryMonth: int = Field(ge=1, le=12)
    expiryYear: int = Field(ge=2000, le=2099)
    cvv: SecretStr

    @field_validator("cardNumber")
    @classmethod
    def _check_card_number(cls, value: SecretStr) -> SecretStr:
        # Spaces are allowed ("4111 1111 1111 1111") and removed.
        digits = value.get_secret_value().replace(" ", "")
        # [0-9] instead of isdigit(): isdigit() also accepts symbols like "²".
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
        """Card number with only the first 6 and last 4 digits visible (PCI DSS)."""
        pan = self.cardNumber.get_secret_value()
        return pan[:6] + "*" * (len(pan) - 10) + pan[-4:]


# ---------------------------------------------------------------------------
# What we answer
# ---------------------------------------------------------------------------


class PaymentResponse(Strict):
    """The result of a payment, sent back to the store."""

    transactionId: str
    approved: bool
    responseCode: str  # ISO 8583 field 39: "00" approved, "51" insufficient funds...
    message: str
    authCode: str | None = None  # only when approved
    panMasked: str
    amount: Amount
    currency: Currency
    transmittedAt: datetime


# ---------------------------------------------------------------------------
# What we save in Firestore
# ---------------------------------------------------------------------------


class TransactionLog(Strict):
    """One entry of the transaction log, modelled on an ISO 8583 authorization response.

    Entries form a hash chain: entryHash is computed from this entry's data plus
    prevHash (the entryHash of the previous entry). Changing or deleting an old
    entry breaks the chain, so tampering can be detected.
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