"""Copy the FAQ file into Firestore (collection `faq`), so admins can edit answers there.

Run from the site/ folder, after `gcloud auth application-default login`:
    python -m scripts.upload_faq
Then restart the web app (or redeploy) so it reloads the FAQ.
"""
import json

from src.app.knowledge import FAQ_FILE


def main() -> None:
    from firebase_admin import firestore

    from src.app.firebase_app import ensure_app

    ensure_app()
    db = firestore.client()
    rows = json.loads(FAQ_FILE.read_text(encoding="utf-8"))
    for row in rows:
        data = {k: row[k] for k in ("question", "answer", "tags", "active")}
        db.collection("faq").document(row["id"]).set(data)
    print(f"Uploaded {len(rows)} FAQ entries to Firestore.")


if __name__ == "__main__":
    main()
