"""Read the NVIDIA key on the host for piping into sbx secret set-custom."""

import os
from pathlib import Path
import shlex
import sys

root = Path(__file__).resolve().parent.parent
key = os.environ.get("NVIDIA_API_KEY", "").strip()
config = os.environ.get("NVIDIA_ENV_FILE")
paths = (Path(config),) if config else (root / ".env", root.parent / ".env")

try:
    for path in paths:
        if key or not path.is_file():
            continue
        for line in path.read_text().splitlines():
            name, sep, value = line.strip().removeprefix("export ").partition("=")
            if sep and name.strip() == "NVIDIA_API_KEY":
                parts = shlex.split(value, comments=True)
                key = parts[0] if len(parts) == 1 else ""
except (OSError, ValueError):
    sys.exit("Could not read NVIDIA_API_KEY from the configured .env file.")

if len(key) < 8 or any(c.isspace() for c in key):
    sys.exit("Set NVIDIA_API_KEY on the host or in the project's .env file.")
sys.stdout.write(key)
