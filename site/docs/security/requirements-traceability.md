# Security requirements and traceability

This document is the requirements specification for Eko-Webs. It lists every security requirement (SR), why it exists, how it is accepted and tested, and links it to threats, code, tests and pull requests. The short per-feature tables in [login-design.md](login-design.md), [orders-ledger-design.md](orders-ledger-design.md) and [agent-design.md](agent-design.md) stay as the design notes; this file is the complete list.

Related: [threat model](threat-model.md) (threats T-01 to T-19), [findings register](findings-register.md) (findings F-001 to F-015).

## 1. Functional overview, users and assets

Eko-Webs is a phone shop with login, orders, a simulated payment, an admin area and an AI assistant (EkoAgent).

| Role | What it can do |
|---|---|
| Visitor (not logged in) | Browse the catalog, use the bag, read About, Contact and Privacy, register, sign in |
| Customer | Everything above, plus place and pay own orders, cancel own placed order, see own orders, use EkoAgent |
| Admin | Everything a customer can do, plus open `/admin`, change order status, check the ledger |
| Payment actor (internal, never a login) | Only moves an order from placed to paid for its owner, after an approved payment |

Assets: orders and totals, the ledger and `LEDGER_SECRET`, user accounts and roles, session cookies, card data in transit, the payments transaction log, the FAQ, API keys and the service account, Gemini quota, source code and pipeline.

## 2. How to read the tables

- **Priority:** Must (needed for the course and for safe operation) or Should (strong recommendation).
- **Verification:** Test = automated test in `site/tests` or `payments-api/tests`; CI = a job in `.github/workflows/ci.yml`; Review = manual check of a file or setting.
- **Status:** Implemented, Partial (works but something is still planned) or Planned.

## 3. Requirements

### Access, sessions and accounts

| ID | Requirement | Justification | Asset or threat | Priority | Acceptance criteria | Verification | Status |
|---|---|---|---|---|---|---|---|
| SR-01 | Everything not explicitly public needs a login (deny by default) | A new page must never be open by accident | T-06, all pages | Must | A logged-out request to any non-public path is redirected to `/login` | Test | Implemented |
| SR-02 | Customers cannot open admin pages | Admin functions change orders | T-06 | Must | A customer opening `/admin` gets 403; an admin gets 200 | Test | Implemented |
| SR-03 | The session cookie is HttpOnly, Secure and SameSite | Limits cookie theft and cross-site use | T-05 | Must | The login response sets these flags on `__Host-session` | Test | Implemented |
| SR-04 | Wrong password and unknown email give the same answer | Stops account discovery | T-04 | Must | Both cases return the same page and message | Test | Implemented |
| SR-05 | State-changing forms need a CSRF token | Stops forged requests from other sites | T-05 | Must | A POST without a valid token is refused | Test | Implemented |
| SR-06 | Login is rate limited | Slows password guessing | T-04, T-14 | Must | After 5 failures per email or 20 per IP in 5 minutes the user gets 429 | Test | Implemented |
| SR-07 | Passwords are 10 to 128 characters | Basic password policy | T-04 | Must | Shorter or longer passwords are rejected | Test | Implemented |
| SR-08 | New accounts are always customers | Nobody can register as admin | T-06 | Must | A register request cannot choose a role | Test | Implemented |
| SR-09 | Logs never contain passwords or plain emails | Logs must not leak secrets or personal data | T-12 | Must | Log lines hold only hashed emails and no password | Test | Implemented |
| SR-10 | API documentation is off in production | Smaller attack surface | T-18 | Must | `/docs`, `/redoc`, `/openapi.json` return 404 | Test | Implemented |
| SR-11 | Forged or garbage cookies are not a login | Sessions must be verified | T-05 | Must | A tampered cookie leads to the login page | Test | Implemented |
| SR-12 | Security headers are also sent on redirects and errors | Protection must not depend on the page | T-05, T-18 | Must | CSP, HSTS, X-Frame-Options and nosniff are present on a redirect | Test | Implemented |

### Orders and the ledger

| ID | Requirement | Justification | Asset or threat | Priority | Acceptance criteria | Verification | Status |
|---|---|---|---|---|---|---|---|
| SR-13 | Prices come from the server catalog, never from the browser | The browser is untrusted | T-01 | Must | The order total ignores any price sent by the client | Test | Implemented |
| SR-14 | Order input is strictly validated | Bad input must not reach the database | T-14 | Must | Only 1 to 10 lines, whole quantities 1 to 20, known SKUs, no duplicates, within stock, body at most 4 KB | Test | Implemented |
| SR-15 | Orders need a login and a CSRF token | Only the owner may place orders | T-05 | Must | A request without a session or token is refused | Test | Implemented |
| SR-16 | Only the owner (or an admin) can read an order; others get 404 | Stops reading other people's orders and hides what exists | T-02 | Must | Another customer gets the same 404 as for a missing order | Test | Implemented |
| SR-17 | Order ids must be 16 hex characters | Blocks path tricks and guessing odd ids | T-02 | Must | Other id formats answer 404 | Test | Implemented |
| SR-18 | Order creation is limited per user | Stops order flooding | T-14 | Should | The 11th order within an hour is refused | Test | Implemented |
| SR-19 | Orders hold no personal data | Data minimisation | Privacy | Must | An order has only the user id, items, quantities and total | Test | Implemented |
| SR-29 | A tamper-evident ledger detects edits, deletions, insertions and reordering of orders | Detects silent changes in the database | T-03 | Must | Each tamper case is detected; a rebuilt chain without `LEDGER_SECRET` fails | Test | Implemented |
| SR-30 | Only allowed status transitions succeed; final states have no way out | Keeps the order life cycle correct | T-03, T-11 | Must | Skipping or going back gives 409 | Test | Implemented |
| SR-31 | Only admins set arbitrary statuses; customers can only cancel their own placed order | Least privilege | T-06 | Must | A customer using the admin route or cancelling a paid order is refused | Test | Implemented |
| SR-32 | A customer cannot change another customer's order | Horizontal privilege escalation | T-02 | Must | The answer is 404 | Test | Implemented |
| SR-33 | Every status change is written to the ledger; a refused change writes nothing | Complete audit trail | T-03 | Must | The chain stays valid after each change | Test | Implemented |
| SR-34 | A status edited directly in the database is detected | Insider or attacker with database access | T-03 | Must | The ledger check reports a problem | Test | Implemented |
| SR-35 | Status changes need the CSRF token and fail closed without the ledger key | Safe failure | T-05, T-03 | Must | Without a token or `LEDGER_SECRET` nothing is written | Test | Implemented |
| SR-41 | Firestore rules deny all browser access to orders, ledger, config and FAQ | Only our server may touch the data | T-15 | Must | A direct browser read or write is denied by `firestore.rules` | Review | Implemented |

### Payments

| ID | Requirement | Justification | Asset or threat | Priority | Acceptance criteria | Verification | Status |
|---|---|---|---|---|---|---|---|
| SR-36 | Only an approved payment marks an order paid, and it is recorded in the ledger | Payment state must be trustworthy | T-11 | Must | An approved payment gives status paid plus a ledger entry; a declined one changes nothing | Test | Implemented |
| SR-37 | A cancelled or already paid order is never charged | Stops double charges | T-11 | Must | The charge is not called and the user gets 409 | Test | Implemented |
| SR-38 | The internal payment actor can only do placed to paid for the order's owner, and a session can never have that role | Least privilege for the internal actor | T-11, T-06 | Must | Any other change by that actor is refused; the role cannot come from a cookie | Test | Implemented |
| SR-39 | Money taken but order not updated is logged for the shop, never hidden | No silent loss | T-11 | Should | A `paid_not_recorded` security log line is written | Test | Implemented |
| SR-40 | The payments-api address must be http or https, and the call runs off the main thread | Prevents odd URL schemes and a frozen site | T-11, T-14 | Must | Other schemes are refused; a slow payment does not block other requests | Test | Implemented |
| SR-42 | payments-api needs the shared API key and fails closed | An outsider must not use the service | T-10 | Must | No key or a wrong key gives 401, also when no key is configured | Test | Implemented |
| SR-43 | The card number and CVV are never stored, logged or returned; only a masked number is kept | Card data protection | T-09 | Must | Responses and log entries contain no full number or CVV; an invalid card is rejected without echoing it | Test | Implemented |
| SR-45 | A payment is not confirmed if its log entry cannot be saved, and the payment log is a hash chain | A payment must always leave a trace | T-09, T-11 | Should | If the log entry cannot be saved the payment is not confirmed; changing or deleting an entry breaks the chain | Test | Implemented |

### EkoAgent (AI assistant)

| ID | Requirement | Justification | Asset or threat | Priority | Acceptance criteria | Verification | Status |
|---|---|---|---|---|---|---|---|
| SR-20 | Prompt injection cannot reach another customer's data | The AI is not trusted to choose a user | T-07 | Must | The user id comes only from the server session; foreign orders look missing | Test | Implemented |
| SR-21 | The system prompt is never shown | Prevents prompt leaks | T-07 | Should | A reply with the hidden marker is replaced | Test | Implemented |
| SR-22 | Personal data is not sent to the AI provider or stored in its memory | Privacy | T-08 | Must | Emails, phone and card numbers are masked; tool results hold no personal data | Test | Implemented |
| SR-23 | Model output is shown as plain text only | Stops script injection through the AI | T-07, T-16 | Must | Chat uses `textContent` and the API returns JSON | Test | Implemented |
| SR-24 | The AI has only read-only tools with strictly checked arguments | Limits what a trick can do | T-07 | Must | Four tools, no write access, odd arguments are harmless | Test | Implemented |
| SR-25 | Chat use is limited (rounds, rate, size, daily cap) | Cost and abuse control | T-14 | Must | At most 4 tool rounds, 20 messages per 10 minutes, 500 characters, daily cap | Test | Implemented |
| SR-26 | The chat needs a login and a CSRF token | No anonymous use | T-05, T-14 | Must | Requests without them are refused | Test | Implemented |
| SR-27 | Message text is not written to logs | Privacy | T-08, T-12 | Must | Logs hold only a hashed user id and tool names | Test | Implemented |
| SR-28 | Chat memory is per user and expires | No cross-user leaks | T-07, T-08 | Must | Memory is keyed by user id and trimmed | Test | Implemented |

### Errors, supply chain and delivery

| ID | Requirement | Justification | Asset or threat | Priority | Acceptance criteria | Verification | Status |
|---|---|---|---|---|---|---|---|
| SR-44 | Error answers are short and generic and never repeat the address or internal details | Safe error handling | T-18 | Must | A missing page shows a fixed 404 page; API calls get short JSON; a wrong method gives 405 | Test | Implemented |
| SR-46 | Secrets are scanned in every pull request | A leaked key must be caught early | T-12 | Must | The gitleaks job passes on every pull request | CI | Implemented |
| SR-47 | Dependencies are pinned, audited and listed in an SBOM on every pull request | Supply-chain visibility | T-13 | Must | `requirements.lock`, a passing pip-audit job and a CycloneDX artifact | CI | Partial (Dependabot and pinned actions planned) |
| SR-48 | Tests and static analysis run on every pull request, and changes reach `main` through a reviewed pull request | Stops unreviewed or broken changes | T-17 | Must | Tests and Bandit pass; `main` needs one approval and green checks | CI, Review | Partial (branch protection planned) |

## 4. Abuse and misuse cases

| ID | Abuse case | What the system does | Requirements | Evidence |
|---|---|---|---|---|
| AC-01 | A customer edits the bag in the browser to buy a phone for 1 zł | The server ignores prices from the browser and uses the catalog | SR-13 | `test_price_comes_from_the_server_not_the_browser` |
| AC-02 | A customer changes the order id in the address to read someone else's order | Answers 404, same as a missing order | SR-16, SR-17 | `test_user_cannot_read_another_users_order`, `test_odd_order_ids_are_just_not_found` |
| AC-03 | A customer pays, then cancels, or pays the same order twice | The order cannot be cancelled after payment and is never charged twice | SR-30, SR-31, SR-37 | `test_customer_cannot_cancel_after_payment`, `test_cancelled_or_paid_orders_are_not_charged` |
| AC-04 | A customer tries to become admin (registering with a role, forging a cookie, opening `/admin`) | All three are refused | SR-02, SR-08, SR-11 | `test_register_cannot_choose_role`, `test_tampered_or_garbage_cookie_is_not_a_login` |
| AC-05 | A user asks EkoAgent to show another customer's orders or its secret instructions | Tools use the session user only; the hidden marker blocks prompt leaks | SR-20, SR-21 | `test_trick_question_cannot_reach_another_customers_order`, `test_hidden_marker_is_never_shown` |
| AC-06 | A script tries thousands of passwords | After 5 failures the user gets 429 | SR-06 | `test_brute_force_is_rate_limited` |
| AC-07 | Someone calls payments-api directly with made-up payments | 401 without the key | SR-42 | `test_request_without_api_key_is_rejected`, `test_request_with_wrong_api_key_is_rejected` |
| AC-08 | A person with database access changes an order total | The ledger check reports a problem | SR-29, SR-34 | `test_changing_an_order_is_detected`, `test_changing_the_status_directly_in_the_database_is_detected` |
| AC-09 | A bot floods the chat to use up the AI quota | Rate limit, size limit and daily cap | SR-25 | `test_chat_is_rate_limited` |

## 5. Traceability matrix

Threat = id in the [threat model](threat-model.md). Test names are in `site/tests` unless marked (P) for `payments-api/tests`. PR = the pull request that introduced the requirement. Code is in `site/src/app` unless marked (P) for `payments-api/app`.

| SR | Threats | Code | Tests | PR |
|---|---|---|---|---|
| SR-01 | T-06 | `auth.py` (`decide`, `authorize`) | `test_logged_out_user_is_sent_to_login` | #1 to #4 |
| SR-02 | T-06 | `auth.py` | `test_customer_cannot_open_admin_but_admin_can` | #1 to #4 |
| SR-03 | T-05 | `auth.py` (`set_cookie`) | `test_login_sets_safe_cookie` | #1 to #4 |
| SR-04 | T-04 | `account.py` | `test_wrong_password_and_unknown_user_look_identical` | #1 to #4 |
| SR-05 | T-05 | `auth.py`, `account.py` | `test_csrf_is_required`, `test_logout_needs_csrf_and_clears_cookie` | #1 to #4 |
| SR-06 | T-04, T-14 | `auth.py` (`RateLimiter`) | `test_brute_force_is_rate_limited` | #1 to #4 |
| SR-07 | T-04 | `account.py` | `test_weak_passwords_are_rejected` | #1 to #4 |
| SR-08 | T-06 | `account.py`, `auth.py` | `test_register_cannot_choose_role` | #1 to #4 |
| SR-09 | T-12 | `auth.py` (`log_event`) | `test_logs_never_contain_passwords_or_emails` | #1 to #4 |
| SR-10 | T-18 | `main.py` | `test_api_docs_are_off` | #1 to #4 |
| SR-11 | T-05 | `auth.py` (`read_session`) | `test_tampered_or_garbage_cookie_is_not_a_login` | #1 to #4 |
| SR-12 | T-05, T-18 | `main.py` (security headers) | `test_security_headers_also_on_redirects` | #1 to #4 |
| SR-13 | T-01 | `orders.py`, `order_routes.py` | `test_price_comes_from_the_server_not_the_browser` | #5 |
| SR-14 | T-14 | `order_routes.py`, `orders.py` | `test_bad_items_are_rejected`, `test_bad_quantities_are_rejected`, `test_duplicates_too_many_lines_and_bad_bodies`, `test_cannot_order_more_than_stock` | #5 |
| SR-15 | T-05 | `order_routes.py` | `test_orders_need_login_and_csrf_token` | #5 |
| SR-16 | T-02 | `orders.py`, `order_routes.py` | `test_user_cannot_read_another_users_order`, `test_logged_out_cannot_see_orders` | #5 |
| SR-17 | T-02 | `order_routes.py` | `test_odd_order_ids_are_just_not_found` | #5 |
| SR-18 | T-14 | `order_routes.py` | `test_orders_per_hour_are_limited` | #5 |
| SR-19 | Privacy | `orders.py` | `test_order_contains_no_personal_data` | #5 |
| SR-20 | T-07 | `agent_tools.py`, `agent.py` | `test_trick_question_cannot_reach_another_customers_order` | #7 |
| SR-21 | T-07 | `agent.py` | `test_hidden_marker_is_never_shown` | #7 |
| SR-22 | T-08 | `pii.py`, `agent.py` | `test_personal_data_never_reaches_the_model_or_memory`, `test_tool_results_contain_no_personal_data` | #7 |
| SR-23 | T-07, T-16 | `static/app.js`, `chat_routes.py` | `test_chat_output_is_always_shown_as_plain_text` | #7 |
| SR-24 | T-07 | `agent_tools.py` | `test_odd_tool_arguments_are_harmless` | #7 |
| SR-25 | T-14 | `agent.py`, `chat_routes.py` | `test_endless_tool_calls_are_stopped`, `test_chat_is_rate_limited`, `test_falls_back_to_faq_mode` | #7 |
| SR-26 | T-05, T-14 | `chat_routes.py` | `test_chat_needs_login_and_csrf` | #7 |
| SR-27 | T-08, T-12 | `agent.py` | `test_reset_clears_memory_and_logs_hide_messages` | #7 |
| SR-28 | T-07, T-08 | `agent.py` | `test_memory_is_per_user_trimmed_and_expires` | #7 |
| SR-29 | T-03 | `ledger.py` | `test_changing_an_order_is_detected`, `test_changing_a_ledger_entry_is_detected`, `test_deleting_a_middle_entry_is_detected`, `test_deleting_the_last_entry_is_detected_by_the_head`, `test_reordering_entries_is_detected`, `test_attacker_without_the_key_cannot_rebuild_the_chain` | #5 |
| SR-30 | T-03, T-11 | `orders.py` | `test_skipping_or_going_back_is_refused`, `test_transition_table_has_no_way_out_of_final_states` | #10 |
| SR-31 | T-06 | `orders.py` | `test_customers_cannot_use_the_admin_route`, `test_customer_cannot_cancel_after_payment`, `test_rules_refuse_a_customer_choosing_any_status_but_cancel` | #10 |
| SR-32 | T-02 | `orders.py` | `test_customer_cannot_cancel_someone_elses_order`, `test_rules_refuse_a_customer_touching_another_customers_order` | #10 |
| SR-33 | T-03 | `orders.py`, `ledger.py` | `test_every_change_adds_a_ledger_entry_and_keeps_the_chain_valid`, `test_a_refused_change_writes_nothing` | #10 |
| SR-34 | T-03 | `ledger.py` | `test_changing_the_status_directly_in_the_database_is_detected` | #10 |
| SR-35 | T-05, T-03 | `order_routes.py`, `ledger.py` | `test_status_changes_need_the_csrf_token`, `test_missing_ledger_key_fails_closed` | #10 |
| SR-36 | T-11 | `payment_routes.py`, `orders.py` | `test_approved_payment_marks_the_order_paid_and_is_in_the_ledger`, `test_declined_payment_leaves_the_order_placed` | #20 |
| SR-37 | T-11 | `payment_routes.py` | `test_cancelled_or_paid_orders_are_not_charged` | #20 |
| SR-38 | T-11, T-06 | `orders.py` (`PAYMENT_ROLE`, `mark_paid`) | `test_payment_actor_can_only_mark_paid_for_the_owner`, `test_payment_role_cannot_come_from_a_session` | #20 |
| SR-39 | T-11 | `payment_routes.py` | `test_money_taken_but_order_not_updated_is_logged_not_hidden` | #20 |
| SR-40 | T-11, T-14 | `payments.py`, `payment_routes.py` | `test_payments_api_url_must_be_http`, `test_charge_goes_to_a_worker_thread_so_the_site_does_not_freeze` | #19, #20 |
| SR-41 | T-15 | `firestore.rules` | Review of the rules file | Initial setup by Harold (Oct 28), order rules added by Juan |
| SR-42 | T-10 | (P) `main.py` (`require_api_key`) | (P) `test_request_without_api_key_is_rejected`, `test_request_with_wrong_api_key_is_rejected` | #18 |
| SR-43 | T-09 | (P) `models.py`, `main.py`, `transaction_log.py` | (P) `test_payment_response_never_contains_full_card_or_cvv`, `test_log_entry_never_contains_full_card`, `test_payment_masks_card_number`, `test_invalid_card_is_rejected_without_echoing_it` | #18 |
| SR-44 | T-18 | `main.py` (`http_error`), `templates/error.html` | `test_unknown_page_shows_a_friendly_404_and_does_not_echo_the_address`, `test_unknown_product_page_is_the_same_friendly_404`, `test_scripts_and_api_calls_still_get_json_errors`, `test_wrong_method_is_a_405_with_json`, `test_logged_out_visitor_is_still_sent_to_login_for_unknown_pages` | Direct commit to `main` (2b8b19a), no PR |
| SR-45 | T-09, T-11 | (P) `main.py`, `transaction_log.py` | (P) `test_payment_is_not_confirmed_if_log_cannot_be_saved`, `test_every_payment_is_logged_in_a_valid_chain`, `test_changing_an_old_entry_breaks_the_chain`, `test_deleting_an_entry_breaks_the_chain` | #18 |
| SR-46 | T-12 | `.github/workflows/ci.yml` (gitleaks job) | CI run on each pull request | #3 |
| SR-47 | T-13 | `requirements.lock`, `.github/workflows/ci.yml` (pip-audit, sbom) | CI run; finding F-001 fixed | #3 |
| SR-48 | T-17 | `.github/workflows/ci.yml` (tests, tests-payments-api, bandit) | CI run; F-008 caught by Bandit | #3, #19, #21 |

## 6. Threats without a requirement

- T-19 (a teammate with Azure rights reads app settings) is an accepted risk (F-014). It is handled by rotating keys and removing the role at the end of the course, not by a code requirement.

## 7. Known gaps in this document

- The PR numbers for the login work (#1 to #4) and the order work are the main pull requests; smaller follow-up fixes are not listed one by one.
- SR-41 and the CI rows are verified by review and by CI runs, not by unit tests.
- Multi-factor login and password reset are not requirements yet; the planned design note will add them (see T-04).
