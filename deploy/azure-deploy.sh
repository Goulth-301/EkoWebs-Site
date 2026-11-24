#!/usr/bin/env bash
# Deploys the storefront to Azure App Service (Linux, Python 3.12).
# Run from anywhere:  bash deploy/azure-deploy.sh
# Needs: Azure CLI logged in (az login) and python3 with pip.
# Never put secrets in this file.
set -euo pipefail

RG="${AZ_RESOURCE_GROUP:-EcommerceWSB}"
APP="${AZ_WEBAPP_NAME:-ecommerceWSB}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STAGE="$WORK/stage"
ZIP="$WORK/app.zip"

python3 -m pip --version >/dev/null || { echo "python3 with pip is required"; exit 1; }

# The app reads its catalog from ../seed/data/phones, so the package keeps
# the repo layout: site/ + seed/data/phones/ + .packages/ (dependencies).
mkdir -p "$STAGE/site" "$STAGE/seed/data/phones"
tar -C "$ROOT/site" \
  --exclude='.venv' --exclude='__pycache__' --exclude='*.pyc' --exclude='.env*' \
  -cf - . | tar -C "$STAGE/site" -xf -
cp "$ROOT"/seed/data/phones/*.json "$STAGE/seed/data/phones/"

# Azure's remote build did not run for zip deploys, so we ship the
# dependencies ourselves: Linux x86_64 wheels for Python 3.12, whatever
# system this script runs on (Mac included).
python3 -m pip install --quiet --target "$STAGE/.packages" \
  --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 \
  --implementation cp --python-version 3.12 --only-binary=:all: \
  -r "$ROOT/site/requirements.lock"
find "$STAGE/.packages" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
rm -rf "$STAGE/.packages/bin"

(cd "$STAGE" && zip -qr "$ZIP" .)
echo "Package: $(du -h "$ZIP" | cut -f1)"

az webapp config appsettings set -g "$RG" -n "$APP" --output none \
  --settings SCM_DO_BUILD_DURING_DEPLOYMENT=false WEBSITES_PORT=8000
az webapp config set -g "$RG" -n "$APP" --output none \
  --startup-file "cd site && PYTHONPATH=/home/site/wwwroot/.packages python -m uvicorn src.app.main:app --host 0.0.0.0 --port 8000"

az webapp deploy -g "$RG" -n "$APP" --src-path "$ZIP" --type zip --clean true
echo "Done: https://$(az webapp show -g "$RG" -n "$APP" --query defaultHostName -o tsv)"
