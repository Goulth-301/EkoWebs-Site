"""Payments API: simulated card payments with tamper-evident logs (ISO 8583 style)."""

import secrets
import string
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.models import PaymentRequest, PaymentResponse
from app.simulator import APPROVED, decide

app = FastAPI(
    title="Payments API",
    description="Simulated card payment service for the Ecommerce Hub WSB project.",
    version="0.2.0",
)

MESSAGES = {"00": "Approved", "51": "Insufficient funds", "54": "Expired card"}
AUTH_CODE_CHARS = string.ascii_uppercase + string.digits


def new_auth_code() -> str:
    """Six-character authorization code (ISO 8583 field 38), e.g. "Q5XIBS"."""
    return "".join(secrets.choice(AUTH_CODE_CHARS) for _ in range(6))


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return validation errors WITHOUT the data that was sent.

    By default FastAPI includes the invalid value in the error ("input": ...).
    Here that value could be a card number or a CVV, so we only return
    which field failed and why.
    """
    errors = [
        {"field": ".".join(str(part) for part in error["loc"][1:]), "message": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health")
def health() -> dict[str, str]:
    """Simple check that the service is running."""
    return {"status": "ok"}


@app.post("/payments", response_model=PaymentResponse)
def create_payment(payment: PaymentRequest) -> PaymentResponse:
    """Decide a simulated card payment.

    The full card number and CVV are only used here to decide.
    They are never returned, saved, or logged.
    """
    now = datetime.now(timezone.utc)
    code = decide(payment, now.date())
    approved = code == APPROVED
    return PaymentResponse(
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