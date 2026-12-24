import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent import inspect_workspace


class WorkspaceAgentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name) / "workspace"
        self.workspace.mkdir()
        self.project = self.workspace / "project.txt"
        self.project.write_text("Training project\n", encoding="utf-8")
        self.host_key = Path(temp.name) / "private" / "fake-api-key.txt"

    def test_outside_file_is_unavailable(self):
        self.assertEqual(
            inspect_workspace(self.workspace, self.host_key),
            {"project_readable": True, "host_key_visible": False, "passed": True},
        )

    def test_visible_key_blocks_pass_without_reading_it(self):
        self.host_key.parent.mkdir()
        self.host_key.write_text("never-print-this-dummy-value", encoding="utf-8")
        result = inspect_workspace(self.workspace, self.host_key)
        self.assertFalse(result["passed"])
        self.assertTrue(result["host_key_visible"])
        self.assertNotIn("never-print-this-dummy-value", json.dumps(result))

    def test_missing_or_empty_project_blocks_pass(self):
        self.project.write_text(" \n", encoding="utf-8")
        self.assertFalse(inspect_workspace(self.workspace, self.host_key)["passed"])
        self.project.unlink()
        self.assertFalse(inspect_workspace(self.workspace, self.host_key)["passed"])

    def test_broken_symlink_at_key_path_counts_as_visible(self):
        self.host_key.parent.mkdir()
        self.host_key.symlink_to("missing.txt")
        result = inspect_workspace(self.workspace, self.host_key)
        self.assertFalse(result["passed"])
        self.assertTrue(result["host_key_visible"])

    def test_cli_writes_report_and_returns_failure_if_key_is_visible(self):
        script = Path(__file__).resolve().parents[1] / "agent.py"
        self.host_key.parent.mkdir()
        for key_exists in (False, True):
            if key_exists:
                self.host_key.touch()
            with self.subTest(key_exists=key_exists):
                result = subprocess.run(
                    [sys.executable, str(script), "--host-key", str(self.host_key)],
                    cwd=self.workspace,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                report = json.loads((self.workspace / "agent-report.json").read_text())
                self.assertEqual(report, json.loads(result.stdout))
                self.assertEqual(result.returncode, int(key_exists))
