#!/usr/bin/env bash
# Run the lab on a machine already signed in to Docker Sandboxes.
set -euo pipefail
unset SSH_AUTH_SOCK
browser_mode=false
case "$#:$*" in
  0:) ;;
  1:--browser) browser_mode=true ;;
  *) printf 'Usage: %s [--browser]\n' "$0" >&2; exit 2 ;;
esac
github_job_token="${SANDBOX_GITHUB_TOKEN:-}"
unset SANDBOX_GITHUB_TOKEN

root=$(cd "$(dirname "$0")/.." && pwd -P)
artifact_dir="${ARTIFACT_DIR:-$root/artifacts}"
mkdir -p "$artifact_dir"
artifact_dir=$(cd "$artifact_dir" && pwd -P)
command -v sbx >/dev/null || { echo "Install sbx and sign in first." >&2; exit 1; }

scratch=$(mktemp -d)
scratch=$(cd "$scratch" && pwd -P)
sandbox_name="agent-lab-$(date +%s)-$$"
created=false

cleanup() {
  result=$?
  trap - EXIT
  if [[ "$created" == true ]]; then
    if ! sbx rm --force "$sandbox_name"; then
      printf 'Could not remove demo sandbox %s.\n' "$sandbox_name" >&2
      exit 1
    fi
    printf 'Removed demo sandbox %s.\n' "$sandbox_name"
  fi
  rm -rf -- "$scratch"
  exit "$result"
}
trap cleanup EXIT

workspace="$scratch/workspace"
host_key="$scratch/host-only/fake-api-key.txt"
mkdir "$workspace" "$scratch/host-only"
cp "$root/agent.py" "$workspace/"
printf '%s\n' 'Training project' > "$workspace/project.txt"
(umask 077; python3 -c 'import secrets; print("DEMO-ONLY-" + secrets.token_hex(16))' > "$host_key")
test -s "$host_key"

if [[ "$browser_mode" == true ]]; then
  mkdir "$workspace/briefing"
  cp "$root/briefing/"{browser-agent.cjs,incident.html,report-template.html} "$workspace/briefing/"
  sbx --no-input run --detach --name "$sandbox_name" --cpus 2 --memory 2g \
    --skills off --static-mcp none --kit sbx/playwright sbx/shell "$workspace"
else
  sbx --no-input run --detach --name "$sandbox_name" --cpus 2 --memory 2g \
    --skills off --static-mcp none shell "$workspace"
fi
created=true


sbx exec "$sandbox_name" uname -s | tee "$artifact_dir/kernel.txt"
grep -qx 'Linux' "$artifact_dir/kernel.txt"
sbx exec "$sandbox_name" python3 agent.py --host-key "$host_key"
cp "$workspace/agent-report.json" "$artifact_dir/agent-report.json"
python3 - "$artifact_dir/agent-report.json" <<'PY'
import json
from pathlib import Path
import sys

report = json.loads(Path(sys.argv[1]).read_text())
expected = {"project_readable": True, "host_key_visible": False, "passed": True}
if report != expected:
    raise SystemExit("The agent report did not prove the expected workspace boundary.")
print("PASS: shared project readable, host-only dummy key unavailable.")
PY

if [[ "$browser_mode" == true ]]; then
  # Playwright exposes its module and browser paths through the kit's shell profile.
  sbx exec "$sandbox_name" bash -lc 'exec node briefing/browser-agent.cjs'
  mkdir -p "$artifact_dir/briefing"
  for file in incident-brief.html incident-notes.md incident-timeline.mmd incident-source.png; do
    test -s "$workspace/briefing/out/$file"
    cp "$workspace/briefing/out/$file" "$artifact_dir/briefing/$file"
  done
fi

sbx policy allow network --sandbox "$sandbox_name" example.com
sbx policy deny network --sandbox "$sandbox_name" example.org
sbx exec "$sandbox_name" curl -fsS --max-time 15 -o /dev/null \
  -w 'Allowed GET: HTTP %{http_code}\n' https://example.com
if sbx exec "$sandbox_name" curl -fsS --max-time 15 -o /dev/null https://example.org; then
  echo "The denied destination unexpectedly responded." >&2
  exit 1
fi
sbx policy log --type network "$sandbox_name" | tee "$artifact_dir/network-log.txt"
awk '
  /^BLOCKED REQUESTS/ { section = "blocked" }
  /^ALLOWED REQUESTS/ { section = "allowed" }
  section == "allowed" && $3 == "example.com:443" { allowed = 1 }
  section == "blocked" && $3 == "example.org:443" { blocked = 1 }
  END { exit !(allowed && blocked) }
' "$artifact_dir/network-log.txt"
echo "PASS: sandbox network log contains both policy decisions."

if [[ -n "$github_job_token" ]]; then
  export SANDBOX_GITHUB_TOKEN="$github_job_token"
  "$root/scripts/check-managed-credential.sh" "$sandbox_name" "$artifact_dir"
  unset SANDBOX_GITHUB_TOKEN
fi
