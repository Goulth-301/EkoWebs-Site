"""Customer area: the invoice of a paid order and changing your password.

Access: every path here needs a signed-in user (auth.decide: private by default).
Rules:
- You only see your own orders and invoices; anything else is a 404, the same
  answer as "does not exist" (admins may open any order, like in order_routes).
- An invoice exists only for a paid order with an approved payment of exactly
  the order's total (payment_history.invoice_payment). It is built on the fly
  from the order and the payment log: nothing new is saved.
- Changing the password asks for the CURRENT password again, is rate limited,
  and signs out every other device.
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from src.app import account, auth, payment_history
from src.app.account import render
from src.app.order_routes import visible_order

router = APIRouter()
VAT_PERCENT = 23  # Polish prices include VAT
PASSWORD_LIMIT = auth.RateLimiter(limit=5, window_seconds=900)
EXPIRED = "Your form expired. Please try again."
WRONG_PASSWORD = "Your current password is not correct."
TOO_MANY = "Too many attempts. Please wait a few minutes and try again."
UNAVAILABLE = "This is temporarily unavailable. Please try again later."


# --- invoice -------------------------------------------------------------------

def invoice_number(order_id: str, paid_at: str) -> str:
    """'EW/2026/12/3F9A1C2B': year and month of the payment + the start of the order id."""
    try:
        moment = datetime.fromisoformat(paid_at.replace("Z", "+00:00"))
        period = f"{moment:%Y/%m}"
    except ValueError:
        period = "0000/00"
    return f"EW/{period}/{order_id[:8].upper()}"


@router.get("/orders/{order_id}/invoice", include_in_schema=False)
async def invoice(request: Request, order_id: str):
    user = request.state.user
    order = visible_order(request, order_id)  # someone else's order -> 404
    attempts = payment_history.attempts(order["id"])
    if attempts is None:
        raise HTTPException(status_code=503, detail="Invoices are temporarily unavailable")
    payment = payment_history.invoice_payment(order, attempts)
    if payment is None:
        raise HTTPException(status_code=404, detail="No invoice for this order")
    gross = order["totalPLN"]
    vat = round(gross * VAT_PERCENT / (100 + VAT_PERCENT))
    buyer = user.email if order["uid"] == user.uid else f"Customer ID {order['uid']}"
    return render(request, "invoice.html", order=order, payment=payment, buyer=buyer,
                  number=invoice_number(order["id"], payment["at"]),
                  gross=gross, vat=vat, net=gross - vat, vat_percent=VAT_PERCENT, active_page="account")


# --- password ------------------------------------------------------------------

def password_page(request: Request, status: int = 200, error: str | None = None):
    return render(request, "account_password.html", status, error=error,
                  user=request.state.user, active_page="account")


@router.get("/account/password", include_in_schema=False)
async def change_password_page(request: Request):
    return password_page(request)


@router.post("/account/password", include_in_schema=False)
async def change_password(request: Request):
    user = request.state.user
    form = await auth.read_form(request)
    if form is None or not auth.csrf_ok(request, form):
        auth.log_event("password_change", "csrf_rejected", request, email=user.email, uid=user.uid)
        return password_page(request, 403, EXPIRED)
    if PASSWORD_LIMIT.blocked(user.uid):
        auth.log_event("password_change", "rate_limited", request, email=user.email, uid=user.uid)
        return password_page(request, 429, TOO_MANY)

    current = form.get("current_password", "")
    new = form.get("new_password", "")
    # 1. Is it really you? Check the current password with Firebase.
    if not current or len(current) > 128:
        right = False
    else:
        try:
            right = auth.firebase_sign_in(user.email, current) is not None
        except Exception as exc:
            auth.log.error("SECURITY event=password_change outcome=unavailable reason=%s", type(exc).__name__)
            return password_page(request, 503, UNAVAILABLE)
    if not right:
        PASSWORD_LIMIT.record(user.uid)
        auth.log_event("password_change", "wrong_password", request, email=user.email, uid=user.uid)
        return password_page(request, 401, WRONG_PASSWORD)

    # 2. Is the new password good enough? (same rules as sign-up)
    if new != form.get("new_password2", ""):
        problem = "The two new passwords do not match."
    elif new == current:
        problem = "The new password must be different from the current one."
    else:
        problem = auth.password_problem(user.email, new)
    if problem:
        return password_page(request, 400, problem)

    # 3. Change it. Firebase ends every session of this account (all devices)...
    try:
        auth.change_password(user.uid, new)
    except Exception as exc:
        auth.log.error("SECURITY event=password_change outcome=failed reason=%s", type(exc).__name__)
        return password_page(request, 503, UNAVAILABLE)
    PASSWORD_LIMIT.reset(user.uid)
    auth.log_event("password_change", "success", request, email=user.email, uid=user.uid)

    # ...so this browser signs in again with the new password and stays signed in.
    response, result = account.start_session(request, user.email, new)
    if result != "ok":
        response = RedirectResponse("/login", status_code=303)
        auth.delete_cookie(response, auth.session_cookie_name())
        return response
    response.headers["location"] = "/account?done=password"
    return response
