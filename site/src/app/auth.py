"""Accounts, sessions, roles, CSRF and rate limiting.

Rules (details in docs/security/login-design.md):
- Firebase Authentication checks the password. We never store or hash passwords.
- The browser only holds a Firebase session cookie: HttpOnly, Secure, SameSite=Lax.
- Every path is private unless it is listed as public below (deny by default).
- Roles live in Firebase custom claims: "customer" (default), "vendor" or "admin".
- Logs never contain passwords, cookies or plain email addresses.
"""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import logging
import os
import re
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import parse_qs, quote

from fastapi import Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse

from src.app.firebase_app import ensure_app
from src.app.net import tls_context

log = logging.getLogger("uvicorn.error")

SESSION_SECONDS = 2 * 60 * 60
ROLES = {"customer", "vendor", "admin"}
MAX_FORM_BYTES = 8192


# --- settings -------------------------------------------------------------

def cookie_secure() -> bool:
    """Cookies are Secure unless you run locally over http with COOKIE_SECURE=0."""
    return os.environ.get("COOKIE_SECURE", "1") != "0"


def session_cookie_name() -> str:
    return "__Host-session" if cookie_secure() else "session"


def csrf_cookie_name() -> str:
    return "__Host-csrf" if cookie_secure() else "csrf"


def set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(
        name, value, max_age=max_age, httponly=True,
        secure=cookie_secure(), samesite="lax", path="/",
    )


def delete_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/", httponly=True, secure=cookie_secure(), samesite="lax")


# --- who is the user ------------------------------------------------------

@dataclass(frozen=True)
class User:
    uid: str
    email: str
    role: str


class AuthUnavailable(Exception):
    """Firebase could not be reached or is misconfigured (not the user's fault)."""


def read_session(cookie: str, check_revoked: bool = False) -> User | None:
    """Return the logged-in user for a session cookie, or None. Fails closed."""
    try:
        ensure_app()
        from firebase_admin import auth

        claims = auth.verify_session_cookie(cookie, check_revoked=check_revoked)
    except Exception:  # any problem at all means "not logged in"
        return None
    role = claims.get("role")
    return User(
        uid=claims["uid"],
        email=claims.get("email", ""),
        role=role if role in ROLES else "customer",
    )


_BAD_CREDENTIALS = {
    "INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND",
    "USER_DISABLED", "INVALID_EMAIL", "TOO_MANY_ATTEMPTS_TRY_LATER",
}


def firebase_sign_in(email: str, password: str) -> str | None:
    """Check email and password with Firebase. Returns an ID token, or None if wrong."""
    api_key = os.environ.get("FIREBASE_WEB_API_KEY")
    if not api_key:
        raise AuthUnavailable("FIREBASE_WEB_API_KEY is not set")
    payload = json.dumps({"email": email, "password": password, "returnSecureToken": True})
    conn = http.client.HTTPSConnection("identitytoolkit.googleapis.com", timeout=8, context=tls_context())
    try:
        conn.request(
            "POST", f"/v1/accounts:signInWithPassword?key={quote(api_key)}", payload,
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        data = response.read(65536)
    except (OSError, http.client.HTTPException) as exc:
        raise AuthUnavailable("Firebase is not reachable") from exc
    finally:
        conn.close()
    if response.status == 200:
        return json.loads(data)["idToken"]
    try:
        message = json.loads(data)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = ""
    if response.status == 400 and message.split(" ")[0] in _BAD_CREDENTIALS:
        return None
    raise AuthUnavailable(f"Firebase returned {response.status} {message[:40]}")


def create_session(id_token: str) -> str:
    ensure_app()
    from firebase_admin import auth

    return auth.create_session_cookie(id_token, expires_in=timedelta(seconds=SESSION_SECONDS))


def create_account(email: str, password: str) -> bool:
    """Create a customer account. False if the email is already taken."""
    ensure_app()
    from firebase_admin import auth

    try:
        user = auth.create_user(email=email, password=password)
    except auth.EmailAlreadyExistsError:
        return False
    auth.set_custom_user_claims(user.uid, {"role": "customer"})
    return True


def revoke_sessions(uid: str) -> None:
    ensure_app()
    from firebase_admin import auth

    auth.revoke_refresh_tokens(uid)


def list_accounts(limit: int = 500) -> list[dict]:
    """Accounts and their roles, for the admin users page (reads Firebase Authentication)."""
    ensure_app()
    from firebase_admin import auth

    accounts = []
    for record in auth.list_users().iterate_all():
        role = (record.custom_claims or {}).get("role")
        accounts.append({
            "uid": record.uid,
            "email": record.email or "",
            "role": role if role in ROLES else "customer",
            "disabled": bool(record.disabled),
        })
        if len(accounts) >= limit:
            break
    return sorted(accounts, key=lambda account: account["email"])


def set_role(uid: str, role: str) -> None:
    """Change one account's role and end its sessions, so the new role applies at the next sign-in."""
    if role not in ROLES:
        raise ValueError("unknown role")
    ensure_app()
    from firebase_admin import auth

    auth.set_custom_user_claims(uid, {"role": role})
    auth.revoke_refresh_tokens(uid)


def change_password(uid: str, password: str) -> None:
    """Set a new password and end every session of this account (all devices)."""
    ensure_app()
    from firebase_admin import auth

    auth.update_user(uid, password=password)
    auth.revoke_refresh_tokens(uid)


# --- what each path needs (deny by default) -------------------------------

PUBLIC_PATHS = {
    "/", "/shop", "/bag", "/approach", "/contact", "/privacy",
    "/login", "/register", "/api/products",
}
PUBLIC_PREFIXES = ("/static/", "/product-images/", "/product/", "/api/products/")
ADMIN_PREFIX = "/admin"
VENDOR_PREFIX = "/vendor"


def decide(path: str, user: User | None) -> str:
    """Return "allow", "login" (must sign in) or "forbidden" (wrong role)."""
    if path == ADMIN_PREFIX or path.startswith(ADMIN_PREFIX + "/"):
        if user is None:
            return "login"
        return "allow" if user.role == "admin" else "forbidden"
    if path == VENDOR_PREFIX or path.startswith(VENDOR_PREFIX + "/"):
        if user is None:
            return "login"
        return "allow" if user.role in ("vendor", "admin") else "forbidden"
    if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
        return "allow"
    return "allow" if user else "login"


async def authorize(request: Request, call_next):
    """Middleware: runs before every route."""
    path = request.url.path
    cookie = request.cookies.get(session_cookie_name())
    user = read_session(cookie, check_revoked=path.startswith((ADMIN_PREFIX, VENDOR_PREFIX))) if cookie else None
    request.state.user = user
    verdict = decide(path, user)
    if verdict == "allow":
        return await call_next(request)
    log_event("access", verdict, request, email=user.email if user else None,
              uid=user.uid if user else None)
    if verdict == "forbidden":
        return PlainTextResponse("Forbidden", status_code=403)
    if path.startswith("/api/"):
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


# --- logging --------------------------------------------------------------

def client_ip(request: Request) -> str:
    """Azure adds the real client address at the END of X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        last = forwarded.split(",")[-1].strip()
        if last.count(":") == 1:  # "1.2.3.4:5678" -> drop the port
            last = last.split(":")[0]
        return last[:45]
    return request.client.host if request.client else "unknown"


def log_event(event: str, outcome: str, request: Request, email: str | None = None,
              uid: str | None = None) -> None:
    """One line per security event. The email is hashed, never logged in clear."""
    who = hashlib.sha256(email.lower().encode()).hexdigest()[:10] if email else "-"
    level = logging.INFO if outcome == "success" else logging.WARNING
    log.log(level, "SECURITY event=%s outcome=%s ip=%s user=%s uid=%s path=%r",
            event, outcome, client_ip(request), who, uid or "-", request.url.path)


# --- CSRF -----------------------------------------------------------------

_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,64}$")


def csrf_token_for(request: Request) -> str:
    """Reuse the visitor's CSRF cookie value if it looks valid, otherwise make a new one."""
    existing = request.cookies.get(csrf_cookie_name(), "")
    return existing if _TOKEN_RE.match(existing) else secrets.token_urlsafe(32)


def csrf_ok(request: Request, form: dict[str, str]) -> bool:
    cookie = request.cookies.get(csrf_cookie_name(), "")
    sent = form.get("csrf_token", "")
    return bool(cookie) and hmac.compare_digest(cookie, sent)


# --- reading forms (no extra dependency) ----------------------------------

async def read_form(request: Request) -> dict[str, str] | None:
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/x-www-form-urlencoded":
        return None
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_FORM_BYTES:
            return None
    try:
        parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True, max_num_fields=20)
    except (UnicodeDecodeError, ValueError):
        return None
    return {key: values[0] for key, values in parsed.items()}


# --- validation -----------------------------------------------------------

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s]{2,}$")


def email_ok(email: str) -> bool:
    return len(email) <= 254 and bool(EMAIL_RE.match(email))


def password_problem(email: str, password: str) -> str | None:
    if len(password) < 10:
        return "Use at least 10 characters for the password."
    if len(password) > 128:
        return "The password is too long (128 characters maximum)."
    if password.lower() == email.lower():
        return "The password must be different from the email."
    return None


# --- rate limiting (in memory: fine for one App Service instance) ---------

class RateLimiter:
    def __init__(self, limit: int, window_seconds: int):
        self.limit, self.window = limit, window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def _purge(self, key: str) -> deque[float]:
        if len(self.hits) > 10_000:  # keep memory bounded
            self.hits.clear()
        queue = self.hits[key]
        cutoff = time.monotonic() - self.window
        while queue and queue[0] < cutoff:
            queue.popleft()
        return queue

    def blocked(self, key: str) -> bool:
        return len(self._purge(key)) >= self.limit

    def record(self, key: str) -> None:
        self._purge(key).append(time.monotonic())

    def reset(self, key: str) -> None:
        self.hits.pop(key, None)


LOGIN_BY_EMAIL = RateLimiter(limit=5, window_seconds=300)
LOGIN_BY_IP = RateLimiter(limit=20, window_seconds=300)
REGISTER_BY_IP = RateLimiter(limit=5, window_seconds=3600)


def reset_limits() -> None:
    for limiter in (LOGIN_BY_EMAIL, LOGIN_BY_IP, REGISTER_BY_IP):
        limiter.hits.clear()
