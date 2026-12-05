"""Paying an order: the browser sends the card, we pass it to payments-api.

- The amount always comes from the SAVED order, never from the browser.
- You can only pay your own orders (someone else's order looks like "not found").
- The card number and CVV are passed on and forgotten: never saved, never logged.
- Payment attempts per user are limited, to stop people testing stolen cards.
"""
import re

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from src.app import auth, orders, payments
from src.app.order_routes import read_json

router = APIRouter()
PAY_LIMIT_PER_USER = auth.RateLimiter(limit=5, window_seconds=600)
RESULT_FIELDS = ("approved", "responseCode", "message", "authCode", "panMasked", "amount", "transmittedAt")


def read_card(payload) -> dict | None:
    """Return the four card fields if they have the right types, else None."""
    if not isinstance(payload, dict):
        return None
    card = {
        "cardNumber": payload.get("cardNumber"),
        "expiryMonth": payload.get("expiryMonth"),
        "expiryYear": payload.get("expiryYear"),
        "cvv": payload.get("cvv"),
    }
    if not isinstance(card["cardNumber"], str) or not isinstance(card["cvv"], str):
        return None
    if type(card["expiryMonth"]) is not int or type(card["expiryYear"]) is not int:  # type() rejects True/False
        return None
    return card


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


@router.post("/api/orders/{order_id}/pay", include_in_schema=False)
async def pay_order(request: Request, order_id: str):
    user = request.state.user
    if user is None:
        return error(401, "Not authenticated")
    if not auth.csrf_ok(request, {"csrf_token": request.headers.get("x-csrf-token", "")}):
        auth.log_event("payment", "csrf_rejected", request, email=user.email, uid=user.uid)
        return error(403, "Please refresh the page and try again.")
    if PAY_LIMIT_PER_USER.blocked(user.uid):
        auth.log_event("payment", "rate_limited", request, email=user.email, uid=user.uid)
        return error(429, "Too many payment attempts. Please try again later.")

    order = orders.repo().get(order_id) if re.match(orders.ORDER_ID_PATTERN, order_id) else None
    if order is None or order["uid"] != user.uid:
        if order is not None:
            auth.log_event("payment", "denied", request, email=user.email, uid=user.uid)
        return error(404, "Order not found")

    if order["status"] != "placed":  # never charge a cancelled or already paid order
        return error(409, f"This order is {order['status']} and cannot be paid.")

    card = read_card(await read_json(request))
    if card is None:
        return error(422, "Please check the card details.")

    PAY_LIMIT_PER_USER.record(user.uid)
    try:
        # run in a worker thread so a slow payment does not freeze the whole site
        status, data = await run_in_threadpool(payments.charge, order["id"], order["totalPLN"], card)
    except payments.PaymentUnavailable as exc:
        auth.log.error("SECURITY event=payment outcome=unavailable reason=%s", exc)
        return error(503, "Payments are temporarily unavailable. Please try again later.")

    if status == 200:
        outcome = "approved" if data.get("approved") else "declined"
        auth.log_event("payment", outcome, request, email=user.email, uid=user.uid)
        result = {field: data.get(field) for field in RESULT_FIELDS}
        if outcome == "approved":
            try:
                await run_in_threadpool(orders.mark_paid, user.uid, order["id"])
                result["orderStatus"] = "paid"
            except (orders.OrderError, orders.OrdersUnavailable) as exc:
                # The card was charged but the order could not be updated: needs the shop's attention.
                auth.log.error("SECURITY event=payment outcome=paid_not_recorded order=%s reason=%s",
                               order["id"], type(exc).__name__)
        return JSONResponse(result)
    if status == 409:
        return error(409, "This order is already paid.")
    if status == 422:
        return error(422, "Please check the card details.")
    auth.log.error("SECURITY event=payment outcome=upstream_error status=%s", status)
    return error(502, "The payment could not be processed. Please try again later.")
