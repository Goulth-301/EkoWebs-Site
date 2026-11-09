"""Payments API: simulated card payments with tamper-evident logs (ISO 8583 style)."""

from fastapi import FastAPI

app = FastAPI(
    title="Payments API",
    description="Simulated card payment service for the Ecommerce Hub WSB project.",
    version="0.1.0",
)


@app.get("/health")
def health() -> dict[str, str]:
    """Simple check that the service is running."""
    return {"status": "ok"}