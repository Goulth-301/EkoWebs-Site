# EkoAgent (AI assistant): design and security

## What it does
A chat assistant at `/assistant` (sign-in required). It answers shop questions from an FAQ knowledge base, suggests phones from the catalog, and reads the signed-in customer's own orders. It cannot place, change or cancel anything: every tool is read-only.

## How it works (agentic workflow)
0. **Quota saver:** a clear FAQ question (top keyword score at least 14 and at least 1.8 times the runner-up) is answered straight from the knowledge base with no AI call. Order status and phone recommendations always go to the AI because they need live lookups.
1. **Input masking:** emails, card numbers and long digit strings are replaced by `[email]`, `[card number]`, `[number]` before anything else happens (`pii.py`, dynamic PII masking).
2. **Tool loop:** the model (Google Gemini) may call tools: `search_faq`, `search_products`, `list_my_orders`, `get_order`. The server runs the tools, feeds the results back, and repeats for at most 4 rounds.
3. **Output cleaning:** the answer is masked again, capped at 1200 characters, and blocked if it contains the hidden marker from the system prompt.
4. **Memory:** only the masked question and the final answer are kept, per user, for the last 5 exchanges and 30 minutes (in memory, not in the database).
5. **Fallback:** if there is no key, the model is down, or the daily cap (150 calls by default) is reached, EkoAgent answers from the FAQ alone (keyword search). Basic help keeps working.

## Knowledge base
FAQ entries live in Firestore (`faq`, edited by admins, read only by our backend) with a copy in `src/app/data/faq.json` as a fallback. Search is keyword scoring (TF-IDF style): question words count most, then tags, then answer. Upload with `python -m scripts.upload_faq`; restart to reload.

## Threats and defences (OWASP LLM Top 10 style)
| ID | Threat | Defence | Test |
|----|--------|---------|------|
| SR-20 | Prompt injection asks for another customer's data | The user id comes from the server session; tools take no user argument and ignore `uid`/`email`; `get_order` checks the owner; foreign orders look like missing ones | `test_trick_question_cannot_reach_another_customers_order`, `test_model_cannot_choose_another_user`, `test_tools_only_return_the_users_own_orders` |
| SR-21 | Leaking the system prompt | Hidden marker in the prompt; any reply containing it is replaced | `test_hidden_marker_is_never_shown` |
| SR-22 | Personal data sent to the AI provider or stored | Input masking, no emails or user ids in tool results, memory stores masked text only | `test_personal_data_never_reaches_the_model_or_memory`, `test_tool_results_contain_no_personal_data` |
| SR-23 | Model output injected into the page (XSS) | Chat is rendered with `textContent` only, and the API returns JSON | `test_chat_output_is_always_shown_as_plain_text` |
| SR-24 | Excessive agency | Only 4 read-only tools, no write access, tool arguments strictly checked | `test_odd_tool_arguments_are_harmless` |
| SR-25 | Runaway cost or looping | Max 4 tool rounds, 20 messages per user per 10 minutes, 500-character messages, daily cap | `test_endless_tool_calls_are_stopped`, `test_chat_is_rate_limited`, `test_falls_back_to_faq_mode` |
| SR-26 | CSRF or anonymous use of the chat | Login and CSRF token required | `test_chat_needs_login_and_csrf` |
| SR-27 | Message content in logs | Logs hold only a hashed user id and tool names | `test_reset_clears_memory_and_logs_hide_messages` |
| SR-28 | Cross-user memory leaks | Memory is keyed by user id and expires | `test_memory_is_per_user_trimmed_and_expires` |

## Settings (Azure, never in code)
- `GEMINI_API_KEY`: from Google AI Studio.
- `GEMINI_MODEL`: optional, default `gemini-3.1-flash-lite`. Change it here if Google renames models.
- `GEMINI_TIMEOUT`: optional, seconds to wait for each model call (default 40, between 5 and 90).
- `CHAT_DAILY_CAP`: optional, default 150 model calls per day.
- `KNOWLEDGE_SOURCE`: optional, follows `CATALOG_SOURCE` (Firestore on Azure).

## Known limits (for the report)
- Free-tier Gemini prompts may be used by Google to improve its products. That is why masked text and no personal data are sent. Do not use real customer data here.
- No filter can stop every prompt injection. The design assumes the model can be fooled and makes sure the server still cannot leak or change anything.
- Memory, rate limits and the daily cap are per server process and reset on restart.
- FAQ search is keyword based, so paraphrases with no shared words are missed; the AI path covers most of those.
