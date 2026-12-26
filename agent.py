"""Use a browser to reconcile a practice task board with a small task plan."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOARD = ROOT / "board" / "index.html"
SEED = '<script id="initial-tasks" type="application/json">[]</script>'


def load_plan(path):
    plan = json.loads(path.read_text(encoding="utf-8"))
    tasks = plan.get("tasks") if isinstance(plan, dict) else None
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 10:
        raise ValueError("The plan must contain between one and ten tasks.")
    titles = set()
    for task in tasks:
        title = task.get("title") if isinstance(task, dict) else None
        if (
            not isinstance(title, str) or not title or len(title) > 90
            or " ".join(title.split()) != title or type(task.get("done")) is not bool
        ):
            raise ValueError("Each task needs a title of up to 90 characters and a boolean done value.")
        if title in titles:
            raise ValueError("Task titles must be unique.")
        titles.add(title)
    return [{"title": task["title"], "done": task["done"]} for task in tasks]


def apply_plan(page, tasks):
    """Read and change the board through the same controls a student uses."""
    actions = []
    for task in tasks:
        title = task["title"]
        checkbox = page.get_by_role("checkbox", name=title, exact=True)
        if checkbox.count() == 0:
            page.get_by_role("textbox", name="Task title").fill(title)
            page.get_by_role("button", name="Add task", exact=True).click()
            checkbox.wait_for()
            actions.append({"action": "add", "title": title})
        if checkbox.is_checked() != task["done"]:
            checkbox.click()
            actions.append({"action": "set_done", "title": title, "done": task["done"]})
    return actions


def read_columns(page):
    return {
        column: page.get_by_role("list", name=label).locator("li span").all_inner_texts()
        for column, label in (("todo", "To do tasks"), ("done", "Done tasks"))
    }


def assert_columns(actual, plan):
    for column, done in (("todo", False), ("done", True)):
        expected = sorted(task["title"] for task in plan if task["done"] == done)
        if sorted(actual[column]) != expected:
            raise RuntimeError(f"{column}: expected {expected!r}, observed {actual[column]!r}")


def snapshot_html(template, columns):
    tasks = [
        {"title": title, "done": column == "done"}
        for column, titles in columns.items()
        for title in titles
    ]
    encoded = json.dumps(tasks).replace("<", "\\u003c")
    if template.count(SEED) != 1:
        raise RuntimeError("The board template must contain one initial task list.")
    return template.replace(SEED, SEED.replace("[]", encoded), 1)


def run(tasks, output):
    from playwright.sync_api import sync_playwright

    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context(
                viewport={"width": 1120, "height": 820}, offline=True, service_workers="block"
            )
            page = context.new_page()
            page.set_default_timeout(5000)
            page.goto(BOARD.as_uri())
            print("Read: opened the practice board in Chromium with web traffic disabled.")
            actions = apply_plan(page, tasks)
            columns = read_columns(page)
            assert_columns(columns, tasks)
            if apply_plan(page, tasks):
                raise RuntimeError("Reapplying the same task plan changed the board.")
            assert_columns(read_columns(page), tasks)
            page.screenshot(path=output / "board.png", full_page=True)
            print(f"Verified: {len(columns['todo'])} to do, {len(columns['done'])} done. The second pass made no changes.")
        finally:
            browser.close()

    snapshot = snapshot_html(BOARD.read_text(encoding="utf-8"), columns)
    (output / "task-board.html").write_text(snapshot, encoding="utf-8")
    (output / "board-evidence.json").write_text(
        json.dumps({"actions": actions, "columns": columns, "second_pass_changes": 0}, indent=2) + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "board" / "task-plan.json")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts")
    args = parser.parse_args()
    try:
        run(load_plan(args.plan), args.output)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
