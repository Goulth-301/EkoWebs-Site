# Ecommerce Hub WSB

Course project repository containing Firestore catalog data and validation/upload scripts, plus a separate local storefront prototype in [`site/`](site/).

## Project links

- [Trello board](https://trello.com/b/tG3MHaM7/the-e-commerce-project)
- [Firestore console](https://console.firebase.google.com/u/0/project/ecommerce-wsb/firestore)

## Repository layout

- `seed/data/` — catalog and variant data, organized by category.
- `seed/schema.py` — strict Pydantic schemas for products and variants.
- `seed/validate.py` — validates seed data without writing to Firestore.
- `seed/upload.py` — validates and uploads catalog data to Firestore.
- `site/` — independent FastAPI storefront prototype; see its [README](site/README.md) for local setup.
- `firestore.rules`, `firestore.indexes.json`, `firebase.json` — Firestore and Firebase configuration.
- `site/items-pictures` - pictures from items to sell

## Validate catalog data

From the repository root, install the Python dependencies and run:

```sh
python -m pip install -r requirements.txt
python seed/validate.py
```

To preview an upload plan without changing Firestore:

```sh
python seed/upload.py --dry-run
```

For a real upload, authenticate with Google Application Default Credentials and run `python seed/upload.py`. The script validates data and requires typing `yes` before writing. Review its output before confirming.

## Configuration and data

Do not commit service account keys, credentials, or real customer data. Keep local credentials outside the repository and use the synthetic/sample catalog data for development.

The storefront's AI assistance disclosure is recorded in [`site/docs/ai-disclosure/log.md`](site/docs/ai-disclosure/log.md).
