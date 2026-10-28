"""Validate the catalog data files before anything is uploaded.

Run from the repo root:
    python seed/validate.py

Checks, in order:
  1. Each product and variant matches seed/schema.py (types, allowed values, rules).
  2. No duplicate product ids or SKUs.
  3. Every variant points to an existing product, with the same category.
  4. pricePLN equals priceUSD * USD_TO_PLN (our fixed exchange rate).
  5. Every product has at least one variant.

All problems are listed at once, so you can fix them in one go.
Exits with code 1 if anything is wrong, so other scripts can stop early.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import ValidationError

from schema import PRODUCT_ADAPTER, VARIANT_ADAPTER

# Data lives in one folder per batch, each with products.json and variants.json:
#   seed/data/sample/   seed/data/phones/   seed/data/laptops/ ...
DATA_DIR = Path(__file__).parent / "data"

# Fixed exchange rate for this project: 1 USD = 4 PLN
USD_TO_PLN = 4


def _load_json_list(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise SystemExit(f"{path}: expected a JSON list [ ... ] at the top level")
    return data


def _load_all(filename: str) -> list[tuple[str, dict]]:
    """Read every seed/data/<folder>/<filename>. Returns (folder, item) pairs."""
    files = sorted(DATA_DIR.glob(f"*/{filename}"))
    if not files:
        raise SystemExit(f"No {filename} found in {DATA_DIR}/<folder>/")
    return [(path.parent.name, item) for path in files for item in _load_json_list(path)]


def _describe(error: ValidationError) -> str:
    parts = []
    for e in error.errors():
        where = ".".join(str(p) for p in e["loc"] if not str(p).endswith("Product") and not str(p).endswith("Variant"))
        parts.append(f"{where or '(item)'}: {e['msg']}")
    return "; ".join(parts)


def load_and_validate() -> tuple[list, list, list[str]]:
    """Return (products, variants, errors). Valid items are pydantic models."""
    errors: list[str] = []
    products, variants = [], []

    for i, (folder, raw) in enumerate(_load_all("products.json")):
        label = raw.get("id", f"#{i}") if isinstance(raw, dict) else f"#{i}"
        try:
            products.append(PRODUCT_ADAPTER.validate_python(raw))
        except ValidationError as e:
            errors.append(f"[{folder}] product {label}: {_describe(e)}")

    for i, (folder, raw) in enumerate(_load_all("variants.json")):
        label = raw.get("sku", f"#{i}") if isinstance(raw, dict) else f"#{i}"
        try:
            variants.append(VARIANT_ADAPTER.validate_python(raw))
        except ValidationError as e:
            errors.append(f"[{folder}] variant {label}: {_describe(e)}")

    # duplicates
    seen_ids: set[str] = set()
    for p in products:
        if p.id in seen_ids:
            errors.append(f"product {p.id}: duplicate id")
        seen_ids.add(p.id)

    seen_skus: set[str] = set()
    for v in variants:
        if v.sku in seen_skus:
            errors.append(f"variant {v.sku}: duplicate sku")
        seen_skus.add(v.sku)

    # cross-checks between variants and products
    products_by_id = {p.id: p for p in products}
    for v in variants:
        product = products_by_id.get(v.productId)
        if product is None:
            errors.append(f"variant {v.sku}: productId '{v.productId}' does not exist")
        elif product.category != v.category:
            errors.append(f"variant {v.sku}: category '{v.category}' but product is '{product.category}'")
        if v.pricePLN != v.priceUSD * USD_TO_PLN:
            errors.append(
                f"variant {v.sku}: pricePLN should be {v.priceUSD * USD_TO_PLN} (priceUSD x {USD_TO_PLN}), got {v.pricePLN}"
            )

    with_variants = {v.productId for v in variants}
    for p in products:
        if p.id not in with_variants:
            errors.append(f"product {p.id}: has no variants")

    return products, variants, errors


def main() -> int:
    products, variants, errors = load_and_validate()
    if errors:
        print(f"Found {len(errors)} problem(s):")
        for err in errors:
            print(f"  - {err}")
        return 1

    by_category: dict[str, int] = {}
    for v in variants:
        by_category[v.category] = by_category.get(v.category, 0) + 1
    print(f"OK  {len(products)} products, {len(variants)} variants")
    for category, count in sorted(by_category.items()):
        print(f"    {category:<12} {count} variant(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
