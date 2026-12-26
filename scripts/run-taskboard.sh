#!/usr/bin/env bash
set -euo pipefail
unset SSH_AUTH_SOCK
mode="${1:---check}"
case "$mode" in
  --check|--agentic-check|--app) ;;
  *) echo "Usage: $0 [--check|--agentic-check|--app]" >&2; exit 2 ;;
esac
port="${TASKBOARD_PORT:-8090}"
if [[ ! "$port" =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
  echo "TASKBOARD_PORT must be a port from 1 to 65535." >&2
  exit 2
fi
model="${NVIDIA_MODEL:-nvidia/nemotron-3.5-super-vl-120b-a12b}"
nvidia_host=integrate.api.nvidia.com

root=$(cd "$(dirname "$0")/.." && pwd -P)
artifact_dir="$root/artifacts"
if [[ -n "${ARTIFACT_DIR:-}" ]]; then artifact_dir="$ARTIFACT_DIR"; fi
command -v sbx >/dev/null || { echo "Install sbx and sign in first." >&2; exit 1; }
if [[ "$mode" != --check ]]; then
  set +x
  nvidia_key=$(python3 "$root/scripts/nvidia-key.py")
fi
unset NVIDIA_API_KEY

scratch=$(mktemp -d)
scratch=$(cd "$scratch" && pwd -P)
workspace="$scratch/workspace"
sandbox_name="taskboard-$(date +%s)-$$"
attempted=false
secret_set=false
placeholder="sbx-cs-$sandbox_name"

cleanup() {
  result=$?
  trap - EXIT INT TERM
  if [[ "$secret_set" == true ]]; then
    if ! sbx secret rm --sandbox "$sandbox_name" --placeholder "$placeholder" --force; then
      printf 'Could not remove the NVIDIA credential mapping for %s.\n' "$sandbox_name" >&2
      result=1
    fi
  fi
  if [[ "$attempted" == true ]] && sbx inspect "$sandbox_name" >/dev/null 2>&1; then
    if ! sbx rm --force "$sandbox_name"; then
      printf 'Could not remove %s. The temporary workspace remains at %s.\n' "$sandbox_name" "$scratch" >&2
      exit 1
    fi
  fi
  rm -rf -- "$scratch"
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir -p "$workspace/board" "$scratch/host-only" "$scratch/evidence"
cp "$root/"{agent.py,agentic.py,capture_dashboard.py,app.py,app.html,app.css,app.js,tws-logo.png,requirements.txt} "$workspace/"
cp "$root/board/"{index.html,task-plan.json} "$workspace/board/"
host_fixture="$scratch/host-only/fake-key.txt"
(umask 077; printf '%s\n' 'DUMMY-KEY-FOR-THE-TRAINING-LAB' > "$host_fixture")
test -s "$host_fixture"

attempted=true
sbx --no-input run --detach --name "$sandbox_name" --cpus 2 --memory 2g \
  --skills off --static-mcp none --deny-network example.org \
  --kit sbx/playwright:1.66.0-0 \
  sbx/shell@sha256:8c717c549fb6290283d8544d972d7ebe0b846293a44a9beb33028703a9bc8f0e \
  "$workspace"

sbx exec "$sandbox_name" uname -s | tee "$scratch/evidence/kernel.txt"
grep -qx Linux "$scratch/evidence/kernel.txt"
sbx exec "$sandbox_name" test -r board/task-plan.json
sbx exec "$sandbox_name" test ! -e "$host_fixture"
printf '%s\n' 'Shared task plan: readable' 'Host-only dummy key: outside the workspace' \
  | tee "$scratch/evidence/workspace-check.txt"

# Only Python dependency installation reaches these registries.
for host in pypi.org files.pythonhosted.org; do
  sbx policy allow network --sandbox "$sandbox_name" "$host"
done
sbx exec "$sandbox_name" bash -lc '
  set -e
  uv venv --python python3 /tmp/taskboard-venv
  uv pip install --python /tmp/taskboard-venv/bin/python --index-url https://pypi.org/simple \
    --require-hashes --only-binary :all: -r requirements.txt
'

for host in pypi.org files.pythonhosted.org; do
  sbx policy rm network --force --sandbox "$sandbox_name" --resource "$host"
  sbx policy deny network --sandbox "$sandbox_name" "$host"
done

if [[ "$mode" != --check ]]; then
  sbx policy allow network --sandbox "$sandbox_name" "$nvidia_host:443"
  printf '%s' "$nvidia_key" | sbx --no-input secret set-custom --sandbox "$sandbox_name" \
    --host "$nvidia_host" --header Authorization --placeholder "$placeholder" --value-stdin >/dev/null
  unset nvidia_key
  secret_set=true
  sbx exec "$sandbox_name" test ! -e .env
  sbx exec "$sandbox_name" sh -c 'test -z "${NVIDIA_API_KEY+x}"'
  sbx exec "$sandbox_name" curl -fsS --max-time 15 -o /dev/null "https://$nvidia_host/v1/models"
  printf '%s\n' 'NVIDIA endpoint reachable and sandbox-scoped credential mapping registered.' \
    | tee "$scratch/evidence/nvidia-credential-check.txt"
fi

if [[ "$mode" == --app ]]; then
  sbx port publish "$sandbox_name" "127.0.0.1:$port:8090"
  printf 'Open http://127.0.0.1:%s (Ctrl+C to stop).\n' "$port"
  sbx exec "$sandbox_name" bash -lc '
    export TASKBOARD_NVIDIA_TOKEN="$1"
    exec /tmp/taskboard-venv/bin/python app.py --bind 0.0.0.0 --port 8090 --model "$2" --origin "$3"
  ' app "$placeholder" "$model" "http://127.0.0.1:$port"
  exit
fi

# Python follows the kit's PLAYWRIGHT_BROWSERS_PATH from its login profile.
# Playwright puts Chromium in an offline context before the task starts.
sbx exec "$sandbox_name" bash -lc 'exec /tmp/taskboard-venv/bin/python agent.py'
if [[ "$mode" == --agentic-check ]]; then
  sbx exec "$sandbox_name" bash -lc '
    set -e
    export TASKBOARD_NVIDIA_TOKEN="$1"
    /tmp/taskboard-venv/bin/python capture_dashboard.py --model "$2" --output artifacts --live
    /tmp/taskboard-venv/bin/python agentic.py --model "$2" --verify-demo release --output artifacts/agentic-release.json
  ' agentic "$placeholder" "$model"
  cp "$workspace/artifacts/"{agentic-run.json,agentic-release.json,release-handoff.md} "$scratch/evidence/"
else
  sbx exec "$sandbox_name" bash -lc 'exec /tmp/taskboard-venv/bin/python capture_dashboard.py --output artifacts'
fi
if sbx exec "$sandbox_name" curl -fsS --max-time 12 -o /dev/null https://example.org; then
  echo "The denied destination unexpectedly responded." >&2
  exit 1
fi
sbx policy log --type network "$sandbox_name" | tee "$scratch/evidence/network-log.txt"
grep -Eqi 'example[.]org:443.*(deny|denied|block)' "$scratch/evidence/network-log.txt"
printf '%s\n' 'PASS: Docker recorded the sandbox-scoped network denial.'

mkdir -p "$artifact_dir"
for file in task-board.html board.png board-evidence.json; do
  test -s "$workspace/artifacts/$file"
  cp "$workspace/artifacts/$file" "$artifact_dir/$file"
done
cp "$scratch/evidence/"*.txt "$artifact_dir/"
if [[ "$mode" == --agentic-check ]]; then
  cp "$scratch/evidence/"{agentic-run.json,agentic-release.json,release-handoff.md} "$artifact_dir/"
fi
printf 'Evidence saved to %s\n' "$artifact_dir"
