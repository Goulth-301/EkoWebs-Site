"""Customer area: payment status on the order page, invoices, changing the password.

The payment log (Firestore "transactions") is replaced by an in-memory list.
"""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from conftest import PASSWORD, USERS, csrf, login
from src.app import auth, customer_routes, orders, payment_history
from src.app.main import app
from test_orders import order, pick_variant, signed_in

CARA = "cara@example.test"  # her own account, so changing its password affects no other test
NEW_PASSWORD = "Another-Good-Pass7"


@pytest.fixture(autouse=True)
def payment_log():
    log = payment_history.MemoryPaymentHistory()
    payment_history.use_history(log)
    yield log
    payment_history.use_history(None)


@pytest.fixture(autouse=True)
def cara(monkeypatch):
    USERS[CARA] = (PASSWORD, "uid-cara", "customer")
    customer_routes.PASSWORD_LIMIT.hits.clear()
    changes = []

    def change_password(uid, password):
        email = next(e for e, (_, u, _) in USERS.items() if u == uid)
        USERS[email] = (password, uid, USERS[email][2])
        changes.append(uid)

    monkeypatch.setattr(auth, "change_password", change_password)
    yield changes
    USERS.pop(CARA, None)


def placed_order(client) -> dict:
    _, variant = pick_variant()
    response = order(client, [{"sku": variant.sku, "qty": 1}])
    assert response.status_code == 201
    return response.json()


def log_payment(log, placed, code="00", amount=None, stan=1):
    log.entries.append({
        "orderId": placed["id"], "stan": str(stan).zfill(6), "mti": "0110",
        "transmittedAt": datetime(2026, 12, 8, 19, 30, tzinfo=timezone.utc),
        "panMasked": "411111******1111", "amount": placed["totalPLN"] if amount is None else amount,
        "currency": "985", "responseCode": code, "authCode": "6DF92B" if code == "00" else None,
        "prevHash": "a" * 64, "entryHash": "b" * 64,
    })


def paid_order(client, log) -> dict:
    """An order with a declined attempt, then an approved one, marked paid like payment_routes does."""
    placed = placed_order(client)
    log_payment(log, placed, code="51", stan=1)
    log_payment(log, placed, code="00", stan=2)
    orders.mark_paid(orders.repo().get(placed["id"])["uid"], placed["id"])
    return placed


# --- payment status on the order page ----------------------------------------------

def test_order_page_shows_payment_attempts_safely(payment_log):
    ana = signed_in("ana@example.test")
    placed = paid_order(ana, payment_log)

    page = ana.get(f"/orders/{placed['id']}").text

    assert "Declined: insufficient funds" in page and "Approved" in page
    assert "•••• 1111" in page and "6DF92B" in page
    assert "411111" not in page  # only the last 4 digits are shown
    assert "a" * 64 not in page and "b" * 64 not in page  # no hashes
    assert f"/orders/{placed['id']}/invoice" in page


def test_order_without_payment_says_so(payment_log):
    ana = signed_in("ana@example.test")
    placed = placed_order(ana)

    page = ana.get(f"/orders/{placed['id']}").text

    assert "No payment yet." in page
    assert "/invoice" not in page


def test_order_page_still_works_when_the_payment_log_is_down():
    class Broken:
        def for_order(self, order_id):
            raise RuntimeError("Firestore is down")

    payment_history.use_history(Broken())
    ana = signed_in("ana@example.test")
    placed = placed_order(ana)

    response = ana.get(f"/orders/{placed['id']}")

    assert response.status_code == 200
    assert "temporarily unavailable" in response.text
    assert ana.get(f"/orders/{placed['id']}/invoice").status_code == 503


def test_safe_attempt_keeps_only_safe_fields():
    attempt = payment_history.safe_attempt({"panMasked": "<script>", "responseCode": "99",
                                            "authCode": "XXXXXX", "entryHash": "h", "amount": "100"})

    assert attempt["cardLast4"] == "????"
    assert attempt["result"] == "Not approved" and attempt["authCode"] == ""
    assert attempt["amount"] is None
    assert "entryHash" not in attempt and "panMasked" not in attempt


# --- invoice ---------------------------------------------------------------------

def test_customer_sees_the_invoice_of_a_paid_order(payment_log):
    ana = signed_in("ana@example.test")
    placed = paid_order(ana, payment_log)

    response = ana.get(f"/orders/{placed['id']}/invoice")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    page = response.text
    assert f"EW/2026/12/{placed['id'][:8].upper()}" in page
    assert "ana@example.test" in page and "6DF92B" in page and "•••• 1111" in page
    total = placed["totalPLN"]
    vat = round(total * 23 / 123)
    assert customer_routes.invoice_number(placed["id"], "2026-12-08T19:30:00+00:00").startswith("EW/2026/12/")
    assert f"{vat / 100:,.2f}".replace(",", " ").replace(".", ",") in page
    assert f"{(total - vat) / 100:,.2f}".replace(",", " ").replace(".", ",") in page


def test_no_invoice_for_an_unpaid_order(payment_log):
    ana = signed_in("ana@example.test")
    placed = placed_order(ana)

    assert ana.get(f"/orders/{placed['id']}/invoice").status_code == 404
    log_payment(payment_log, placed)  # approved in the log, but the order was never marked paid
    assert ana.get(f"/orders/{placed['id']}/invoice").status_code == 404


def test_no_invoice_when_the_paid_amount_is_different(payment_log):
    ana = signed_in("ana@example.test")
    placed = placed_order(ana)
    log_payment(payment_log, placed, amount=1)
    orders.mark_paid("uid-ana", placed["id"])

    assert ana.get(f"/orders/{placed['id']}/invoice").status_code == 404


def test_no_invoice_for_a_cancelled_order(payment_log):
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    placed = paid_order(ana, payment_log)
    page = f"/orders/{placed['id']}"
    boss.post(f"/admin/orders/{placed['id']}/status", data={"status": "cancelled", "csrf_token": csrf(boss, page)})

    assert orders.repo().get(placed["id"])["status"] == "cancelled"
    assert ana.get(f"{page}/invoice").status_code == 404


def test_someone_elses_invoice_is_not_found(payment_log):
    ana, ben = signed_in("ana@example.test"), signed_in("ben@example.test")
    placed = paid_order(ana, payment_log)

    assert ben.get(f"/orders/{placed['id']}/invoice").status_code == 404


def test_admin_sees_the_invoice_without_the_customer_email(payment_log):
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    placed = paid_order(ana, payment_log)

    page = boss.get(f"/orders/{placed['id']}/invoice").text

    assert "Customer ID uid-ana" in page
    assert "ana@example.test" not in page


@pytest.mark.parametrize("bad_id", ["ORD-123", "0" * 15, "g" * 16, "0123456789ABCDEF", "0123456789abcdef"])
def test_odd_invoice_ids_are_not_found(bad_id):
    ana = signed_in("ana@example.test")

    assert ana.get(f"/orders/{bad_id}/invoice").status_code == 404


def test_invoice_needs_login():
    visitor = TestClient(app, base_url="https://testserver", follow_redirects=False)

    response = visitor.get("/orders/0123456789abcdef/invoice")

    assert response.status_code == 303
    assert response.headers["location"].endswith("/login")


# --- changing the password -----------------------------------------------------------

def cara_client():
    client = TestClient(app, base_url="https://testserver", follow_redirects=False)
    assert login(client, CARA).status_code == 303
    return client


def change(client, current=PASSWORD, new=NEW_PASSWORD, repeat=None, token=True):
    data = {"current_password": current, "new_password": new,
            "new_password2": new if repeat is None else repeat}
    if token:
        data["csrf_token"] = csrf(client, "/account/password")
    return client.post("/account/password", data=data)


def test_customer_changes_the_password(cara):
    client = cara_client()

    response = change(client)

    assert response.status_code == 303
    assert response.headers["location"] == "/account?done=password"
    assert cara == ["uid-cara"]
    assert USERS[CARA][0] == NEW_PASSWORD
    assert client.cookies.get("__Host-session")  # this browser stays signed in
    assert "Password changed" in client.get("/account?done=password").text


def test_wrong_current_password_is_refused_and_limited(cara):
    client = cara_client()

    for _ in range(5):
        assert change(client, current="Not-My-Password1").status_code == 401
    assert change(client).status_code == 429  # even the right password waits now
    assert cara == [] and USERS[CARA][0] == PASSWORD


@pytest.mark.parametrize("new, repeat", [
    ("short", None),                         # too short
    (NEW_PASSWORD, "Something-Else-99"),     # the two do not match
    (PASSWORD, None),                        # same as now
    (CARA, None),                            # same as the email
    ("x" * 129, None),                       # too long
])
def test_weak_or_wrong_new_passwords_are_refused(cara, new, repeat):
    client = cara_client()

    assert change(client, new=new, repeat=repeat).status_code == 400
    assert cara == []


def test_password_change_needs_csrf_token(cara):
    client = cara_client()

    assert change(client, token=False).status_code == 403
    assert cara == []


def test_password_page_needs_login():
    visitor = TestClient(app, base_url="https://testserver", follow_redirects=False)

    assert visitor.get("/account/password").status_code == 303
    assert visitor.post("/account/password", data={"current_password": "x"}).status_code == 303


def test_account_page_links_to_password_and_orders():
    page = cara_client().get("/account").text

    assert "/account/password" in page and "/orders" in page
