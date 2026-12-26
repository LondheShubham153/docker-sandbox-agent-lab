import json
import unittest

from agentic import MAX_TURNS, run_loop, use_tool


def tool_reply(name, **arguments):
    return {"tool_calls": [{
        "id": f"call-{name}", "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }]}


class AgentLoopTests(unittest.TestCase):
    def test_model_receives_observations_and_must_verify_after_edit(self):
        task = "Check staging"
        replies = iter([
            tool_reply("add_task", title=task),
            tool_reply("read_board"),
            {"content": "Added even though the tool was blocked"},
            tool_reply("add_task", title=task),
            {"content": "Finished too early"},
            tool_reply("read_board"),
            {"content": "Check staging is in To do."},
        ])
        executed = []
        events = []
        todo = []

        def ask(messages):
            if len(executed) == 2 and messages[-1]["role"] == "tool":
                self.assertEqual(json.loads(messages[-1]["content"])["columns"]["todo"], [task])
            return next(replies)

        def call(name, args):
            executed.append(name)
            if name == "add_task":
                todo.append(args["title"])
            return {"columns": {"todo": list(todo), "done": []}, "changed": name == "add_task"}

        run_loop("Add a staging task", ask, call, events.append)
        self.assertEqual(executed, ["read_board", "add_task", "read_board"])
        self.assertIn("Read the board", next(event["error"] for event in events if "error" in event))
        self.assertEqual(events[-1], {"type": "done", "message": "Check staging is in To do."})

    def test_model_cannot_finish_without_an_observation(self):
        events = []
        with self.assertRaisesRegex(RuntimeError, "step limit"):
            run_loop("Look at the board", lambda _: {"content": "Done"}, None, events.append)
        self.assertEqual(len(events), MAX_TURNS)

    def test_only_declared_tools_and_arguments_are_accepted(self):
        with self.assertRaisesRegex(ValueError, "not available"):
            use_tool(None, "read_file", {"path": "example"})
        with self.assertRaisesRegex(ValueError, "must be a boolean"):
            use_tool(None, "set_done", {"title": "Check staging", "done": "true"})
        with self.assertRaisesRegex(ValueError, "exact task title"):
            use_tool(None, "add_task", {"title": "Check staging", "extra": True})


if __name__ == "__main__":
    unittest.main()
