# Order security: design

## What an attacker could want
1. Pay less (change the price in the request).
2. Read or change somebody else's order.
3. Quietly edit or delete orders in the database (insider, stolen key, bad rule).
4. Place thousands of orders.

## How the code stops each one
| Threat | Defence | Test |
|--------|---------|------|
| Price tampering | Browser sends only SKU + quantity. The server prices everything from the catalog | `test_price_comes_from_the_server_not_the_browser` |
| Fake or silly input | Strict checks: 1-10 lines, quantity 1-20 whole numbers, known SKUs, no duplicates, stock, 4 KB body limit | `test_bad_items_are_rejected`, `test_bad_quantities_are_rejected`, `test_cannot_order_more_than_stock` |
| Forged requests (CSRF) | Token in a header must match the CSRF cookie | `test_orders_need_login_and_csrf_token` |
| Reading another user's order | Owner or admin only. Other people's orders answer 404, same as a missing order | `test_user_cannot_read_another_users_order` |
| Path tricks in order ids | Ids must be 16 hex characters | `test_odd_order_ids_are_just_not_found` |
| Order flooding | 10 orders per user per hour | `test_orders_per_hour_are_limited` |
| Personal data leaks | Orders hold only the Firebase user id, never names or emails | `test_order_contains_no_personal_data` |
| Direct database access from browsers | Firestore rules deny all client access to `orders`, `ledger`, `config` | `firestore.rules` |
| Editing or deleting data | Tamper-evident ledger (below) | `test_changing_an_order_is_detected` and 6 more |

## The ledger (keyed hash chain, no blockchain needed)
Each order adds one entry to `ledger`. An entry's hash = HMAC-SHA256(secret key, position + previous hash + record). The record has the order id and a digest of the whole order.

- Change an order: its digest no longer matches the ledger.
- Change, delete, insert or re-order an entry: the chain breaks.
- Rebuild the chain: impossible without `LEDGER_SECRET`, which lives only in Azure settings (`test_attacker_without_the_key_cannot_rebuild_the_chain`).
- Remove the newest entry: caught by `config/ledgerHead`, and every append is also written to the server log (`LEDGER appended seq=... hash=...`) as an outside copy.
- Order, entry and head are written in one database transaction, so two simultaneous customers cannot break the chain.

Why not a real blockchain? One organisation owns the data, so a chain with a secret key gives the same tamper evidence with no cost, no mining and no wallets. A public blockchain would add complexity, fees and a privacy problem.

Check it: admin page `/admin/ledger`, or `python -m scripts.verify_ledger`. Demo with made-up data: `python -m scripts.ledger_demo`.

## Settings (Azure, never in code)
- `LEDGER_SECRET`: random, at least 32 characters. Without it, orders are refused (fail closed).
- `ORDERS_SOURCE`: `firestore` on Azure (default when `CATALOG_SOURCE=firestore`), `memory` for local tests.

## Known limits (for the report)
- Someone who has BOTH database write access and `LEDGER_SECRET` could rewrite history. Mitigation: the secret and the database are in different systems, and the log copy of the head.
- Stock is checked but not reduced: the catalog is loaded at startup and is read-only here. A real shop would reserve stock in the same transaction.
- Payment is simulated. No card data is processed.
- Order status changes (shipped, delivered) and their ledger events come in the next step.
