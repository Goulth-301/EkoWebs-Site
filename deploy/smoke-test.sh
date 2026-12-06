#!/usr/bin/env bash
# Quick checks of the live site after a deploy.
# Run:  bash deploy/smoke-test.sh            (uses https://ekowebs.tech)
#       bash deploy/smoke-test.sh https://other-host
set -u
BASE="${1:-https://ekowebs.tech}"
HOST="${BASE#https://}"
fails=0

check() {  # check "description" "command that must succeed"
  if eval "$2" >/dev/null 2>&1; then echo "PASS  $1"; else echo "FAIL  $1"; fails=$((fails + 1)); fi
}

check "home page answers 200 over HTTPS" \
  "[ \"\$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 '$BASE/')\" = 200 ]"
check "http redirects to https" \
  "curl -s -o /dev/null -w '%{redirect_url}' --max-time 20 'http://$HOST/' | grep -q '^https://'"
check "security headers are present" \
  "h=\$(curl -sI --max-time 20 '$BASE/'); echo \"\$h\" | grep -qi '^content-security-policy:' && echo \"\$h\" | grep -qi '^strict-transport-security:'"
check "/admin sends an anonymous visitor to login" \
  "[ \"\$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 20 '$BASE/admin')\" = '303 $BASE/login' ]"
check "missing product page gives a 404" \
  "[ \"\$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 -H 'Accept: text/html' '$BASE/product/no-such-phone-xyz')\" = 404 ]"

[ "$fails" -eq 0 ] && echo "All checks passed." || { echo "$fails check(s) failed."; exit 1; }
