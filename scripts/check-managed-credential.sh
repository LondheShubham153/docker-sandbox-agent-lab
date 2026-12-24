#!/usr/bin/env bash
# This test needs a read-only token for the workflow's private GitHub repo.
set -euo pipefail
sandbox_name="$1"
artifact_dir="$2"
test -n "${SANDBOX_GITHUB_TOKEN:-}"
test -n "${GITHUB_REPOSITORY:-}"
github_job_token="$SANDBOX_GITHUB_TOKEN"
unset SANDBOX_GITHUB_TOKEN
placeholder="sbx-training-placeholder"
url="https://api.github.com/repos/$GITHUB_REPOSITORY"

sbx policy allow network --sandbox "$sandbox_name" api.github.com
anonymous_status=$(sbx exec "$sandbox_name" curl -sS --max-time 15 -o /dev/null -w '%{http_code}' "$url")
if [[ "$anonymous_status" != 404 ]]; then
  printf 'Expected HTTP 404 for an anonymous request to the private repo, got %s.\n' "$anonymous_status" >&2
  exit 1
fi

# Pass the token over stdin on the runner. Explicitly give the guest only the placeholder.
printf '%s' "$github_job_token" | sbx --no-input secret set-custom \
  --sandbox "$sandbox_name" --host api.github.com --header Authorization \
  --placeholder "$placeholder" --value-stdin
unset github_job_token

authenticated_status=$(sbx exec "$sandbox_name" sh -c '
  test "$1" = sbx-training-placeholder || exit 1
  exec curl -sS --max-time 15 -o /dev/null -w "%{http_code}" \
    -H "Authorization: Bearer $1" "$2"
' sh "$placeholder" "$url")

if [[ "$authenticated_status" != 200 ]]; then
  printf 'Expected HTTP 200 with proxy-managed authentication, got %s.\n' "$authenticated_status" >&2
  exit 1
fi
printf 'PASS: anonymous HTTP %s, proxy-managed HTTP %s. The guest was given only a placeholder.\n' \
  "$anonymous_status" "$authenticated_status" | tee "$artifact_dir/credential-proof.txt"
