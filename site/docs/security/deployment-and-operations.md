# Deployment and operations

How a change gets from a pull request to the live site, and how we check it. Related: [architecture](architecture.md) section 7, [threat model](threat-model.md) T-17.

## Release procedure
1. Open a pull request from a branch. CI must be green: tests (site and payments-api), Bandit, pip-audit, gitleaks, SBOM.
2. Another team member reviews and approves. Nobody merges their own change without a second person looking at it.
3. Merge to `main`.
4. On a computer with the Azure CLI signed in (`az login`), from the repository root:
   - Site: `bash deploy/azure-deploy.sh`
   - payments-api (only if it changed): `bash deploy/azure-deploy-payments.sh`
5. If the FAQ changed: `python -m scripts.upload_faq` (from `site/`), then restart the site (`az webapp restart -g EcommerceWSB -n ecommerceWSB`). The FAQ is read only at start.
6. Run the smoke test: `bash deploy/smoke-test.sh`.
7. Write a line in the team chat: what was deployed and the commit.

## Release checklist (check before the demo)
| Check | How |
|---|---|
| Both apps are HTTPS only | Azure portal, app, Settings, Configuration, General settings |
| Minimum TLS version is 1.2 on both | Same page |
| Certificate for `ekowebs.tech` is valid | Browser padlock, or the smoke test |
| No secret is in app code or scripts | gitleaks is green |
| App settings are present | Azure portal, Environment variables (names only, never screenshot values) |
| `COOKIE_SECURE` and `ENABLE_DOCS` are not set | Same page |
| Azure budget alert exists | Azure portal, Cost Management, Budgets |

## Smoke test
`deploy/smoke-test.sh` runs five checks against the live site and prints PASS or FAIL for each: home page answers 200 over HTTPS, plain http redirects to https, security headers are present, `/admin` sends an anonymous visitor to login, and a missing product page gives a friendly 404 (an anonymous visitor asking for any other unknown path is sent to login first, by design).

## Rollback
The previous version is any earlier commit on `main`. Check it out (`git checkout <commit>`), run the same deploy script, run the smoke test, then go back to `main`. The deploy zip is rebuilt from the lock file each time, so the result matches what CI tested for that commit.

## CI notes
- The pipeline token is read-only (`permissions: contents: read`).
- Third-party actions are pinned to full commit hashes.
- Bandit and SBOM results are kept as build artifacts for each run.
- Still open: branch protection on `main` (Harold) and Dependabot.
