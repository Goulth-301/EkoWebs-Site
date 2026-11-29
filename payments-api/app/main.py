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
    """Six-character authorization code (ISO 8583 field 38), e.g. "6DF92B"."""
    return secrets.token_hex(3).upper()  # 3 random bytes = 6 characters


def get_log_store():
    """The real log store (Firestore). The tests replace it with MemoryLogStore."""
    return FirestoreLogStore()


def require_api_key(x_api_key: str = Header(default="")) -> None:
    """Only our own store may call this service.

    The store sends the shared key in the X-Api-Key header. The key lives in the
    PAYMENTS_API_KEY environment variable of BOTH services, never in the code.
    No key configured = nobody gets in (fail closed).
    """
    expected = os.environ.get("PAYMENTS_API_KEY", "")
    if not expected or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return validation errors WITHOUT the data that was sent.

    By default FastAPI includes the invalid value in the error ("input": ...).
    Here that value could be a card number or a CVV, so we only return
    which field failed and why.
    """
    errors = []
    for error in exc.errors():
        field = str(error["loc"][-1])  # the last part is the field name, e.g. "cardNumber"
        errors.append({"field": field, "message": error["msg"]})
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health")
def health() -> dict[str, str]:
    """Simple check that the service is running."""
    return {"status": "ok"}


@app.post("/payments", response_model=PaymentResponse, dependencies=[Depends(require_api_key)])
def create_payment(payment: PaymentRequest, log_store=Depends(get_log_store)) -> PaymentResponse:
    """Decide a simulated card payment and save it in the transaction log.

    The full card number and CVV are only used here to decide.
    They are never returned, saved, or logged.
    """
    # An order can be paid only once.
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

    # No log, no payment: if we cannot record it, we do not confirm it.
    try:
        log_store.save(payment.orderId, response)
    except Exception:
        logger.exception("Could not save the transaction log")
        raise HTTPException(status_code=503, detail="Payment service temporarily unavailable")

    return response
