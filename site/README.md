# Ecommerce Hub

A local smartphone storefront built with FastAPI and server-rendered pages. It reads the phone catalog from `../seed/data/phones/` and product photos from `items-pictures/`.

## Run locally

Use Python 3.11 or 3.12. From the repository root:

```sh
cd site
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
uvicorn src.app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Stop the server with `Ctrl+C`. Keep it bound to `127.0.0.1`.

`requirements.txt` lists direct dependencies. `requirements.lock` pins the local dependency set.

## Catalog source: JSON or Firestore

By default the site reads `../seed/data/phones/*.json`, so it runs without any login. To read the catalog from Firestore instead, set `CATALOG_SOURCE=firestore` before starting it:

```sh
gcloud auth application-default login        # once, uses your own Google login
CATALOG_SOURCE=firestore uvicorn src.app.main:app --reload --host 127.0.0.1 --port 8000
```

- The server reads only active documents of category `phones`. Browsers never talk to Firestore; the Firestore rules still apply to direct client access.
- The catalog is read once when the server starts. After changing data in Firestore, restart the server to see it.
- If Firestore cannot be reached, the site falls back to the JSON files and writes the reason to the log. Look for "Catalog loaded from Firestore" at startup to confirm which source is in use.
- Fields the site does not know are ignored with a warning in the log, so a new field in Firestore does not break the site.
- On Azure, set `FIREBASE_SERVICE_ACCOUNT_B64` (base64 of a service account key) as an app setting. Never commit key files; keep them outside the repo.
- Run the checks with `pip install pytest` and then `python -m pytest tests -q` from `site/`.

## Storefront behavior and limits

- Browse, search, and filter 26 phone models; view photos, descriptions, specifications, and storage/color configurations.
- Add available variants to a browser-local bag. The bag persists in local storage.
- Checkout is simulated. It does not create an order or process payment.
- Catalog prices and stock are project data, not live offers or inventory.
- There is no authentication, order database, or payment processing.
- Contact form submissions are only previewed locally; they are not sent or saved.

Use sample information only. Do not enter real account, order, contact, or payment details.

## Source layout

- `src/app/main.py` — FastAPI application, page/API routes, and response security headers.
- `src/app/catalog.py` — typed catalog loading (JSON or Firestore), variant mapping, image paths, and search.
- `tests/` — checks that the Firestore source matches the JSON catalog.
- `src/app/templates/` — server-rendered storefront pages.
- `src/app/static/` — browser JavaScript and CSS.
- `items-pictures/` — product photos matched by model ID.
- `../seed/data/phones/` — checked-in product and variant data.
- `docs/engineering/working-agreement.md` — project conventions and current limitations.
- `docs/ai-disclosure/log.md` — record of AI assistance used during project work.

Dynamic catalog text is rendered as text, not interpreted as HTML. Review and understand changes before extending the project. Formal requirements, threat modeling, automated checks, dependency scanning, an SBOM, and CI still need to be developed.
