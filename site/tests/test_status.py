"""Order status changes: who may do what, and every change is recorded in the ledger."""
import pytest

from src.app import auth, orders
from test_orders import order, pick_variant, signed_in


def place(client):
    _, variant = pick_variant()
    return order(client, [{"sku": variant.sku, "qty": 1}]).json()["id"]


def form_token(client, oid):
    client.get(f"/orders/{oid}")  # makes sure the CSRF cookie is set
    return client.cookies.get("__Host-csrf")


def set_status(client, oid, status, token=True):
    data = {"status": status}
    if token:
        data["csrf_token"] = form_token(client, oid)
    return client.post(f"/admin/orders/{oid}/status", data=data)


def cancel(client, oid, token=True):
    return client.post(f"/orders/{oid}/cancel", data={"csrf_token": form_token(client, oid)} if token else {})


def status_of(oid):
    return orders.repo().get(oid)["status"]


# --- the life cycle ---------------------------------------------------------

def test_admin_moves_an_order_through_the_whole_life_cycle():
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    for step in ("paid", "shipped", "delivered"):
        assert set_status(boss, oid, step).status_code == 303
        assert status_of(oid) == step
    assert "Delivered" in ana.get(f"/orders/{oid}").text
    assert orders.verify_ledger()["ok"]


@pytest.mark.parametrize("path", [
    ["shipped"], ["delivered"], ["paid", "delivered"], ["paid", "placed"],
    ["cancelled", "paid"], ["paid", "shipped", "delivered", "cancelled"],
])
def test_skipping_or_going_back_is_refused(path):
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    for step in path[:-1]:
        assert set_status(boss, oid, step).status_code == 303
    before = status_of(oid)
    assert set_status(boss, oid, path[-1]).status_code == 409
    assert status_of(oid) == before


@pytest.mark.parametrize("bad", ["", "refunded", "PAID", "paid; DROP", "x" * 500])
def test_unknown_statuses_are_refused(bad):
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    assert set_status(boss, oid, bad).status_code in (409, 422)
    assert status_of(oid) == "placed"


# --- who may change it ------------------------------------------------------

def test_customers_cannot_use_the_admin_route():
    ana = signed_in("ana@example.test")
    oid = place(ana)
    assert ana.post(f"/admin/orders/{oid}/status", data={"status": "paid", "csrf_token": "x"}).status_code == 403
    assert status_of(oid) == "placed"
    anonymous = signed_in("ana@example.test")
    anonymous.cookies.clear()
    assert anonymous.post(f"/admin/orders/{oid}/status", data={"status": "paid"}).status_code == 303


def test_customer_can_cancel_own_placed_order():
    ana = signed_in("ana@example.test")
    oid = place(ana)
    assert cancel(ana, oid).status_code == 303
    assert status_of(oid) == "cancelled"
    assert orders.verify_ledger()["ok"]


def test_customer_cannot_cancel_after_payment():
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    set_status(boss, oid, "paid")
    assert cancel(ana, oid).status_code == 409
    assert status_of(oid) == "paid"


def test_customer_cannot_cancel_someone_elses_order():
    ana, ben = signed_in("ana@example.test"), signed_in("ben@example.test")
    oid = place(ana)
    assert ben.post(f"/orders/{oid}/cancel", data={"csrf_token": ben.token}).status_code == 404
    assert status_of(oid) == "placed"


def test_customer_cannot_pick_a_status_through_the_cancel_route():
    ana = signed_in("ana@example.test")
    oid = place(ana)
    ana.post(f"/orders/{oid}/cancel", data={"status": "delivered", "csrf_token": form_token(ana, oid)})
    assert status_of(oid) == "cancelled"  # the route always means "cancel", whatever is sent


def test_status_changes_need_the_csrf_token():
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    assert set_status(boss, oid, "paid", token=False).status_code == 403
    assert cancel(ana, oid, token=False).status_code == 403
    assert status_of(oid) == "placed"


def test_unknown_or_odd_order_ids_are_not_found():
    boss = signed_in("boss@example.test")
    for oid in ("0" * 16, "../x", "A" * 16):
        assert boss.post(f"/admin/orders/{oid}/status", data={"status": "paid", "csrf_token": boss.token}).status_code == 404


# --- the ledger records every change ----------------------------------------

def test_every_change_adds_a_ledger_entry_and_keeps_the_chain_valid(caplog):
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    set_status(boss, oid, "paid")
    set_status(boss, oid, "shipped")
    events = [entry["record"]["event"] for entry in orders.repo().ledger_entries()]
    assert events == ["created", "status:paid", "status:shipped"]
    assert orders.verify_ledger()["ok"]


def test_changing_the_status_directly_in_the_database_is_detected():
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    set_status(boss, oid, "paid")
    orders.repo().orders[oid]["status"] = "delivered"  # an attacker with database access
    result = orders.verify_ledger()
    assert not result["ok"] and any("modified" in problem for problem in result["problems"])


def test_a_refused_change_writes_nothing():
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    set_status(boss, oid, "delivered")  # refused: skips steps
    assert [e["record"]["event"] for e in orders.repo().ledger_entries()] == ["created"]


def test_missing_ledger_key_fails_closed(monkeypatch):
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    monkeypatch.setenv("ORDERS_SOURCE", "firestore")
    monkeypatch.delenv("LEDGER_SECRET")
    assert set_status(boss, oid, "paid").status_code == 503
    assert status_of(oid) == "placed"


# --- pages ------------------------------------------------------------------

def test_pages_show_the_right_controls():
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    oid = place(ana)
    assert "Cancel this order" in ana.get(f"/orders/{oid}").text
    assert "Change status" not in ana.get(f"/orders/{oid}").text
    assert "Change status" in boss.get(f"/orders/{oid}").text
    assert "Cancel this order" not in boss.get(f"/orders/{oid}").text
    assert oid in boss.get("/admin/orders").text
    assert ana.get("/admin/orders").status_code == 403
    set_status(boss, oid, "paid")
    assert "Cancel this order" not in ana.get(f"/orders/{oid}").text


def test_transition_table_has_no_way_out_of_final_states():
    assert orders.TRANSITIONS["delivered"] == set() and orders.TRANSITIONS["cancelled"] == set()
    assert set(orders.TRANSITIONS) == set(orders.STATUSES)


# --- the rules themselves (second layer, in case a route is ever added carelessly) ---

ANA = auth.User(uid="uid-ana", email="ana@example.test", role="customer")
BEN = auth.User(uid="uid-ben", email="ben@example.test", role="customer")
BOSS = auth.User(uid="uid-boss", email="boss@example.test", role="admin")


def test_rules_refuse_a_customer_touching_another_customers_order():
    oid = place(signed_in("ana@example.test"))
    with pytest.raises(orders.OrderError) as error:
        orders.change_status(BEN, oid, "cancelled")
    assert error.value.status == 404 and status_of(oid) == "placed"


def test_rules_refuse_a_customer_choosing_any_status_but_cancel():
    oid = place(signed_in("ana@example.test"))
    for wanted in ("paid", "shipped", "delivered"):
        with pytest.raises(orders.OrderError) as error:
            orders.change_status(ANA, oid, wanted)
        assert error.value.status in (403, 409)  # 403 customer rule, 409 life-cycle rule
    assert status_of(oid) == "placed"


def test_rules_let_the_owner_cancel_and_the_admin_do_anything_allowed():
    oid = place(signed_in("ana@example.test"))
    assert orders.change_status(ANA, oid, "cancelled")["status"] == "cancelled"
    oid2 = place(signed_in("ana@example.test"))
    assert orders.change_status(BOSS, oid2, "paid")["status"] == "paid"
