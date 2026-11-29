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
    response = client.post("/payments/preview", json=VALID_PAYMENT)

    assert response.status_code == 200
    assert response.json()["panMasked"] == "411111******1111"


def test_invalid_card_is_rejected_without_echoing_it():
    bad_payment = {**VALID_PAYMENT, "cardNumber": "4111 abcs 1111 1111", "cvv": "12"}

    response = client.post("/payments/preview", json=bad_payment)

    assert response.status_code == 422
    fields = [error["field"] for error in response.json()["detail"]]
    assert "cardNumber" in fields
    assert "cvv" in fields
    assert "abcs" not in response.text

def test_usd_is_rejected_only_pln_allowed():
    usd_payment = {**VALID_PAYMENT, "currency": "USD"}

    response = client.post("/payments/preview", json=usd_payment)

    assert response.status_code == 422
    fields = [error["field"] for error in response.json()["detail"]]
    assert "currency" in fields
    

    