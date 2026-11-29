"""Checks that the Firestore catalog source gives the same catalog as the JSON files.

Run from the site/ folder:  python -m pytest tests -q
No network or Firebase login is needed: Firestore is replaced by a small fake.
"""

import json
from datetime import datetime, timezone

import pytest

from src.app import catalog

NOW = datetime(2026, 11, 25, tzinfo=timezone.utc)


class FakeSnapshot:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data

    def to_dict(self):
        return dict(self._data)


class FakeQuery:
    def __init__(self, docs, filters=()):
        self.docs = docs
        self.filters = list(filters)

    def where(self, *, filter):
        return FakeQuery(self.docs, [*self.filters, filter])

    def stream(self):
        for doc_id, data in self.docs.items():
            if all(data.get(f.field_path) == f.value for f in self.filters):
                yield FakeSnapshot(doc_id, data)


class FakeDB:
    def __init__(self, collections):
        self.collections = collections

    def collection(self, name):
        return FakeQuery(self.collections[name])


def read(name):
    return json.loads((catalog.PRODUCT_DATA / name).read_text(encoding="utf-8"))


def firestore_docs():
    """Documents shaped like HS's upload script writes them (extra bookkeeping fields)."""
    stamps = {"active": True, "createdAt": NOW, "updatedAt": NOW}
    products = {row["id"]: {**row, **stamps} for row in read("products.json")}
    variants = {row["sku"]: {**row, **stamps} for row in read("variants.json")}
    return {"products": products, "variants": variants}


@pytest.fixture
def use_firestore(monkeypatch):
    monkeypatch.setenv("CATALOG_SOURCE", "firestore")

    def install(collections):
        monkeypatch.setattr(catalog, "_firestore_client", lambda: FakeDB(collections))

    return install


def json_products():
    return catalog._build_products(read("products.json"), read("variants.json"))


def test_json_is_the_default(monkeypatch):
    monkeypatch.delenv("CATALOG_SOURCE", raising=False)
    products, source = catalog._load_products()
    assert source == "json"
    assert products == json_products()


def test_firestore_gives_the_same_catalog_as_json(use_firestore):
    use_firestore(firestore_docs())
    products, source = catalog._load_products()
    assert source == "firestore"
    assert products == json_products()


def test_inactive_and_non_phone_documents_are_hidden(use_firestore):
    docs = firestore_docs()
    first_id = next(iter(docs["products"]))
    docs["products"][first_id]["active"] = False
    docs["products"]["dell-s2722dc"] = {**docs["products"][first_id], "id": "dell-s2722dc", "category": "monitors", "active": True}
    use_firestore(docs)
    products, source = catalog._load_products()
    ids = [product.id for product in products]
    assert source == "firestore"
    assert first_id not in ids
    assert "dell-s2722dc" not in ids


def test_unknown_fields_are_ignored(use_firestore):
    docs = firestore_docs()
    first_id = next(iter(docs["products"]))
    docs["products"][first_id]["somethingNew"] = "added by a teammate"
    use_firestore(docs)
    products, source = catalog._load_products()
    assert source == "firestore"
    assert products == json_products()


def test_display_order_follows_products_json(use_firestore):
    docs = firestore_docs()
    docs["products"] = dict(sorted(docs["products"].items()))  # Firestore order: by id
    use_firestore(docs)
    products, _ = catalog._load_products()
    assert [p.id for p in products] == [row["id"] for row in read("products.json")]


def test_falls_back_to_json_when_firestore_fails(monkeypatch):
    monkeypatch.setenv("CATALOG_SOURCE", "firestore")

    def broken():
        raise RuntimeError("no credentials")

    monkeypatch.setattr(catalog, "_firestore_client", broken)
    products, source = catalog._load_products()
    assert source == "json"
    assert products == json_products()


def test_falls_back_when_firestore_has_no_phones(use_firestore):
    use_firestore({"products": {}, "variants": {}})
    _, source = catalog._load_products()
    assert source == "json"
