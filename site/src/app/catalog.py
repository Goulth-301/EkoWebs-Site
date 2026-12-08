"""Read the phone catalog (local JSON files or Firestore) and the product photos.

The catalog comes from the checked-in JSON files by default. Set the environment
variable CATALOG_SOURCE=firestore to read it from Firestore instead (see README).
If Firestore cannot be reached, the site falls back to the JSON files and logs why.

Photos: a photo uploaded by a vendor (Firestore "productImages", only with
CATALOG_SOURCE=firestore) wins over a photo in items-pictures/.
"""

import json
import logging
import os
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field


APP_FILE = Path(__file__).resolve()
REPOSITORY_ROOT = APP_FILE.parents[3]
PRODUCT_DATA = REPOSITORY_ROOT / "seed" / "data" / "phones"
PHOTO_DIRECTORY = APP_FILE.parents[2] / "items-pictures"

logger = logging.getLogger("uvicorn.error")  # shows up in the Azure log stream
CATALOG_CATEGORY = "phones"
# Fields Firestore adds or that this site does not use; dropped without a warning.
BOOKKEEPING_FIELDS = {"active", "createdAt", "updatedAt"}


class Variant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sku: str = Field(min_length=3, max_length=40)
    productId: str
    category: str
    ramGB: int = Field(gt=0)
    storageGB: int = Field(gt=0)
    color: str = Field(min_length=1, max_length=40)
    priceUSD: int = Field(gt=0)
    pricePLN: int = Field(gt=0)
    stock: int = Field(ge=0)
    active: bool = True


class Product(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)
    name: str = Field(min_length=2, max_length=100)
    brand: str = Field(min_length=2, max_length=40)
    category: str
    description: str = Field(min_length=20, max_length=1000)
    useCases: list[str]
    tags: list[str]
    specs: dict[str, Any]
    variants: tuple[Variant, ...]
    imageUrl: str | None = None


def _read_json(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, list):
        raise ValueError(f"Catalog file must contain a JSON list: {path}")
    return value


def _firestore_client():
    """Connect to Firestore with the Admin SDK (server side only).

    On Azure, set FIREBASE_SERVICE_ACCOUNT_B64 (base64 of the service account JSON).
    On your computer, leave it unset and log in once with:
        gcloud auth application-default login
    """
    from firebase_admin import firestore

    from src.app.firebase_app import ensure_app

    ensure_app()
    return firestore.client()


def _fetch_collection(db, name: str, allowed: set[str]) -> list[dict[str, Any]]:
    """Read the active phone documents of one collection, keeping only known fields."""
    from google.cloud.firestore_v1.base_query import FieldFilter

    query = (
        db.collection(name)
        .where(filter=FieldFilter("category", "==", CATALOG_CATEGORY))
        .where(filter=FieldFilter("active", "==", True))
    )
    rows: list[dict[str, Any]] = []
    for snapshot in query.stream():
        data = snapshot.to_dict() or {}
        unknown = set(data) - allowed - BOOKKEEPING_FIELDS
        if unknown:
            logger.warning("Firestore %s/%s: ignoring unknown fields %s", name, snapshot.id, sorted(unknown))
        rows.append({key: value for key, value in data.items() if key in allowed})
    return rows


def _photo_versions(db) -> dict[str, str]:
    """{product id: photo version} for the vendor photos. Reads only the version field,
    never the pictures themselves. A problem here only means "no vendor photos"."""
    try:
        return {
            snapshot.id: str(version)
            for snapshot in db.collection("productImages").select(["version"]).stream()
            if (version := (snapshot.to_dict() or {}).get("version"))
        }
    except Exception as exc:
        logger.warning("Could not read the vendor photo list (%s); using local photos only", type(exc).__name__)
        return {}


def _read_firestore() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, str]]:
    db = _firestore_client()
    products = _fetch_collection(db, "products", set(Product.model_fields) - {"variants", "imageUrl"})
    variants = _fetch_collection(db, "variants", set(Variant.model_fields))
    if not products:
        raise ValueError("Firestore returned no active phone products")
    # Firestore returns documents sorted by id; keep the display order of products.json.
    order = {row["id"]: index for index, row in enumerate(_read_json(PRODUCT_DATA / "products.json"))}
    products.sort(key=lambda row: (order.get(row["id"], len(order)), row["id"]))
    return products, variants, _photo_versions(db)


def _build_products(product_rows: list[dict[str, Any]], variant_rows: list[dict[str, Any]],
                    photo_versions: dict[str, str] | None = None) -> tuple[Product, ...]:
    variants_by_product: dict[str, list[Variant]] = {}

    for row in variant_rows:
        variant = Variant.model_validate(row)
        variants_by_product.setdefault(variant.productId, []).append(variant)

    products: list[Product] = []
    for row in product_rows:
        variants = tuple(
            sorted(
                variants_by_product.get(row["id"], []),
                key=lambda item: (item.pricePLN, item.storageGB, item.color, item.sku),
            )
        )
        if not variants:  # a phone with nothing to buy is not shown in the shop
            continue
        image_path = PHOTO_DIRECTORY / f"{row['id']}.webp"
        if photo_versions and row["id"] in photo_versions:  # uploaded by a vendor
            image_url = f"/product/{row['id']}/image?v={quote(photo_versions[row['id']])}"
        elif image_path.is_file():
            image_url = f"/product-images/{image_path.name}"
        else:
            image_url = None
        products.append(Product.model_validate({**row, "variants": variants, "imageUrl": image_url}))

    return tuple(products)


def _load_products() -> tuple[tuple[Product, ...], str]:
    """Return the products and where they came from: "firestore" or "json"."""
    if os.environ.get("CATALOG_SOURCE", "json").strip().lower() == "firestore":
        try:
            products = _build_products(*_read_firestore())
            logger.info("Catalog loaded from Firestore: %d products", len(products))
            return products, "firestore"
        except Exception:
            logger.exception("Could not load the catalog from Firestore; using the local JSON files instead")

    products = _build_products(
        _read_json(PRODUCT_DATA / "products.json"),
        _read_json(PRODUCT_DATA / "variants.json"),
    )
    return products, "json"


def reload() -> None:
    """Read the catalog again (used after a vendor adds or changes a phone).

    Other modules must read catalog.PRODUCTS (not a copy made at import time),
    so they always see the latest catalog.
    """
    global PRODUCTS, CATALOG_SOURCE_USED, PRODUCTS_BY_ID, VARIANTS_BY_SKU
    products, source = _load_products()
    PRODUCTS_BY_ID = {product.id: product for product in products}
    VARIANTS_BY_SKU = {
        variant.sku: (product, variant)
        for product in products
        for variant in product.variants
    }
    PRODUCTS, CATALOG_SOURCE_USED = products, source


PRODUCTS: tuple[Product, ...] = ()
CATALOG_SOURCE_USED = "json"
PRODUCTS_BY_ID: dict[str, Product] = {}
VARIANTS_BY_SKU: dict[str, tuple[Product, Variant]] = {}
reload()


def find_product(product_id: str) -> Product | None:
    return PRODUCTS_BY_ID.get(product_id)


def find_variant(sku: str) -> tuple[Product, Variant] | None:
    return VARIANTS_BY_SKU.get(sku)


def search_products(query: str = "", brand: str | None = None) -> list[Product]:
    normalized_query = query.strip().casefold()
    normalized_brand = brand.strip().casefold() if brand else None
    results = []
    for product in PRODUCTS:
        if normalized_brand and product.brand.casefold() != normalized_brand:
            continue
        searchable_text = " ".join(
            (
                product.name,
                product.brand,
                product.description,
                *product.tags,
                *product.useCases,
                *[str(value) for value in product.specs.values()],
            )
        ).casefold()
        if not normalized_query or normalized_query in searchable_text:
            results.append(product)
    return results
