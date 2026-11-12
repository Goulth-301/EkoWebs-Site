"""Read the checked-in phone catalog and local product photos."""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


APP_FILE = Path(__file__).resolve()
REPOSITORY_ROOT = APP_FILE.parents[3]
PRODUCT_DATA = REPOSITORY_ROOT / "seed" / "data" / "phones"
PHOTO_DIRECTORY = APP_FILE.parents[2] / "items-pictures"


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


def _load_products() -> tuple[Product, ...]:
    product_rows = _read_json(PRODUCT_DATA / "products.json")
    variant_rows = _read_json(PRODUCT_DATA / "variants.json")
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
        image_path = PHOTO_DIRECTORY / f"{row['id']}.webp"
        image_url = f"/product-images/{image_path.name}" if image_path.is_file() else None
        products.append(Product.model_validate({**row, "variants": variants, "imageUrl": image_url}))

    return tuple(products)


PRODUCTS = _load_products()
PRODUCTS_BY_ID = {product.id: product for product in PRODUCTS}
VARIANTS_BY_SKU = {
    variant.sku: (product, variant)
    for product in PRODUCTS
    for variant in product.variants
}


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
