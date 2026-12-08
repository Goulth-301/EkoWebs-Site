"""Vendor area: add phones, change prices and stock, hide phones. Uses a fake catalog store."""
import io
import json

import pytest
from PIL import Image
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


def test_shop_uses_the_vendor_photo_when_there_is_one():
    product = json.loads((catalog.PRODUCT_DATA / "products.json").read_text(encoding="utf-8"))[0]
    variants = [v for v in json.loads((catalog.PRODUCT_DATA / "variants.json").read_text(encoding="utf-8"))
                if v["productId"] == product["id"]]

    built = catalog._build_products([product], variants, {product["id"]: "abc123"})

    assert built[0].imageUrl == f"/product/{product['id']}/image?v=abc123"


# --- the photo ------------------------------------------------------------------

def picture(fmt="PNG", size=(800, 600), mode="RGB", **save_options) -> bytes:
    output = io.BytesIO()
    Image.new(mode, size, 0 if mode == "L" else (40, 120, 90)).save(output, fmt, **save_options)
    return output.getvalue()


def upload(client, data, filename="phone.png", content_type="image/png", token=True):
    page = f"/vendor/products/{PRODUCT_ID}"
    fields = {"csrf_token": csrf(client, page)} if token else {}
    return client.post(f"{page}/photo", data=fields, files={"photo": (filename, data, content_type)})


def saved_photo(store) -> Image.Image:
    return Image.open(io.BytesIO(store.images[PRODUCT_ID]["data"]))


def test_vendor_uploads_a_photo(store):
    client = signed_in()
    create(client)

    response = upload(client, picture("PNG", (1200, 800)))

    assert response.status_code == 303
    assert response.headers["location"] == f"/vendor/products/{PRODUCT_ID}?done=photo"
    photo = saved_photo(store)
    assert photo.format == "WEBP"
    assert photo.size == (500, 333)  # fits in 500 x 500, proportions kept
    assert store.images[PRODUCT_ID]["updatedBy"] == "uid-vera"
    assert store.reloads == [1, 1]  # once for the phone, once for the photo


def test_a_new_photo_replaces_the_old_one(store):
    client = signed_in()
    create(client)

    upload(client, picture("PNG", (300, 300)))
    first = store.images[PRODUCT_ID]["version"]
    upload(client, picture("JPEG", (400, 200)), "new.jpg", "image/jpeg")

    assert len(store.images) == 1
    assert store.images[PRODUCT_ID]["version"] != first
    assert saved_photo(store).size == (400, 200)  # small photos are not blown up


def test_hidden_data_in_the_photo_is_removed(store):
    client = signed_in()
    create(client)
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # camera maker; GPS data lives in the same EXIF block
    jpeg = picture("JPEG", exif=exif.tobytes()) + b"<script>alert(1)</script>"

    assert upload(client, jpeg, "p.jpg", "image/jpeg").status_code == 303
    saved = store.images[PRODUCT_ID]["data"]
    assert b"SecretCam" not in saved and b"<script>" not in saved
    assert not saved_photo(store).getexif()


@pytest.mark.parametrize("data, filename, content_type", [
    (b"just some text, not a picture", "phone.png", "image/png"),
    (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "x.svg", "image/svg+xml"),
    (picture("GIF"), "phone.gif", "image/gif"),
    (picture("BMP"), "phone.png", "image/png"),  # wrong format behind a .png name
    (picture("PNG")[:200], "cut.png", "image/png"),  # broken file
    (b"", "empty.png", "image/png"),
])
def test_files_that_are_not_accepted_photos_are_rejected(store, data, filename, content_type):
    client = signed_in()
    create(client)

    response = upload(client, data, filename, content_type)

    assert response.status_code == 422
    assert store.images == {}


def test_too_big_photo_is_rejected(store):
    client = signed_in()
    create(client)

    response = upload(client, b"\0" * (vc.MAX_PHOTO_BYTES + 1))

    assert response.status_code == 413
    assert store.images == {}


def test_huge_image_in_a_small_file_is_rejected(store):
    client = signed_in()
    create(client)
    bomb = picture("PNG", (8000, 6000), mode="L", optimize=True)  # 48 million pixels, a few KB
    assert len(bomb) < vc.MAX_PHOTO_BYTES

    assert upload(client, bomb).status_code == 422
    assert store.images == {}


def test_two_files_at_once_are_rejected(store):
    client = signed_in()
    create(client)
    page = f"/vendor/products/{PRODUCT_ID}"
    files = [("photo", ("a.png", picture(), "image/png")), ("photo", ("b.png", picture(), "image/png"))]

    response = client.post(f"{page}/photo", data={"csrf_token": csrf(client, page)}, files=files)

    assert response.status_code == 422
    assert store.images == {}


def test_photo_upload_needs_csrf_token(store):
    client = signed_in()
    create(client)

    assert upload(client, picture(), token=False).status_code == 403
    assert store.images == {}


def test_customer_cannot_upload_or_see_the_preview(store):
    create(signed_in())
    store.set_image(PRODUCT_ID, vc.process_photo(picture()), "uid-vera")
    client = signed_in("ana@example.test")

    files = {"photo": ("phone.png", picture(), "image/png")}
    assert client.post(f"/vendor/products/{PRODUCT_ID}/photo", files=files).status_code == 403
    assert client.get(f"/vendor/products/{PRODUCT_ID}/image").status_code == 403


def test_photo_for_unknown_phone_is_not_found(store):
    client = signed_in()
    page = "/vendor/products/new"
    response = client.post("/vendor/products/no-such-phone/photo", data={"csrf_token": csrf(client, page)},
                           files={"photo": ("phone.png", picture(), "image/png")})

    assert response.status_code == 404
    assert store.images == {}


def test_vendor_removes_the_photo(store):
    client = signed_in()
    create(client)
    upload(client, picture())
    page = f"/vendor/products/{PRODUCT_ID}"

    response = post(client, f"{page}/photo/delete", {}, page)

    assert response.status_code == 303
    assert response.headers["location"] == f"{page}?done=photo_removed"
    assert store.images == {}


def test_edit_page_shows_the_photo_card(store):
    client = signed_in()
    create(client)
    page = f"/vendor/products/{PRODUCT_ID}"

    assert "Remove photo" not in client.get(page).text
    upload(client, picture())
    text = client.get(page).text

    assert f"/vendor/products/{PRODUCT_ID}/image?v=" in text
    assert "Remove photo" in text
    assert client.get(f"/vendor/products/{PRODUCT_ID}/image").headers["content-type"] == "image/webp"


def test_shop_serves_the_photo_only_for_phones_in_the_shop(store):
    shop_id = catalog.PRODUCTS[0].id  # a phone that is in the shop
    store.products[shop_id] = {"id": shop_id}
    store.set_image(shop_id, vc.process_photo(picture()), "uid-vera")
    store.products["hidden-phone"] = {"id": "hidden-phone"}
    store.set_image("hidden-phone", vc.process_photo(picture()), "uid-vera")
    visitor = TestClient(app, base_url="https://testserver", follow_redirects=False)

    response = visitor.get(f"/product/{shop_id}/image")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    assert "public" in response.headers["cache-control"]
    assert visitor.get("/product/hidden-phone/image").status_code == 404  # not in the shop
