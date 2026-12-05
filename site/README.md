# Eko-Webs shop (site)

The FastAPI shop with server-rendered pages: catalog, bag, checkout, login, orders, admin pages and the EkoAgent assistant. The overview of the whole project is in the [main README](../README.md).

## Run locally

Use Python 3.11 or 3.12. From the repository root:

```sh
cd site
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
COOKIE_SECURE=0 uvicorn src.app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Stop the server with `Ctrl+C`. Keep it bound to `127.0.0.1`. `COOKIE_SECURE=0` is only for your computer over http; never set it on Azure.

`requirements.txt` lists direct dependencies and `requirements.lock` pins the full set. Run the tests with `pip install pytest` and then `python -m pytest -q` from `site/`.

## What runs without any cloud account

With no settings the shop reads `../seed/data/phones/*.json`, keeps orders in memory and answers EkoAgent questions from the FAQ file. This is how the tests run too. Login, real orders and the AI need the settings below.

## Settings (app settings on Azure, never in code)

| Setting | Used for |
|---|---|
| `CATALOG_SOURCE=firestore` | Read the catalog, orders and FAQ from Firestore instead of files |
| `FIREBASE_SERVICE_ACCOUNT_B64` | Base64 of the service account key (server only) |
| `FIREBASE_WEB_API_KEY` | Password sign-in through Firebase (server only) |
| `LEDGER_SECRET` | Key of the order ledger, at least 32 characters. Without it orders are refused |
| `GEMINI_API_KEY` | EkoAgent AI answers. Without it EkoAgent still answers FAQ questions |
| `GEMINI_MODEL`, `GEMINI_TIMEOUT`, `CHAT_DAILY_CAP` | Optional: model name, timeout in seconds, daily limit of AI calls |
| `PAYMENTS_API_URL`, `PAYMENTS_API_KEY` | Address and shared key of the payments service. The same key is set on payments-api |
| `ENABLE_DOCS=1` | Only on your computer, to see `/docs` |

To use Firestore from your computer run `gcloud auth application-default login` once and start the server with `CATALOG_SOURCE=firestore`. If Firestore cannot be reached the shop falls back to the JSON files and writes the reason to the log. The catalog and FAQ are read when the server starts, so restart after changing them.

## What the shop does

- Browse, search and filter 26 phone models; photos, specifications, storage and color options.
- Bag kept in the browser. Checkout sends only product ids and quantities; prices are set on the server.
- Accounts with email and password (Firebase). Roles: customer and admin. Pages are closed unless listed as public.
- Orders with a status flow (placed, paid, shipped, delivered, cancelled) and a tamper-evident ledger. Admins can check it at `/admin/ledger`.
- Payment through the payment simulator (`payments-api`). Test cards: `4111 1111 1111 1111` approved, `4000 0000 0000 0002` declined.
- EkoAgent chat for signed-in users: FAQ answers, product search and a read-only look at your own orders. Emails, phone and card numbers are masked before text goes to the AI.
- Friendly 404 page; scripts and `/api/` calls keep short JSON errors. Error text never shows internal details.
- Contact form is a demo; nothing is sent or saved.

Catalog prices and stock are sample data. Nothing is shipped and no real money moves. Use made-up details only.

## Source layout

- `src/app/main.py` — app setup, page routes, security headers, error pages.
- `src/app/auth.py`, `account.py` — sessions, roles, deny-by-default check, login, register, rate limits.
- `src/app/orders.py`, `order_routes.py`, `ledger.py` — orders, status rules and the hash-chain ledger.
- `src/app/payments.py`, `payment_routes.py` — calls to the payment service and marking orders paid.
- `src/app/agent.py`, `agent_tools.py`, `llm.py`, `knowledge.py`, `pii.py`, `chat_routes.py` — EkoAgent.
- `src/app/catalog.py` — catalog loading (JSON or Firestore) and search.
- `src/app/templates/`, `static/` — pages, JavaScript and CSS.
- `scripts/` — `upload_faq.py`, `make_admin.py`, `verify_ledger.py`, `ledger_demo.py`, `gemini_smoke.py`.
- `tests/` — security and behaviour tests, no network needed.
- `docs/` — design notes, findings register, working agreement and AI use log.
- `items-pictures/` — product photos matched by model id.
