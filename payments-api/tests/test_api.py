from fastapi.testclient import TestClient

from app.log_store import MemoryLogStore
from app.main import app, get_log_store
from app.transaction_log import verify_chain

# In the tests we use a fake log store, so we don't need Firestore.
memory_store = MemoryLogStore()


def use_memory_store():
    return memory_store


app.dependency_overrides[get_log_store] = use_memory_store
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


def test_every_payment_is_logged_in_a_valid_chain():
    before = len(memory_store.entries)
    declined = {**VALID_PAYMENT, "cardNumber": "4000 0000 0000 0002"}

    client.post("/payments", json=VALID_PAYMENT)
    client.post("/payments", json=declined)

    assert len(memory_store.entries) == before + 2
    assert memory_store.entries[-1].responseCode == "51"
    assert verify_chain(memory_store.entries) is True


def test_invalid_request_is_not_logged():
    before = len(memory_store.entries)
    bad_payment = {**VALID_PAYMENT, "cvv": "12"}

    response = client.post("/payments", json=bad_payment)

    assert response.status_code == 422
    assert len(memory_store.entries) == before


class BrokenLogStore:
    """Pretends that Firestore is down."""

    def save(self, order_id, response):
        raise RuntimeError("Firestore is down")


def use_broken_store():
    return BrokenLogStore()


def test_payment_is_not_confirmed_if_log_cannot_be_saved():
    app.dependency_overrides[get_log_store] = use_broken_store
    response = client.post("/payments", json=VALID_PAYMENT)
    app.dependency_overrides[get_log_store] = use_memory_store  # put the fake store back

    assert response.status_code == 503
    assert "Firestore" not in response.text