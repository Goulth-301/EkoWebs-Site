"""Catalog schema for Firestore: what a valid product and variant look like.

Firestore itself accepts any field, so the structure of our data lives here.
The seed scripts validate every item against these models before uploading,
and the backend (and later the AI assistant) can reuse them to read data.

Collections:
    products/{id}   one document per model, e.g. "iphone-11"
    variants/{sku}  one document per thing you can buy, e.g. "APL-IP11-128-BLK"

Prices are integers in minor units (cents / groszy): 54900 means 549.00.
createdAt / updatedAt are added by the upload script, not written in the data files.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator

# ---------------------------------------------------------------------------
# Reusable field types
# ---------------------------------------------------------------------------

# lowercase words joined by hyphens: "iphone-11", "apple"
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", min_length=2, max_length=80)]
# uppercase codes joined by hyphens: "APL-IP11-128-BLK"
Sku = Annotated[str, Field(pattern=r"^[A-Z0-9]+(-[A-Z0-9]+)*$", min_length=3, max_length=40)]
# money in minor units, between 0.01 and 100,000.00
Cents = Annotated[int, Field(gt=0, le=10_000_000)]

Category = Literal["phones", "laptops", "desktops", "audio", "peripherals", "accessories"]
UseCase = Literal[
    "everyday", "office", "study", "gaming", "travel",
    "gym", "music", "photography", "creative", "home",
]
Connection = Literal["wired", "wireless"]
OperatingSystem = Literal["ios", "android", "macos", "windows", "linux", "none"]

StorageGB = Literal[32, 64, 128, 256, 512, 1024, 2048, 4096]
RamGB = Literal[4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128]


class Strict(BaseModel):
    """Base for every model: unknown fields are errors, and "5" is not accepted as 5."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


def _no_markup(value: str) -> str:
    """Reject HTML-like text. Product text is shown on the site and read by the AI assistant."""
    if "<" in value or ">" in value:
        raise ValueError("must not contain '<' or '>'")
    return value.strip()


# ---------------------------------------------------------------------------
# Specs: fixed characteristics of a product model (one set per category)
# ---------------------------------------------------------------------------

class PhoneSpecs(Strict):
    screenInches: float = Field(ge=4, le=8)
    chip: str = Field(min_length=2, max_length=60)
    mainCameraMP: int = Field(ge=1, le=300)
    has5G: bool
    os: Literal["ios", "android"]


class LaptopSpecs(Strict):
    screenInches: float = Field(ge=10, le=19)
    cpu: str = Field(min_length=2, max_length=60)
    gpu: str = Field(min_length=2, max_length=60)
    weightKg: float = Field(gt=0, le=6)
    os: Literal["macos", "windows", "linux", "none"]


class DesktopSpecs(Strict):
    cpu: str = Field(min_length=2, max_length=60)
    gpu: str = Field(min_length=2, max_length=60)
    formFactor: Literal["tower", "mini"]
    os: Literal["macos", "windows", "linux", "none"]


class AudioSpecs(Strict):
    connection: Connection
    formFactor: Literal["over-ear", "on-ear", "in-ear", "speaker"]
    noiseCancelling: bool
    batteryHours: int | None = Field(default=None, ge=1, le=200)
    connector: Literal["3.5mm", "usb-c", "lightning"] | None = None

    @model_validator(mode="after")
    def _match_connection(self) -> AudioSpecs:
        if self.connection == "wireless":
            if self.batteryHours is None:
                raise ValueError("wireless audio needs batteryHours")
            if self.connector is not None:
                raise ValueError("wireless audio must not set connector")
        else:
            if self.connector is None:
                raise ValueError("wired audio needs connector")
            if self.batteryHours is not None:
                raise ValueError("wired audio must not set batteryHours")
        return self


class PeripheralSpecs(Strict):
    type: Literal["keyboard", "mouse", "monitor"]
    connection: Connection
    # monitors only
    screenInches: float | None = Field(default=None, ge=15, le=57)
    resolution: Literal["1920x1080", "2560x1440", "3440x1440", "3840x2160", "5120x2880"] | None = None
    refreshHz: int | None = Field(default=None, ge=50, le=540)

    @model_validator(mode="after")
    def _monitor_fields(self) -> PeripheralSpecs:
        monitor_fields = (self.screenInches, self.resolution, self.refreshHz)
        if self.type == "monitor":
            if any(v is None for v in monitor_fields):
                raise ValueError("monitors need screenInches, resolution and refreshHz")
            if self.connection != "wired":
                raise ValueError("monitors must be wired")
        elif any(v is not None for v in monitor_fields):
            raise ValueError("screenInches, resolution and refreshHz are only for monitors")
        return self


class AccessorySpecs(Strict):
    type: Literal["charger", "cable", "case", "power-bank"]
    compatibleWith: list[Annotated[str, Field(min_length=2, max_length=60)]] = Field(min_length=1, max_length=20)
    watts: int | None = Field(default=None, ge=5, le=250)

    @model_validator(mode="after")
    def _charger_watts(self) -> AccessorySpecs:
        needs_watts = self.type in ("charger", "power-bank")
        if needs_watts and self.watts is None:
            raise ValueError(f"{self.type} needs watts")
        if not needs_watts and self.watts is not None:
            raise ValueError("watts is only for chargers and power banks")
        return self


# ---------------------------------------------------------------------------
# Products: collection "products"
# ---------------------------------------------------------------------------

class ProductBase(Strict):
    id: Slug
    name: str = Field(min_length=2, max_length=100)
    brand: Slug
    description: str = Field(min_length=20, max_length=1000)
    useCases: list[UseCase] = Field(min_length=1, max_length=6)
    tags: list[Slug] = Field(default_factory=list, max_length=20)
    active: bool = True

    _clean_text = field_validator("name", "description")(_no_markup)


class PhoneProduct(ProductBase):
    category: Literal["phones"]
    specs: PhoneSpecs


class LaptopProduct(ProductBase):
    category: Literal["laptops"]
    specs: LaptopSpecs


class DesktopProduct(ProductBase):
    category: Literal["desktops"]
    specs: DesktopSpecs


class AudioProduct(ProductBase):
    category: Literal["audio"]
    specs: AudioSpecs


class PeripheralProduct(ProductBase):
    category: Literal["peripherals"]
    specs: PeripheralSpecs


class AccessoryProduct(ProductBase):
    category: Literal["accessories"]
    specs: AccessorySpecs


# "category" decides which specs model applies
Product = Annotated[
    Union[PhoneProduct, LaptopProduct, DesktopProduct, AudioProduct, PeripheralProduct, AccessoryProduct],
    Field(discriminator="category"),
]


# ---------------------------------------------------------------------------
# Variants: collection "variants" (what the customer actually buys)
# ---------------------------------------------------------------------------

class VariantBase(Strict):
    sku: Sku
    productId: Slug
    priceUSD: Cents
    pricePLN: Cents
    stock: int = Field(ge=0, le=100_000)
    active: bool = True


class PhoneVariant(VariantBase):
    category: Literal["phones"]
    ramGB: RamGB  # some phones change RAM with storage (e.g. Galaxy S26 Ultra 1TB has 16GB)
    storageGB: StorageGB
    color: Slug


class LaptopVariant(VariantBase):
    category: Literal["laptops"]
    ramGB: RamGB
    storageGB: StorageGB
    color: Slug


class DesktopVariant(VariantBase):
    category: Literal["desktops"]
    ramGB: RamGB
    storageGB: StorageGB


class AudioVariant(VariantBase):
    category: Literal["audio"]
    color: Slug


class PeripheralVariant(VariantBase):
    category: Literal["peripherals"]
    color: Slug


class AccessoryVariant(VariantBase):
    category: Literal["accessories"]
    color: Slug | None = None
    lengthM: float | None = Field(default=None, gt=0, le=10)


Variant = Annotated[
    Union[PhoneVariant, LaptopVariant, DesktopVariant, AudioVariant, PeripheralVariant, AccessoryVariant],
    Field(discriminator="category"),
]

# Use these to validate plain dicts (e.g. loaded from JSON)
PRODUCT_ADAPTER: TypeAdapter[Product] = TypeAdapter(Product)
VARIANT_ADAPTER: TypeAdapter[Variant] = TypeAdapter(Variant)


# ---------------------------------------------------------------------------
# Quick self-test: python seed/schema.py
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    product = PRODUCT_ADAPTER.validate_python({
        "id": "iphone-11",
        "name": "iPhone 11",
        "brand": "apple",
        "category": "phones",
        "description": "6.1-inch Liquid Retina display, A13 Bionic chip and a dual 12 MP camera system.",
        "useCases": ["everyday", "photography"],
        "tags": ["ios", "dual-camera"],
        "specs": {"screenInches": 6.1, "chip": "A13 Bionic", "mainCameraMP": 12, "has5G": False, "os": "ios"},
    })
    variant = VARIANT_ADAPTER.validate_python({
        "sku": "APL-IP11-128-BLK",
        "productId": "iphone-11",
        "category": "phones",
        "ramGB": 4,
        "storageGB": 128,
        "color": "black",
        "priceUSD": 54900,
        "pricePLN": 219900,
        "stock": 5,
    })
    print(f"OK  product: {product.name} ({type(product).__name__})")
    print(f"OK  variant: {variant.sku} -> {variant.priceUSD / 100:.2f} USD / {variant.pricePLN / 100:.2f} PLN")
