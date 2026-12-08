"""Catalog data for the vendor area: validation rules and where products are saved.

- The same rules as seed/schema.py (strict types, no HTML, fixed lists of values).
  seed/ is not deployed to Azure, so the phone rules are repeated here.
- Products and variants are saved in Firestore ("products" and "variants").
- Nothing is ever deleted: products and variants are switched off (active = False).
- One photo per phone, in Firestore ("productImages", document id = product id).
  The server never keeps the uploaded file: it decodes it and saves a new WebP
  (at most 500 x 500, no EXIF/GPS or other hidden data). Removing a photo deletes it.
- Tests use MemoryCatalogRepo, so they need no Firestore.
"""
from __future__ import annotations

import hashlib
import io
import re
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# --- the rules (same values as seed/schema.py) -----------------------------

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", min_length=2, max_length=80)]
Sku = Annotated[str, Field(pattern=r"^[A-Z0-9]+(-[A-Z0-9]+)*$", min_length=3, max_length=40)]
Cents = Annotated[int, Field(gt=0, le=10_000_000)]  # 0.01 to 100 000.00
UseCase = Literal["everyday", "office", "study", "gaming", "travel",
                  "gym", "music", "photography", "creative", "home"]
USE_CASES = ("everyday", "office", "study", "gaming", "travel",
             "gym", "music", "photography", "creative", "home")
RAM_OPTIONS = (4, 6, 8, 12, 16, 18, 24, 32)
STORAGE_OPTIONS = (32, 64, 128, 256, 512, 1024, 2048)


def _no_markup(value: str) -> str:
    if "<" in value or ">" in value:
        raise ValueError("must not contain '<' or '>'")
    return value.strip()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PhoneSpecs(Strict):
    screenInches: float = Field(ge=4, le=8)
    chip: str = Field(min_length=2, max_length=60)
    mainCameraMP: int = Field(ge=1, le=300)
    has5G: bool
    os: Literal["ios", "android"]

    _clean = field_validator("chip")(_no_markup)


class PhoneProduct(Strict):
    id: Slug
    name: str = Field(min_length=2, max_length=100)
    brand: Slug
    category: Literal["phones"] = "phones"
    description: str = Field(min_length=20, max_length=1000)
    useCases: list[UseCase] = Field(min_length=1, max_length=6)
    tags: list[Slug] = Field(default_factory=list, max_length=20)
    specs: PhoneSpecs
    active: bool = True

    _clean = field_validator("name", "description")(_no_markup)


class PhoneVariant(Strict):
    sku: Sku
    productId: Slug
    category: Literal["phones"] = "phones"
    ramGB: Literal[4, 6, 8, 12, 16, 18, 24, 32]
    storageGB: Literal[32, 64, 128, 256, 512, 1024, 2048]
    color: Slug
    priceUSD: Cents
    pricePLN: Cents
    stock: int = Field(ge=0, le=100_000)
    active: bool = True


class VariantUpdate(Strict):
    """The only things a vendor can change on an existing variant."""
    priceUSD: Cents
    pricePLN: Cents
    stock: int = Field(ge=0, le=100_000)
    active: bool


# --- turning form text into values -----------------------------------------

def slugify(text: str) -> str:
    """'Pixel 12 Pro' -> 'pixel-12-pro'. Only a-z, 0-9 and single hyphens survive."""
    return re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")[:80]


def make_sku(product_id: str, ram_gb: int, storage_gb: int, color: str) -> str:
    """'pixel-12-pro', 12, 256, 'obsidian' -> 'PIXEL-12-PRO-12-256-OBSIDI' (at most 40 characters)."""
    base = re.sub(r"[^A-Z0-9]+", "-", product_id.upper()).strip("-")[:20].strip("-")
    color_code = re.sub(r"[^A-Z0-9]+", "", color.upper())[:6] or "X"
    return f"{base}-{ram_gb}-{storage_gb}-{color_code}"


def parse_money(text: str) -> int | None:
    """'4796', '4796.00' or '4 796,00' -> 479600 cents. None if it is not a price."""
    cleaned = text.strip().replace(" ", "").replace(",", ".")
    if not re.fullmatch(r"\d{1,6}(\.\d{1,2})?", cleaned):
        return None
    try:
        return int(Decimal(cleaned) * 100)
    except InvalidOperation:
        return None


def parse_int(text: str) -> int | None:
    text = text.strip()
    return int(text) if re.fullmatch(r"\d{1,6}", text) else None


def parse_float(text: str) -> float | None:
    text = text.strip().replace(",", ".")
    return float(text) if re.fullmatch(r"\d{1,2}(\.\d{1,2})?", text) else None


def parse_list(text: str) -> list[str]:
    """'everyday, photography' -> ['everyday', 'photography'] (no duplicates, order kept)."""
    items = [slugify(part) for part in text.split(",")]
    return list(dict.fromkeys(item for item in items if item))


def first_error(exc) -> str:
    """A short, safe message from a pydantic error: which field, what is wrong. Never the value."""
    error = exc.errors()[0]
    field = ".".join(str(part) for part in error["loc"]) or "form"
    return f"Check '{field}': {error['msg']}."


# --- the product photo ----------------------------------------------------------

MAX_PHOTO_BYTES = 2 * 1024 * 1024        # what the vendor may upload
PHOTO_SIZE = 500                         # the saved photo fits in 500 x 500
PHOTO_FORMATS = ["JPEG", "PNG", "WEBP"]  # the only decoders Pillow may use
MAX_PHOTO_PIXELS = 40_000_000            # stops "decompression bombs" (tiny file, huge image)
MAX_SAVED_BYTES = 900_000                # a Firestore document holds at most 1 MiB


class PhotoRejected(Exception):
    """The upload is not a photo we accept. The message is safe to show to the vendor."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def process_photo(data: bytes) -> bytes:
    """Check an uploaded photo and return a brand-new WebP made from its pixels.

    Re-drawing the picture throws away everything that is not pixels: EXIF data
    (GPS position, camera serial), comments and anything hidden after the image.
    """
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not data:
        raise PhotoRejected("Choose a photo first.")
    if len(data) > MAX_PHOTO_BYTES:
        raise PhotoRejected("The photo is too big (2 MB maximum).", status=413)
    try:
        with Image.open(io.BytesIO(data), formats=PHOTO_FORMATS) as image:
            if image.width * image.height > MAX_PHOTO_PIXELS:
                raise PhotoRejected("The photo has too many pixels. Use a smaller one.")
            image.seek(0)  # animated PNG or WebP: keep only the first frame
            image.load()   # decode everything now, so a broken file fails here
            picture = ImageOps.exif_transpose(image)  # photos taken sideways stand up
            has_alpha = picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info
            picture = picture.convert("RGBA" if has_alpha else "RGB")
            picture.thumbnail((PHOTO_SIZE, PHOTO_SIZE))
            output = io.BytesIO()
            picture.save(output, "WEBP", quality=82, method=4)
    except PhotoRejected:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise PhotoRejected("That file is not a JPG, PNG or WebP photo.") from None
    webp = output.getvalue()
    if len(webp) > MAX_SAVED_BYTES:
        raise PhotoRejected("The photo has too much detail to save. Try a simpler one.")
    return webp


def photo_version(webp: bytes) -> str:
    """A short fingerprint of the photo, used in its address (?v=...) so browsers fetch new photos."""
    return hashlib.sha256(webp).hexdigest()[:12]


# --- where the data lives ----------------------------------------------------

class CatalogConflict(Exception):
    """The product or variant already exists."""


class CatalogNotFound(Exception):
    """The product or variant does not exist."""


class MemoryCatalogRepo:
    """Keeps everything in dictionaries. Used by the tests."""

    def __init__(self):
        self.products: dict[str, dict] = {}
        self.variants: dict[str, dict] = {}
        self.images: dict[str, dict] = {}

    def list_products(self) -> list[dict]:
        return [self._with_variants(p) for p in sorted(self.products.values(), key=lambda p: p["name"])]

    def get_product(self, product_id: str) -> dict | None:
        product = self.products.get(product_id)
        return self._with_variants(product) if product else None

    def create_product(self, product: dict, variant: dict) -> None:
        if product["id"] in self.products or variant["sku"] in self.variants:
            raise CatalogConflict()
        self.products[product["id"]] = dict(product)
        self.variants[variant["sku"]] = dict(variant)

    def add_variant(self, variant: dict) -> None:
        if variant["productId"] not in self.products:
            raise CatalogNotFound()
        if variant["sku"] in self.variants:
            raise CatalogConflict()
        self.variants[variant["sku"]] = dict(variant)

    def update_variant(self, sku: str, changes: dict) -> None:
        if sku not in self.variants:
            raise CatalogNotFound()
        self.variants[sku].update(changes)

    def set_product_active(self, product_id: str, active: bool) -> None:
        if product_id not in self.products:
            raise CatalogNotFound()
        self.products[product_id]["active"] = active

    def set_image(self, product_id: str, webp: bytes, uid: str) -> None:
        if product_id not in self.products:
            raise CatalogNotFound()
        self.images[product_id] = {"data": webp, "version": photo_version(webp), "updatedBy": uid}

    def get_image(self, product_id: str) -> dict | None:
        image = self.images.get(product_id)
        return dict(image) if image else None

    def image_version(self, product_id: str) -> str | None:
        image = self.images.get(product_id)
        return image["version"] if image else None

    def delete_image(self, product_id: str) -> None:
        self.images.pop(product_id, None)

    def _with_variants(self, product: dict) -> dict:
        variants = [dict(v) for v in self.variants.values() if v["productId"] == product["id"]]
        return {**product, "variants": sorted(variants, key=lambda v: (v["pricePLN"], v["sku"]))}


class FirestoreCatalogRepo:
    """The real store: Firestore collections "products" and "variants" (Admin SDK, server only)."""

    def __init__(self, db):
        self.db = db

    def list_products(self) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        products = [{"active": True, **s.to_dict(), "id": s.id} for s in self.db.collection("products")
                    .where(filter=FieldFilter("category", "==", "phones")).stream()]
        variants = [{"active": True, **s.to_dict(), "sku": s.id} for s in self.db.collection("variants")
                    .where(filter=FieldFilter("category", "==", "phones")).stream()]
        by_product: dict[str, list[dict]] = {}
        for variant in variants:
            by_product.setdefault(variant.get("productId", ""), []).append(variant)
        return [{**p, "variants": sorted(by_product.get(p["id"], []), key=lambda v: (v.get("pricePLN", 0), v["sku"]))}
                for p in sorted(products, key=lambda p: p.get("name", ""))]

    def get_product(self, product_id: str) -> dict | None:
        from google.cloud.firestore_v1.base_query import FieldFilter

        snapshot = self.db.collection("products").document(product_id).get()
        if not snapshot.exists:
            return None
        variants = [{"active": True, **s.to_dict(), "sku": s.id} for s in self.db.collection("variants")
                    .where(filter=FieldFilter("productId", "==", product_id)).stream()]
        return {"active": True, **snapshot.to_dict(), "id": product_id,
                "variants": sorted(variants, key=lambda v: (v.get("pricePLN", 0), v["sku"]))}

    def create_product(self, product: dict, variant: dict) -> None:
        from firebase_admin import firestore
        from google.api_core.exceptions import AlreadyExists, Conflict

        now = firestore.SERVER_TIMESTAMP
        batch = self.db.batch()  # both documents are written, or neither
        batch.create(self.db.collection("products").document(product["id"]),
                     {**product, "createdAt": now, "updatedAt": now})
        batch.create(self.db.collection("variants").document(variant["sku"]),
                     {**variant, "createdAt": now, "updatedAt": now})
        try:
            batch.commit()
        except (AlreadyExists, Conflict):
            raise CatalogConflict() from None

    def add_variant(self, variant: dict) -> None:
        from firebase_admin import firestore
        from google.api_core.exceptions import AlreadyExists, Conflict

        if not self.db.collection("products").document(variant["productId"]).get().exists:
            raise CatalogNotFound()
        now = firestore.SERVER_TIMESTAMP
        try:
            self.db.collection("variants").document(variant["sku"]).create(
                {**variant, "createdAt": now, "updatedAt": now})
        except (AlreadyExists, Conflict):
            raise CatalogConflict() from None

    def update_variant(self, sku: str, changes: dict) -> None:
        from firebase_admin import firestore
        from google.api_core.exceptions import NotFound

        try:
            self.db.collection("variants").document(sku).update(
                {**changes, "updatedAt": firestore.SERVER_TIMESTAMP})
        except NotFound:
            raise CatalogNotFound() from None

    def set_product_active(self, product_id: str, active: bool) -> None:
        from firebase_admin import firestore
        from google.api_core.exceptions import NotFound

        try:
            self.db.collection("products").document(product_id).update(
                {"active": active, "updatedAt": firestore.SERVER_TIMESTAMP})
        except NotFound:
            raise CatalogNotFound() from None

    def set_image(self, product_id: str, webp: bytes, uid: str) -> None:
        from firebase_admin import firestore

        if not self.db.collection("products").document(product_id).get().exists:
            raise CatalogNotFound()
        self.db.collection("productImages").document(product_id).set({
            "productId": product_id, "data": webp, "contentType": "image/webp",
            "version": photo_version(webp), "bytes": len(webp),
            "updatedBy": uid, "updatedAt": firestore.SERVER_TIMESTAMP,
        })  # set() replaces the old photo: one photo per phone

    def get_image(self, product_id: str) -> dict | None:
        snapshot = self.db.collection("productImages").document(product_id).get()
        if not snapshot.exists:
            return None
        data = snapshot.to_dict() or {}
        if not isinstance(data.get("data"), bytes):
            return None
        return {"data": data["data"], "version": data.get("version", "")}

    def image_version(self, product_id: str) -> str | None:
        snapshot = self.db.collection("productImages").document(product_id).get(field_paths=["version"])
        return (snapshot.to_dict() or {}).get("version") if snapshot.exists else None

    def delete_image(self, product_id: str) -> None:
        self.db.collection("productImages").document(product_id).delete()


_repo = None


def use_repo(repo) -> None:
    """Tests call this with a MemoryCatalogRepo; None goes back to Firestore."""
    global _repo
    _repo = repo


def repo():
    global _repo
    if _repo is None:
        from firebase_admin import firestore

        from src.app.firebase_app import ensure_app

        ensure_app()
        _repo = FirestoreCatalogRepo(firestore.client())
    return _repo
