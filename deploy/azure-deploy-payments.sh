#!/usr/bin/env bash
# Deploys payments-api to its own Azure App Service app (Linux, Python 3.12).
# Run from anywhere:  bash deploy/azure-deploy-payments.sh
# Needs: Azure CLI logged in (az login) and python3 with pip.
# Never put secrets in this file. Set these once with "az webapp config appsettings set":
#   on the payments app: PAYMENTS_API_KEY, FIREBASE_SERVICE_ACCOUNT_B64, FIREBASE_PROJECT_ID
#   on the site app:     PAYMENTS_API_KEY (the same value), PAYMENTS_API_URL (https://<payments host>)
set -euo pipefail

RG="${AZ_RESOURCE_GROUP:-EcommerceWSB}"
APP="${AZ_PAYMENTS_APP_NAME:-ecommercewsb-payments}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STAGE="$WORK/stage"
ZIP="$WORK/payments.zip"

python3 -m pip --version >/dev/null || { echo "python3 with pip is required"; exit 1; }

# Package layout: app/ (our code) + .packages/ (dependencies).
mkdir -p "$STAGE"
tar -C "$ROOT/payments-api" \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='tests' --exclude='.env*' --exclude='.venv' \
  -cf - app requirements.txt | tar -C "$STAGE" -xf -

# Same approach as the site: ship Linux x86_64 wheels for Python 3.12 ourselves.
python3 -m pip install --quiet --target "$STAGE/.packages" \
  --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 \
  --implementation cp --python-version 3.12 --only-binary=:all: \
  -r "$ROOT/payments-api/requirements.txt"
find "$STAGE/.packages" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
rm -rf "$STAGE/.packages/bin"

(cd "$STAGE" && zip -qr "$ZIP" .)
echo "Package: $(du -h "$ZIP" | cut -f1)"

az webapp config appsettings set -g "$RG" -n "$APP" --output none \
  --settings SCM_DO_BUILD_DURING_DEPLOYMENT=false WEBSITES_PORT=8000
az webapp update -g "$RG" -n "$APP" --https-only true --output none
az webapp config set -g "$RG" -n "$APP" --output none --min-tls-version 1.2 \
  --startup-file "PYTHONPATH=/home/site/wwwroot/.packages python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"

az webapp deploy -g "$RG" -n "$APP" --src-path "$ZIP" --type zip --clean true
echo "Done: https://$(az webapp show -g "$RG" -n "$APP" --query defaultHostName -o tsv)"
