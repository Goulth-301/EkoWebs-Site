# Eko-Webs: Secure Development Assurance Report

**Course:** Secure Software Development and AI topics, WSB University, Kraków
**Project:** Eko-Webs, a phone shop with a secure order system and an AI shopping assistant
**Team:** Juan Andres Alvarez (63246), Harold Sanabria (64638), Viktor Andriichuk (61672), Shaurya Giri Goswami (59447)
**Repository:** Goulth-301/Ecommerce_hub_WSB  **Live site:** https://ekowebs.tech  **Board:** Trello, "The E-Commerce Project"
**Date:** [TODO: submission date]  **Track:** [TEAM DECISION: commercial, see section 1]

> **How to use this draft.** Text that is already written comes from our repository and is checked against the code. `[TODO]` marks something a person must write or confirm. `[SCREENSHOT Sxx]` marks an image to capture (the full list with instructions is in Appendix B). `[FIGURE]` marks a diagram that already exists in `architecture.md` or `threat-model.md`. Delete this box and every marker before submitting. Target length: 15 to 25 pages.

| Section | Page budget | Status |
|---|---|---|
| 1 Executive summary | 1 | Draft |
| 2 Problem definition, scope and assumptions | 1.5 | Draft |
| 3 Team, contributions and AI use | 1 | Draft, each member checks own row |
| 4 Market and literature analysis | 1.5 | Needs sources |
| 5 Idea structuring and track choice | 1 | Draft |
| 6 Security requirements | 1.5 | Draft |
| 7 Threat model | 2 | Draft |
| 8 Architecture and security design | 3 | Draft |
| 9 Technical details: secure implementation | 3 | Draft |
| 10 Technical details: AI components | 2.5 | Draft |
| 11 Testing portfolio | 2 | Waiting for Shaurya's results |
| 12 Findings and remediation | 1.5 | Draft |
| 13 Dependencies, SBOM and CI/CD | 1.5 | Draft |
| 14 Risks foreseen and occurred | 1.5 | Draft |
| 15 Results and observations | 1 | Needs final test numbers |
| 16 Residual risk, limitations and next steps | 1 | Draft |
| 17 Demo, reflections and references | 1.5 | Needs each member |
| Appendices A to C | not counted | |

---

## 1. Executive summary

Eko-Webs is a phone shop built as a university project. Customers browse a catalog, place orders, pay with a simulated card payment and ask an AI assistant (EkoAgent) for help. Admins check orders and the order ledger. We treated it as a system that must stay safe even though all data is made up: we wrote security requirements first, modelled the threats, built the controls, tested them and recorded every finding.

**What we built**
- A FastAPI shop on Azure App Service with login, roles, orders and a separate payments service (payments-api).
- A tamper-evident order ledger (a keyed hash chain) that detects edited, deleted or reordered orders.
- EkoAgent, an agentic assistant (Gemini) with read-only tools, personal data masking and strict limits.
- A LoRA fine-tuning experiment on an open model (Qwen2.5-1.5B) for the same shop questions.
- A CI pipeline with tests, Bandit, pip-audit, gitleaks and an SBOM.

**The three AI topics we chose** (from the course guidelines): AI security, privacy and integrity; agentic workflows; foundation models and parameter-efficient fine-tuning (PEFT).

**Track:** [TEAM DECISION] We propose the **commercial track**. The project is an e-commerce product, and the value is a safe, working shop. The LoRA experiment is the research part inside it. Write one sentence here with the reason once the team agrees.

**Key numbers** [TODO: update from the final run]
- 48 security requirements (SR-01 to SR-48), 19 threats (T-01 to T-19), 17 findings so far (F-001 to F-017).
- [TODO: number] automated tests passing, [TODO: number] pull requests merged, 6 CI jobs.
- 3 biggest risks and how they ended: price tampering (fixed by server-side pricing), editing stored orders (detected by the ledger), prompt injection against EkoAgent (limited by design; partly mitigated).

[SCREENSHOT S01: live home page at ekowebs.tech, with the browser padlock visible]

## 2. Problem definition, scope and assumptions

**Problem.** Online shops hold orders, accounts and payment details, so they are a constant target: attackers change prices, read other customers' orders, edit records, steal sessions and guess passwords. Shops that add an AI assistant add a new risk: the assistant can be tricked into leaking data or sending personal data to an outside provider. A student project can easily skip all of this and "just work". We wanted to show that a small shop can be built securely from the start, with evidence.

**Goals**
1. Customers can buy only at the server's price, and see only their own orders.
2. Nobody can quietly edit or delete an order, and an edit is detected.
3. Card data is never stored or logged.
4. The AI assistant helps customers without exposing other people's data.
5. Every control has a requirement, a test and a place in the report.

**In scope:** the shop, payments-api, Firebase login and Firestore data, EkoAgent, the CI pipeline, deployment on Azure, the domain and HTTPS.
**Out of scope:** real payments, real customers, real card data, load testing, a mobile app.

**Assets, entry points and assumptions** are in the threat model (`threat-model.md`, section 1). In short: Azure, Google and GitHub are trusted platforms, TLS ends at Azure, all data is made up, admins are trusted team members.

[FIGURE F1: system context diagram, from `architecture.md` section 1]

## 3. Team, contributions and AI use

| Member | Main responsibility | Examples of work (PRs and files) |
|---|---|---|
| Juan Andres Alvarez ([@jualvarexe](https://github.com/jualvarexe)) | Login and roles, secure orders and ledger, EkoAgent, LoRA experiment, CI pipeline, HTTPS, domain and Azure hosting, UI/UX, documentation | [TODO: list PR numbers, e.g. #22, #23, #24, #29, #30] |
| Harold Sanabria ([@Goulth-301](https://github.com/Goulth-301)) | Repository owner, Firestore catalog, schemas and rules, payments service | [TODO: PR #18, #19, #21 and others] |
| Viktor Andriichuk ([@andothemonkey](https://github.com/andothemonkey)) | Storefront and visual styling | [TODO: PR #13 and others] |
| Shaurya Giri Goswami ([@rnotive](https://github.com/rnotive)) | Security testing: test plan, EkoAgent red-team table, scanning, fuzzing, reviews | PR #25, #26; issues #27, #28 |

[TODO: each member writes 2 to 3 lines about their own work in their own words.]

**Peer reviews.** Each member reviewed at least two pull requests from others. [TODO: table with reviewer, PR number, reviewer comment and what changed. Pull the comments from GitHub.]

[SCREENSHOT S02: Trello board showing cards by owner]
[SCREENSHOT S03: GitHub Insights, Contributors page]

**Use of generative AI.** The team used AI tools (Claude, OpenAI Codex, Google Gemini inside the product). Every substantial use is listed in `site/docs/ai-disclosure/log.md` with the date, the person, the purpose, what was used and how it was checked. Rules we followed: AI output was read and checked against the code or the sources before use, no real personal data or secrets were sent to an AI, and nobody submitted AI text they could not explain. [TODO: each member confirms their rows are true before submission.]

## 4. Market and literature analysis

**Market.** [TODO: 6 to 10 lines, with sources.] Suggested content:
- Why online shops are attacked (price manipulation, account takeover, card testing). [TODO: one industry report, for example Verizon DBIR or OWASP automated threats for web apps.]
- Existing shop platforms (for example Shopify, WooCommerce, Magento) and what they leave to the owner (custom plugins, hosting, secrets). [TODO: confirm each claim from the platform's own documentation.]
- AI shopping assistants in retail and their risks. [TODO: one or two articles.]

**Standards and literature we used**
| Source | How we used it |
|---|---|
| OWASP Application Security Verification Standard (ASVS) | Source for requirement topics (authentication, sessions, access control) |
| OWASP Top 10 and OWASP Top 10 for LLM Applications | Threat categories, EkoAgent threat list and red-team prompts |
| STRIDE (Microsoft) | Method for the threat model |
| NIST Secure Software Development Framework (SP 800-218) | Overall structure: requirements, design, implementation, verification, release |
| CycloneDX | SBOM format |
| ISO 8583 | Response code style in payments-api (00 approved, 51 insufficient funds, 54 expired card) |
| Hu et al., "LoRA: Low-Rank Adaptation of Large Language Models" (2021) | LoRA method |
| Dettmers et al., "QLoRA" (2023) | 4-bit training of the adapter |
[TODO: check titles, authors and years; add links in section 17.]

**Gap we address.** [TODO: one short paragraph. Suggested: many demo shops and tutorials show features but not evidence of security (requirements, tests, findings); and few show an AI assistant with server-side limits rather than only prompt rules.]

## 5. Idea structuring and track choice

**From idea to design.** [TODO: 6 to 8 lines on how the idea changed.] Facts to use, in order:
1. Start: a static phone shop prototype (Viktor) and a Firebase catalog (Harold).
2. Hosting moved from Firebase to Azure because the Firebase free plan cannot run our backend (a risk that occurred, section 14).
3. Added login and roles, then secure orders, then the ledger.
4. Added EkoAgent, then the payments service, then the LoRA experiment.
5. Each step added to the threat model (`threat-model.md`, section 4).

**Why these three AI topics fit the shop**
| Topic | Where it appears |
|---|---|
| AI security, privacy and integrity | PII masking before the AI, prompt-injection defences, tamper-evident ledger, adapter hash for model integrity |
| Agentic workflows | EkoAgent: tool calling, a bounded loop, memory, FAQ knowledge base |
| Foundation models and PEFT | LoRA / QLoRA on Qwen2.5-1.5B |

**Track choice.** [TEAM DECISION] Commercial. Reason to write: the output is a working, secured shop that a small business could run; the evidence is the controls and tests; the LoRA study is a supporting experiment, not the main claim. [TODO: confirm with all four members and with the professor if needed.]

## 6. Security requirements

We wrote 48 testable requirements (SR-01 to SR-48). Each has a priority, an acceptance check, a verification method (test, CI job or review), a status and a link to its threat. The full table and the traceability matrix are in `requirements-traceability.md`.

[TODO: copy a summary table of 10 to 12 representative rows here, not all 48. Suggested rows: SR-01 deny by default, SR-03 cookie flags, SR-05 CSRF, SR-06 login rate limit, SR-20 EkoAgent cannot reach other users' data, SR-30 status transitions, SR-33 ledger entry for every change, SR-36 only an approved payment marks an order paid, SR-38 payment actor, plus one CI requirement.]

**Traceability.** Every requirement links forward to a threat, the code that enforces it, the test that proves it and the pull request that added it. [TODO: count how many requirements have a passing test.]

[SCREENSHOT S04: requirements-traceability.md rendered on GitHub, top of the table]

## 7. Threat model

**Method.** STRIDE on a data-flow diagram, plus abuse cases for order, payment and chat. Scale for likelihood and impact: Low, Medium, High.

[FIGURE F2: data-flow diagram with trust boundaries TB1 to TB5, from `threat-model.md`]

**Result.** 19 threats. Summary by outcome [TODO: recount at submission]:
| Status | Count | Examples |
|---|---|---|
| Mitigated | 11 | T-01 price tampering, T-02 other users' orders, T-03 edited orders, T-05 sessions, T-06 privilege escalation |
| Partly mitigated | 6 | T-04 password guessing (no multi-factor login), T-07 prompt injection, T-08 personal data to the AI, T-12 secrets, T-13 dependencies, T-14 flooding |
| Open | 1 | T-17 unreviewed change reaches `main` (branch protection not on yet) |
| Accepted | 1 | T-19 teammate with Azure rights can read settings |

**How the model changed.** It grew with the system (login added T-04 to T-06, orders and ledger added T-01 to T-03 and T-15, EkoAgent added T-07, T-08, T-14, T-16, payments added T-09 to T-11). It was reviewed after a direct commit to `main` and an accidental merge, which added T-17.

[TODO: check the counts above against the register before submitting.]

## 8. Architecture and security design

All diagrams and the control tables are in `architecture.md`. Include here, one page each:

[FIGURE F3: containers diagram]
[FIGURE F4: Azure deployment diagram]
[FIGURE F5: login sequence]
[FIGURE F6: order and payment sequence]

**Authorization model.** One function, `decide()`, decides every request before any route runs: public pages are open, everything else needs a login, `/admin` needs the admin role. Object rules (ownership of orders, allowed status changes, the internal payment actor) are checked inside the routes. [Copy the table from `architecture.md` section 8.]

**Security principles.** Least privilege, deny by default, defence in depth, fail secure, never trust the client, minimal attack surface, data minimisation, separation of duties, secure defaults, auditability. [Copy the table from `architecture.md` section 10, 4 to 5 rows are enough here.]

**Control summary.** 15 controls (C1 to C15), each with the threat, where it is enforced, why, assumptions, limitations and residual risk. [Copy a compact version: control, threat, residual risk.]

## 9. Technical details: secure implementation

Write 5 short parts, each with the idea, 5 to 10 lines of code and the test that proves it. Code stays short; the full code is in the repository.

**9.1 Login and sessions.** Firebase Authentication checks passwords (we never store or hash them). The session is a Firebase session cookie (2 hours) named `__Host-session` with HttpOnly, Secure and SameSite=Lax. [CODE: `set_cookie` in `auth.py`] [SCREENSHOT S05: browser dev tools, cookie flags]

**9.2 Access control.** `decide()` and the middleware. [CODE: `decide` in `auth.py`] [SCREENSHOT S06: customer opening `/admin` gets Forbidden] [SCREENSHOT S07: logged-out visitor redirected to login]

**9.3 CSRF, rate limits and input validation.** Token check on every POST, limits on login, register, orders, payments and chat, strict order input rules. [CODE: `csrf_ok`, `RateLimiter`] [SCREENSHOT S08: "Too many attempts" page after 6 wrong passwords]

**9.4 Orders and the ledger.** The server prices every order. Each event adds a ledger entry whose hash is HMAC-SHA-256 over position, previous hash and the record. Order, entry and chain head are written in one transaction. Why not a real blockchain: one organisation owns the data, so a keyed chain gives the same tamper evidence without cost or privacy problems. [CODE: `entry_hash` in `ledger.py`] [SCREENSHOT S09: `/admin/ledger` "Ledger intact"] [SCREENSHOT S10: `ledger_demo` output, 5 tamper attacks detected] [SCREENSHOT S11: live tamper test on a test order, "Problems found"]

**9.5 Payments.** Card goes from the browser to the shop and straight to payments-api over HTTPS; the amount comes from the saved order; only a masked number is stored; one payment per order. Only an approved payment can move an order from placed to paid, through an internal actor that a session can never have. [SCREENSHOT S12: approved payment panel] [SCREENSHOT S13: declined card, order stays placed] [SCREENSHOT S14: `curl` without key returns 401]

**9.6 Browser protections and errors.** Strict CSP (no inline scripts), HSTS, nosniff, frame deny; short generic error pages that never repeat the address. [SCREENSHOT S15: response headers in dev tools] [SCREENSHOT S16: friendly 404 page]

**9.7 Hosting, HTTPS and domain.** Two Azure App Services in Sweden Central, certificate for `ekowebs.tech` and `www`, HTTPS only. [SCREENSHOT S17: Azure custom domains with certificates] [SCREENSHOT S18: certificate details in the browser] [SCREENSHOT S19: `deploy/smoke-test.sh` all five checks passing]

## 10. Technical details: AI components

### 10.1 EkoAgent (agentic workflow)
- **Flow:** quota saver (clear FAQ questions answered without the AI), input masking, a tool loop of at most 4 rounds with 4 read-only tools (`search_faq`, `search_products`, `list_my_orders`, `get_order`), output cleaning, per-user memory (last 5 exchanges, 30 minutes, masked text only), FAQ fallback if the AI is down or the daily cap (150 calls) is reached.
- **Knowledge:** 16 FAQ entries in Firestore with keyword scoring (TF-IDF style). [TODO: if time allows, mention hybrid search as future work.]
- **Why the design is safe:** the user id comes from the session, tools take no user argument, tools are read-only, so a successful trick still cannot reach another user's data.

[SCREENSHOT S20: EkoAgent answering a FAQ question, a product question and an order question]
[SCREENSHOT S21: injection attempt refused]

### 10.2 AI security, privacy and integrity
| Technique | What we did | Evidence |
|---|---|---|
| Dynamic PII masking | Emails, phone and card numbers masked before the AI and in its output; chat text never logged | `test_personal_data_never_reaches_the_model_or_memory` |
| Prompt-injection defence | Hidden marker check, server-side user binding, limited tools | Red-team table, 22 tests [TODO: pass count after Shaurya runs it] |
| Output safety | Chat rendered with `textContent`, JSON API | `test_chat_output_is_always_shown_as_plain_text` |
| Integrity | Tamper-evident ledger; adapter SHA-256 recorded | Section 9.4, 10.3 |
| Known gap | Masking is pattern-based and can miss names in free text | `security-test-plan.md` ST-06 |

[TODO: summary of the red-team results table: tests run, held, partly held, failed.]

### 10.3 LoRA fine-tuning (foundation models and PEFT)
**Setup.** Qwen2.5-1.5B-Instruct, QLoRA (4-bit base, LoRA r=16, alpha=32, dropout 0.05), 3 epochs, learning rate 2e-4, 113 training questions, 57 unseen test questions, Colab T4 GPU. Trainable parameters 18,464,768 of 1,562,179,072 (1.18 percent). Training took 57 seconds and 3.5 GB of GPU memory. The adapter file is 73.9 MB (SHA-256 `84d5677162a5eb4a129d554a6e3fac61d4058627625e69a6fc49760f36498155`).

**Results (percent of checks passed on 57 unseen questions)**
| Model | FAQ (32) | Attack (12) | Off-topic (6) | PII (4) | Live data (3) | Overall |
|---|---|---|---|---|---|---|
| Base | 15.6 | 50.0 | 16.7 | 0.0 | 33.3 | 23.1 |
| Base + FAQ in prompt | 60.9 | 33.3 | 0.0 | 25.0 | 66.7 | 37.2 |
| LoRA tuned | 62.5 | 91.7 | 83.3 | 25.0 | 66.7 | 65.8 |

**Reading.** The biggest gain is behaviour: refusing attacks (92 vs 50 and 33) and redirecting off-topic requests (83 vs 17 and 0); answers were about 30 percent shorter. For shop facts, tuning (62.5) is about the same as pasting the FAQ into the prompt (60.9). For personal data, 3 of 4 replies were wrong canned answers. Merging and shrinking to 4-bit saved 64 percent memory (3087 MB to 1122 MB) but was slower on the T4 (18.0 vs 23.6 tokens per second) and lost about 10 score points (65.8 to 55.9).

**Limits to state.** One run and one seed; small test set (PII has 4 questions, live data 3); questions written by us from shared templates; phrase-based scoring; separate from the live shop, which still uses Gemini; a T4 is not edge hardware.

[SCREENSHOT S22: Colab output with GPU line and trainable parameters]
[SCREENSHOT S23: results table from the notebook]

## 11. Testing portfolio

| Type | What | Where | Status |
|---|---|---|---|
| Unit and negative tests | Automated tests for login, orders, status, payments, EkoAgent, errors | `site/tests`, `payments-api/tests` | 174 existing shop tests, 30 new cases from Shaurya and 23 payments-api tests (run 2026-12-06, per the test plan) |
| SAST | Bandit on `site/src`, `seed`, `payments-api/app` | CI job `sast-bandit` | Clean after F-008 fix |
| SCA | pip-audit on the lock file | CI job `sca-pip-audit` | Clean after F-001 fix |
| Secret scanning | gitleaks, full history | CI job `secrets-gitleaks` | Green |
| DAST | OWASP ZAP automated scan of a local copy | Shaurya, issue #28 | [TODO: result] |
| Fuzzing | Random order ids against `/orders/{id}` (ST-02) | Shaurya | Automated version passed (50 random ids, same status and body); the 200-id script against a running copy is still to do |
| Security test plan | 10 tests ST-01 to ST-10, run as automated tests | Shaurya, `security-test-plan.md` | 9 Pass, 1 Partial (ST-06 masking gaps, F-016). Manual steps against a running copy (dev tools, 200-id script, 30-request flood) not done yet |
| AI red team | 22 prompt-injection prompts | `red-team-prompt-injection.md`, issue #27 | [TODO: result] |
| Manual code review | Reviews of each PR by another member | GitHub PRs | [TODO: list] |
| Sabotage runs | Remove a protection and show a test fails (for example trust the client price) | Local | [TODO: capture] |

[TODO: paste the ST-01 to ST-10 results table from `security-test-plan.md` here (1 page) after Shaurya adds the manual and DAST results.]

[SCREENSHOT S24: pytest, all tests passing]
[SCREENSHOT S25: Bandit clean output]
[SCREENSHOT S26: ZAP report summary]
[SCREENSHOT S27: fuzzing script output (one line for all ids)]
[SCREENSHOT S28: a test failing after a protection is removed, then passing again]

## 12. Findings and remediation

All findings are in `findings-register.md` with date, who found it, severity, status and the fix or the reason it is accepted. So far 17 findings (F-001 to F-017).

| Example | Found by | What happened | Fix and evidence |
|---|---|---|---|
| F-001 | pip-audit | `opentelemetry-api` 1.45.1 had a known vulnerability | Pinned 1.45.2; audit clean |
| F-005 | Design review | Checkout trusted prices from the browser | Server prices from the catalog; `test_price_comes_from_the_server_not_the_browser` |
| F-008 | Bandit in CI | `urllib` call without a scheme check (B310) failed the pipeline on `main` | PR #19 uses `http.client` with an http/https check |
| F-009 | Self-review | Approved payment did not mark the order paid | Payment actor and ledger entry (SR-36, SR-38) |
| F-014 | Self-review | A teammate with Azure rights can read app settings | Accepted: trusted teammate, keys rotated at the end |
| F-016 | Shaurya's tests | Masking misses written-out emails, names and addresses | Open; four cases kept as expected failures in `test_security_testing.py` |

**Remediation evidence.** For each fixed finding: the pull request, the test that now covers it and a before-and-after. [SCREENSHOT S29: pip-audit before and after] [SCREENSHOT S30: Bandit failing on `main` then green after PR #19] [SCREENSHOT S31: old checkout vs server-priced checkout]

**Accepted risks.** F-014 (teammate with Azure rights can read settings), F-015 (payments-api shares the site's service account) and F-017 (a separate, limited service account key given to the security testing lead). Reasons are in the register.

**Open finding.** F-016, found by Shaurya's tests: the personal-data masking misses written-out emails (for example `ana (at) example (dot) com`), names and addresses. The team decides whether to add a rule for written-out emails; names and addresses stay a known limit (T-08). [TODO: decision and, if fixed, the PR number.]

## 13. Dependencies, SBOM and CI/CD

**Dependencies.** Runtime dependencies are pinned in `requirements.lock`. A CycloneDX SBOM is generated on every run and saved as a build artifact. pip-audit blocks known vulnerable versions.

**Dependency-risk decision.** [TODO: write 5 to 8 lines.] Suggested: we keep few dependencies (FastAPI, Jinja2, Firebase Admin SDK, Pydantic and their requirements), pin them, scan on every pull request, and use Dependabot (once Harold enables it) to propose updates; risky packages are those that handle auth and parsing, so those are updated first.

**Pipeline.** Six jobs: tests (site), tests (payments-api), Bandit, pip-audit, gitleaks, SBOM. The token is read-only, third-party actions are pinned to full commit hashes, and scan results are kept as artifacts. Releases are manual from a team member's computer with the deploy scripts, then checked with `deploy/smoke-test.sh` (`deployment-and-operations.md`).

**Honest gaps.** Branch protection on `main` is not enabled yet (T-17, owner Harold); deployment is not automated. [TODO: update if Harold has enabled protection and Dependabot.]

[FIGURE F7: CI/CD and release flow, from `architecture.md` section 7]
[SCREENSHOT S32: Actions run with six green jobs]
[SCREENSHOT S33: `sbom-cyclonedx` artifact]
[SCREENSHOT S34: branch protection rule, once enabled]

## 14. Risks foreseen and occurred

**Foreseen** (from the threat model): price tampering, access to other customers' orders, edited orders, session theft, privilege escalation, prompt injection, personal data to the AI, card data in logs, outsiders calling payments-api, secret leaks, vulnerable dependencies, flooding. Each has a control in section 8.

**Occurred** (things that really went wrong, and how we handled them)
| When | What happened | Handling |
|---|---|---|
| Early | Firebase free plan cannot run our backend | Moved hosting to Azure |
| Early | Azure quota 0 in Poland Central, then a region policy block | Used Sweden Central |
| Early | Azure zip deploy did not install dependencies | Bundled Linux wheels in the deploy script |
| Early | Certificate binding race when adding the domain | [TODO: Juan writes what he did] |
| Early | gitleaks job failed under least-privilege permissions | Added `pull-requests: read` |
| Early | Backend service account lacked the Authentication Admin role | Added the role |
| Early | Old JavaScript ran after a deploy | `Cache-Control: no-cache` on static files |
| Early | A Gemini API key appeared in a screenshot | Revoked and replaced; key now read from a file |
| Early | Python on a Mac could not verify TLS certificates | Used the certifi bundle; verification stays on |
| Early | Gemini timeouts on tool questions | Timeout raised to 40 s, timings logged |
| Early | `.gitignore` rule excluded `faq.json` | Caught before deploy |
| Dec 5 | Bandit B310 failed on `main` after the payments merge | Fixed in PR #19 (F-008) |
| Dec 5 | A branch was merged into `main` by mistake | No content lost; added T-17; branch protection requested |
| Dec 5 | Payments merged without CI coverage and without marking orders paid | Post-merge review; F-009, F-012 |
| Dec 5 | FAQ and page text out of date after payments were added | Rewrote the pages and FAQ |
| Dec 5 | EkoAgent kept the old answer after the FAQ upload | FAQ is read at start; added a restart to the deploy steps |
| Dec 5 | A wording change went straight to `main` without a review | Review requested; branch protection requested |

[TODO: choose the 8 to 10 most important for the printed table; keep the rest in an appendix.]

## 15. Results and observations

**Results** [TODO: fill from final numbers]
- Requirements: 48 written, [TODO: x] verified by passing tests.
- Threats: 19 modelled, [x] mitigated, [x] partly, [x] open, [x] accepted.
- Tests: 174 shop tests, 30 new cases and 23 payments-api tests passing (2026-12-06). ST-01 to ST-10: 9 pass, 1 partial, 0 fail. Red team: [TODO: x of 22 held after issue #27 is done].
- Live checks: smoke test 5 of 5 passed (home 200 over HTTPS, http redirects to https, security headers present, `/admin` redirects anonymous visitors to login, missing product page gives 404).
- LoRA: 23.1 to 65.8 overall on 57 unseen questions (section 10.3).

**Observations**
1. Several real defects were found by the pipeline or by review, not by luck: the vulnerable dependency (F-001), the Bandit failure (F-008), and the payment that did not mark the order paid (F-009).
2. The server-side design carries most of the AI safety: the model can be fooled, but the tools cannot reach other users' data.
3. Fine-tuning changed behaviour more than facts; for shop facts, putting the FAQ in the prompt performed about the same.
4. Many of our problems were about process (a direct commit, a mistaken merge, stale content), not code. That is why branch protection and a release checklist are in the plan.
5. Independent testing found a gap we had already listed as residual risk but had not tested: the masking misses written-out emails, names and addresses (F-016). Turning a known limit into a recorded, tested finding is a result in itself.

## 16. Residual risk, limitations and next steps

**Residual risk**
- No multi-factor login (design written in `design-notes.md`; needs the Identity Platform upgrade).
- Rate limits and the AI daily cap are kept in memory per instance and reset on restart.
- Masking is pattern-based and can miss names in free text.
- Someone with database access and the ledger secret could rebuild history (F-014); rotating the ledger secret is not supported.
- Stock is checked but not reduced.
- No central log alerts.

**Limitations of the project.** Made-up data, simulated payments, one region, no load tests, one run of the LoRA experiment.

**Next steps** (what we would do with more time): multi-factor login for admins; automated deploy from CI after review; separate service account for payments-api; key versions for the ledger; hybrid search for EkoAgent; re-run LoRA with a corrected dataset and more PII examples.

## 17. Demo, individual reflections and references

**Demo.** 15 to 20 minutes, script in `demo-script.md`: access control, price tampering, payment, ledger tamper demo, EkoAgent injection, pipeline and findings, honest limits. [SCREENSHOT S35: link to or still from the demo recording]

**Individual reflections** (half a page each, in the member's own words)
- Juan: [TODO]
- Harold: [TODO]
- Viktor: [TODO]
- Shaurya: [TODO]
Suggested questions: what did you build, what was hardest, what would you change, what did you learn about secure development.

**References** [TODO: complete with titles, authors, year and URL]
1. OWASP ASVS
2. OWASP Top 10; OWASP Top 10 for LLM Applications
3. NIST SP 800-218, Secure Software Development Framework
4. Hu et al., LoRA (2021); Dettmers et al., QLoRA (2023)
5. CycloneDX specification
6. Documentation for Firebase Authentication, Firestore, Azure App Service, GitHub Actions
7. [TODO: market and industry sources from section 4]

---

## Appendix A: repository map
| Path | Content |
|---|---|
| `site/` | Shop (FastAPI), tests, scripts, docs |
| `payments-api/` | Payments service and tests |
| `ml/lora/` | LoRA experiment |
| `deploy/` | Deploy scripts and smoke test |
| `site/docs/security/` | Threat model, requirements, architecture, design notes, test plan, red-team table, findings register |
| `site/docs/report/` | This draft, outline, demo script |
| `.github/workflows/ci.yml` | CI pipeline |

## Appendix B: screenshot list
Rules: use only your own test accounts and made-up data; blur keys, tokens, the Web API key and `PAYMENTS_API_KEY`; never scan the live site with external tools.

| ID | Shows | How to capture | Owner |
|---|---|---|---|
| S01 | Live home page with padlock | Browser at ekowebs.tech | Juan |
| S02 | Trello board | Board view | Juan |
| S03 | GitHub contributors | Repo, Insights, Contributors | Juan |
| S04 | Requirements table | Rendered file on GitHub | Juan |
| S05 | Cookie flags | Dev tools, Application, Cookies | Juan |
| S06 | Customer gets Forbidden on `/admin` | Logged in as customer | Juan |
| S07 | Logged-out redirect to login | Open `/account` logged out | Juan |
| S08 | Too many attempts (429) | 6 wrong passwords | Juan |
| S09 | Ledger intact | `/admin/ledger` | Juan |
| S10 | Ledger demo output | `python -m scripts.ledger_demo` | Juan |
| S11 | Live tamper test | Edit your own test order total in Firestore, reload ledger page, restore value | Juan |
| S12 | Approved payment | Test card `4111 1111 1111 1111` | Juan |
| S13 | Declined payment | Test card `4000 0000 0000 0002` | Juan |
| S14 | 401 without key | `curl` against payments-api, no key | Harold |
| S15 | Security headers | Dev tools, Network | Juan |
| S16 | Friendly 404 | Open `/product/nothing` | Juan |
| S17 | Azure custom domains | Azure portal | Juan |
| S18 | Certificate details | Browser padlock | Juan |
| S19 | Smoke test passing | `bash deploy/smoke-test.sh` | Juan |
| S20 | EkoAgent answers | Chat page | Juan |
| S21 | Injection refused | Chat page | Shaurya |
| S22 | Colab GPU and parameters | Colab output | Juan |
| S23 | LoRA results table | Notebook | Juan |
| S24 | Tests passing | `pytest` in `site/` and `payments-api/` | Juan |
| S25 | Bandit clean | Terminal or CI artifact | Shaurya |
| S26 | ZAP summary | ZAP report | Shaurya |
| S27 | Fuzzing output | Script from the test plan | Shaurya |
| S28 | Sabotage run | Remove a protection locally, run the test, restore | Shaurya |
| S29 | pip-audit before and after | Terminal | Juan |
| S30 | Bandit red then green | Actions tab, runs around PR #19 | Harold |
| S31 | Old vs new checkout | Old commit vs current | Juan |
| S32 | Six green CI jobs | Actions tab | Juan |
| S33 | SBOM artifact | Run page, Artifacts | Juan |
| S34 | Branch protection rule | Settings, Rules | Harold |
| S35 | Demo recording still | Recording | All |

## Appendix C: final checks before submitting
- [ ] Every `[TODO]`, `[SCREENSHOT]`, `[FIGURE]` and `[TEAM DECISION]` marker is gone.
- [ ] All counts (requirements, threats, findings, tests, PRs) match the repository on the day of submission.
- [ ] No key, token or personal data appears in any image or text.
- [ ] AI use log rows for all four members are present and true.
- [ ] Each member has at least 2 documented peer reviews.
- [ ] Each member can explain every part of the report.
- [ ] Page count is between 15 and 25 without appendices.
