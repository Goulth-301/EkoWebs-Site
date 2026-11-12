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
- `src/app/catalog.py` — typed catalog loading, variant mapping, image paths, and search.
- `src/app/templates/` — server-rendered storefront pages.
- `src/app/static/` — browser JavaScript and CSS.
- `items-pictures/` — product photos matched by model ID.
- `../seed/data/phones/` — checked-in product and variant data.
- `docs/engineering/working-agreement.md` — project conventions and current limitations.
- `docs/ai-disclosure/log.md` — record of AI assistance used during project work.

Dynamic catalog text is rendered as text, not interpreted as HTML. Review and understand changes before extending the project. Formal requirements, threat modeling, automated checks, dependency scanning, an SBOM, and CI still need to be developed.
