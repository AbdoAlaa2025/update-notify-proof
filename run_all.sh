#!/usr/bin/env bash
# يطلق الهارنس على كل تطبيق في proof-inputs.json (أو على اللي تسميه في $1)
set -euo pipefail
: "${GITHUB_TOKEN:?export GITHUB_TOKEN الأول}"
REPO=AbdoAlaa2025/update-notify-proof
jq -c '.apps[]' proof-inputs.json | while read -r a; do
  label=$(jq -r .label <<<"$a"); only="${1:-}"
  [ -n "$only" ] && [ "$only" != "$label" ] && continue
  curl -s -X POST -H "Authorization: Bearer $GITHUB_TOKEN" -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/$REPO/actions/workflows/notify-proof.yml/dispatches" \
    -d "$(jq -c '{ref:"main",inputs:{apk_url:.apk_url,pkg:.pkg,expect:.expect,label:.label}}' <<<"$a")"
  echo "dispatched $label"
done
