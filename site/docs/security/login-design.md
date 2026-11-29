# Login and access control: design

## How it works
1. The user sends email and password to our server over HTTPS.
2. The server asks **Firebase Authentication** to check them. We never store or hash passwords ourselves.
3. If correct, the server asks Firebase for a **session cookie** (valid 2 hours) and sends it to the browser as `HttpOnly; Secure; SameSite=Lax`, so JavaScript cannot read it.
4. On every request a middleware reads the cookie, verifies it with Firebase, and decides with one table (`decide()` in `auth.py`): **allow**, **go to login**, or **forbidden**.

Roles are Firebase custom claims: `customer` (default for every new account) or `admin`. Admin is granted only with `python -m scripts.make_admin <email>`; the register form cannot set it.

## Security requirements (testable)
| ID | Requirement | Test |
|----|-------------|------|
| SR-01 | Everything not explicitly public needs a login (deny by default) | `test_logged_out_user_is_sent_to_login` |
| SR-02 | Customers cannot open admin pages | `test_customer_cannot_open_admin_but_admin_can` |
| SR-03 | Session cookie is HttpOnly, Secure, SameSite | `test_login_sets_safe_cookie` |
| SR-04 | Wrong password and unknown email give the same answer | `test_wrong_password_and_unknown_user_look_identical` |
| SR-05 | State-changing forms need a CSRF token | `test_csrf_is_required`, `test_logout_needs_csrf_and_clears_cookie` |
| SR-06 | Login is rate limited (5 failures per email / 20 per IP, 5 min) | `test_brute_force_is_rate_limited` |
| SR-07 | Passwords are 10 to 128 characters | `test_weak_passwords_are_rejected` |
| SR-08 | New accounts are always customers | `test_register_cannot_choose_role` |
| SR-09 | Logs never contain passwords or plain emails | `test_logs_never_contain_passwords_or_emails` |
| SR-10 | API docs are off in production | `test_api_docs_are_off` |
| SR-11 | Forged or garbage cookies are not a login | `test_tampered_or_garbage_cookie_is_not_a_login` |
| SR-12 | Security headers also on redirects and errors | `test_security_headers_also_on_redirects` |

## Settings (Azure app settings, never in code)
- `FIREBASE_WEB_API_KEY`: Firebase project settings, Web API key (used only on the server).
- `COOKIE_SECURE`: leave unset on Azure. Use `COOKIE_SECURE=0` only on your computer over http.
- `ENABLE_DOCS=1`: only on your computer, to see `/docs`.

## Known limits (for the report)
- Rate limiting is in memory: fine for one App Service instance, resets on restart.
- Lockout per email lets someone block a victim for 5 minutes; accepted trade-off.
- Normal pages accept a session until it expires (2 h); admin pages also check revocation, and logout revokes the user's sessions.
- Multi-factor authentication is not implemented. Design only: Firebase supports TOTP/SMS as a second step.
