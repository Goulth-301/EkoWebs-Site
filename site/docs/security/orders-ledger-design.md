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

## Order status changes
Life cycle (anything else is refused with HTTP 409):

| From | Allowed next |
|---|---|
| placed | paid, cancelled |
| paid | shipped, cancelled |
| shipped | delivered |
| delivered, cancelled | none (final) |

Who may change it:
- **Admin** (role claim): follows the table above, through `/admin/orders` and the form on the order page. `/admin/...` is already admin-only by the deny-by-default middleware.
- **Customer**: may only **cancel their own order while it is "placed"**, with the button on the order page. The cancel route always means "cancel", whatever else is sent.
- Someone else's order always answers 404, the same as an order that does not exist.

Integrity:
- A status change updates the order and adds a ledger entry (`status:<new>`) with the digest of the updated order, plus the new chain head, in **one database transaction**. The order is read inside the transaction, so two people changing the same order at the same time cannot both succeed.
- Editing a status directly in the database is detected by the ledger check (order no longer matches its latest entry).
- Forms need the CSRF token. If `LEDGER_SECRET` is missing the change is refused (HTTP 503), nothing is written.
- Security log: `SECURITY event=order_status outcome=to_<status>` (hashed email) and the `LEDGER appended seq=... hash=...` line.

| ID | Requirement | Test |
|---|---|---|
| SR-30 | Only allowed status transitions succeed; final states have no way out | `test_skipping_or_going_back_is_refused`, `test_transition_table_has_no_way_out_of_final_states` |
| SR-31 | Only admins set arbitrary statuses; customers can only cancel their own placed order | `test_customers_cannot_use_the_admin_route`, `test_customer_cannot_cancel_after_payment`, `test_rules_refuse_a_customer_choosing_any_status_but_cancel` |
| SR-32 | A customer cannot change another customer's order (answer is 404) | `test_customer_cannot_cancel_someone_elses_order`, `test_rules_refuse_a_customer_touching_another_customers_order` |
| SR-33 | Every status change is recorded in the ledger; a refused change writes nothing | `test_every_change_adds_a_ledger_entry_and_keeps_the_chain_valid`, `test_a_refused_change_writes_nothing` |
| SR-34 | A status edited directly in the database is detected | `test_changing_the_status_directly_in_the_database_is_detected` |
| SR-35 | Status changes need the CSRF token and fail closed without the ledger key | `test_status_changes_need_the_csrf_token`, `test_missing_ledger_key_fails_closed` |
| SR-36 | Only an approved payment marks an order paid, and it is recorded in the ledger. A declined payment changes nothing | `test_approved_payment_marks_the_order_paid_and_is_in_the_ledger`, `test_declined_payment_leaves_the_order_placed` |
| SR-37 | A cancelled or already paid order is never charged | `test_cancelled_or_paid_orders_are_not_charged` |
| SR-38 | The internal payment actor can only do placed to paid for the order's owner, and a session can never have that role | `test_payment_actor_can_only_mark_paid_for_the_owner`, `test_payment_role_cannot_come_from_a_session` |
| SR-39 | Money taken but order not updated is logged for the shop, never hidden | `test_money_taken_but_order_not_updated_is_logged_not_hidden` |
| SR-40 | The payments-api address must be http or https, and the call runs off the main thread so a slow payment cannot freeze the site | `test_payments_api_url_must_be_http`, `test_charge_goes_to_a_worker_thread_so_the_site_does_not_freeze` |

## Settings (Azure, never in code)
- `LEDGER_SECRET`: random, at least 32 characters. Without it, orders are refused (fail closed).
- `ORDERS_SOURCE`: `firestore` on Azure (default when `CATALOG_SOURCE=firestore`), `memory` for local tests.

## Known limits (for the report)
- Someone who has BOTH database write access and `LEDGER_SECRET` could rewrite history. Mitigation: the secret and the database are in different systems, and the log copy of the head.
- Stock is checked but not reduced: the catalog is loaded at startup and is read-only here. A real shop would reserve stock in the same transaction.
- Payment is simulated by our own payments-api service with test cards. No real money or real card is used. Card details are passed on and never saved or logged by the site; payments-api keeps only a masked card number.
