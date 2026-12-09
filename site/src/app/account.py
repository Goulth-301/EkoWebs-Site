"""Pages for sign in, sign up, sign out, the account page and the admin area."""
import secrets
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from src.app import auth

router = APIRouter()
TEMPLATES = Jinja2Templates(directory=Path(__file__).parent / "templates")

GENERIC_LOGIN_ERROR = "Incorrect email or password."
TOO_MANY = "Too many attempts. Please wait a few minutes and try again."
UNAVAILABLE = "Sign-in is temporarily unavailable. Please try again later."


def render(request: Request, name: str, status: int = 200, **context):
    token = auth.csrf_token_for(request)
    context["csrf_token"] = token
    context.setdefault("active_page", name.split(".")[0])
    response = TEMPLATES.TemplateResponse(
        request=request, name=name, context=context, status_code=status
    )
    auth.set_cookie(response, auth.csrf_cookie_name(), token, auth.SESSION_SECONDS)
    response.headers["Cache-Control"] = "no-store"
    return response


def start_session(request: Request, email: str, password: str):
    """Sign in with Firebase and return a redirect with the session cookie, or an error page."""
    try:
        id_token = auth.firebase_sign_in(email, password)
        if id_token is None:
            return None, "bad"
        session = auth.create_session(id_token)
    except Exception as exc:  # Firebase down or misconfigured
        auth.log.error("SECURITY event=login outcome=unavailable reason=%s", type(exc).__name__)
        return None, "down"
    response = RedirectResponse("/account", status_code=303)
    auth.set_cookie(response, auth.session_cookie_name(), session, auth.SESSION_SECONDS)
    auth.set_cookie(response, auth.csrf_cookie_name(), secrets.token_urlsafe(32), auth.SESSION_SECONDS)
    return response, "ok"


@router.get("/login", include_in_schema=False)
async def login_page(request: Request):
    return render(request, "login.html")


@router.post("/login", include_in_schema=False)
async def login(request: Request):
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        auth.log_event("login", "csrf_rejected", request)
        return render(request, "login.html", 403, error="Your form expired. Please try again.")
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")
    ip_key = auth.client_ip(request)
    if auth.LOGIN_BY_EMAIL.blocked(email) or auth.LOGIN_BY_IP.blocked(ip_key):
        auth.log_event("login", "rate_limited", request, email=email)
        return render(request, "login.html", 429, error=TOO_MANY)
    if not auth.email_ok(email) or not password or len(password) > 128:
        auth.LOGIN_BY_EMAIL.record(email)
        auth.LOGIN_BY_IP.record(ip_key)
        auth.log_event("login", "invalid_input", request, email=email)
        return render(request, "login.html", 401, error=GENERIC_LOGIN_ERROR)
    response, result = start_session(request, email, password)
    if result == "ok":
        auth.LOGIN_BY_EMAIL.reset(email)
        auth.log_event("login", "success", request, email=email)
        return response
    if result == "down":
        return render(request, "login.html", 503, error=UNAVAILABLE)
    auth.LOGIN_BY_EMAIL.record(email)
    auth.LOGIN_BY_IP.record(ip_key)
    auth.log_event("login", "failure", request, email=email)
    return render(request, "login.html", 401, error=GENERIC_LOGIN_ERROR)


@router.get("/register", include_in_schema=False)
async def register_page(request: Request):
    return render(request, "register.html")


@router.post("/register", include_in_schema=False)
async def register(request: Request):
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        auth.log_event("register", "csrf_rejected", request)
        return render(request, "register.html", 403, error="Your form expired. Please try again.")
    email = form.get("email", "").strip().lower()
    password = form.get("password", "")
    ip_key = auth.client_ip(request)
    if auth.REGISTER_BY_IP.blocked(ip_key):
        auth.log_event("register", "rate_limited", request, email=email)
        return render(request, "register.html", 429, error=TOO_MANY)
    auth.REGISTER_BY_IP.record(ip_key)
    problem = None
    if not auth.email_ok(email):
        problem = "Please enter a valid email address."
    elif password != form.get("password2", ""):
        problem = "The two passwords do not match."
    else:
        problem = auth.password_problem(email, password)
    if problem:
        return render(request, "register.html", 400, error=problem)
    try:
        created = auth.create_account(email, password)
    except Exception as exc:
        auth.log.error("SECURITY event=register outcome=unavailable reason=%s", type(exc).__name__)
        return render(request, "register.html", 503, error=UNAVAILABLE)
    if not created:
        auth.log_event("register", "email_taken", request, email=email)
        return render(request, "register.html", 400,
                      error="We could not create this account. If you already have one, sign in.")
    auth.log_event("register", "success", request, email=email)
    response, result = start_session(request, email, password)
    return response if result == "ok" else RedirectResponse("/login", status_code=303)


@router.post("/logout", include_in_schema=False)
async def logout(request: Request):
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        auth.log_event("logout", "csrf_rejected", request)
        return RedirectResponse("/account", status_code=303)
    user = request.state.user
    if user:
        try:
            auth.revoke_sessions(user.uid)  # also kills the cookie on the server side
        except Exception as exc:
            auth.log.error("SECURITY event=logout outcome=revoke_failed reason=%s", type(exc).__name__)
        auth.log_event("logout", "success", request, email=user.email, uid=user.uid)
    response = RedirectResponse("/", status_code=303)
    auth.delete_cookie(response, auth.session_cookie_name())
    return response


ACCOUNT_NOTICES = {"password": "Password changed. Your other devices were signed out."}


@router.get("/account", include_in_schema=False)
async def account(request: Request):
    notice = ACCOUNT_NOTICES.get(request.query_params.get("done", ""))
    return render(request, "account.html", user=request.state.user, notice=notice)


@router.get("/admin", include_in_schema=False)
async def admin(request: Request):
    return render(request, "admin.html", user=request.state.user)
