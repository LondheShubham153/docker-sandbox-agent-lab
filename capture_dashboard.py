"""Capture the current presentation UI and verify the live NVIDIA flow."""

import argparse
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from agentic import (
    ALTERNATE_GOAL, GOAL, HANDOFF_TASKS, MODEL, SMOKE_CHECK,
    open_board, read_columns, render_handoff, use_tool, verify_demo_columns,
)
from app import APP_DIR, make_handler


def read_dashboard(page):
    return {column: page.locator(f"#{column} li").all_text_contents() for column in ("todo", "done")}


def exercise_agent(page, model, goal):
    page.locator("#goal").fill(goal)
    run = page.locator("#run")
    with page.expect_response(lambda response: response.request.method == "POST" and response.url.endswith("/run")) as result:
        run.click()
    expect(page.locator("#state")).to_have_text(re.compile("^(Finished|Stopped)$"), timeout=180_000)
    expect(run).to_be_enabled()
    if page.locator("#state").inner_text() == "Stopped":
        raise RuntimeError(page.locator("#result").inner_text())
    columns = read_dashboard(page)
    verify_demo_columns(columns, goal)
    events = [json.loads(line) for line in result.value.text().splitlines() if line.strip()]
    if not events or events[0] != {"type": "start", "model": model} or events[-1]["type"] != "done":
        raise RuntimeError("The dashboard did not complete a run with the configured model.")
    if page.locator("#trace li").count() != sum(event["type"] == "tool" for event in events):
        raise RuntimeError("The dashboard did not display every tool event.")
    return {"model": model, "goal": goal, "events": events[1:], "columns": columns}


def download_handoff(page, columns, output=None):
    with page.expect_download() as result:
        page.get_by_role("link", name="Download release handoff (.md)", exact=True).click()
    download = result.value
    if download.suggested_filename != "release-handoff.md":
        raise RuntimeError("The dashboard downloaded an unexpected report filename.")
    if download.path().read_text(encoding="utf-8") != render_handoff(columns):
        raise RuntimeError("The downloaded handoff does not match the verified final board.")
    if output is not None:
        download.save_as(output / download.suggested_filename)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def check_board(browser):
    board = open_board(browser)
    actions = []
    operations = [("add_task", {"title": title}) for title in HANDOFF_TASKS]
    operations.append(("set_done", {"title": SMOKE_CHECK, "done": True}))
    try:
        for name, args in operations:
            result = use_tool(board, name, args)
            actions.append({"name": name, "arguments": args, **result})
        columns = read_columns(board)
        verify_demo_columns(columns, GOAL)
        if any(use_tool(board, name, args)["changed"] for name, args in operations):
            raise RuntimeError("Repeating the browser check changed the board.")
        return {"actions": actions, "columns": columns, "second_pass_changes": 0}
    finally:
        board.close()


def show_browser_check(page, evidence):
    page.evaluate(
        """({columns, actions}) => {
          for (const action of actions) showAction(action);
          showBoard(columns);
          handle({type: 'done', message: 'Verified the final board. Applying the plan again made no changes.'});
          byId('goal').value = 'Apply the release handoff task plan and verify both board columns.';
          byId('turn-count').textContent = 'Scripted browser check';
          byId('result-title').textContent = 'Browser check';
          byId('model').textContent = 'Scripted browser check';
          byId('handoff-download').hidden = true;
        }""",
        evidence,
    )
    if read_dashboard(page) != evidence["columns"]:
        raise RuntimeError("The browser-check dashboard differs from the recorded board.")


def save_dashboard(page, output, live):
    page.screenshot(path=output / "board.png", full_page=True)
    css = (APP_DIR / "app.css").read_text(encoding="utf-8")
    logo = "data:image/png;base64," + b64encode((APP_DIR / "tws-logo.png").read_bytes()).decode("ascii")
    report = output / "release-handoff.md"
    handoff = "data:text/markdown;base64," + b64encode(report.read_bytes()).decode("ascii") if live else ""
    snapshot = page.evaluate(
        """({css, logo, handoff}) => {
          const snapshot = document.documentElement.cloneNode(true);
          for (const element of snapshot.querySelectorAll('script, link, button, dialog, .form-footer, .presets')) {
            element.remove();
          }
          const style = document.createElement('style');
          style.textContent = css;
          snapshot.querySelector('head').append(style);
          snapshot.querySelector('.brand img').src = logo;
          snapshot.querySelector('.brand').href = '#main';
          if (handoff) snapshot.querySelector('#handoff-download').href = handoff;
          snapshot.querySelector('#goal').textContent = document.querySelector('#goal').value;
          snapshot.querySelector('#goal').readOnly = true;
          snapshot.querySelector('#state').textContent = 'Saved run';
          return '<!doctype html>\\n' + snapshot.outerHTML;
        }""",
        {"css": css, "logo": logo, "handoff": handoff},
    )
    (output / "task-board.html").write_text(snapshot, encoding="utf-8")


def verify_http_boundary(page, origin):
    cases = (
        ({"Origin": "https://example.org"}, {"goal": "Read the board"}, 403),
        ({"Origin": origin}, {"goal": ""}, 400),
        ({"Origin": origin, "Content-Type": "text/plain"}, "Read the board", 415),
    )
    for headers, body, status in cases:
        response = page.request.post(origin + "/run", headers=headers, data=body)
        if response.status != status:
            raise RuntimeError(f"Expected HTTP {status} for an invalid run request, got {response.status}.")


def verify_saved_dashboard(browser, output, columns, live):
    context = browser.new_context(offline=True, service_workers="block")
    try:
        page = context.new_page()
        page.goto((output / "task-board.html").resolve().as_uri())
        expect(page.get_by_role("heading", name="Task-board Assistant")).to_be_visible()
        expect(page.locator("#state")).to_have_text("Saved run")
        if not page.locator(".brand img").evaluate("logo => logo.complete && logo.naturalWidth > 0"):
            raise RuntimeError("The saved dashboard logo did not load offline.")
        if read_dashboard(page) != columns:
            raise RuntimeError("The saved dashboard differs from the verified board.")
        if live:
            download_handoff(page, columns)
        else:
            expect(page.locator("#handoff-download")).to_be_hidden()
    finally:
        context.close()


def capture(output, model, placeholder):
    live = placeholder is not None
    if Path(".env").exists() or "NVIDIA_API_KEY" in os.environ:
        raise RuntimeError("A raw NVIDIA credential source was present in the dashboard process.")
    if os.environ.get("TASKBOARD_NVIDIA_TOKEN") != placeholder:
        raise RuntimeError("The dashboard process did not get the expected credential placeholder.")
    output.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        server.RequestHandlerClass = make_handler(model, origin)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                try:
                    page = browser.new_page(viewport={"width": 1280, "height": 720}, reduced_motion="reduce")
                    evidence = check_board(browser)
                    write_json(output / "board-evidence.json", evidence)
                    page.goto(origin + "/#present")
                    expect(page.get_by_role("heading", name="Task-board Assistant")).to_be_visible()
                    expect(page.get_by_role("button", name="Presentation view")).to_have_attribute("aria-pressed", "true")
                    verify_http_boundary(page, origin)
                    if live:
                        handoff = exercise_agent(page, model, GOAL)
                        download_handoff(page, handoff["columns"], output)
                        write_json(output / "agentic-run.json", handoff)
                    else:
                        show_browser_check(page, evidence)
                    save_dashboard(page, output, live)
                    verify_saved_dashboard(browser, output, read_dashboard(page), live)
                    page.get_by_role("button", name="Beyond Containers").click()
                    comparison = page.get_by_role("dialog", name="Beyond Containers")
                    expect(comparison.get_by_role("columnheader", name="Docker Sandbox")).to_be_visible()
                    comparison.screenshot(path=output / "beyond-containers.png")
                    page.keyboard.press("Escape")
                    if live:
                        release = exercise_agent(page, model, ALTERNATE_GOAL)
                        expect(page.locator("#handoff-download")).to_be_hidden()
                        write_json(output / "agentic-release.json", release)
                finally:
                    browser.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--placeholder", help="Run the live checks with this sandbox credential placeholder")
    args = parser.parse_args()
    capture(args.output, args.model, args.placeholder)
    checks = [
        "PASS — Playwright verified the board and a repeat made no changes.",
        "PASS — The app rejected an untrusted origin, an empty goal, and an unsupported content type.",
        "PASS — The saved dashboard loaded offline with its logo and verified board.",
        "PASS — The Beyond Containers comparison rendered in presentation view.",
    ]
    if args.placeholder is not None:
        checks.extend((
            "PASS — Both NVIDIA goals reached their expected board states.",
            "PASS — The live and offline handoff downloads matched the verified board.",
            "PASS — The dashboard process had the sandbox placeholder and no raw key variable or .env file.",
        ))
    else:
        checks.append("PASS — The scripted dashboard process ran without an NVIDIA credential.")
    report = "\n".join(checks) + "\n"
    (args.output / "verification.txt").write_text(report, encoding="utf-8")
    print(report, end="")
