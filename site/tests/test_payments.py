"""Tests for paying an order: the site in the middle of the browser and payments-api.

payments-api itself is replaced by a fake here, so these tests need no network.
"""
import json
import logging

import pytest

from src.app import payment_routes, payments
from test_orders import order, pick_variant, signed_in

CARD = {"cardNumber": "4111 1111 1111 1111", "expiryMonth": 12, "expiryYear": 2030, "cvv": "123"}


@pytest.fixture(autouse=True)
def fake_payments_api(monkeypatch):
    """Replace the real call to payments-api. Records what the site sent."""
    calls = []

    def charge(order_id, amount, card):
        calls.append({"orderId": order_id, "amount": amount, "card": card})
        approved = card["cardNumber"].replace(" ", "") != "4000000000000002"
        return 200, {
            "approved": approved,
            "responseCode": "00" if approved else "51",
            "message": "Approved" if approved else "Insufficient funds",
            "authCode": "6DF92B" if approved else None,
            "panMasked": "411111******1111" if approved else "400000******0002",
            "amount": amount,
            "transmittedAt": "2026-11-29T20:15:00Z",
        }

    monkeypatch.setattr(payments, "charge", charge)
    payment_routes.PAY_LIMIT_PER_USER.hits.clear()
    return calls


def new_order(client, qty=2):
    _, variant = pick_variant()
    response = order(client, [{"sku": variant.sku, "qty": qty}])
    assert response.status_code == 201
    return response.json()


def pay(client, order_id, card=CARD, token=True, raw=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-CSRF-Token"] = client.token
    body = raw if raw is not None else json.dumps(card)
    return client.post(f"/api/orders/{order_id}/pay", content=body, headers=headers)


def test_amount_comes_from_the_saved_order_not_the_browser(fake_payments_api):
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    response = pay(ana, placed["id"], card={**CARD, "amount": 1, "totalPLN": 1})

    assert response.status_code == 200
    assert response.json()["approved"] is True
    assert fake_payments_api[0]["amount"] == placed["totalPLN"]
    assert fake_payments_api[0]["orderId"] == placed["id"]


def test_declined_payment_is_reported():
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    response = pay(ana, placed["id"], card={**CARD, "cardNumber": "4000 0000 0000 0002"})

    assert response.status_code == 200
    assert response.json()["approved"] is False
    assert response.json()["responseCode"] == "51"


def test_cannot_pay_someone_elses_order(fake_payments_api):
    ana, ben = signed_in("ana@example.test"), signed_in("ben@example.test")
    placed = new_order(ana)

    assert pay(ben, placed["id"]).status_code == 404     # same answer as "does not exist"
    assert pay(ben, "0" * 16).status_code == 404
    assert pay(ben, "not-an-id").status_code == 404
    assert fake_payments_api == []


def test_paying_needs_login_and_csrf_token(fake_payments_api):
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    assert pay(ana, placed["id"], token=False).status_code == 403
    ana.token = "x" * 30
    assert pay(ana, placed["id"]).status_code == 403
    assert fake_payments_api == []


@pytest.mark.parametrize("card", [
    {**CARD, "expiryMonth": "12"}, {**CARD, "expiryYear": True}, {**CARD, "cardNumber": 4111},
    {"cvv": "123"}, [], "nope",
])
def test_bad_card_payloads_are_rejected(card, fake_payments_api):
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    assert pay(ana, placed["id"], card=card).status_code == 422
    assert fake_payments_api == []


def test_card_number_and_cvv_never_reach_logs_or_response(caplog):
    ana = signed_in("ana@example.test")
    placed = new_order(ana)
    caplog.clear()
    caplog.set_level(logging.DEBUG)

    response = pay(ana, placed["id"], card={**CARD, "cvv": "9876"})

    assert "4111 1111 1111 1111" not in caplog.text and "4111111111111111" not in caplog.text
    assert "9876" not in caplog.text
    assert "4111 1111 1111 1111" not in response.text and "9876" not in response.text


def test_payment_attempts_are_limited():
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    for _ in range(5):
        assert pay(ana, placed["id"], card={**CARD, "cardNumber": "4000 0000 0000 0002"}).status_code == 200
    assert pay(ana, placed["id"]).status_code == 429


def test_payments_api_down_gives_a_safe_error(monkeypatch):
    def down(order_id, amount, card):
        raise payments.PaymentUnavailable("URLError")

    monkeypatch.setattr(payments, "charge", down)
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    response = pay(ana, placed["id"])

    assert response.status_code == 503
    assert "URLError" not in response.text


def test_already_paid_order_is_reported(monkeypatch):
    monkeypatch.setattr(payments, "charge", lambda order_id, amount, card: (409, {"detail": "This order is already paid"}))
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    assert pay(ana, placed["id"]).status_code == 409


# --- an approved payment marks the order paid (and the ledger records it) ----

from src.app import auth, ledger, orders  # noqa: E402
from test_status import status_of  # noqa: E402

DECLINED = {**CARD, "cardNumber": "4000 0000 0000 0002"}


def test_approved_payment_marks_the_order_paid_and_is_in_the_ledger(fake_payments_api):
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    response = pay(ana, placed["id"])

    assert response.status_code == 200 and response.json()["orderStatus"] == "paid"
    assert status_of(placed["id"]) == "paid"
    records = [entry for entry in orders.repo().ledger_entries()]
    assert len(records) == 2  # created + status:paid
    assert orders.verify_ledger()["ok"] is True


def test_declined_payment_leaves_the_order_placed():
    ana = signed_in("ana@example.test")
    placed = new_order(ana)

    assert pay(ana, placed["id"], card=DECLINED).status_code == 200
    assert status_of(placed["id"]) == "placed"
    assert len(orders.repo().ledger_entries()) == 1


def test_cancelled_or_paid_orders_are_not_charged(fake_payments_api):
    ana = signed_in("ana@example.test")
    first = new_order(ana)
    assert pay(ana, first["id"]).status_code == 200
    calls_after_first = len(fake_payments_api)

    assert pay(ana, first["id"]).status_code == 409  # already paid: no second charge
    cancelled = new_order(ana)
    orders.change_status(auth.User("uid-ana", "ana@example.test", "customer"), cancelled["id"], "cancelled")
    assert pay(ana, cancelled["id"]).status_code == 409

    assert len(fake_payments_api) == calls_after_first


def test_charge_goes_to_a_worker_thread_so_the_site_does_not_freeze(monkeypatch):
    import threading

    seen = []

    def charge(order_id, amount, card):
        seen.append(threading.current_thread().name)
        return 200, {"approved": False, "responseCode": "51", "message": "no"}

    monkeypatch.setattr(payments, "charge", charge)
    ana = signed_in("ana@example.test")
    pay(ana, new_order(ana)["id"])

    assert seen and "worker" in seen[0].lower()


def test_money_taken_but_order_not_updated_is_logged_not_hidden(monkeypatch, caplog):
    def broken(uid, order_id):
        raise orders.OrdersUnavailable("db down")

    monkeypatch.setattr(orders, "mark_paid", broken)
    ana = signed_in("ana@example.test")
    placed = new_order(ana)
    caplog.set_level(logging.ERROR)

    response = pay(ana, placed["id"])

    assert response.status_code == 200 and response.json()["approved"] is True
    assert "paid_not_recorded" in caplog.text and placed["id"] in caplog.text


def test_payment_actor_can_only_mark_paid_for_the_owner():
    placed_order = {"id": "a" * 16, "uid": "uid-ana", "status": "placed"}
    actor = auth.User("uid-ana", "", orders.PAYMENT_ROLE)

    orders.check_transition(placed_order, "paid", actor)  # allowed
    for bad in ("cancelled", "shipped", "delivered"):
        with pytest.raises(orders.OrderError):
            orders.check_transition(placed_order, bad, actor)
    with pytest.raises(orders.OrderError) as other:
        orders.check_transition(placed_order, "paid", auth.User("uid-ben", "", orders.PAYMENT_ROLE))
    assert other.value.status == 404
    with pytest.raises(orders.OrderError):  # a normal customer still cannot mark paid
        orders.check_transition(placed_order, "paid", auth.User("uid-ana", "", "customer"))


def test_payment_role_cannot_come_from_a_session():
    assert orders.PAYMENT_ROLE not in auth.ROLES


def test_payments_api_url_must_be_http(monkeypatch):
    monkeypatch.undo()  # use the real charge()
    monkeypatch.setenv("PAYMENTS_API_URL", "file:///etc/passwd")
    with pytest.raises(payments.PaymentUnavailable):
        payments.charge("a" * 16, 100, CARD)
