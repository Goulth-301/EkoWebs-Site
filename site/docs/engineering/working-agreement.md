# Engineering working agreement

How the four of us work on Eko-Webs. It follows the secure development course: security is built in at every step and every claim has evidence.

## Project conventions

- Server-side code does the checking. Browser checks are for comfort only. Prices, roles and order ownership are always decided on the server.
- Deny by default: a page is closed unless it is listed as public (`auth.PUBLIC_PATHS`). Admin pages need the admin role.
- Validate input at the boundary with allowlist rules and Pydantic models. Limit sizes. Render untrusted text as text, with no `innerHTML` or inline scripts (the CSP blocks them).
- No homemade cryptography. Passwords are handled by Firebase Authentication; the ledger uses HMAC-SHA-256 from the standard library.
- Secrets live in Azure app settings or a local file outside the repo. Never in code, tests, logs or screenshots. gitleaks checks every pull request.
- Logs have `SECURITY` events with hashed emails, and never passwords, tokens, card numbers or message text.
- Pin direct dependencies in `requirements.txt` and the full set in `requirements.lock`. Review new dependencies before adding them.
- Test and demo data is made up. No real personal, payment or login data, and no scanning of the live site; security tests run on a local copy.

## Change workflow

1. Work on a branch, never directly on `main`. Name it after the change.
2. For security-relevant features, write the requirement and its acceptance test first (see the design notes in `security/`).
3. Open a pull request. CI must be green: tests, Bandit, pip-audit, gitleaks, SBOM.
4. A teammate reviews it. Review comments that point to real problems become entries in the findings register.
5. After the merge: deploy, restart the app and check the change in the browser.
6. Record findings, fixes and remaining risk in `security/findings-register.md`.

Each member takes part in at least two documented peer reviews.

## Roles

| Area | Main person |
|---|---|
| Login, orders, ledger, EkoAgent, LoRA, CI, hosting, domain, UI/UX | Juan |
| Repository owner, Firestore catalog and rules, payments | Harold |
| Storefront and styling | Viktor |
| Security testing: test plan, red-team table, scanning, fuzzing, reviews | Shaurya |

Everyone must be able to explain every part of the project, including parts written mostly by a teammate or with AI help.

## Generative AI

Every substantial use is written in [`ai-disclosure/log.md`](../ai-disclosure/log.md): tool, purpose, prompt summary, what was used and how we verified it. We read and test generated code, check suggested dependencies and only submit what we can explain.

## Known limits

- Payments are simulated. The payment service shares the shop's Firebase service account (accepted risk F-015).
- A teammate with Contributor rights on the shop app can read its settings (accepted risk F-014). Keys are rotated at the end of the course.
- Password reset and multi-factor login are not built yet.
- The whole list of findings and accepted risks is in [`security/findings-register.md`](../security/findings-register.md).
