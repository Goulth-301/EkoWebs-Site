"""Uploads the catalog to Firestore.

From the repo root:
    python seed/upload.py --dry-run   (only shows what would be written)
    python seed/upload.py

It uses your Google login (gcloud auth application-default login), no key file.
The data is validated first and nothing is written if there are errors. The
document ids are the product id and the SKU, so running it again updates the same
documents. Documents that are not in the JSON files are not deleted.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from validate import load_and_validate

REPO_ROOT = Path(__file__).resolve().parent.parent
BATCH_SIZE = 400  # Firestore allows max 500 writes per batch


def read_project_id() -> str:
    """Reads the project id from .firebaserc, so it is not in the code."""
    rc = REPO_ROOT / ".firebaserc"
    try:
        return json.loads(rc.read_text(encoding="utf-8"))["projects"]["default"]
    except (FileNotFoundError, KeyError, json.JSONDecodeError):
        raise SystemExit("Could not read the project id from .firebaserc. Run 'firebase init firestore' first.")


def upload_collection(db, firestore, name: str, docs: dict[str, dict]) -> tuple[int, int]:
    """Writes the docs to a collection and returns (created, updated)."""
    collection = db.collection(name)

    # keep the createdAt of the documents that already exist
    existing: dict[str, object] = {}
    for snap in collection.select(["createdAt"]).stream():
        existing[snap.id] = (snap.to_dict() or {}).get("createdAt")

    created = updated = 0
    batch, pending = db.batch(), 0
    for doc_id, data in docs.items():
        data = dict(data)
        data["updatedAt"] = firestore.SERVER_TIMESTAMP
        if doc_id in existing and existing[doc_id] is not None:
            data["createdAt"] = existing[doc_id]
            updated += 1
        else:
            data["createdAt"] = firestore.SERVER_TIMESTAMP
            created += 1

        batch.set(collection.document(doc_id), data)
        pending += 1
        if pending == BATCH_SIZE:
            batch.commit()
            batch, pending = db.batch(), 0

    if pending:
        batch.commit()
    return created, updated


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload the catalog to Firestore.")
    parser.add_argument("--dry-run", action="store_true", help="validate and show the plan, write nothing")
    args = parser.parse_args()

    products, variants, errors = load_and_validate()
    if errors:
        print(f"Validation failed with {len(errors)} problem(s). Run: python seed/validate.py")
        return 1

    project_id = read_project_id()
    product_docs = {p.id: p.model_dump() for p in products}
    variant_docs = {v.sku: v.model_dump() for v in variants}

    print(f"Project:  {project_id}")
    print(f"Products: {len(product_docs)} -> collection 'products'")
    print(f"Variants: {len(variant_docs)} -> collection 'variants'")

    if args.dry_run:
        print("Dry run: nothing was written.")
        return 0

    answer = input(f"Write these documents to '{project_id}'? Type 'yes' to continue: ")
    if answer.strip().lower() != "yes":
        print("Cancelled. Nothing was written.")
        return 1

    # imported here so --dry-run works without firebase-admin installed
    import firebase_admin
    from firebase_admin import firestore

    firebase_admin.initialize_app(options={"projectId": project_id})
    db = firestore.client()

    p_created, p_updated = upload_collection(db, firestore, "products", product_docs)
    v_created, v_updated = upload_collection(db, firestore, "variants", variant_docs)

    print(f"OK  products: {p_created} created, {p_updated} updated")
    print(f"OK  variants: {v_created} created, {v_updated} updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
