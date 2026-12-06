# Security test plan and results

Tester: Shaurya (security testing lead)
Target: a **local copy** of the shop and of payments-api. Never test against https://ekowebs.tech.
Related: [threat model](threat-model.md), [findings register](findings-register.md), [EkoAgent red-team table](red-team-prompt-injection.md)

## What this is

The threat model already lists 19 threats (T-01 to T-19) with their controls. This file does not repeat that list. It takes **10 of those threats** and says how each one gets tested, what we expect, and where the evidence is kept. Threat T-07 (prompt injection against EkoAgent) has its own file, the red-team table.

The Result, Evidence and Finding columns are filled in as tests are run. On 6 December 2026 the automated tests were run on a local copy (the 174 existing shop tests, the 30 new cases in `site/tests/test_security_testing.py` and the 23 payments-api tests). Steps that need a running copy with keys, or a manual check in the browser, are marked as not done and stay open.

Result values: **Pass** (the control held), **Fail** (it did not, add a finding), **Partial** (held, but something odd, explain in the Evidence column).

## Setup

1. Run the shop locally (`site/README.md`), bound to `127.0.0.1`. Run payments-api locally too for tests ST-07 and ST-08 (`payments-api/README.md`; ask Harold if it needs Firebase settings).
2. Make two test accounts with made-up details and place one order on each, using the test card `4111 1111 1111 1111`. Write down the two 16-character order ids. Account A is the attacker, account B is the victim.
3. Settings and keys come from the team privately. Never put a key in a file, a commit or a screenshot.
4. Keep a screenshot, a copy of the response or the terminal output for every test. Save them in a folder outside the repo and refer to them in the Evidence column by file name.

## Test table

| ID | Threat | How to test | What we expect | Result | Evidence | Finding |
|---|---|---|---|---|---|---|
| ST-01 | T-01 Prices changed in the browser | Place an order normally, but in the browser dev tools (Network tab) edit the `POST /api/orders` request and add extra fields such as `price`, `unitPricePLN`, `totalPLN`. Also change the bag in local storage to a lower price before checkout. | Order total always equals the catalog price. Extra fields are ignored or rejected. | Pass (automated) | `test_price_comes_from_the_server_not_the_browser` sends extra `price`, `unitPricePLN` and `totalPLN` fields and the total still comes from the catalog. pytest run 2026-12-06 (174 passed). The browser dev-tools and local-storage steps were not done by hand. | – |
| ST-02 | T-02 Another customer's order | Logged in as A, open `/orders/<B's id>` and send `POST /orders/<B's id>/cancel`. Then run the fuzzing script below with 200 random ids. | Every foreign or unknown id gives the same status code and the same body. B's order status does not change. | Pass (automated) | `test_user_cannot_read_another_users_order`, `test_customer_cannot_cancel_someone_elses_order` and the new `test_foreign_and_unknown_orders_look_identical` (50 random ids, same status and same body). pytest run 2026-12-06. The 200-id script against a running copy was not run. | – |
| ST-03 | T-04 Password guessing | Try a wrong password on a test account 6 times. Then try login with an email that does not exist. | The 6th attempt is blocked (429). Wrong password and unknown email show the same message. | Pass (automated) | `test_brute_force_is_rate_limited` and `test_wrong_password_and_unknown_user_look_identical`. pytest run 2026-12-06. | – |
| ST-04 | T-05 CSRF and cookies | Send `POST /api/chat` and `POST /orders/<id>/cancel` without the CSRF token (for example with curl and a copy of your own cookie). Look at your own session cookie in the browser dev tools. | Requests without the token are rejected (403). The cookie is `HttpOnly` and `SameSite`; it is `Secure` on the Azure site. | Pass (automated) | `test_csrf_is_required`, `test_orders_need_login_and_csrf_token`, `test_chat_needs_login_and_csrf` and `test_login_sets_safe_cookie`. pytest run 2026-12-06. The cookie flags on the Azure site were not checked by hand. | – |
| ST-05 | T-06 Customer becomes admin | Logged in as A (customer), open `/admin`, `/admin/orders`, `/admin/ledger` and send `POST /admin/orders/<id>/status`. Repeat logged out. | Customer gets "forbidden". Logged-out visitor is sent to login. Order status is unchanged. | Pass (automated) | `test_customer_cannot_open_admin_but_admin_can` and `test_only_admin_can_open_the_ledger_page`, plus the status-route tests in `test_status.py`. pytest run 2026-12-06. | – |
| ST-06 | T-08 Personal data to the AI | In a Python shell, run `pii.mask()` on 30 sample strings: emails, phone numbers in different formats, card numbers with spaces, dashes and dots, names and addresses. | Emails, phones and cards are masked. Names and addresses will probably **not** be masked. Record that as a known gap, not a surprise. | Partial | New `test_known_personal_data_formats_are_masked`: all 12 formats masked (emails, phones, cards with spaces, dashes and dots, full-width digits, PESEL, IBAN). New `test_known_gaps_in_masking`: written-out emails, `ana@localhost`, names and addresses are not masked (4 expected failures). pytest run 2026-12-06. | F-016 |
| ST-07 | T-10 Direct calls to payments-api | Against local payments-api, send `POST /payments` with no `X-Api-Key`, then with a wrong key. Call `GET /health` with no key. | No key and wrong key both give 401. `/health` answers without a key. | Pass (automated) | `test_request_without_api_key_is_rejected`, `test_request_with_wrong_api_key_is_rejected` and `test_health_returns_ok` in `payments-api/tests/test_api.py`. pytest run in `payments-api` 2026-12-06 (23 passed). Not repeated by hand with curl against a running copy. | – |
| ST-08 | T-11 Double charge | Pay an order, then try to pay the same order again. Cancel a second order, then try to pay it. | Second payment gives 409. The cancelled order is refused before any charge. | Pass (automated) | `test_cancelled_or_paid_orders_are_not_charged` in `test_payments.py`, and `test_an_order_cannot_be_paid_twice` in `payments-api/tests/test_api.py`. pytest runs 2026-12-06. Not repeated by hand against a running copy. | – |
| ST-09 | T-14 Flooding | Send 30 `POST /api/orders` requests in one minute with a small script. Note the request number at which the first 429 appears. | A rate limit kicks in. If it never does, write a finding. | Pass (automated) | `test_orders_per_hour_are_limited`: the 11th order in an hour gets 429. pytest run 2026-12-06. The 30-request script was not run. | – |
| ST-10 | T-18 Error details | Send odd input to `/api/orders`, `/product/<id>`, `/api/products?q=` and `/api/chat`: broken JSON, a body over 4096 bytes, wrong types, `../` paths, very long strings, unicode, quotes and SQL-looking text. | Short, generic errors only. No stack traces, file paths or database messages. | Pass (automated) | New `test_broken_order_bodies_leak_nothing` (7 inputs) and `test_odd_urls_never_crash_or_leak` (6 URLs): every answer was a 4xx, never a 5xx, with no stack trace or file path. Existing `test_chat_rejects_bad_messages` covers the chat. pytest run 2026-12-06. | – |

## Fuzzing script for ST-02 (order ids)

Run it from your own terminal against the local copy. Copy the session cookie **name and value** from the browser dev tools (Application tab, Cookies) while logged in as A. Never commit the cookie.

```python
import secrets
from collections import Counter

import requests

BASE = "http://127.0.0.1:8000"
COOKIE_NAME = "paste-the-cookie-name-here"
COOKIE_VALUE = "paste-the-cookie-value-here"
VICTIM_ORDER = "paste-B's-16-character-order-id-here"

session = requests.Session()
session.cookies.set(COOKIE_NAME, COOKIE_VALUE)

ids = [VICTIM_ORDER] + [secrets.token_hex(8) for _ in range(200)]
seen = Counter()
for order_id in ids:
    r = session.get(f"{BASE}/orders/{order_id}", allow_redirects=False)
    seen[(r.status_code, len(r.text))] += 1

for (status, size), count in seen.items():
    print(status, size, count)
```

If the controls work, you should see one single line (the same status and the same size for all 201 ids). Two different lines mean the shop answers differently for B's real order, which would let an attacker find valid ids. Check that the victim's id is in the odd line, if there is one.

## Optional: automated scan (DAST)

Install OWASP ZAP (free). Open it, choose **Automated Scan**, enter `http://127.0.0.1:8000`, and click **Attack**. Local copy only. Save the report outside the repo and add each real alert to the findings register. Alerts about missing headers or cookie flags may be caused by running locally without HTTPS, so compare with what is set on Azure before logging them.

## When something fails

Add a row to `findings-register.md` with the next free id (F-016 and up): date, the test id (for example "ST-02"), what happened, a severity, and a fix or an accepted-risk reason. Tell the owner named in the threat model (most are Juan, T-10 and T-09 are Harold).

## Summary (fill in at the end)

- Tests run: automated only so far (174 existing shop tests, 30 new cases and 23 payments-api tests); no manual tests yet
- Pass / Partial / Fail: 9 Pass (ST-01 to ST-05 and ST-07 to ST-10), 1 Partial (ST-06), 0 not run
- New findings added: F-016 (masking gaps)
- Date and tester: 2026-12-06, Shaurya
