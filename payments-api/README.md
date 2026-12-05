# payments-api

A small separate service that simulates card payments for the Eko-Webs shop. It runs as its own Azure App Service app, so card data never has to be handled by the shop itself. No real money moves.

## How it works

- The shop calls `POST /payments` over HTTPS with the order id, the amount and the card details, and sends the shared key in the `X-Api-Key` header. `GET /health` needs no key.
- Without the key, or with a wrong key, the service answers `401` (it fails closed, even if the key is not set).
- The simulator declines the test card `4000 0000 0000 0002` (insufficient funds, code 51) and any expired card (code 54). Everything else is approved, for example `4111 1111 1111 1111`. Response codes follow ISO 8583.
- An order can be paid only once: a second payment for the same order answers `409`.
- The service writes a transaction record to Firestore (`transactions`) with a masked card number only. The full card number and the CVV are never stored, logged or returned. Tests check this.
- The shop marks the order as paid itself, only after an approved answer.

## Settings (Azure app settings, never in code)

| Setting | Meaning |
|---|---|
| `PAYMENTS_API_KEY` | Shared secret. The same value is set on the shop app |
| `FIREBASE_SERVICE_ACCOUNT_B64`, `FIREBASE_PROJECT_ID` | Access to Firestore for the transaction log |

## Tests and deploy

```sh
cd payments-api
python -m pytest -q
```

Deploy from the repository root with `bash deploy/azure-deploy-payments.sh` (needs `az login`). CI runs the tests and Bandit on this folder for every pull request.

## Known limits

This is a simulator for a course. It shares the shop's Firebase service account (accepted risk F-015) and has no real bank connection.
