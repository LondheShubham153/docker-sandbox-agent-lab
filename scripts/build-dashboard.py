"""Build an offline run explorer from the lab's published evidence."""

import argparse
import json
import re
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "dashboard" / "index.html"
RUN_URL = re.compile(r"https://github\.com/[A-Za-z0-9.-]+/[A-Za-z0-9._-]+/actions/runs/[0-9]+")
CREDENTIAL_PROOF = re.compile(r"^PASS: anonymous HTTP (\d{3}), proxy-managed HTTP (\d{3})\.", re.MULTILINE)


def read_optional(directory, filename):
    try:
        return (directory / filename).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def network_decisions(log):
    decisions = {}
    section = None
    for line in (log or "").splitlines():
        if line.strip() == "BLOCKED REQUESTS":
            section = "Blocked"
        elif line.strip() == "ALLOWED REQUESTS":
            section = "Allowed"
        else:
            columns = line.split()
            if section and len(columns) >= 3 and columns[2] in {"example.com:443", "example.org:443"}:
                decisions[columns[2]] = section
    return decisions


def step(title, raw, passed, description, source, destination, filename, evidence):
    return {
        "title": title,
        "status": "missing" if raw is None else ("pass" if passed else "fail"),
        "description": description,
        "from": {"label": source[0], "value": source[1]},
        "to": {"label": destination[0], "value": destination[1]},
        "file": filename,
        "evidence": evidence if raw is not None else "This run did not publish this file.",
    }


def build(evidence_dir, run_url):
    kernel = read_optional(evidence_dir, "kernel.txt")
    workspace = read_optional(evidence_dir, "agent-report.json")
    net_log = read_optional(evidence_dir, "network-log.txt")
    credential = read_optional(evidence_dir, "credential-proof.txt")
    if all(item is None for item in (kernel, workspace, net_log, credential)):
        raise ValueError("No sandbox evidence files found.")

    try:
        report = json.loads(workspace or "{}")
    except json.JSONDecodeError:
        report = {}
    fields = ("project_readable", "host_key_visible", "passed")
    workspace_checks = {
        field: report[field] for field in fields
        if isinstance(report, dict) and isinstance(report.get(field), bool)
    }
    workspace_passed = workspace_checks == {
        "project_readable": True, "host_key_visible": False, "passed": True,
    }
    kernel_passed = (kernel or "").strip() == "Linux"
    network = network_decisions(net_log)
    allowed = network.get("example.com:443", "Unrecorded")
    blocked = network.get("example.org:443", "Unrecorded")
    match = CREDENTIAL_PROOF.search(credential or "")
    before, after = match.groups() if match else ("Unrecorded", "Unrecorded")

    return {
        "run_url": run_url,
        "has_briefing": (evidence_dir / "briefing" / "incident-brief.html").is_file(),
        "steps": [
            step(
                "Sandbox runtime", kernel, kernel_passed,
                "The host starts a Docker Sandbox. The run checks the operating system from inside it.",
                ("Runner", "Starts the sandbox"), ("Sandbox", "Linux reported" if kernel_passed else "Linux not confirmed"),
                "kernel.txt", "uname -s\nLinux" if kernel_passed else "Expected the guest to report Linux.",
            ),
            step(
                "File access", workspace, workspace_passed,
                "The agent checks the shared project and the path of a dummy API key kept outside the mount.",
                ("Shared workspace", "Project readable" if workspace_checks.get("project_readable") is True else "Project access not confirmed"),
                ("Outside the mount", "Dummy key unavailable" if workspace_checks.get("host_key_visible") is False else "Key absence not confirmed"),
                "agent-report.json", json.dumps(workspace_checks, indent=2),
            ),
            step(
                "Network rules", net_log, allowed == "Allowed" and blocked == "Blocked",
                "The runner applied sandbox-scoped network rules. The network log shows what happened to both requests.",
                ("example.com", allowed), ("example.org", blocked),
                "network-log.txt", "example.com:443  " + allowed + "\nexample.org:443  " + blocked,
            ),
            step(
                "Managed credential", credential, (before, after) == ("404", "200"),
                "The anonymous request cannot see the private repo. The proxy attaches the workflow token to the matching request when the sandbox supplies a placeholder.",
                ("Anonymous request", before), ("Proxy-managed request", after),
                "credential-proof.txt", "Anonymous HTTP " + before + "\nProxy-managed HTTP " + after,
            ),
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--run-url", default="")
    args = parser.parse_args()
    if args.run_url and not RUN_URL.fullmatch(args.run_url):
        parser.error("--run-url must be a GitHub Actions run URL")
    try:
        data = build(args.evidence_dir, args.run_url)
    except ValueError as error:
        parser.error(str(error))

    payload = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    output = TEMPLATE.read_text(encoding="utf-8").replace("__SANDBOX_EVIDENCE__", payload, 1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(output, encoding="utf-8")
    print(f"Built {args.output}")


if __name__ == "__main__":
    main()
