# Security findings register

One row per finding from any tool, review, or test. Status: Open / Fixed / Accepted (with reason).

| ID | Date | Found by | Finding | Severity | Status | Fix / reason |
|----|------|----------|---------|----------|--------|--------------|
| F-001 | 2026-11-29 | pip-audit (SCA) | `opentelemetry-api` 1.45.1 has a known vulnerability (CVE-2026-126360); it is pulled in by `fastapi` and `firebase-admin` dependencies | Medium | Fixed | Pinned `opentelemetry-api==1.45.2` in `requirements.lock`; re-audit clean, 7 tests pass |
| F-002 | 2026-11-29 | Bandit (SAST) | Baseline scan of `site/src` and `seed`: no findings at medium or higher | – | Closed | Baseline recorded; CI runs it on every pull request |

## How scans run
GitHub Actions (`.github/workflows/ci.yml`) on every pull request: tests, Bandit, pip-audit, gitleaks, and a CycloneDX SBOM saved as a build artifact.
