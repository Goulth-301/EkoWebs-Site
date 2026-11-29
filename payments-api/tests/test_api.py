from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

VALID_PAYMENT = {
    "orderId": "ORD-TEST1234",
    "amount": 499900,
    "currency": "PLN",
    "cardNumber": "4111 1111 1111 1111",
    "expiryMonth": 12,
    "expiryYear": 2030,
    "cvv": "123",
}


def test_health_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_preview_masks_card_number():
    response = client.post("payments", json=VALID_PAYMENT)

    assert response.status_code == 200
    assert response.json()["panMasked"] == "411111******1111"


def test_invalid_card_is_rejected_without_echoing_it():
    bad_payment = {**VALID_PAYMENT, "cardNumber": "4111 abcs 1111 1111", "cvv": "12"}

    response = client.post("payments", json=bad_payment)

    assert response.status_code == 422
    fields = [error["field"] for error in response.json()["detail"]]
    assert "cardNumber" in fields
    assert "cvv" in fields
    assert "abcs" not in response.text

def test_usd_is_rejected_only_pln_allowed():
    usd_payment = {**VALID_PAYMENT, "currency": "USD"}

    response = client.post("payments", json=usd_payment)

    assert response.status_code == 422
    fields = [error["field"] for error in response.json()["detail"]]
    assert "currency" in fields
    

def test_approved_payment_returns_auth_code():
    response = client.post("/payments", json=VALID_PAYMENT)

    assert response.status_code == 200
    body = response.json()
    assert body["approved"] is True
    assert body["responseCode"] == "00"
    assert len(body["authCode"]) == 6


def test_insufficient_funds_payment_is_declined():
    payment = {**VALID_PAYMENT, "cardNumber": "4000 0000 0000 0002"}

    response = client.post("/payments", json=payment)

    assert response.status_code == 200
    body = response.json()
    assert body["approved"] is False
    assert body["responseCode"] == "51"
    assert body["authCode"] is None


def test_payment_response_never_contains_full_card_or_cvv():
    response = client.post("/payments", json=VALID_PAYMENT)

    assert "4111111111111111" not in response.text
    assert "4111 1111 1111 1111" not in response.text
    assert "cvv" not in response.text