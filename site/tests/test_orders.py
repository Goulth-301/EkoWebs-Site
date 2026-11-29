"""Tests for orders: server-side pricing, access control and the tamper-evident ledger."""
import copy
import json
import logging

import pytest
from fastapi.testclient import TestClient

from conftest import login
from src.app import auth, catalog, ledger, orders
from src.app.main import app

SECRET = "unit-test-secret-" + "k" * 32


def pick_variant(min_stock=3):
    for product in catalog.PRODUCTS:
        for variant in product.variants:
            if variant.stock >= min_stock:
                return product, variant
    raise AssertionError("no variant with enough stock in the test catalog")


def signed_in(email):
    client = TestClient(app, base_url="https://testserver", follow_redirects=False)
    login(client, email)
    client.get("/checkout")  # visiting a page gives us a CSRF token to send in the header
    client.token = client.cookies.get("__Host-csrf")
    return client


def order(client, items, token=True, content_type="application/json", raw=None):
    headers = {"Content-Type": content_type}
    if token:
        headers["X-CSRF-Token"] = client.token
    body = raw if raw is not None else json.dumps({"items": items})
    return client.post("/api/orders", content=body, headers=headers)


# --- placing orders -------------------------------------------------------

def test_price_comes_from_the_server_not_the_browser():
    product, variant = pick_variant()
    ana = signed_in("ana@example.test")
    body = {"items": [{"sku": variant.sku, "qty": 2, "pricePLN": 1, "unitPricePLN": 1, "totalPLN": 1}],
            "totalPLN": 1}
    r = ana.post("/api/orders", content=json.dumps(body),
                 headers={"Content-Type": "application/json", "X-CSRF-Token": ana.token})
    assert r.status_code == 201
    assert r.json()["totalPLN"] == variant.pricePLN * 2
    saved = orders.repo().get(r.json()["id"])
    assert saved["items"][0]["unitPricePLN"] == variant.pricePLN
    assert saved["items"][0]["name"] == product.name


def test_orders_need_login_and_csrf_token():
    _, variant = pick_variant()
    anonymous = TestClient(app, base_url="https://testserver", follow_redirects=False)
    r = anonymous.post("/api/orders", json={"items": [{"sku": variant.sku, "qty": 1}]})
    assert r.status_code == 401
    ana = signed_in("ana@example.test")
    assert order(ana, [{"sku": variant.sku, "qty": 1}], token=False).status_code == 403
    ana.token = "x" * 30
    assert order(ana, [{"sku": variant.sku, "qty": 1}]).status_code == 403
    assert orders.repo().orders == {}


@pytest.mark.parametrize("items", [
    [], "nope", None, [{"sku": "NOPE-SKU", "qty": 1}], [{"qty": 1}], [{"sku": 5, "qty": 1}],
    [{"sku": "A" * 41, "qty": 1}], [1, 2], [{"sku": "x", "qty": 0}],
])
def test_bad_items_are_rejected(items):
    ana = signed_in("ana@example.test")
    assert order(ana, items).status_code == 422
    assert orders.repo().orders == {}


@pytest.mark.parametrize("qty", [0, -1, 21, 1000, "2", 1.5, True, None])
def test_bad_quantities_are_rejected(qty):
    _, variant = pick_variant()
    ana = signed_in("ana@example.test")
    assert order(ana, [{"sku": variant.sku, "qty": qty}]).status_code == 422


def test_duplicates_too_many_lines_and_bad_bodies():
    _, variant = pick_variant()
    ana = signed_in("ana@example.test")
    assert order(ana, [{"sku": variant.sku, "qty": 1}] * 2).status_code == 422
    assert order(ana, [{"sku": variant.sku, "qty": 1}] * 11).status_code == 422
    assert order(ana, [], raw="not json").status_code == 400
    assert order(ana, [], raw="x" * 5000).status_code == 400
    assert order(ana, [], content_type="text/plain", raw="{}").status_code == 400


def test_cannot_order_more_than_stock():
    product = next(p for p in catalog.PRODUCTS for v in p.variants if 0 < v.stock < 20)
    variant = next(v for v in product.variants if 0 < v.stock < 20)
    ana = signed_in("ana@example.test")
    assert order(ana, [{"sku": variant.sku, "qty": variant.stock + 1}]).status_code == 409


def test_orders_per_hour_are_limited():
    _, variant = pick_variant()
    ana = signed_in("ana@example.test")
    for _ in range(10):
        assert order(ana, [{"sku": variant.sku, "qty": 1}]).status_code == 201
    assert order(ana, [{"sku": variant.sku, "qty": 1}]).status_code == 429


def test_order_contains_no_personal_data():
    _, variant = pick_variant()
    ana = signed_in("ana@example.test")
    oid = order(ana, [{"sku": variant.sku, "qty": 1}]).json()["id"]
    text = json.dumps(orders.repo().get(oid)) + json.dumps(orders.repo().ledger_entries())
    assert "ana@example.test" not in text and "@" not in text


def test_ledger_key_missing_fails_closed(monkeypatch):
    monkeypatch.setenv("ORDERS_SOURCE", "firestore")
    monkeypatch.delenv("LEDGER_SECRET")
    with pytest.raises(orders.OrdersUnavailable):
        orders.ledger_secret()


# --- who can see an order -------------------------------------------------

def test_user_cannot_read_another_users_order():
    _, variant = pick_variant()
    ana, ben, boss = (signed_in(e) for e in ("ana@example.test", "ben@example.test", "boss@example.test"))
    oid = order(ana, [{"sku": variant.sku, "qty": 1}]).json()["id"]
    assert ana.get(f"/orders/{oid}").status_code == 200
    assert ben.get(f"/orders/{oid}").status_code == 404      # same answer as "does not exist"
    assert ben.get("/orders/" + "0" * 16).status_code == 404
    assert boss.get(f"/orders/{oid}").status_code == 200     # admins may look
    assert oid not in ben.get("/orders").text and oid in ana.get("/orders").text


def test_logged_out_cannot_see_orders():
    anonymous = TestClient(app, base_url="https://testserver", follow_redirects=False)
    for path in ("/orders", "/orders/" + "a" * 16):
        assert anonymous.get(path).status_code == 303


@pytest.mark.parametrize("bad_id", ["..%2f..%2fadmin", "A" * 16, "zz", "a" * 17, "%2e%2e", "a%2fb"])
def test_odd_order_ids_are_just_not_found(bad_id):
    ana = signed_in("ana@example.test")
    assert ana.get(f"/orders/{bad_id}").status_code == 404


def test_only_admin_can_open_the_ledger_page():
    anonymous = TestClient(app, base_url="https://testserver", follow_redirects=False)
    assert anonymous.get("/admin/ledger").status_code == 303
    assert signed_in("ana@example.test").get("/admin/ledger").status_code == 403
    assert signed_in("boss@example.test").get("/admin/ledger").status_code == 200


# --- the ledger -----------------------------------------------------------

def make_ledger(count=4):
    repo = orders.MemoryRepo()
    for number in range(count):
        item = {"id": f"{number:016x}", "uid": f"u{number}", "items": [{"sku": "S", "qty": 1, "unitPricePLN": 1000}],
                "totalPLN": 1000, "status": "placed", "createdAt": f"2026-11-29T10:0{number}:00+00:00",
                "updatedAt": f"2026-11-29T10:0{number}:00+00:00"}
        repo.create(item, SECRET)
    return repo


def check(repo, secret=SECRET):
    return ledger.verify(secret, repo.ledger_entries(), repo.all_orders(), repo.head())


def test_untouched_ledger_is_ok():
    result = check(make_ledger())
    assert result["ok"] and result["entries"] == 4 and result["problems"] == []


def test_changing_an_order_is_detected():
    repo = make_ledger()
    repo.orders["0000000000000001"]["totalPLN"] = 1
    result = check(repo)
    assert not result["ok"] and "modified" in result["problems"][0]


def test_changing_a_ledger_entry_is_detected():
    repo = make_ledger()
    repo.entries[1]["record"]["orderDigest"] = "f" * 64
    assert any("content was changed" in p for p in check(repo)["problems"])


def test_deleting_a_middle_entry_is_detected():
    repo = make_ledger()
    del repo.entries[1]
    assert not check(repo)["ok"]


def test_deleting_the_last_entry_is_detected_by_the_head():
    repo = make_ledger()
    repo.entries.pop()
    assert any("head" in p for p in check(repo)["problems"])


def test_reordering_entries_is_detected():
    repo = make_ledger()
    repo.entries[1], repo.entries[2] = repo.entries[2], repo.entries[1]
    repo.entries[1]["seq"], repo.entries[2]["seq"] = 2, 3
    assert not check(repo)["ok"]


def test_deleting_an_order_or_adding_a_secret_order_is_detected():
    repo = make_ledger()
    del repo.orders["0000000000000002"]
    assert any("deleted" in p for p in check(repo)["problems"])
    repo = make_ledger()
    repo.orders["ffffffffffffffff"] = copy.deepcopy(repo.orders["0000000000000000"]) | {"id": "ffffffffffffffff"}
    assert any("no ledger entry" in p for p in check(repo)["problems"])


def test_attacker_without_the_key_cannot_rebuild_the_chain():
    repo = make_ledger()
    repo.orders["0000000000000001"]["totalPLN"] = 1
    forged = []  # attacker recomputes every hash with a guessed key
    prev_seq, prev_hash = 0, ledger.GENESIS
    for number, item in enumerate(sorted(repo.orders.values(), key=lambda o: o["id"])):
        entry = ledger.make_entry("attacker-guess", prev_seq, prev_hash, ledger.make_record(item, "created", item["createdAt"]))
        forged.append(entry)
        prev_seq, prev_hash = entry["seq"], entry["hash"]
    repo.entries, repo.head_value = forged, {"seq": prev_seq, "hash": prev_hash}
    assert not check(repo)["ok"]


def test_admin_page_shows_intact_then_broken():
    _, variant = pick_variant()
    ana, boss = signed_in("ana@example.test"), signed_in("boss@example.test")
    for _ in range(2):
        order(ana, [{"sku": variant.sku, "qty": 1}])
    assert "Ledger intact" in boss.get("/admin/ledger").text
    first = next(iter(orders.repo().orders))
    orders.repo().orders[first]["totalPLN"] = 1   # tampering with the database
    page = boss.get("/admin/ledger").text
    assert "Problems found" in page and "modified after it was recorded" in page


def test_ledger_head_is_logged_as_an_anchor(caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    _, variant = pick_variant()
    order(signed_in("ana@example.test"), [{"sku": variant.sku, "qty": 1}])
    assert "LEDGER appended seq=1 hash=" in caplog.text
    assert "ana@example.test" not in caplog.text


def test_nicedate_formats_iso_and_survives_bad_input():
    from src.app.order_routes import nicedate

    assert nicedate("2026-11-29T19:35:01+00:00") == "29 Nov 2026, 19:35 UTC"
    assert nicedate("2026-11-29T20:35:01+01:00") == "29 Nov 2026, 19:35 UTC"
    assert nicedate("not a date") == "not a date"
