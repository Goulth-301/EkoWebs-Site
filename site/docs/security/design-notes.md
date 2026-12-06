# Security design notes

Short designs for areas the course asks us to document. Each note says what we do now, what we would do next, and what we did not build and why.

Related: [architecture](architecture.md), [threat model](threat-model.md), [login design](login-design.md).

## 1. Secrets: inventory and rotation

| Secret | Where it lives | Who can read it | Used by | Rotate when |
|---|---|---|---|---|
| `FIREBASE_WEB_API_KEY` | Azure settings (site) | Azure Contributors | Login call to Firebase | Suspected leak |
| Firebase service account | Azure settings (both apps, as base64); a local file outside the repo for developers | Azure Contributors; developers who were given a key | Database access, session cookies | Suspected leak, a member leaves, course end |
| `LEDGER_SECRET` | Azure settings (site) | Azure Contributors | Ledger hash chain | Course end (see caveat) |
| `PAYMENTS_API_KEY` | Azure settings (both apps) | Azure Contributors | Site to payments-api | Suspected leak, course end |
| `GEMINI_API_KEY` | Azure settings (site); each developer has their own for local tests | Azure Contributors; owner of the personal key | EkoAgent | Suspected leak (this happened once), course end |

Rules:
- A secret is never in the repository, a log, a screenshot or a chat. gitleaks scans every pull request.
- Each developer uses a personal Gemini key. Shared keys (Firebase) are given in private and listed here.
- A key that appears anywhere it should not is treated as leaked: revoke first, replace second.

How to rotate (any key except the ledger secret):
1. Create the new value (new key, or `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`).
2. Set it in Azure app settings (for `PAYMENTS_API_KEY`, on both apps in the same minute).
3. Restart the apps and run the smoke test ([deployment notes](deployment-and-operations.md)).
4. Revoke the old value at its source.

Caveat for `LEDGER_SECRET`: the chain is keyed, so a new secret cannot verify old entries. Rotating it needs a key version stored with each entry. We did not build this because the data is made up. The plan is to keep the secret for the life of the project and retire it, with the data, at course end.

Course-end clean-up: delete the Firebase service account keys (including the one given to Shaurya), the Gemini keys, `PAYMENTS_API_KEY`, `LEDGER_SECRET`, and Harold's Contributor role.

## 2. Logs: what, where, how long, who can read

| Log | Content | Where | Integrity |
|---|---|---|---|
| Security events | login success and failure, forbidden access, CSRF rejection, rate limiting, order status change, payment outcome; hashed email, uid, ip, path | Site output, App Service log stream | Plain text, not tamper-proof |
| Ledger lines | `LEDGER appended seq=... hash=...` for every order event | Site output, plus the ledger in Firestore | The chain, and the log copy of the head, expose edits and a removed last entry |
| Transactions | masked card number, amount, response code, auth code | Firestore `transactions` | Hash chain written by payments-api |
| Never logged | passwords, cookies, plain emails, card numbers, CVV, chat text | – | Covered by tests (SR-09, SR-27, SR-36 to SR-40) |

Who can read: Azure Contributors (log stream) and anyone with Firestore access through the service account or the Firebase console. Browsers can read none of it (Firestore rules).

Retention and limits (honest version):
- App Service logs are not an archive. Before the demo, copy the relevant lines into the evidence folder.
- Firestore data stays until deleted; we delete it at course end.
- There is no alerting. A real shop would send security events to a central service with alerts on repeated failures, forbidden access and `paid_not_recorded`.

## 3. Multi-factor login (design, not built)

Goal: a stolen or guessed password alone is not enough, starting with admins.

Design:
1. Use Firebase Authentication multi-factor with an authenticator app (TOTP). As far as we know this needs the Identity Platform upgrade of the Firebase project.
2. Enrolment: after login, the user opens Account, scans a QR code, enters one code to confirm. Show recovery codes once.
3. Login: Firebase answers the password step with "second factor required"; the site asks for the 6-digit code and only then creates the session cookie.
4. Policy: required for admins, optional for customers.
5. Recovery: recovery codes; if lost, another admin resets the factor in Firebase.
6. Tests to add: admin without a second factor cannot reach `/admin`; a wrong code does not create a session; rate limiting applies to code attempts too.

Why not built: the upgrade needs billing details and a change to the sign-in call, and the course does not require implementation. It is listed as the residual risk of T-04.

## 4. Password reset (not built, and why)

A reset flow is an attack surface of its own: it can reveal which emails have accounts, be used to flood someone's inbox, and gives account takeover to whoever controls the email. For a project with test accounts, the safer choice is to leave it out. A forgotten password means creating a new test account, or an admin resetting it in the Firebase console.

If it were built:
- The site asks Firebase to send the reset email and always shows the same message, whether the account exists or not.
- Rate limit by email and by IP, like login.
- The link comes from Firebase and expires; after a reset, revoke all sessions of that user (`revoke_sessions` exists).
- Log the event with the hashed email.
- Tests: same response for known and unknown email; the limit applies; old sessions stop working.
