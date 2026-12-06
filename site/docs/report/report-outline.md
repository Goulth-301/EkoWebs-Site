# Assurance report: outline

Target: 15 to 25 pages, 17 sections (the order of the Secure Software Development brief). Each row says what goes in, which file already has it, and who writes it. Replace "Owner" with names when the team agrees.

| # | Section | What goes in | Source in the repo | Owner |
|---|---|---|---|---|
| 1 | Executive summary | What Eko-Webs is, what was secured, the three biggest risks and how they were handled | This outline, findings register | Juan |
| 2 | Scope, assets and assumptions | Components, data, what is out of scope (real payments, real customers) | `threat-model.md` section 1 | Juan |
| 3 | Team and contributions | Who did what, with PRs, plus the AI use disclosure | `README.md`, `ai-disclosure/log.md`, working agreement | All |
| 4 | Security requirements | At least 10 testable requirements (we have 48) | `requirements-traceability.md` | Juan |
| 5 | Threat model | Data-flow diagram, trust boundaries, threat register (19 threats) | `threat-model.md` | Juan |
| 6 | Architecture and security design | Diagrams, authorization model, control tables, principles | `architecture.md` | Juan |
| 7 | Secure implementation | Key code decisions with short excerpts: access check, sessions, CSRF, ledger, payments | `architecture.md` section 9, source code | Juan, Harold |
| 8 | Testing portfolio | Unit and negative tests, DAST, fuzzing, manual review, EkoAgent red team | `security-test-plan.md`, `red-team-prompt-injection.md`, evidence folder | Shaurya |
| 9 | Findings and remediation | Each finding with severity, fix and evidence | `findings-register.md` | Shaurya, Juan |
| 10 | Dependency risk and SBOM | SBOM, pip-audit result, decision on dependencies | CI artifacts, F-001 | Juan |
| 11 | CI/CD and release security | Pipeline jobs, pinned actions, branch protection status, deploy procedure | `ci.yml`, `deployment-and-operations.md` | Juan |
| 12 | Secrets, logging and monitoring | Secret inventory, rotation, what is logged | `design-notes.md` sections 1 and 2 | Juan |
| 13 | Privacy and AI security | PII masking, Gemini data flow, injection results, privacy page | `agent-design.md`, `red-team-prompt-injection.md` | Juan, Shaurya |
| 14 | Risks foreseen and occurred | What we expected and what actually went wrong (leaked key, failed Bandit on main, direct commit, stale FAQ) | `threat-model.md`, findings register, evidence checklist | All |
| 15 | Residual risk and limitations | Accepted risks (F-014, F-015), missing multi-factor login, in-memory limits | Control tables, `design-notes.md` | Juan |
| 16 | Results, observations and reflection | Test results, LoRA results, what we would change, individual reflections | Test output, `lora-results.md` | All |
| 17 | References and appendices | Sources, tools and versions, test evidence, screenshots | Evidence folder | All |

## Also needed for the AI course
Problem definition, market and literature analysis, idea structuring, technical details, results, observations and demo. These map to the sections above (problem and market: sections 1 and 2 plus a short literature part in 13; technical details: 6 and 7; results and observations: 8 and 16). The track choice (commercial or research) is written in section 1.

## Rules to follow when writing
- Every claim has a test, a log line, a PR or a screenshot behind it.
- Say what is not done (no multi-factor login, no branch protection yet) in the same plain words as what is done.
- Use our own words and keep the AI use disclosure up to date.
