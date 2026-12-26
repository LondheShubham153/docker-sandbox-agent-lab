import json
import tempfile
import unittest
from pathlib import Path

from agent import BOARD, assert_columns, load_plan, snapshot_html


class TaskPlanTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "plan.json"

    def save(self, tasks):
        self.path.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

    def test_loads_only_board_fields(self):
        self.save([{"title": "Run tests", "done": True, "unused": "ignore"}])
        self.assertEqual(load_plan(self.path), [{"title": "Run tests", "done": True}])

    def test_rejects_duplicates_and_invalid_tasks(self):
        valid = {"title": "Run tests", "done": False}
        for tasks in ([], [valid, valid], [{"title": " ", "done": False}], [{"title": "Run tests", "done": 0}]):
            with self.subTest(tasks=tasks):
                self.save(tasks)
                with self.assertRaises(ValueError):
                    load_plan(self.path)

    def test_verifies_both_columns_and_rejects_duplicate_output(self):
        plan = [{"title": "Run tests", "done": True}, {"title": "Read logs", "done": False}]
        assert_columns({"todo": ["Read logs"], "done": ["Run tests"]}, plan)
        with self.assertRaises(RuntimeError):
            assert_columns({"todo": ["Read logs", "Read logs"], "done": ["Run tests"]}, plan)

    def test_snapshot_keeps_task_text_inside_its_json_block(self):
        title = "</script><b>Stage-check</b>"
        snapshot = snapshot_html(BOARD.read_text(encoding="utf-8"), {"todo": [title], "done": []})
        self.assertNotIn(title, snapshot)
        start = '<script id="initial-tasks" type="application/json">'
        payload = snapshot.split(start, 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(payload), [{"title": title, "done": False}])
