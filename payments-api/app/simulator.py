"""Decides if a test payment is approved. The codes are from ISO 8583 field 39."""

from datetime import date

from app.models import PaymentRequest

APPROVED = "00"
INSUFFICIENT_FUNDS = "51"
EXPIRED_CARD = "54"

# test card that always fails with insufficient funds
INSUFFICIENT_FUNDS_CARD = "4000000000000002"


def is_expired(month: int, year: int, today: date) -> bool:
    """The card still works until the end of its expiry month."""
    return (year, month) < (today.year, today.month)


def decide(payment: PaymentRequest, today: date) -> str:
    if is_expired(payment.expiryMonth, payment.expiryYear, today):
        return EXPIRED_CARD
    if payment.cardNumber.get_secret_value() == INSUFFICIENT_FUNDS_CARD:
        return INSUFFICIENT_FUNDS
    return APPROVED