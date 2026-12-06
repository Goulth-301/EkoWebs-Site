# Architecture and security design: Eko-Webs

This document shows how the system is built and why each security control is where it is. It is based on the code in the repository and complements the [threat model](threat-model.md) (what can go wrong), the [requirements](requirements-traceability.md) (what must hold) and the design notes for [login](login-design.md), [orders and ledger](orders-ledger-design.md) and [EkoAgent](agent-design.md). Threat ids (T-xx), requirement ids (SR-xx) and finding ids (F-xx) point to those documents.

## 1. System context

```mermaid
flowchart LR
  CU(["Customer"])
  AD(["Admin (team member)"])
  SYS["Eko-Webs shop<br/>ekowebs.tech"]
  FB["Firebase Authentication<br/>and Firestore"]
  GM["Google Gemini"]
  GH["GitHub and Actions"]
  CU -- "browse, order, pay, chat" --> SYS
  AD -- "orders, ledger check" --> SYS
  SYS -- "sign-in, data" --> FB
  SYS -- "masked chat text" --> GM
  GH -- "tested code" --> SYS
```

All data is made up and payments are simulated, so no real person or card is involved.

## 2. Containers

```mermaid
flowchart TB
  B["Browser<br/>HTML, CSS, JavaScript (no framework)"]
  subgraph AZ["Azure App Service, Sweden Central"]
    S["Site: FastAPI + Jinja<br/>pages, orders, ledger, EkoAgent"]
    P["payments-api: FastAPI<br/>simulated card decision"]
  end
  FA["Firebase Authentication<br/>accounts, sessions, role claims"]
  DB[("Firestore<br/>products, variants, orders, ledger, config, faq, transactions")]
  GM["Gemini API"]
  B -- "HTTPS" --> S
  S -- "HTTPS + X-Api-Key" --> P
  S --> FA
  S -- "service account" --> DB
  P -- "service account" --> DB
  S -- "masked text" --> GM
```

| Container | Responsibility | Holds secrets |
|---|---|---|
| Browser | Shows pages, keeps the bag in local storage, sends only SKU and quantity | None (session cookie is HttpOnly, so scripts cannot read it) |
| Site | Access control, orders and prices, ledger, payment calls, EkoAgent | `FIREBASE_WEB_API_KEY`, service account, `LEDGER_SECRET`, `PAYMENTS_API_KEY`, `GEMINI_API_KEY` (Azure app settings) |
| payments-api | Approves or declines a simulated card, writes a masked, hash-chained transaction log | `PAYMENTS_API_KEY`, service account |
| Firebase Authentication | Checks passwords, issues and verifies sessions, stores the role claim | Managed by Google |
| Firestore | Stores all data; rules deny every browser request | Managed by Google |

## 3. Deployment

```mermaid
flowchart LR
  DEV["Developer laptop<br/>az CLI"] -- "deploy script (zip)" --> AZ
  subgraph AZ["Azure resource group EcommerceWSB"]
    A1["App Service: ecommerceWSB<br/>HTTPS only, certificate for ekowebs.tech"]
    A2["App Service: ecommercewsb-payments<br/>HTTPS only, TLS 1.2 minimum"]
  end
  DNS["DNS for ekowebs.tech"] --> A1
  A1 -- "HTTPS" --> A2
  A1 --> G["Google Cloud: Firebase, Firestore, Gemini"]
  A2 --> G
```

- Secrets are Azure app settings on each app. They are not in the repository and not in the deploy scripts (`deploy/azure-deploy.sh`, `deploy/azure-deploy-payments.sh`).
- Both apps are reached over HTTPS only. The payments deploy script sets HTTPS only and TLS 1.2 as the minimum. For the site these settings are made in the Azure portal, so they are checked in the [release checklist](deployment-and-operations.md).
- Dependencies are shipped with the zip from the lock file, so what runs is what CI tested.
- Releases are manual from a team member's computer after the pull request is merged. The site must be restarted after a FAQ upload.

## 4. Login and session (sequence)

```mermaid
sequenceDiagram
  participant U as Browser
  participant S as Site
  participant F as Firebase Auth
  U->>S: POST /login (email, password, CSRF token) over HTTPS
  S->>S: check CSRF, rate limit (5 per email, 20 per IP, 5 min)
  S->>F: signInWithPassword
  F-->>S: ID token, or "wrong credentials"
  S->>F: create session cookie (2 hours)
  S-->>U: Set-Cookie __Host-session (HttpOnly, Secure, SameSite=Lax)
  U->>S: later requests with the cookie
  S->>F: verify cookie (admin pages also check revocation)
  S->>S: decide(path, user): allow, login or forbidden
```

## 5. Order and payment flow

```mermaid
sequenceDiagram
  participant U as Browser
  participant S as Site
  participant D as Firestore
  participant P as payments-api
  U->>S: POST /api/orders (SKU and quantity only, CSRF header)
  S->>S: validate, price from the catalog
  S->>D: one transaction: order + ledger entry + ledger head
  U->>S: POST /api/orders/{id}/pay (card, CSRF header)
  S->>S: owner check, status must be "placed", payment rate limit
  S->>P: amount from the saved order + X-Api-Key (worker thread)
  P->>D: masked transaction record (hash chain)
  P-->>S: approved or declined code
  S->>D: if approved: placed to paid + ledger entry in one transaction
  S-->>U: result (no card data stored or logged)
```

## 6. Logging and monitoring

```mermaid
flowchart LR
  S["Site"] -- "SECURITY lines (hashed email)<br/>LEDGER lines (seq, hash)" --> L["App Service log stream"]
  P["payments-api"] -- "masked transactions<br/>hash-chained" --> D[("Firestore transactions")]
  S -- "ledger entries, head" --> D
  A["Admin"] -- "/admin/ledger, verify_ledger" --> S
```

Security events logged: failed and successful login, forbidden access, CSRF rejection, rate limiting, order status changes, payment outcomes. Logs never contain passwords, plain emails, card numbers or chat text.

## 7. CI/CD and release flow

```mermaid
flowchart LR
  PR["Pull request"] --> CI
  subgraph CI["GitHub Actions (read-only token)"]
    T1["tests (site)"]
    T2["tests (payments-api)"]
    T3["Bandit"]
    T4["pip-audit"]
    T5["gitleaks"]
    T6["SBOM"]
  end
  CI --> R["Review + merge to main"]
  R --> DEP["Manual deploy script (az CLI)"]
  DEP --> AZ["Azure App Service"]
```

All third-party actions are pinned to full commit hashes. Bandit and SBOM results are kept as build artifacts. Branch protection on `main` is not enabled yet (T-17, owner Harold).

## 8. Authorization model

Access is decided in one place, `decide()` in `auth.py`, for every request before any route code runs. Anything not listed as public needs a login.

| Resource | Anonymous | Customer | Admin |
|---|---|---|---|
| Home, shop, product pages, bag, approach, contact, privacy, login, register, `/api/products` | Allow | Allow | Allow |
| `/checkout`, `/account`, `/assistant`, `/orders`, `/orders/{id}`, `/api/orders`, `/api/chat` | Redirect to login (401 for `/api/`) | Allow, own data only | Allow |
| `/admin`, `/admin/orders`, `/admin/ledger`, `/admin/orders/{id}/status` | Redirect to login | 403 Forbidden | Allow (revocation checked) |
| Any unknown path that is not public | Redirect to login | Allow, then 404 | Allow, then 404 |

Object-level rules (checked in the routes, not only in the path table):

| Rule | Where |
|---|---|
| An order can be read, paid or cancelled only by its owner (admins can read and change status). Other people's orders answer 404, the same as a missing order | `order_routes.py`, `payment_routes.py` |
| Customers can only cancel their own order while it is "placed" | `orders.py` |
| Status changes follow a fixed table: placed to paid or cancelled, paid to shipped or cancelled, shipped to delivered. Delivered and cancelled are final | `orders.py` |
| Only the internal payment actor can mark an order paid, and only for the owner. A session can never have that role | `orders.py` |
| Roles are `customer` (default) or `admin`; an unknown role counts as customer. Admin is granted only by `scripts/make_admin.py` | `auth.py` |

## 9. Security controls

Each control lists the six points the course asks for.

### C1 Deny-by-default access control
| | |
|---|---|
| Threat addressed | T-06 customer becomes admin; forgotten routes left open (F-004) |
| Where enforced | `auth.authorize` middleware and `decide()`; checks run before routing |
| Why this design | One table decides everything, so a new route is private without anyone remembering to protect it |
| Assumptions | Firebase returns correct role claims; the middleware stays registered (tests would fail otherwise) |
| Limitations | Path-based only: ownership of orders still needs the route-level checks in section 8 |
| Residual risk | Low |

### C2 Session cookie
| | |
|---|---|
| Threat addressed | T-05 session theft and forgery |
| Where enforced | `account.py`, `auth.set_cookie`, `read_session` |
| Why this design | Firebase signs the cookie, so we never store sessions or passwords; `__Host-` prefix, HttpOnly, Secure and SameSite=Lax limit theft and cross-site use |
| Assumptions | TLS ends at Azure; Firebase is trusted |
| Limitations | Normal pages accept a session until it expires (2 hours); only admin pages check revocation |
| Residual risk | Low |

### C3 CSRF protection
| | |
|---|---|
| Threat addressed | T-05 forged requests from another site |
| Where enforced | `auth.csrf_ok` on every POST (forms use a field, JSON calls use the `X-CSRF-Token` header) |
| Why this design | Double-submit token compared in constant time, no server-side state |
| Assumptions | The CSRF cookie cannot be set by another site (`__Host-` prefix) |
| Limitations | Token is reused while the cookie lives |
| Residual risk | Low |

### C4 Login hardening
| | |
|---|---|
| Threat addressed | T-04 password guessing and credential stuffing |
| Where enforced | `auth.RateLimiter` (5 failures per email and 20 per IP in 5 minutes), same answer for wrong password and unknown email, password length 10 to 128 |
| Why this design | Slows guessing and does not reveal which emails have accounts |
| Assumptions | One App Service instance |
| Limitations | Limits are in memory and reset on restart; lockout per email lets someone block a victim for 5 minutes; no multi-factor login yet (see the [design notes](design-notes.md)) |
| Residual risk | Medium |

### C5 Server-side prices and input validation
| | |
|---|---|
| Threat addressed | T-01 price tampering, T-14 flooding |
| Where enforced | `order_routes.py`, `orders.py` |
| Why this design | The browser is never trusted: it sends SKU and quantity, the server looks up the price. Strict limits (1 to 10 lines, quantity 1 to 20, known SKUs, no duplicates, 4 KB body, 10 orders per user per hour) |
| Assumptions | The catalog data is correct |
| Limitations | Stock is checked but not reduced |
| Residual risk | Low |

### C6 Ownership checks
| | |
|---|---|
| Threat addressed | T-02 reading or changing another customer's order |
| Where enforced | Every order and payment route compares the order's owner to the session user |
| Why this design | Path rules cannot know who owns an order; answering 404 for "not yours" avoids confirming that an id exists |
| Assumptions | Order ids are random 16-character hex values |
| Limitations | None known |
| Residual risk | Low |

### C7 Tamper-evident ledger
| | |
|---|---|
| Threat addressed | T-03 silent edits or deletion of orders |
| Where enforced | `ledger.py` (HMAC-SHA-256 hash chain), `orders.py` (one transaction for order, entry and head), `/admin/ledger`, `scripts/verify_ledger.py` |
| Why this design | One organisation owns the data, so a keyed chain gives the tamper evidence of a blockchain without cost, mining or wallets |
| Assumptions | `LEDGER_SECRET` stays only in Azure settings and the database is a separate system |
| Limitations | Someone with both database write access and the secret could rebuild history (F-014); detection happens when the chain is checked, not at the moment of change |
| Residual risk | Low to Medium |

### C8 Service-to-service security (payments-api)
| | |
|---|---|
| Threat addressed | T-10 outsider calls payments-api; T-11 double or wrong charges |
| Where enforced | `require_api_key` (401, also when no key is set); HTTPS and TLS 1.2 minimum; status checked before charging; one payment per order (409) |
| Why this design | The service decides payments but cannot mark an order paid; only the shop can, through a role that a session can never have |
| Assumptions | The shared key stays secret |
| Limitations | One shared key for both services; same service account as the site (F-015) |
| Residual risk | Low to Medium |

### C9 Card data handling
| | |
|---|---|
| Threat addressed | T-09 card number or CVV in logs, orders or responses |
| Where enforced | `payment_routes.py` passes the card on and forgets it; payments-api stores only a masked number; validation errors do not echo the sent data |
| Why this design | Data that is never stored cannot leak |
| Assumptions | Only test cards are used |
| Limitations | The card does pass through server memory for the length of one request |
| Residual risk | Low |

### C10 EkoAgent limits and PII masking
| | |
|---|---|
| Threat addressed | T-07 prompt injection, T-08 personal data to an external AI, T-14 cost |
| Where enforced | `pii.py`, `agent.py`, `agent_tools.py`, `chat_routes.py` |
| Why this design | The model is assumed to be foolable, so the server limits what a trick can reach: read-only tools, user taken from the session, masked input and output, hidden marker check, 4 tool rounds, 20 messages per 10 minutes, daily cap |
| Assumptions | Gemini follows its API contract |
| Limitations | Masking is pattern-based and can miss names in free text; limits are per process |
| Residual risk | Medium |

### C11 Browser protections
| | |
|---|---|
| Threat addressed | T-05 script injection, clickjacking, mixed content |
| Where enforced | `SECURITY_HEADERS` in `main.py` (strict CSP with no inline scripts, HSTS, nosniff, frame deny, no referrer); chat output rendered with `textContent` |
| Why this design | Even if some text were injected, the browser would refuse to run it |
| Assumptions | Browsers enforce CSP |
| Limitations | `style-src 'self'` means no inline styles are allowed, which constrains the front end |
| Residual risk | Low |

### C12 Database access rules
| | |
|---|---|
| Threat addressed | T-15 direct database access from a browser |
| Where enforced | `firestore.rules`: orders, ledger, config and FAQ deny all client access; products are read-only and active only; everything else is denied |
| Why this design | Browsers only talk to our server, so the database never needs to trust a client |
| Assumptions | The service account key stays server-side |
| Limitations | The service account bypasses the rules (it uses IAM instead) |
| Residual risk | Low to Medium |

### C13 Secrets management
| | |
|---|---|
| Threat addressed | T-12 secrets in the repo, logs or screenshots; T-19 teammate reads settings |
| Where enforced | Azure app settings only; gitleaks on every pull request; deploy scripts contain no secrets; fail closed when a key is missing |
| Why this design | One place for secrets that is not part of the code |
| Assumptions | Team members are careful with screenshots |
| Limitations | Contributors on the Azure app can read its settings (accepted, F-014) |
| Residual risk | Medium to Low |

### C14 Build and supply chain
| | |
|---|---|
| Threat addressed | T-13 vulnerable or malicious dependency, T-17 unreviewed change |
| Where enforced | `.github/workflows/ci.yml`: tests, Bandit, pip-audit, gitleaks, CycloneDX SBOM, read-only token, actions pinned by hash |
| Why this design | Every pull request is checked the same way before anyone merges |
| Assumptions | Reviewers read the checks |
| Limitations | No branch protection yet; deployment is manual |
| Residual risk | Medium until branch protection is on |

### C15 Safe errors and logging
| | |
|---|---|
| Threat addressed | T-18 information in errors; repudiation of security events |
| Where enforced | `http_error` handler (fixed texts, never repeats the address), API docs off, `auth.log_event` (hashed email) |
| Why this design | Attackers learn nothing from errors; the team can still trace what happened |
| Assumptions | App Service keeps the log stream available |
| Limitations | Log retention and who can read logs are set by Azure, see the [design notes](design-notes.md) |
| Residual risk | Low |

## 10. Security principles

| Principle | Where we apply it |
|---|---|
| Least privilege | CI token is read-only; customers can only cancel their own placed order; the payment actor can only do placed to paid; Firestore rules give browsers nothing |
| Deny by default | `decide()` treats every path as private unless listed; unknown roles are customers; Firestore rules deny anything not matched |
| Defence in depth | Orders are protected by the access check, CSRF, ownership check, validation, rate limit, ledger and database rules together |
| Fail secure | Missing `PAYMENTS_API_KEY` gives 401; missing `LEDGER_SECRET` refuses orders (503); any session error means not logged in |
| Never trust the client | Prices, user id and role all come from the server; the bag only holds SKU and quantity |
| Minimal attack surface | No admin signup, API docs off, EkoAgent tools are read-only, 4 tools only |
| Data minimisation | Orders hold a user id and no names or emails; masked card numbers only; chat text is not logged; PII masked before the AI |
| Separation of duties | The shop marks orders paid, payments-api only decides; code review is separate from the author |
| Secure defaults | Cookies are Secure unless a developer turns it off locally; HTTPS only |
| Auditability | Security log lines, hash-chained ledger and transaction log |
