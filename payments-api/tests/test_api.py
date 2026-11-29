import os
import secrets

from fastapi.testclient import TestClient

from app.log_store import MemoryLogStore
from app.main import app, get_log_store
from app.transaction_log import verify_chain

# The shared key between the store and this service. Only for tests.
TEST_API_KEY = "test-key-" + "k" * 32
os.environ["PAYMENTS_API_KEY"] = TEST_API_KEY

# In the tests we use a fake log store, so we don't need Firestore.
memory_store = MemoryLogStore()


def use_memory_store():
    return memory_store


app.dependency_overrides[get_log_store] = use_memory_store
client = TestClient(app, headers={"X-Api-Key": TEST_API_KEY})


def payment(**changes):
    """A valid payment for a NEW order (each call gets its own order id)."""
    data = {
        "orderId": secrets.token_hex(8),  # same format as the store's orders, e.g. "a3f09c1b2d4e5f67"
        "amount": 499900,
        "currency": "PLN",
        "cardNumber": "4111 1111 1111 1111",
        "expiryMonth": 12,
        "expiryYear": 2030,
        "cvv": "123",
    }
    data.update(changes)
    return data


def test_health_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_payment_masks_card_number():
    response = client.post("/payments", json=payment())

    assert response.status_code == 200
    assert response.json()["panMasked"] == "411111******1111"


def test_invalid_card_is_rejected_without_echoing_it():
    response = client.post("/payments", json=payment(cardNumber="4111 abcs 1111 1111", cvv="12"))

    assert response.status_code == 422
    fields = [error["field"] for error in response.json()["detail"]]
    assert "cardNumber" in fields
    assert "cvv" in fields
    assert "abcs" not in response.text


def test_usd_is_rejected_only_pln_allowed():
    response = client.post("/payments", json=payment(currency="USD"))

    assert response.status_code == 422
    fields = [error["field"] for error in response.json()["detail"]]
    assert "currency" in fields


def test_approved_payment_returns_auth_code():
    response = client.post("/payments", json=payment())

    assert response.status_code == 200
    body = response.json()
    assert body["approved"] is True
    assert body["responseCode"] == "00"
    assert len(body["authCode"]) == 6


def test_insufficient_funds_payment_is_declined():
    response = client.post("/payments", json=payment(cardNumber="4000 0000 0000 0002"))

    assert response.status_code == 200
    body = response.json()
    assert body["approved"] is False
    assert body["responseCode"] == "51"
    assert body["authCode"] is None


def test_payment_response_never_contains_full_card_or_cvv():
    response = client.post("/payments", json=payment())

    assert "4111111111111111" not in response.text
    assert "4111 1111 1111 1111" not in response.text
    assert "cvv" not in response.text


def test_every_payment_is_logged_in_a_valid_chain():
    before = len(memory_store.entries)

    client.post("/payments", json=payment())
    client.post("/payments", json=payment(cardNumber="4000 0000 0000 0002"))

    assert len(memory_store.entries) == before + 2
    assert memory_store.entries[-1].responseCode == "51"
    assert verify_chain(memory_store.entries) is True


def test_invalid_request_is_not_logged():
    before = len(memory_store.entries)

    response = client.post("/payments", json=payment(cvv="12"))

    assert response.status_code == 422
    assert len(memory_store.entries) == before


class BrokenLogStore:
    """Pretends that Firestore is down."""

    def has_approved(self, order_id):
        return False

    def save(self, order_id, response):
        raise RuntimeError("Firestore is down")


def use_broken_store():
    return BrokenLogStore()


def test_payment_is_not_confirmed_if_log_cannot_be_saved():
    app.dependency_overrides[get_log_store] = use_broken_store
    response = client.post("/payments", json=payment())
    app.dependency_overrides[get_log_store] = use_memory_store  # put the fake store back

    assert response.status_code == 503
    assert "Firestore" not in response.text


# --- new: who may call us, and paying twice ---------------------------------

def test_request_without_api_key_is_rejected():
    no_key = TestClient(app)
    before = len(memory_store.entries)

    response = no_key.post("/payments", json=payment())

    assert response.status_code == 401
    assert len(memory_store.entries) == before


def test_request_with_wrong_api_key_is_rejected():
    wrong_key = TestClient(app, headers={"X-Api-Key": "not-the-key"})

    response = wrong_key.post("/payments", json=payment())

    assert response.status_code == 401


def test_an_order_cannot_be_paid_twice():
    first = payment()

    assert client.post("/payments", json=first).status_code == 200
    second = client.post("/payments", json=first)

    assert second.status_code == 409


def test_a_declined_order_can_be_paid_with_another_card():
    order = payment(cardNumber="4000 0000 0000 0002")

    assert client.post("/payments", json=order).json()["approved"] is False
    retry = client.post("/payments", json={**order, "cardNumber": "4111 1111 1111 1111"})

    assert retry.status_code == 200
    assert retry.json()["approved"] is True
