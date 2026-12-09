"""Order endpoints and pages: place an order, see your orders, admin ledger check."""
import json
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from src.app import auth, orders, payment_history
from src.app.account import TEMPLATES, render

router = APIRouter()
MAX_JSON_BYTES = 4096


def money(cents: int) -> str:
    return f"{cents / 100:,.2f}".replace(",", " ").replace(".", ",") + " zł"


def nicedate(iso: str) -> str:
    """2026-11-29T19:35:01+00:00 -> 29 Nov 2026, 19:35 UTC (falls back to the raw text)."""
    from datetime import datetime, timezone

    try:
        moment = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, AttributeError):
        return str(iso)
    return f"{moment.day} {moment:%b %Y, %H:%M} UTC"


TEMPLATES.env.filters["money"] = money
TEMPLATES.env.filters["nicedate"] = nicedate


async def read_json(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        return None
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_JSON_BYTES:
            return None
    try:
        return json.loads(body)
    except ValueError:
        return None


@router.post("/api/orders", include_in_schema=False)
async def create_order(request: Request):
    user = request.state.user
    if user is None:
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    if not auth.csrf_ok(request, {"csrf_token": request.headers.get("x-csrf-token", "")}):
        auth.log_event("order", "csrf_rejected", request, email=user.email, uid=user.uid)
        return JSONResponse({"detail": "Please refresh the page and try again."}, status_code=403)
    if orders.ORDER_LIMIT_PER_USER.blocked(user.uid):
        auth.log_event("order", "rate_limited", request, email=user.email, uid=user.uid)
        return JSONResponse({"detail": "Too many orders. Please try again later."}, status_code=429)
    payload = await read_json(request)
    try:
        if payload is None:
            raise orders.OrderError(400, "The request could not be read.")
        order = orders.place_order(user, payload)
    except orders.OrderError as error:
        auth.log_event("order", f"rejected_{error.status}", request, email=user.email, uid=user.uid)
        return JSONResponse({"detail": error.message}, status_code=error.status)
    except Exception as exc:  # storage down, key missing
        auth.log.error("SECURITY event=order outcome=unavailable reason=%s", type(exc).__name__)
        return JSONResponse({"detail": "Orders are temporarily unavailable."}, status_code=503)
    orders.ORDER_LIMIT_PER_USER.record(user.uid)
    auth.log_event("order", "created", request, email=user.email, uid=user.uid)
    return JSONResponse({"id": order["id"], "totalPLN": order["totalPLN"],
                         "status": order["status"]}, status_code=201)


@router.get("/orders", include_in_schema=False)
async def my_orders(request: Request):
    user = request.state.user
    mine = sorted(orders.repo().for_user(user.uid), key=lambda o: o["createdAt"], reverse=True)
    return render(request, "orders.html", orders=mine, active_page="account")


def visible_order(request: Request, order_id: str) -> dict:
    """The order if this user may see it; otherwise a 404 (same as "does not exist")."""
    user = request.state.user
    order = orders.repo().get(order_id) if re.match(orders.ORDER_ID_PATTERN, order_id) else None
    if order is None or (order["uid"] != user.uid and user.role != "admin"):
        if order is not None:
            auth.log_event("order_view", "denied", request, email=user.email, uid=user.uid)
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def order_page(request: Request, order: dict, status: int = 200, error: str | None = None):
    user = request.state.user
    next_statuses = [s for s in orders.STATUSES if s in orders.TRANSITIONS[order["status"]]] if user.role == "admin" else []
    can_cancel = user.role != "admin" and order["uid"] == user.uid and order["status"] == "placed"
    attempts = payment_history.attempts(order["id"])  # None = the payment log is unavailable
    invoice_ready = payment_history.invoice_payment(order, attempts) is not None
    return render(request, "order.html", status, order=order, error=error, next_statuses=next_statuses,
                  can_cancel=can_cancel, payments=attempts, invoice_ready=invoice_ready, active_page="account")


@router.get("/orders/{order_id}", include_in_schema=False)
async def order_detail(request: Request, order_id: str):
    return order_page(request, visible_order(request, order_id))


async def change_status(request: Request, order_id: str, new_status: str | None, form: dict | None):
    """Shared by the customer "cancel" button and the admin status form."""
    user = request.state.user
    order = visible_order(request, order_id)
    if form is None or not auth.csrf_ok(request, form):
        auth.log_event("order_status", "csrf_rejected", request, email=user.email, uid=user.uid)
        return order_page(request, order, 403, "Your form expired. Please try again.")
    try:
        updated = orders.change_status(user, order_id, new_status or "")
    except orders.OrderError as error:
        if error.status == 404:
            raise HTTPException(status_code=404, detail="Order not found")
        auth.log_event("order_status", f"rejected_{error.status}", request, email=user.email, uid=user.uid)
        return order_page(request, order, error.status, error.message)
    except Exception as exc:  # storage down, key missing
        auth.log.error("SECURITY event=order_status outcome=unavailable reason=%s", type(exc).__name__)
        return order_page(request, order, 503, "Orders are temporarily unavailable.")
    auth.log_event("order_status", f"to_{updated['status']}", request, email=user.email, uid=user.uid)
    return RedirectResponse(f"/orders/{order_id}", status_code=303)


@router.post("/orders/{order_id}/cancel", include_in_schema=False)
async def cancel_order(request: Request, order_id: str):
    return await change_status(request, order_id, "cancelled", await auth.read_form(request))


@router.post("/admin/orders/{order_id}/status", include_in_schema=False)
async def admin_set_status(request: Request, order_id: str):
    form = await auth.read_form(request)
    return await change_status(request, order_id, (form or {}).get("status"), form)


@router.get("/admin/orders", include_in_schema=False)
async def admin_orders(request: Request):
    everything = sorted(orders.repo().all_orders().values(), key=lambda o: o["createdAt"], reverse=True)
    return render(request, "admin_orders.html", orders=everything[:200], active_page="admin")


@router.get("/admin/ledger", include_in_schema=False)
async def admin_ledger(request: Request):
    user = request.state.user
    try:
        result = orders.verify_ledger()
    except Exception as exc:
        auth.log.error("SECURITY event=ledger_verify outcome=unavailable reason=%s", type(exc).__name__)
        result = {"ok": False, "entries": 0, "head": None,
                  "problems": ["The ledger could not be checked (storage or key problem)."]}
    auth.log_event("ledger_verify", "intact" if result["ok"] else "BROKEN", request,
                   email=user.email, uid=user.uid)
    return render(request, "admin_ledger.html", result=result, active_page="admin")
