# Morrow Supply

A local storefront prototype with a synthetic catalog, product search, product details, a browser-local shopping bag, and a simulated checkout. It uses FastAPI for the local API and server-rendered pages.

## Run locally

Use Python 3.11 or 3.12. From the repository root:

```sh
cd site
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
uvicorn src.app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000> in a browser. Stop the server with `Ctrl+C`. Keep the development server bound to `127.0.0.1`.

`requirements.txt` lists direct dependencies. `requirements.lock` pins the local dependency set.

## Features and limits

- Home, shop, product detail, bag, demo checkout, approach, contact, and privacy pages.
- Product search and category filtering use the local API.
- Bag contents are stored in browser local storage.
- Checkout is simulated and does not create an order or process payment.
- Contact form is a local preview and does not send or store a message.
- There is no authentication, order database, or payment processing.

Use synthetic information only. Do not enter real account, order, contact, or payment details.

## Source layout

- `src/app/main.py` — FastAPI application, routes, and response security headers.
- `src/app/catalog.py` — typed synthetic product data and keyword search.
- `src/app/templates/` — server-rendered pages.
- `src/app/static/` — browser JavaScript and CSS.
- `docs/engineering/working-agreement.md` — project conventions and current limitations.
- `docs/ai-disclosure/log.md` — record of AI assistance used during project work.

Review and understand changes before extending the project. Dynamic catalog text is rendered as text, not interpreted as HTML. The security and engineering agreement is a baseline; formal requirements, threat modeling, automated checks, dependency scanning, an SBOM, and CI still need to be developed.
