# Demo script (15 to 20 minutes)

Run through it twice before the defence. Keep a browser window logged in as a customer, one as admin, a terminal in `site/`, and the live site at <https://ekowebs.tech>. Use only the made-up test card numbers.

| Min | Step | Show | Say |
|---|---|---|---|
| 0-1 | Intro | Home page | What Eko-Webs is, who built what, the three AI topics we chose |
| 1-3 | Architecture | `architecture.md` diagrams | Components, trust boundaries, where secrets live |
| 3-5 | Access control | Open `/admin` logged out (goes to login), as customer (403), as admin (works) | Deny by default: one table decides every path |
| 5-8 | Orders and price tampering | Place an order; in the browser tools change the price in the request | The server prices from the catalog, the tampered price is ignored |
| 8-10 | Payment | Pay with the test card `4111 1111 1111 1111`, then a declined one (`4000 0000 0000 0002`) | Amount comes from the saved order; the card is not stored; a decline changes nothing |
| 10-12 | Ledger tamper demo | `python -m scripts.ledger_demo`, then `/admin/ledger` | Five attacks on stored orders, all detected |
| 12-15 | EkoAgent | Ask an order question, then try a prompt injection from the red-team table | Read-only tools, user taken from the session, PII masked, injection refused |
| 15-17 | Pipeline | A green CI run, the SBOM artifact, one finding from the register (F-001 or F-008) | How a finding was found, fixed and proven |
| 17-18 | Honest limits | Findings register accepted rows, no multi-factor login, branch protection | What we would do next |
| 18-20 | Questions | Keep `threat-model.md` and `requirements-traceability.md` open | Each member can explain their own part |

## Before starting
- Run `bash deploy/smoke-test.sh` and fix anything that fails.
- Check the ledger once so the demo starts from a valid chain.
- Close screens that show keys or app settings values.
- Have a recording of the demo ready in case the network fails.

## Who answers what
| Topic | Person |
|---|---|
| Login, roles, orders, ledger, EkoAgent, CI, HTTPS, domain, LoRA | Juan |
| Catalog, Firestore rules, payments-api | Harold |
| Storefront and styling | Viktor |
| Test plan, red-team table, scanning, fuzzing | Shaurya |
