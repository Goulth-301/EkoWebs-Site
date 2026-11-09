"""Payments API: simulated card payments with tamper-evident logs (ISO 8583 style)."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.models import PaymentRequest

app = FastAPI(
    title="Payments API",
    description="Simulated card payment service for the Ecommerce Hub WSB project.",
    version="0.1.0",
)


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


@app.post("/payments/preview")
def preview_payment(payment: PaymentRequest) -> dict[str, str | int]:
    """TEMPORARY: shows how a payment request is validated and masked.

    It decides nothing and saves nothing. It will be replaced by POST /payments in step 3.
    """
    return {
        "orderId": payment.orderId,
        "amount": payment.amount,
        "currency": payment.currency,
        "panMasked": payment.masked_pan(),
    }