"""Vendor area: staff who manage the catalog (role "vendor"; admins too).

Access: every path under /vendor needs the vendor or admin role (see auth.decide).
Rules:
- Every form needs the CSRF token.
- Every value is checked with the catalog rules (vendor_catalog) before it is saved.
- Products and variants are never deleted, only hidden (active = False).
- One photo per phone: uploaded as a normal HTML form (multipart), 2 MB at most,
  re-drawn as WebP by vendor_catalog.process_photo. The vendor can remove it.
- Each change goes to the security log, and the shop's catalog is reloaded.
"""
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from src.app import auth, catalog
from src.app import vendor_catalog as vc
from src.app.account import render

router = APIRouter()
PRODUCT_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKU_RE = re.compile(r"^[A-Z0-9]+(-[A-Z0-9]+)*$")
EXPIRED = "Your form expired. Please try again."
UNAVAILABLE = "The catalog is temporarily unavailable. Please try again later."
NOTICES = {
    "created": "Phone added. It is now in the shop.",
    "saved": "Changes saved.",
    "variant": "Variant added.",
    "photo": "Photo saved. The shop shows it now.",
    "photo_removed": "Photo removed.",
}
# The whole upload: the photo plus room for the CSRF token and the multipart headers.
MAX_UPLOAD_BODY = vc.MAX_PHOTO_BYTES + 16 * 1024
OPTIONS = {"use_cases": vc.USE_CASES, "ram_options": vc.RAM_OPTIONS, "storage_options": vc.STORAGE_OPTIONS}


# --- helpers ---------------------------------------------------------------

def refresh_shop() -> None:
    """Reload the shop's catalog so customers see the change."""
    try:
        catalog.reload()
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_reload outcome=failed reason=%s", type(exc).__name__)


def log_change(request: Request, action: str, target: str) -> None:
    user = request.state.user
    auth.log_event(f"catalog_{action}", "success", request, email=user.email, uid=user.uid)
    auth.log.info("SECURITY event=catalog_%s target=%s by=%s", action, target, user.uid)


def log_rejected(request: Request, action: str, outcome: str) -> None:
    user = request.state.user
    auth.log_event(f"catalog_{action}", outcome, request, email=user.email, uid=user.uid)


def form_values(form: dict | None) -> dict:
    """What the vendor typed, to show it again after an error (never the CSRF token)."""
    return {key: value for key, value in (form or {}).items() if key != "csrf_token"}


def variant_from_form(form: dict, product_id: str) -> tuple[dict | None, str | None]:
    ram = vc.parse_int(form.get("ramGB", ""))
    storage = vc.parse_int(form.get("storageGB", ""))
    color = vc.slugify(form.get("color", ""))
    price_pln = vc.parse_money(form.get("pricePLN", ""))
    price_usd = vc.parse_money(form.get("priceUSD", ""))
    stock = vc.parse_int(form.get("stock", ""))
    if None in (ram, storage, price_pln, price_usd, stock) or not color:
        return None, "Fill in RAM, storage, color, both prices and stock with valid values."
    try:
        variant = vc.PhoneVariant(
            sku=vc.make_sku(product_id, ram, storage, color), productId=product_id,
            ramGB=ram, storageGB=storage, color=color,
            priceUSD=price_usd, pricePLN=price_pln, stock=stock,
        )
    except ValidationError as exc:
        return None, vc.first_error(exc)
    return variant.model_dump(), None


def product_from_form(form: dict) -> tuple[dict | None, str | None]:
    name = form.get("name", "").strip()
    if len(vc.slugify(name)) < 2:
        return None, "The name needs at least two letters or numbers."
    screen = vc.parse_float(form.get("screenInches", ""))
    camera = vc.parse_int(form.get("mainCameraMP", ""))
    if screen is None or camera is None:
        return None, "Enter the screen size (for example 6.3) and the main camera in MP (for example 50)."
    data = {
        "id": vc.slugify(name),
        "name": name,
        "brand": vc.slugify(form.get("brand", "")),
        "description": form.get("description", "").strip(),
        "useCases": vc.parse_list(form.get("useCases", "")),
        "tags": vc.parse_list(form.get("tags", "")),
        "specs": {
            "screenInches": screen,
            "chip": form.get("chip", "").strip(),
            "mainCameraMP": camera,
            "has5G": form.get("has5G") == "yes",
            "os": form.get("os", ""),
        },
    }
    try:
        product = vc.PhoneProduct.model_validate(data)
    except ValidationError as exc:
        return None, vc.first_error(exc)
    return product.model_dump(), None


async def read_photo_form(request: Request) -> tuple[dict | None, bytes, str | None]:
    """Read the photo form: (text fields, photo bytes, problem).

    problem is None, "too_big" or "bad". The body size is checked BEFORE anything
    is parsed, and the parser accepts one file and two text fields at most.
    """
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "multipart/form-data":
        return None, b"", "bad"
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        return None, b"", "bad"
    if int(length) > MAX_UPLOAD_BODY:
        return None, b"", "too_big"
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_UPLOAD_BODY:
            return None, b"", "too_big"

    async def replay():
        yield body
        yield b""

    try:
        parsed = await MultiPartParser(request.headers, replay(), max_files=1, max_fields=2,
                                       max_part_size=1024).parse()
    except MultiPartException:
        return None, b"", "bad"
    try:
        fields = {key: value for key, value in parsed.items() if isinstance(value, str)}
        upload = parsed.get("photo")
        data = await upload.read(vc.MAX_PHOTO_BYTES + 1) if isinstance(upload, UploadFile) else b""
    finally:
        await parsed.close()
    return fields, data, None


def photo_response(image: dict | None, cache: str) -> Response:
    if image is None:
        raise HTTPException(status_code=404)
    return Response(image["data"], media_type="image/webp",
                    headers={"Cache-Control": cache, "Content-Disposition": "inline"})


def new_page(request: Request, status: int = 200, error: str | None = None, form: dict | None = None):
    return render(request, "vendor_product_new.html", status, error=error,
                  form=form_values(form), active_page="vendor", **OPTIONS)


def product_page(request: Request, product_id: str, status: int = 200,
                 error: str | None = None, notice: str | None = None):
    if not PRODUCT_ID_RE.match(product_id):
        raise HTTPException(status_code=404)
    try:
        product = vc.repo().get_product(product_id)
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_read outcome=unavailable reason=%s", type(exc).__name__)
        return render(request, "vendor.html", 503, products=[], error=UNAVAILABLE, active_page="vendor")
    if product is None:
        raise HTTPException(status_code=404)
    for variant in product["variants"]:  # prices as text for the form, e.g. 399900 -> "3999.00"
        variant["pricePLN_text"] = f"{variant['pricePLN'] / 100:.2f}"
        variant["priceUSD_text"] = f"{variant['priceUSD'] / 100:.2f}"
    try:
        photo_version = vc.repo().image_version(product_id)
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_photo_read outcome=unavailable reason=%s", type(exc).__name__)
        photo_version = None
    shop_product = catalog.find_product(product_id)
    return render(request, "vendor_product.html", status, product=product, error=error,
                  notice=notice, active_page="vendor", photo_version=photo_version,
                  shop_photo=shop_product.imageUrl if shop_product else None, **OPTIONS)


# --- pages -------------------------------------------------------------------

@router.get("/vendor", include_in_schema=False)
async def vendor_home(request: Request):
    try:
        products = vc.repo().list_products()
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_read outcome=unavailable reason=%s", type(exc).__name__)
        return render(request, "vendor.html", 503, products=[], error=UNAVAILABLE, active_page="vendor")
    notice = NOTICES.get(request.query_params.get("done", ""))
    return render(request, "vendor.html", products=products, notice=notice, active_page="vendor")


@router.get("/vendor/products/new", include_in_schema=False)
async def new_product_page(request: Request):
    return new_page(request)


@router.post("/vendor/products/new", include_in_schema=False)
async def create_product(request: Request):
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        log_rejected(request, "create", "csrf_rejected")
        return new_page(request, 403, EXPIRED, form)

    product, error = product_from_form(form)
    variant = None
    if product:
        variant, error = variant_from_form(form, product["id"])
    if error:
        log_rejected(request, "create", "invalid")
        return new_page(request, 422, error, form)

    try:
        vc.repo().create_product(product, variant)
    except vc.CatalogConflict:
        return new_page(request, 409, "A phone with this name already exists.", form)
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_create outcome=failed reason=%s", type(exc).__name__)
        return new_page(request, 503, UNAVAILABLE, form)

    log_change(request, "create", product["id"])
    refresh_shop()
    return RedirectResponse(f"/vendor/products/{product['id']}?done=created", status_code=303)


@router.get("/vendor/products/{product_id}", include_in_schema=False)
async def edit_product_page(request: Request, product_id: str):
    return product_page(request, product_id, notice=NOTICES.get(request.query_params.get("done", "")))


@router.post("/vendor/products/{product_id}/active", include_in_schema=False)
async def set_product_active(request: Request, product_id: str):
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        log_rejected(request, "visibility", "csrf_rejected")
        return product_page(request, product_id, 403, EXPIRED)
    if not PRODUCT_ID_RE.match(product_id) or form.get("active") not in ("yes", "no"):
        raise HTTPException(status_code=404)
    try:
        vc.repo().set_product_active(product_id, form["active"] == "yes")
    except vc.CatalogNotFound:
        raise HTTPException(status_code=404) from None
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_visibility outcome=failed reason=%s", type(exc).__name__)
        return product_page(request, product_id, 503, UNAVAILABLE)
    log_change(request, "show" if form["active"] == "yes" else "hide", product_id)
    refresh_shop()
    return RedirectResponse(f"/vendor/products/{product_id}?done=saved", status_code=303)


@router.post("/vendor/products/{product_id}/variants", include_in_schema=False)
async def add_variant(request: Request, product_id: str):
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        log_rejected(request, "add_variant", "csrf_rejected")
        return product_page(request, product_id, 403, EXPIRED)
    if not PRODUCT_ID_RE.match(product_id):
        raise HTTPException(status_code=404)
    variant, error = variant_from_form(form, product_id)
    if error:
        log_rejected(request, "add_variant", "invalid")
        return product_page(request, product_id, 422, error)
    try:
        vc.repo().add_variant(variant)
    except vc.CatalogNotFound:
        raise HTTPException(status_code=404) from None
    except vc.CatalogConflict:
        return product_page(request, product_id, 409, "This phone already has that RAM, storage and color.")
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_add_variant outcome=failed reason=%s", type(exc).__name__)
        return product_page(request, product_id, 503, UNAVAILABLE)
    log_change(request, "add_variant", variant["sku"])
    refresh_shop()
    return RedirectResponse(f"/vendor/products/{product_id}?done=variant", status_code=303)


@router.post("/vendor/variants/{sku}", include_in_schema=False)
async def update_variant(request: Request, sku: str):
    form = await auth.read_form(request)
    product_id = (form or {}).get("productId", "")
    if not SKU_RE.match(sku) or not PRODUCT_ID_RE.match(product_id):
        raise HTTPException(status_code=404)
    if form is None or not auth.csrf_ok(request, form):
        log_rejected(request, "update_variant", "csrf_rejected")
        return product_page(request, product_id, 403, EXPIRED)

    price_pln = vc.parse_money(form.get("pricePLN", ""))
    price_usd = vc.parse_money(form.get("priceUSD", ""))
    stock = vc.parse_int(form.get("stock", ""))
    if None in (price_pln, price_usd, stock):
        log_rejected(request, "update_variant", "invalid")
        return product_page(request, product_id, 422, "Enter both prices and the stock with valid numbers.")
    try:
        changes = vc.VariantUpdate(priceUSD=price_usd, pricePLN=price_pln, stock=stock,
                                   active=form.get("active") == "on").model_dump()
    except ValidationError as exc:
        log_rejected(request, "update_variant", "invalid")
        return product_page(request, product_id, 422, vc.first_error(exc))
    try:
        vc.repo().update_variant(sku, changes)
    except vc.CatalogNotFound:
        raise HTTPException(status_code=404) from None
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_update_variant outcome=failed reason=%s", type(exc).__name__)
        return product_page(request, product_id, 503, UNAVAILABLE)
    log_change(request, "update_variant", sku)
    refresh_shop()
    return RedirectResponse(f"/vendor/products/{product_id}?done=saved", status_code=303)


# --- the photo -----------------------------------------------------------------

@router.post("/vendor/products/{product_id}/photo", include_in_schema=False)
async def upload_photo(request: Request, product_id: str):
    if not PRODUCT_ID_RE.match(product_id):
        raise HTTPException(status_code=404)
    form, data, problem = await read_photo_form(request)
    if problem == "too_big":
        log_rejected(request, "photo", "too_big")
        return product_page(request, product_id, 413, "The photo is too big (2 MB maximum).")
    if problem == "bad":
        log_rejected(request, "photo", "invalid")
        return product_page(request, product_id, 422, "Choose one JPG, PNG or WebP photo and try again.")
    if not auth.csrf_ok(request, form):
        log_rejected(request, "photo", "csrf_rejected")
        return product_page(request, product_id, 403, EXPIRED)
    try:
        webp = vc.process_photo(data)
    except vc.PhotoRejected as exc:
        log_rejected(request, "photo", "invalid")
        return product_page(request, product_id, exc.status, str(exc))
    try:
        vc.repo().set_image(product_id, webp, request.state.user.uid)
    except vc.CatalogNotFound:
        raise HTTPException(status_code=404) from None
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_photo outcome=failed reason=%s", type(exc).__name__)
        return product_page(request, product_id, 503, UNAVAILABLE)
    log_change(request, "photo", product_id)
    refresh_shop()
    return RedirectResponse(f"/vendor/products/{product_id}?done=photo", status_code=303)


@router.post("/vendor/products/{product_id}/photo/delete", include_in_schema=False)
async def remove_photo(request: Request, product_id: str):
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        log_rejected(request, "photo_remove", "csrf_rejected")
        return product_page(request, product_id, 403, EXPIRED)
    if not PRODUCT_ID_RE.match(product_id):
        raise HTTPException(status_code=404)
    try:
        vc.repo().delete_image(product_id)
    except Exception as exc:
        auth.log.error("SECURITY event=catalog_photo_remove outcome=failed reason=%s", type(exc).__name__)
        return product_page(request, product_id, 503, UNAVAILABLE)
    log_change(request, "photo_remove", product_id)
    refresh_shop()
    return RedirectResponse(f"/vendor/products/{product_id}?done=photo_removed", status_code=303)


@router.get("/vendor/products/{product_id}/image", include_in_schema=False)
async def vendor_photo(product_id: str):
    """Preview for the vendor page: works for hidden phones too (vendor or admin only)."""
    if not PRODUCT_ID_RE.match(product_id):
        raise HTTPException(status_code=404)
    try:
        image = vc.repo().get_image(product_id)
    except Exception:
        raise HTTPException(status_code=503) from None
    return photo_response(image, "private, no-store")


@router.get("/product/{product_id}/image", include_in_schema=False)
async def shop_photo(product_id: str):
    """Public photo for the shop: only for phones that are in the shop right now."""
    if not PRODUCT_ID_RE.match(product_id) or catalog.find_product(product_id) is None:
        raise HTTPException(status_code=404)
    try:
        image = vc.repo().get_image(product_id)
    except Exception:
        raise HTTPException(status_code=503) from None
    return photo_response(image, "public, max-age=86400")
