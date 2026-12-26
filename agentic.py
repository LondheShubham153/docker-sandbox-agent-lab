"""Let an NVIDIA-hosted language model choose from a small set of real browser tools."""

import argparse
import json
import os
import re
from pathlib import Path
from urllib import error, request

from agent import BOARD, read_columns

MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
ALTERNATE_GOAL = 'Add "Check release logs" and leave it in To do.'
GOAL = (
    'Add "Review staging logs", "Run the smoke check", and "Draft the handoff". '
    'Mark only "Run the smoke check" done. Verify the board and create a release handoff Markdown file.'
)
PROMPT = (
    "You are a task-board agent. Use only the provided browser tools. "
    "First call read_board. Use the user's exact task titles. "
    "Use add_task to create missing tasks, and set_done only for existing tasks. "
    "After edits, call read_board to verify. If the user requests a release handoff file, "
    "call create_handoff after verification. Otherwise leave the report absent. "
    "If the goal is already satisfied, "
    "or after verification, give a short final answer. Do not claim work you did not perform."
)
MAX_TURNS = 12


def function(name, description, properties):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


TOOLS = [
    function("read_board", "Read the current To do and Done columns.", {}),
    function("add_task", "Add a task with the exact title.", {"title": {"type": "string"}}),
    function("set_done", "Change whether an existing task is complete.", {
        "title": {"type": "string"}, "done": {"type": "boolean"},
    }),
    function("create_handoff", "Create a downloadable release-handoff.md from the verified board.", {}),
]


def render_handoff(columns):
    lines = [
        "# Release handoff",
        "",
        "Task-board snapshot. Status reflects the board at the end of the run.",
    ]
    for column, heading, mark in (("todo", "To do", " "), ("done", "Done", "x")):
        lines.extend(("", f"## {heading}", ""))
        for title in columns[column]:
            text = re.sub(r"([\\`*_\[\]<>])", r"\\\1", title)
            lines.append(f"- [{mark}] {text}")
        if not columns[column]:
            lines.append("No tasks.")
    return "\n".join(lines) + "\n"


def ask_model(model, messages):
    token = os.environ.get("TASKBOARD_NVIDIA_TOKEN")
    if not token:
        raise RuntimeError("Start with the sandbox launcher to configure NVIDIA authentication.")
    body = json.dumps({
        "model": model, "messages": messages, "tools": TOOLS,
        "temperature": 0, "max_tokens": 768,
    }).encode()
    req = request.Request(ENDPOINT, data=body, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
    })
    try:
        with request.urlopen(req, timeout=40) as response:
            return json.load(response)["choices"][0]["message"]
    except error.HTTPError as exc:
        raise RuntimeError(f"NVIDIA returned HTTP {exc.code}. Check the API key, model access, or quota.") from exc
    except (error.URLError, KeyError, IndexError, OSError, ValueError) as exc:
        raise RuntimeError("The NVIDIA model request failed. Check sandbox connectivity and try again.") from exc


def use_tool(page, name, args):
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be an object.")
    if name == "read_board" and not args:
        return {"columns": read_columns(page), "changed": False}
    if name == "create_handoff" and not args:
        columns = read_columns(page)
        return {
            "columns": columns, "changed": False,
            "artifact": {"name": "release-handoff.md", "content": render_handoff(columns)},
        }
    if name not in {"add_task", "set_done"}:
        raise ValueError("That tool or argument set is not available.")
    fields = {"title"} if name == "add_task" else {"title", "done"}
    title = args.get("title")
    if (
        set(args) != fields or not isinstance(title, str) or not title
        or len(title.encode("utf-16-le")) > 180 or " ".join(title.split()) != title
    ):
        raise ValueError("Use the exact task title, up to 90 characters.")
    if name == "set_done" and type(args["done"]) is not bool:
        raise ValueError("done must be a boolean.")

    checkbox = page.get_by_role("checkbox", name=title, exact=True)
    changed = False
    if name == "add_task" and checkbox.count() == 0:
        page.get_by_role("textbox", name="Task title").fill(title)
        page.get_by_role("button", name="Add task", exact=True).click()
        checkbox.wait_for()
        changed = True
    elif name == "set_done":
        if checkbox.count() == 0:
            raise ValueError("That task does not exist. Read the board or add it first.")
        if checkbox.is_checked() != args["done"]:
            checkbox.click()
            changed = True
    return {"columns": read_columns(page), "changed": changed}


def run_loop(goal, ask, call, emit):
    messages = [{"role": "system", "content": PROMPT}, {"role": "user", "content": goal}]
    verified = False
    observed = False
    pending = []
    handoff_created = False
    for turn in range(1, MAX_TURNS + 1):
        emit({"type": "turn", "number": turn})
        reply = ask(messages)
        calls = reply.get("tool_calls") or []
        if not calls:
            answer = (reply.get("content") or "").strip()
            if verified and not pending and answer:
                emit({"type": "done", "message": answer})
                return
            messages.append({"role": "assistant", "content": answer})
            if pending and observed:
                instruction = (
                    "These tool requests were blocked and had no effect. "
                    "Retry them now that you have read the board: "
                    + json.dumps([{"tool": name, "arguments": args} for name, args in pending])
                )
            else:
                instruction = "Call read_board to verify before finishing."
            messages.append({"role": "user", "content": instruction})
            continue

        messages.append({"role": "assistant", "content": reply.get("content"), "tool_calls": calls})
        for tool_call in calls:
            tool = tool_call["function"]
            name = tool["name"]
            args = {}
            try:
                args = json.loads(tool["arguments"])
                if name == "create_handoff" and not verified:
                    if args == {}:
                        pending.append((name, args))
                    raise ValueError("Read the board after all edits before creating the handoff.")
                if not observed and name != "read_board":
                    if name in {"add_task", "set_done"} and isinstance(args, dict):
                        pending.append((name, args))
                    raise ValueError("Read the board before making changes.")
                result = call(name, args)
                pending = [item for item in pending if item != (name, args)]
                if name == "read_board":
                    observed = verified = True
                elif name == "create_handoff":
                    handoff_created = True
                elif result["changed"]:
                    verified = False
                    if handoff_created:
                        pending.append(("create_handoff", {}))
                        handoff_created = False
            except (ValueError, TypeError) as exc:
                result = {"error": str(exc)}
            emit({"type": "tool", "name": name, "arguments": args, **result})
            messages.append({
                "role": "tool", "tool_call_id": tool_call["id"],
                "content": json.dumps(result),
            })
    raise RuntimeError("The model reached its step limit. Review the actions it took.")


def run_browser(goal, model, emit):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context(offline=True, service_workers="block")
            page = context.new_page()
            page.set_default_timeout(5000)
            page.goto(BOARD.as_uri())
            run_loop(
                goal,
                lambda messages: ask_model(model, messages),
                lambda name, args: use_tool(page, name, args),
                emit,
            )
            return read_columns(page)
        finally:
            browser.close()


def verify_demo_columns(columns, demo):
    expected = {"todo": ["Check release logs"], "done": []}
    if demo == "handoff":
        expected = {"todo": ["Draft the handoff", "Review staging logs"], "done": ["Run the smoke check"]}
    if {key: sorted(value) for key, value in columns.items()} != expected:
        raise RuntimeError("The model reached a different board state than the demo goal requests.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--goal", default=GOAL)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify-demo", choices=("handoff", "release"))
    args = parser.parse_args()
    events = []
    try:
        goal = ALTERNATE_GOAL if args.verify_demo == "release" else args.goal
        columns = run_browser(goal, args.model, events.append)
        if args.verify_demo:
            verify_demo_columns(columns, args.verify_demo)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"model": args.model, "goal": goal, "events": events,
                                          "columns": columns}, indent=2) + "\n")
        print(f"Verified model-driven browser run with {len(events)} events. Trace: {args.output}")
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
