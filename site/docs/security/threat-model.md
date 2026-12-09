# Threat model: Eko-Webs

Method: STRIDE on a data-flow diagram, plus abuse cases for the main workflows (order, payment, chat). Every threat is about our own system. Scale: Likelihood (L) and Impact (I) are Low, Medium or High; Risk is the combination (High only if both are at least Medium and one is High). Owners are the team member responsible for the mitigation.

Related documents: [login design](login-design.md), [orders and ledger design](orders-ledger-design.md), [EkoAgent design](agent-design.md), [findings register](findings-register.md).

## 1. System model

### Context
Customers buy sample phones on <https://ekowebs.tech>. Vendors (shop staff, given the role by an admin) keep the catalog up to date, including one photo per phone. Admins check orders and the ledger and manage the vendor role. The shop is a FastAPI app on Azure App Service. Payments are decided by a second app (payments-api) that simulates a card payment. Login is done by Firebase Authentication, data lives in Firestore, and the assistant EkoAgent asks Google Gemini for answers.

### Data-flow diagram

```mermaid
flowchart LR
  subgraph NET["Untrusted: Internet"]
    C["Customer browser"]
    AD["Admin browser"]
    V["Vendor browser"]
  end
  subgraph AZ["Azure App Service (our code)"]
    S["Site (FastAPI)"]
    P["payments-api"]
  end
  subgraph GC["Google Cloud and Firebase (platform services)"]
    FA["Firebase Authentication"]
    DB[("Firestore: catalog, product photos, orders, ledger, FAQ, transactions")]
    GM["Gemini API"]
  end
  subgraph DEV["Build and release"]
    GH["GitHub and Actions CI"]
  end
  C -- "1 HTTPS pages, forms, JSON" --> S
  AD -- "2 HTTPS admin pages" --> S
  S -- "3 sign-in, session cookie check" --> FA
  S -- "4 read and write via service account" --> DB
  S -- "5 HTTPS card, amount, API key" --> P
  P -- "6 masked transaction record" --> DB
  S -- "7 masked chat text, tool results" --> GM
  GH -- "8 deploy by az CLI" --> AZ
  V -- "9 HTTPS catalog forms, photo upload" --> S
```

### Trust boundaries
| ID | Boundary | What protects it |
|---|---|---|
| TB1 | Internet to site | HTTPS only, deny-by-default access check, CSRF token, security headers (CSP, HSTS), input validation, rate limits |
| TB2 | Site to payments-api | HTTPS only (TLS 1.2), shared API key, fails closed with 401 |
| TB3 | Site and payments-api to Firebase and Firestore | Service account (server only), Firestore rules deny all browser access |
| TB4 | Site to Gemini | Email, phone and card numbers masked first, read-only tools bound to the signed-in user, no message text logged |
| TB5 | Developers to GitHub to Azure | Pull requests, CI (tests, Bandit, pip-audit, gitleaks, SBOM), secrets only in Azure settings |

### Assets
Orders and their total; the order ledger and its secret (`LEDGER_SECRET`); user accounts and roles (Firebase); session cookies; card data in transit; the payments transaction log; the FAQ knowledge base; API keys and the Firebase service account; Gemini quota; catalog, prices and stock data; product photos (`productImages`); invoices shown to customers (built from orders and the transaction log, not stored); the source code and pipeline.

### Entry points
Web pages and `/api/products`; login and register forms; bag, checkout, order and payment endpoints; the chat endpoint; admin pages (`/admin`, `/admin/ledger`, `/admin/users`); vendor pages (`/vendor`, product and variant forms, photo upload); customer pages (`/orders/{id}` payment section, `/orders/{id}/invoice`, `/account/password`); the public photo address `/product/{id}/image`; the contact form (does nothing); `POST /payments` on payments-api.

### External dependencies
Firebase Authentication, Firestore, Google Gemini, Azure App Service, GitHub and GitHub Actions, the domain registrar DNS.

### Assumptions
Azure, Google and GitHub are trusted platforms. TLS ends at Azure. All data is made up and no real card is ever used. Admins are trusted team members. Vendors are trusted shop staff (one shop, no outside suppliers), so any vendor may edit any product. Team members are trusted, except for the accepted risk F-014.

## 2. Threat register (summary)

| ID | Threat | STRIDE | Asset | L | I | Risk | Status | Owner |
|---|---|---|---|---|---|---|---|---|
| T-01 | Customer changes prices in the browser or the request | Tampering | Order total | M | H | High | Mitigated | Juan |
| T-02 | Customer reads or cancels another customer's order | Info disclosure | Orders | M | H | High | Mitigated | Juan |
| T-03 | Someone with database access edits or deletes stored orders | Tampering, Repudiation | Orders, ledger | L | H | Medium | Mitigated | Juan |
| T-04 | Password guessing or credential stuffing | Spoofing | User accounts | M | M | Medium | Partly mitigated | Juan |
| T-05 | Session theft, forged cookie or CSRF | Spoofing | Sessions | L | H | Medium | Mitigated | Juan |
| T-06 | Customer becomes admin | Elevation of privilege | Admin pages, roles | L | H | Medium | Mitigated | Juan |
| T-07 | Prompt injection makes EkoAgent leak data or its rules | Info disclosure, EoP | Other users' orders, system prompt | M | H | High | Partly mitigated | Juan |
| T-08 | Personal data leaves to the external AI | Info disclosure | Email, phone, card numbers in chat | M | M | Medium | Partly mitigated | Juan |
| T-09 | Card number or CVV appears in logs, orders or responses | Info disclosure | Card data | L | H | Medium | Mitigated | Harold |
| T-10 | Outsider calls payments-api directly | Spoofing | Transaction log, payment decisions | M | M | Medium | Mitigated | Harold |
| T-11 | Double charge, or paying a cancelled or paid order | Tampering | Payments, order status | M | M | Medium | Mitigated | Juan |
| T-12 | Secrets leak through the repo, logs or screenshots | Info disclosure | Keys, service account | M | H | High | Partly mitigated | Juan |
| T-13 | Vulnerable or malicious dependency | Tampering | Source and runtime | M | H | High | Mitigated | Juan |
| T-14 | Flooding with orders, payments or chat requests | Denial of service | Availability, Gemini quota, database | M | M | Medium | Partly mitigated | Juan |
| T-15 | Direct access to Firestore from a browser | Info disclosure, Tampering | All stored data | L | H | Medium | Mitigated | Juan |
| T-16 | FAQ content altered to steer the assistant (indirect injection) | Tampering | FAQ, answers to users | L | M | Low | Mitigated | Juan |
| T-17 | Unreviewed or mistaken change reaches `main` and is deployed | Tampering | Source, pipeline | L | M | Low | Mitigated | Harold |
| T-18 | Errors reveal internal details | Info disclosure | Paths, queries, stack traces | M | L | Low | Mitigated | Juan |
| T-19 | Teammate with Azure rights reads app settings | Info disclosure | Ledger secret, API keys | L | H | Medium | Accepted (F-014) | Harold |
| T-20 | Vendor or customer gets more rights (becomes admin, or changes another admin) | Elevation of privilege | Roles, admin pages | L | H | Medium | Mitigated | Harold |
| T-21 | Harmful file uploaded as a product photo | Tampering, Denial of service | Site process, shop pages, visitors | M | M | Medium | Mitigated | Harold |
| T-22 | Vendor (or a stolen vendor session) misuses the catalog | Tampering | Catalog, prices, stock | L | M | Low | Mitigated (accepted design) | Harold |
| T-23 | Customer reads another customer's invoice or payment details | Info disclosure | Payment log, invoices | L | H | Medium | Mitigated | Harold |
| T-24 | Someone using an open or stolen session changes the password and locks the owner out | Spoofing, Elevation of privilege | User accounts | L | H | Medium | Mitigated | Harold |
| T-25 | The admin users page shows more than needed or fails with many accounts | Info disclosure, Denial of service | Account emails, roles page | L | L | Low | Accepted | Harold |

## 3. Threat register (scenarios, controls, mitigation, residual risk)

| ID | Attack scenario | Existing controls | Planned mitigation | Residual risk |
|---|---|---|---|---|
| T-01 | An attacker edits the bag in local storage or sends a request with a cheaper price. | Client sends only product id and quantity; the server prices every order from the catalog; test `test_price_comes_from_the_server_not_the_browser` (F-005). | Keep the test as a regression test. | Low |
| T-02 | A logged-in customer guesses or changes an order id in the address to open or cancel someone else's order. | Ownership check on every order route; same 404 for "not yours" and "does not exist"; random order ids; negative tests in `test_orders.py`. | Add fuzzing of order ids (security test plan). | Low |
| T-03 | A person with Firestore access changes an order total or deletes an order to hide it. | Keyed hash-chain ledger (HMAC-SHA-256) with verifier; `/admin/ledger` check page; `ledger_demo` shows 5 tamper attacks detected; Firestore rules deny browser access. | Run the live tamper demo for the report. | Low to Medium: someone with both database access and the ledger secret could rebuild the chain (F-014). |
| T-04 | An attacker tries many passwords or leaked passwords against known emails. | Firebase password hashing; limit of 5 failed attempts then a 429 page; same message for wrong password and unknown email; password minimum 10 characters. | Write a documented design for multi-factor login (required by the course); password reset design. | Medium: no multi-factor login yet. |
| T-05 | A script steals the session cookie, forges a cookie, or tricks a logged-in user into a POST from another site. | `__Host-` cookie with HttpOnly, Secure, SameSite; cookie signed and checked by Firebase; CSRF token on every POST; admin pages also check revocation; CSP blocks injected scripts. | None. | Low |
| T-06 | A customer edits their role or opens `/admin` directly. | Role stored in Firebase custom claims and set only by the server or a script; allowlist `ROLES`; unknown role is treated as customer; deny-by-default `decide()`; negative tests. | None. | Low |
| T-07 | A chat message tells the AI to ignore its rules, show the system prompt or fetch another user's orders. | Tools are read-only and bound to the signed-in user on the server (the AI cannot choose a user); hidden marker check blocks prompt leaks; trick-question tests; daily cap (F-007, `agent-design.md`). | Red-team table of about 20 injection prompts with results. | Medium: AI behaviour cannot be fully guaranteed, so the server limits what a trick can reach. |
| T-08 | A user types an email, phone or card number into the chat and it is sent to Gemini. | Emails, phone and card numbers are masked before sending; privacy note under the chat box and on the Privacy page; chat text is never logged. | More masking tests (names, addresses). | Medium to Low: masking is pattern-based and can miss free-text names. |
| T-09 | A bug or log line writes the full card number or CVV. | Card goes only to payments-api over HTTPS; only a masked number is stored there; orders hold no card data; tests check logs and responses never contain the number or CVV (SR-36 to SR-40). | None. | Low: test cards only; real card data is forbidden by the course. |
| T-10 | Someone finds the payments-api address and posts fake or probing requests. | Shared API key (`X-Api-Key`); 401 without or with a wrong key, also when the key is not set; HTTPS only, TLS 1.2; payments-api cannot mark an order paid, only the shop can. | Rotate the key at the end of the course. | Low to Medium: key sits in Azure settings (F-014). |
| T-11 | A user pays twice, pays a cancelled order, or pays while the order update fails. | Status checked before any charge; second payment for the same order gives 409; charge runs in a worker thread; a lost update is logged as `paid_not_recorded` (F-009, F-010, F-011, F-013). | None. | Low |
| T-12 | A key is committed, printed in a log or shown in a screenshot (this happened once with a Gemini key). | gitleaks on every pull request; secrets only in Azure settings or a file outside the repo; no secrets in logs; the leaked key was revoked and replaced. | Rotate and delete all keys at course end; warn the team before screenshots. | Medium to Low: human error remains possible. |
| T-13 | A dependency has a known vulnerability or a malicious update. | Lock file; pip-audit on pull requests (it found F-001 and F-018, both fixed); Bandit; CycloneDX SBOM saved as an artifact; Dependabot weekly updates; GitHub Actions pinned by commit hash. | Write down each dependency-risk decision in the findings register. | Medium to Low |
| T-14 | A bot floods checkout, payment or chat endpoints. | Rate limits on login, orders, payments and chat; request size limits; FAQ answers without the AI (saves quota); daily cap of 150 AI calls. | Azure budget alert. | Medium: limits are kept in memory per instance and there is no WAF. |
| T-15 | An attacker uses the public Firebase settings to read or write Firestore. | Firestore rules deny all client access to orders, ledger, config and FAQ; browsers only talk to our server. | Separate service account for payments-api (F-015); delete keys at course end. | Low to Medium: the service account key is the real secret. |
| T-16 | Someone changes a FAQ answer to include instructions or false information. | FAQ is editable only with Firestore access; answers are shown as plain text; rules deny client writes; the file copy is reviewed in pull requests. | None. | Low |
| T-17 | A change reaches `main` and the live site without a review (a direct commit and an accidental merge have both happened). | CI runs on every push and pull request; branch protection on `main` (one approval and green checks), which blocked #40 until pip-audit and the tests passed; deploy is manual from a person's computer. | Document the deploy steps. | Low |
| T-18 | A broken page or odd request shows a stack trace, a path or a query. | Short generic errors; friendly 404 page that never repeats the address; API docs turned off in production; tests for error pages. | None. | Low |
| T-19 | A teammate with Contributor rights on the Azure app reads its settings. | Trusted teammate who needs those rights; uses own login; accepted in the findings register. | Rotate keys at course end; remove the role. | Low (accepted) |
| T-20 | A vendor opens `/admin`, or an admin tries to give the admin role from the web, change their own role or demote another admin. | Deny-by-default `decide()` with a separate `/vendor` rule; roles only in Firebase custom claims; `/admin/users` gives only customer or vendor, never to yourself or another admin; admin only through `scripts/make_admin.py`; a role change ends the person's sessions; tokens are checked for revocation on `/admin` and `/vendor`; negative tests (SR-49, SR-50). | None. | Low. The `set_role` function itself would accept "admin"; only the route stops it (accepted, see findings register). |
| T-21 | A vendor uploads an SVG with a script, a file that pretends to be a PNG, a broken image that targets a bug in the image library, a huge file, or a tiny file that opens as a giant image. | Body size checked before reading (2 MB); one file only; Pillow may only open JPEG, PNG and WebP; images over 40 million pixels refused; every photo re-drawn as a new WebP of at most 500 x 500 without EXIF; served as `image/webp` with `nosniff` and CSP; Pillow kept up to date by pip-audit and Dependabot (F-018) (SR-53, SR-54). | None. | Medium to Low: a new bug in Pillow is possible until it is updated; opening a 40-million-pixel image can use a lot of memory on a small server (accepted, see findings register). |
| T-22 | A vendor (or someone with a vendor's session) sets wrong prices, empties the stock, or hides every phone. | Only vendor and admin roles; CSRF token; strict allowlist validation and price limits; ids and SKUs made by the server; nothing is deleted, only hidden; every change logged with the user id (SR-51, SR-52, SR-58). | None. | Medium to Low: any vendor can edit any product. This is a design decision (one shop, vendors are staff); separate suppliers would need an owner on each product (accepted, see findings register). |
| T-23 | A customer changes the order id in `/orders/{id}/invoice` or reads the payment section to learn card data. | Same ownership check as the order page, with the same 404 for "not yours" and "does not exist"; 16-hex id format; only the last 4 card digits and no hashes leave the server; an invoice only for a paid order whose approved payment matches the total (SR-55, SR-56). | None. | Low |
| T-24 | Someone at a computer where the owner forgot to sign out changes the password to take over the account. | Current password required and checked with Firebase; 5 wrong tries in 15 minutes, then 429; CSRF token; sign-up password rules; other devices signed out after the change; logged (SR-57). | Multi-factor login (design in `design-notes.md`). | Low to Medium: no multi-factor login. |
| T-25 | An admin reads every account's email on `/admin/users`; with more than 500 accounts a role change can wrongly answer 404. | Admin role only; tokens checked for revocation; no other personal data shown. | Add a line to the privacy page; look up one account instead of the list. | Low (accepted, see findings register). |

## 4. How the threat model changed during development

| Date | Change | What the model gained |
|---|---|---|
| 2026-11-24 | Static shop on Azure with HTTPS | TB1 and TB5; threats about hosting, certificates and public pages |
| 2026-11-29 | Login and roles (Firebase) | New identity service; T-04, T-05, T-06, T-18 |
| 2026-11-29 | Orders and ledger, Firestore | New data store and trust boundary TB3; T-01, T-02, T-03, T-15 |
| 2026-11-29 | EkoAgent with Gemini | New external service TB4; T-07, T-08, T-14, T-16 |
| 2026-12-05 | payments-api as a second app | New component and boundary TB2; T-09, T-10, T-11; findings F-008 to F-015 |
| 2026-12-05 | Review after merging | T-17 added after a direct commit to `main` and an accidental merge; T-19 recorded as an accepted risk |
| 2026-12-07 | Dependabot added; branch protection on `main` confirmed (one approval, green checks) | T-13 and T-17 lowered |
| 2026-12-08 | Vendor role, admin page for roles, vendor catalog with photo upload, customer area (payment status, invoices, change password) (#40) | New actor (vendor), new entry points and the first file upload; data flow 9; new asset (product photos); T-20 to T-25; findings F-018 and F-019 |

The model is reviewed again whenever a component, boundary, login rule or external service changes, and after every significant finding.
