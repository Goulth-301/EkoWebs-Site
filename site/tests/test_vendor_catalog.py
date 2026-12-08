"""Vendor area: add phones, change prices and stock, hide phones. Uses a fake catalog store."""
import json

import pytest
from fastapi.testclient import TestClient

from conftest import PASSWORD, USERS, csrf, login
from src.app import catalog
from src.app import vendor_catalog as vc
from src.app.main import app

VENDOR = "vera@example.test"
NEW_PHONE = {
    "name": "Pixel 12 Pro", "brand": "Google",
    "description": "Big bright screen, a great camera and a battery for two days.",
    "useCases": "everyday, photography", "tags": "5g, android",
    "screenInches": "6.3", "chip": "Tensor G6", "mainCameraMP": "50", "has5G": "yes", "os": "android",
    "ramGB": "12", "storageGB": "256", "color": "Obsidian",
    "pricePLN": "3999,00", "priceUSD": "999.00", "stock": "10",
}
PRODUCT_ID = "pixel-12-pro"
FIRST_SKU = "PIXEL-12-PRO-12-256-OBSIDI"


@pytest.fixture(autouse=True)
def vendor_user():
    USERS[VENDOR] = (PASSWORD, "uid-vera", "vendor")
    yield
    USERS.pop(VENDOR, None)


@pytest.fixture(autouse=True)
def store(monkeypatch):
    """A fake catalog store, and a counter of how many times the shop reloaded its catalog."""
    repo = vc.MemoryCatalogRepo()
    repo.reloads = []
    vc.use_repo(repo)
    monkeypatch.setattr(catalog, "reload", lambda: repo.reloads.append(1))
    yield repo
    vc.use_repo(None)


def signed_in(email=VENDOR):
    client = TestClient(app, base_url="https://testserver", follow_redirects=False)
    assert login(client, email).status_code == 303
    return client


def post(client, path, data, page):
    return client.post(path, data={**data, "csrf_token": csrf(client, page)})


def create(client, **changes):
    return post(client, "/vendor/products/new", {**NEW_PHONE, **changes}, "/vendor/products/new")


# --- adding a phone -----------------------------------------------------------

def test_vendor_adds_a_phone(store):
    response = create(signed_in())

    assert response.status_code == 303
    assert response.headers["location"] == f"/vendor/products/{PRODUCT_ID}?done=created"
    product = store.products[PRODUCT_ID]
    assert product["brand"] == "google"
    assert product["useCases"] == ["everyday", "photography"]
    variant = store.variants[FIRST_SKU]
    assert variant["pricePLN"] == 399900 and variant["priceUSD"] == 99900 and variant["stock"] == 10
    assert store.reloads == [1]  # the shop sees the new phone


def test_admin_can_also_add_a_phone(store):
    assert create(signed_in("boss@example.test")).status_code == 303


def test_html_in_the_description_is_rejected(store):
    response = create(signed_in(), description="<script>alert(1)</script> and more text here")

    assert response.status_code == 422
    assert "<script>alert" not in response.text  # shown escaped, never as HTML
    assert store.products == {}


@pytest.mark.parametrize("field, value", [
    ("ramGB", "7"), ("storageGB", "100"), ("pricePLN", "0"), ("pricePLN", "abc"),
    ("priceUSD", "-5"), ("stock", "-1"), ("stock", "1.5"), ("useCases", "dancing"),
    ("os", "windows"), ("screenInches", "12"), ("name", "!"), ("color", "!!!"),
])
def test_invalid_values_are_rejected(store, field, value):
    assert create(signed_in(), **{field: value}).status_code == 422
    assert store.products == {} and store.variants == {}


def test_same_phone_twice_is_a_conflict(store):
    client = signed_in()

    assert create(client).status_code == 303
    assert create(client).status_code == 409
    assert len(store.products) == 1


def test_adding_needs_csrf_token(store):
    client = signed_in()
    response = client.post("/vendor/products/new", data=NEW_PHONE)

    assert response.status_code == 403
    assert store.products == {}


def test_customer_cannot_add_phones(store):
    client = signed_in("ana@example.test")

    assert client.get("/vendor/products/new").status_code == 403
    assert client.post("/vendor/products/new", data=NEW_PHONE).status_code == 403
    assert store.products == {}


# --- editing ------------------------------------------------------------------

def test_vendor_changes_price_and_stock(store):
    client = signed_in()
    create(client)
    page = f"/vendor/products/{PRODUCT_ID}"

    response = post(client, f"/vendor/variants/{FIRST_SKU}",
                    {"productId": PRODUCT_ID, "pricePLN": "3499", "priceUSD": "899", "stock": "3", "active": "on"}, page)

    assert response.status_code == 303
    variant = store.variants[FIRST_SKU]
    assert (variant["pricePLN"], variant["priceUSD"], variant["stock"], variant["active"]) == (349900, 89900, 3, True)


def test_unchecked_box_takes_a_variant_off_sale(store):
    client = signed_in()
    create(client)

    post(client, f"/vendor/variants/{FIRST_SKU}",
         {"productId": PRODUCT_ID, "pricePLN": "3999", "priceUSD": "999", "stock": "10"}, f"/vendor/products/{PRODUCT_ID}")

    assert store.variants[FIRST_SKU]["active"] is False


def test_bad_price_update_is_rejected(store):
    client = signed_in()
    create(client)

    response = post(client, f"/vendor/variants/{FIRST_SKU}",
                    {"productId": PRODUCT_ID, "pricePLN": "0", "priceUSD": "999", "stock": "10", "active": "on"},
                    f"/vendor/products/{PRODUCT_ID}")

    assert response.status_code == 422
    assert store.variants[FIRST_SKU]["pricePLN"] == 399900


def test_vendor_hides_and_shows_a_phone(store):
    client = signed_in()
    create(client)
    page = f"/vendor/products/{PRODUCT_ID}"

    post(client, f"{page}/active", {"active": "no"}, page)
    assert store.products[PRODUCT_ID]["active"] is False
    post(client, f"{page}/active", {"active": "yes"}, page)
    assert store.products[PRODUCT_ID]["active"] is True


def test_vendor_adds_a_variant_once(store):
    client = signed_in()
    create(client)
    page = f"/vendor/products/{PRODUCT_ID}"
    variant = {"ramGB": "16", "storageGB": "512", "color": "porcelain", "pricePLN": "4999", "priceUSD": "1199", "stock": "5"}

    assert post(client, f"{page}/variants", variant, page).status_code == 303
    assert post(client, f"{page}/variants", variant, page).status_code == 409
    assert len(store.variants) == 2


def test_unknown_product_or_variant_is_not_found(store):
    client = signed_in()
    create(client)
    page = f"/vendor/products/{PRODUCT_ID}"

    assert client.get("/vendor/products/no-such-phone").status_code == 404
    assert client.get("/vendor/products/..%2fadmin").status_code == 404
    response = post(client, "/vendor/variants/NO-SUCH-SKU",
                    {"productId": PRODUCT_ID, "pricePLN": "1", "priceUSD": "1", "stock": "1"}, page)
    assert response.status_code == 404


def test_catalog_list_page_shows_phones(store):
    client = signed_in()
    create(client)

    page = client.get("/vendor")

    assert page.status_code == 200
    assert "Pixel 12 Pro" in page.text


# --- the shop's catalog ---------------------------------------------------------

def test_shop_skips_a_phone_without_variants():
    product = json.loads((catalog.PRODUCT_DATA / "products.json").read_text(encoding="utf-8"))[0]

    assert catalog._build_products([product], []) == ()
