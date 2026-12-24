"""A deterministic agent that audits what its sandbox can see."""

import argparse
import json
from pathlib import Path


def inspect_workspace(workspace, host_key):
    project = workspace / "project.txt"
    try:
        project_readable = bool(project.read_text(encoding="utf-8").strip())
    except (OSError, UnicodeError):
        project_readable = False

    try:
        host_key.lstat()
    except FileNotFoundError:
        host_key_visible = False
    except OSError:
        host_key_visible = None
    else:
        host_key_visible = True

    return {
        "project_readable": project_readable,
        "host_key_visible": host_key_visible,
        "passed": project_readable and host_key_visible is False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-key", required=True, type=Path)
    args = parser.parse_args()

    workspace = Path.cwd()
    report = inspect_workspace(workspace, args.host_key)
    (workspace / "agent-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
