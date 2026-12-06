# Eko-Webs

A smartphone shop built by four students at WSB University for the e-commerce, secure software development and AI courses. It looks like a normal shop. The interesting part is under the hood: orders that cannot be quietly edited, a safe login, a payment simulator and an AI assistant that only sees your own data.

**Live demo:** <https://ekowebs.tech> (student demo: sample catalog, test cards only, nothing is shipped and no real money moves)

## What is in it

| Part | What it does | Where |
|---|---|---|
| Storefront | Browse 26 phones, choose storage and color, bag, checkout | `site/` |
| Login and roles | Firebase email/password, `__Host-` session cookie, customer and admin roles, deny by default | `site/src/app/auth.py`, `account.py` |
| Secure orders | Prices set on the server, status flow placed, paid, shipped, delivered, cancelled, keyed hash-chain ledger with an admin check page | `site/src/app/orders.py`, `ledger.py` |
| Payments | Separate service that simulates a card payment; the shop stores only the result | `payments-api/` |
| EkoAgent | AI assistant (Google Gemini) with FAQ search and read-only tools; personal data is masked before it reaches the AI | `site/src/app/agent*.py`, `pii.py` |
| LoRA experiment | QLoRA fine-tuning of a small open model on our FAQ, with results | `ml/lora/` |
| Catalog data | Phone catalog and variants, schemas, upload scripts for Firestore | `seed/` |
| CI/CD | Tests, static analysis, dependency audit, secret scan, SBOM on every pull request | `.github/workflows/ci.yml` |
| Deployment | Scripts for two Azure App Service apps (site and payments-api) | `deploy/` |

## How the pieces fit

```
Browser --HTTPS--> Site (FastAPI, Azure App Service) --> Firestore (orders, ledger, catalog, FAQ)
                        |  \--> Firebase Authentication (login)
                        |  \--> Google Gemini (EkoAgent, masked text only)
                        \--HTTPS + API key--> payments-api (Azure App Service) --> Firestore (masked transaction log)
```

Card numbers go from the browser to the site and straight on to payments-api. They are never saved in an order and never written to logs. Only a masked number is kept, in the payments service log.

## Documentation

All design notes are in `site/docs/`:

- [Architecture and security design](site/docs/security/architecture.md)
- [Threat model](site/docs/security/threat-model.md)
- [Security requirements and traceability](site/docs/security/requirements-traceability.md)
- [Security test plan](site/docs/security/security-test-plan.md) and [EkoAgent red-team table](site/docs/security/red-team-prompt-injection.md)
- [Design notes](site/docs/security/design-notes.md): secrets, logs, multi-factor login, password reset
- [Deployment and operations](site/docs/security/deployment-and-operations.md)
- [Report outline](site/docs/report/report-outline.md) and [demo script](site/docs/report/demo-script.md)
- [Login and access control](site/docs/security/login-design.md)
- [Order security and the ledger](site/docs/security/orders-ledger-design.md)
- [EkoAgent design and security](site/docs/security/agent-design.md)
- [Security findings register](site/docs/security/findings-register.md) (every scan result, review finding and accepted risk)
- [Engineering working agreement](site/docs/engineering/working-agreement.md)
- [Generative AI use log](site/docs/ai-disclosure/log.md)
- [LoRA experiment and results](ml/lora/README.md)
- [Storefront setup](site/README.md)

## Run it on your computer

```sh
cd site
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.lock
COOKIE_SECURE=0 uvicorn src.app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Without any settings the site runs on the checked-in catalog and in-memory data, so you do not need cloud accounts to try it. Never commit keys; settings are listed in [`site/README.md`](site/README.md).

## Tests and checks

```sh
cd site && python -m pytest -q            # shop tests (login, roles, orders, ledger, payments, agent, errors)
cd payments-api && python -m pytest -q    # payments service tests
```

On every pull request GitHub Actions also runs Bandit (static analysis), pip-audit (known vulnerable dependencies), gitleaks (secrets) and creates a CycloneDX SBOM that you can download from the run.

## Deploy

Needs the Azure CLI (`az login`) and Python. From the repository root:

```sh
bash deploy/azure-deploy-payments.sh   # payments-api
cd site && bash ../deploy/azure-deploy.sh   # the shop
```

Then restart the site app so it reloads the FAQ, and run `python -m scripts.upload_faq` from `site/` after changing `faq.json`.

## Try the demo

Register an account, add a phone to the bag and check out. Pay with the test card `4111 1111 1111 1111` (approved) or `4000 0000 0000 0002` (declined). Use made-up details only. Admins can open `/admin/ledger` to verify that no order was changed.

## Catalog data

```sh
python -m pip install -r requirements.txt
python seed/validate.py            # check the data without writing anything
python seed/upload.py --dry-run    # preview an upload to Firestore
```

A real upload needs Google Application Default Credentials and asks you to type `yes` first.

## Team

| Member | Main work |
|---|---|
| Juan Andres Alvarez ([@jualvarexe](https://github.com/jualvarexe)) | Login and roles, secure orders and ledger, EkoAgent, LoRA experiment, CI pipeline, HTTPS, domain and Azure hosting, UI/UX, documentation |
| Harold Sanabria ([@Goulth-301](https://github.com/Goulth-301)) | Repository owner, Firestore catalog, schemas and rules, payments service |
| Viktor Andriichuk ([@andothemonkey](https://github.com/andothemonkey)) | Storefront and visual styling |
| Shaurya Giri Goswami ([@rnotive](https://github.com/rnotive)) | Security testing lead: test plan, EkoAgent red-team table, scanning, fuzzing and reviews |

Board: [Trello](https://trello.com/b/tG3MHaM7/the-e-commerce-project) · Database: [Firestore console](https://console.firebase.google.com/u/0/project/ecommerce-wsb/firestore)

## Safety notes

- Do not commit service account keys, API keys or real customer data. Use fake emails and the sample catalog.
- Do not scan or attack the live site. Run security tests on your own local copy only.
- This is a course project: prices and stock are sample data, payments are simulated, and nothing is shipped.
