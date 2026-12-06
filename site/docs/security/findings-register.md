# Security findings register

One row per finding from any tool, review, or test. Status: Open / Fixed / Accepted (with reason).

| ID | Date | Found by | Finding | Severity | Status | Fix / reason |
|----|------|----------|---------|----------|--------|--------------|
| F-001 | 2026-11-29 | pip-audit (SCA) | `opentelemetry-api` 1.45.1 has a known vulnerability (CVE-2026-126360); it is pulled in by `fastapi` and `firebase-admin` dependencies | Medium | Fixed | Pinned `opentelemetry-api==1.45.2` in `requirements.lock`; re-audit clean, 7 tests pass |
| F-002 | 2026-11-29 | Bandit (SAST) | Baseline scan of `site/src` and `seed`: no findings at medium or higher | – | Closed | Baseline recorded; CI runs it on every pull request |
| F-003 | 2026-11-29 | Self-review | FastAPI interactive docs (`/docs`, `/openapi.json`) were public and listed every API route | Low | Fixed | Disabled unless `ENABLE_DOCS=1`; covered by `test_api_docs_are_off` |
| F-004 | 2026-11-29 | Self-review | No login or roles; any unknown path was reachable | Medium | Fixed | Deny-by-default access control and customer/admin roles (see `login-design.md`) |
| F-005 | 2026-11-29 | Design review | Checkout was a front-end demo: order prices and totals would have been trusted from the browser | High | Fixed | Orders are priced on the server from the catalog; client sends only SKU and quantity (`test_price_comes_from_the_server_not_the_browser`) |
| F-006 | 2026-11-29 | Design review | No protection against silent edits or deletion of stored orders | Medium | Fixed | Keyed hash-chain ledger with verifier, admin check page and Firestore rules denying client access (see `orders-ledger-design.md`) |
| F-007 | 2026-11-29 | Design review | A chat assistant could be tricked (prompt injection) into revealing other customers' orders, or send personal data to an external AI | High | Mitigated | Server-side user binding for tools, read-only tools, PII masking, output cleaning, daily cap; tests including trick questions (see `agent-design.md`) |
| F-008 | 2026-12-05 | Bandit (CI on main) | `payments.py` opened a URL with `urllib` without checking the scheme (B310); the Bandit job failed on `main` after the payments merge | Medium | Fixed | PR #19 switched to `http.client` with an http/https-only check (`test_payments_api_url_must_be_http`) |
| F-009 | 2026-12-05 | Self-review | An approved payment did not mark the order as paid, so the ledger never recorded payments | Medium | Fixed | Internal payment actor can only do placed to paid, with a ledger entry (SR-36, SR-38) |
| F-010 | 2026-12-05 | Self-review | A cancelled or already paid order could still be sent to payments-api for a charge | Medium | Fixed | Order status is checked before any charge (SR-37) |
| F-011 | 2026-12-05 | Self-review | The payment call blocked the async route, so one slow payment could freeze the whole site | Low | Fixed | Call runs in a worker thread (SR-40, `test_charge_goes_to_a_worker_thread_so_the_site_does_not_freeze`) |
| F-012 | 2026-12-05 | Self-review | CI did not run the payments-api tests or scan its code | Low | Fixed | New `tests-payments-api` job; Bandit also scans `payments-api/app` |
| F-013 | 2026-12-05 | Self-review | Card could be charged while the order update fails (database down) with nobody noticing | Low | Mitigated | Logged as `paid_not_recorded` for the shop to fix by hand (SR-39) |
| F-014 | 2026-12-05 | Self-review | A team member with Contributor rights on the site app can read its app settings, including the ledger key | Medium | Accepted | Trusted teammate who needs to manage payments settings; uses own login; keys are rotated at course end |
| F-015 | 2026-12-05 | Self-review | payments-api uses the same Firebase service account as the site, so it has more rights than it needs | Low | Accepted | Simpler for a student project; a separate account with Firestore-only rights would be better in production |
| F-016 | 2026-12-06 | Security testing (Shaurya), `test_known_gaps_in_masking` | The personal-data masking before text goes to Gemini misses written-out emails such as `ana (at) example (dot) com`, and also free-text names and addresses (the last two are the residual risk already noted for T-08) | Low | Open | Proposed: add a rule for written-out emails; names and addresses stay a known limit. Needs a decision from Juan. The four cases are marked xfail in `site/tests/test_security_testing.py` until fixed |
| F-017 | 2026-12-07 | Self-review (Juan) | A Firebase service account key had to be given to the security testing lead so he can run the shop locally, which adds one more copy of a server secret outside Azure | Low | Accepted | A separate account `shaurya-testing` was created with only the Firebase Authentication Admin role (no database role); the key is sent privately, kept outside the repo and deleted with the account key at course end (see `design-notes.md`, section 1) |

## How scans run
GitHub Actions (`.github/workflows/ci.yml`) on every pull request: tests, Bandit, pip-audit, gitleaks, and a CycloneDX SBOM saved as a build artifact.
