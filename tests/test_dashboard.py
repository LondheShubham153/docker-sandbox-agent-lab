import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class DashboardTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.script = Path(__file__).resolve().parents[1] / "scripts" / "build-dashboard.py"

    def generate(self, *args):
        output = self.work / "dashboard.html"
        result = subprocess.run(
            [sys.executable, str(self.script), str(self.work), str(output), *args],
            capture_output=True, text=True, check=False,
        )
        return result, output

    def test_complete_evidence_and_safe_field_selection(self):
        (self.work / "kernel.txt").write_text("Linux\n")
        (self.work / "agent-report.json").write_text(json.dumps({
            "project_readable": True, "host_key_visible": False, "passed": True,
            "unexpected": "</script>should-not-be-exported",
        }))
        (self.work / "network-log.txt").write_text(
            "BLOCKED REQUESTS\nlab network example.org:443 forward\n"
            "ALLOWED REQUESTS\nlab network example.com:443 forward\n"
        )
        (self.work / "credential-proof.txt").write_text(
            "PASS: anonymous HTTP 404, proxy-managed HTTP 200. The guest was given only a placeholder.\n"
        )

        (self.work / "briefing").mkdir()
        (self.work / "briefing" / "incident-brief.html").write_text("<h1>Incident brief</h1>")
        url = "https://github.com/example/project/actions/runs/100"
        result, output = self.generate("--run-url", url)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = output.read_text()
        data = json.loads(re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html)[1])
        self.assertEqual(data["run_url"], url)
        self.assertTrue(data["has_briefing"])
        self.assertEqual([item["status"] for item in data["steps"]], ["pass"] * 4)
        self.assertNotIn("should-not-be-exported", html)

    def test_local_run_distinguishes_failed_and_missing_checks(self):
        (self.work / "kernel.txt").write_text("Darwin\n")
        result, output = self.generate()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(re.search(
            r'<script id="report-data" type="application/json">(.*?)</script>', output.read_text()
        )[1])
        self.assertEqual([item["status"] for item in data["steps"]], ["fail", "missing", "missing", "missing"])
        self.assertFalse(data["has_briefing"])

    def test_invalid_run_link_is_rejected(self):
        (self.work / "kernel.txt").write_text("Linux\n")
        result, output = self.generate("--run-url", "javascript:alert(1)")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())
