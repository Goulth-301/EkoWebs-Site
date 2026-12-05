from datetime import date

from app.models import PaymentRequest
from app.simulator import APPROVED, EXPIRED_CARD, INSUFFICIENT_FUNDS, decide

TODAY = date(2026, 11, 29)


def make_payment(card="4111111111111111", month=12, year=2030):
    return PaymentRequest(
        orderId="ORD-TEST1234",
        amount=499900,
        currency="PLN",
        cardNumber=card,
        expiryMonth=month,
        expiryYear=year,
        cvv="123",
    )


def test_valid_card_is_approved():
    assert decide(make_payment(), TODAY) == APPROVED


def test_insufficient_funds_card_is_declined():
    assert decide(make_payment(card="4000 0000 0000 0002"), TODAY) == INSUFFICIENT_FUNDS


def test_expired_card_is_declined():
    assert decide(make_payment(month=10, year=2026), TODAY) == EXPIRED_CARD


def test_card_expiring_this_month_is_still_valid():
    assert decide(make_payment(month=11, year=2026), TODAY) == APPROVED