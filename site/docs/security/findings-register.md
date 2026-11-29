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

## How scans run
GitHub Actions (`.github/workflows/ci.yml`) on every pull request: tests, Bandit, pip-audit, gitleaks, and a CycloneDX SBOM saved as a build artifact.
