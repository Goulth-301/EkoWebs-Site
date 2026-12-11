"""Payments API: simulated card payments with tamper-evident logs (ISO 8583 style)."""

import logging
import os
import secrets
import uuid
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.log_store import FirestoreLogStore
from app.models import PaymentRequest, PaymentResponse
from app.simulator import APPROVED, decide

logger = logging.getLogger("payments-api")

app = FastAPI(
    title="Payments API",
    description="Simulated card payment service for the Ecommerce Hub WSB project.",
    version="0.4.0",
)

MESSAGES = {"00": "Approved", "51": "Insufficient funds", "54": "Expired card"}


def new_auth_code() -> str:
    """Random 6 character auth code (field 38 in ISO 8583)."""
    return secrets.token_hex(3).upper()


def get_log_store():
    """Returns the Firestore log. In the tests we change it for the memory one."""
    return FirestoreLogStore()


def require_api_key(x_api_key: str = Header(default="")) -> None:
    """Only the shop can call this API, it has to send the key in X-Api-Key.

    The key is in the PAYMENTS_API_KEY setting on Azure, not in the code.
    If the key is not set, we reject everything.
    """
    expected = os.environ.get("PAYMENTS_API_KEY", "")
    if not expected or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI shows the wrong value in the error, and it could be the card or the CVV.
    So we only send back the field name and the message."""
    errors = []
    for error in exc.errors():
        field = str(error["loc"][-1])
        errors.append({"field": field, "message": error["msg"]})
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/payments", response_model=PaymentResponse, dependencies=[Depends(require_api_key)])
def create_payment(payment: PaymentRequest, log_store=Depends(get_log_store)) -> PaymentResponse:
    """Decides the payment and saves it in the log.
    The card number and CVV are only used here, we never save or return them."""
    # one order can only be paid once
    try:
        already_paid = log_store.has_approved(payment.orderId)
    except Exception:
        logger.exception("Could not read the transaction log")
        raise HTTPException(status_code=503, detail="Payment service temporarily unavailable")
    if already_paid:
        raise HTTPException(status_code=409, detail="This order is already paid")

    now = datetime.now(timezone.utc)
    code = decide(payment, now.date())
    approved = code == APPROVED
    response = PaymentResponse(
        transactionId=str(uuid.uuid4()),
        approved=approved,
        responseCode=code,
        message=MESSAGES[code],
        authCode=new_auth_code() if approved else None,
        panMasked=payment.masked_pan(),
        amount=payment.amount,
        currency=payment.currency,
        transmittedAt=now,
    )

    # if we can't save the log, we don't confirm the payment
    try:
        log_store.save(payment.orderId, response)
    except Exception:
        logger.exception("Could not save the transaction log")
        raise HTTPException(status_code=503, detail="Payment service temporarily unavailable")

    return response
