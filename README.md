# Task-board Assistant

A Python browser project for students learning Playwright, Docker Sandboxes, and GitHub Actions. The assistant reads a small JSON plan, opens a practice board in Chromium, adds three tasks, and marks the smoke check done. It verifies both columns and applies the same plan a second time to prove it doesn't create duplicates.

The board is a local HTML file. The agent follows explicit rules, so it needs no model account, API key, app server, or published port.

## Show it in four steps

| Step | What to show |
| --- | --- |
| 1. Give the agent a task plan | Open board/task-plan.json. Predict which tasks will move to Done. |
| 2. Run the browser inside Docker Sandboxes | Run the script below. The shell kit and Playwright kit give Python a local Chromium browser inside the sandbox's Linux VM. |
| 3. Check the boundary | The sandbox can read the task plan and write outputs. The dummy key in a sibling folder is outside its mount. A separate curl test verifies Docker blocks example.org and records the decision. |
| 4. Show CI | Download task-board-evidence from a manual Actions run. Open the interactive board snapshot and compare it with the machine-readable evidence. |

## Run locally in Docker Sandboxes

Install a [supported version of sbx](https://docs.docker.com/sandboxes-cli/install/) and run sbx login in your terminal. If Docker asks for a local network preset, choose one before running the script. The lab adds rules only for its disposable sandbox.

    python3 -m unittest discover -s tests -v
    bash scripts/run-taskboard.sh

Open **artifacts/task-board.html** in a browser. You can move tasks between columns or add one yourself. This is an interactive snapshot, and edits there don't change the recorded evidence. **artifacts/board.png** is the actual browser screenshot. **board-evidence.json** records the actions and final columns.

The first run provisions Chromium and downloads hash-checked Python packages, which can take a few minutes. Rehearse before presenting. To make a different demonstration, change board/task-plan.json and rerun the script.

## What is shared

- The sandbox mounts a temporary directory containing only the Python program, dependency lock, board, and task plan. The Git checkout, credentials, and dummy host key stay outside that mount. The runner disables the shared skills store and MCP servers and doesn't forward the host SSH agent.
- The shell and browser kits are pinned. Python dependencies are pinned with hashes and are installed from PyPI. The run removes its temporary registry allow rules and denies those hosts before starting the offline browser. Docker enforces a separate sandbox-scoped denial for the network exercise.
- Each run has a fresh sandbox name and bounded CPU and memory. The script copies outputs out before removing the sandbox. The local browser snapshot does not make a public deployment.

## Run in GitHub Actions

Pushes and pull requests run the Python unit tests on GitHub's hosted Ubuntu runner. For the full browser lab, open **Actions → Task-board Assistant → Run workflow** on the default branch.

The live job uses a repository-scoped runner labelled **sbx-demo** with sbx installed and signed in. Use a one-job ephemeral runner on a supported Mac or a Linux runner with working KVM. Keep the repository private when using a personal machine as a runner. On Ubuntu, configure access to KVM before registering the runner. [Docker's CI guide](https://docs.docker.com/sandboxes-cli/workflows/automation/) · [GitHub's ephemeral runner guidance](https://docs.github.com/en/actions/reference/runners/self-hosted-runners#ephemeral-runners-for-autoscaling)

The sandbox job runs on manual dispatch from the default branch, independently of PR checks. The workflow grants read-only repository access and does not persist checkout credentials. No workflow token is passed into the sandbox. Uploading the artifact is the delivery step.

[Docker Sandboxes workspace model](https://docs.docker.com/sandboxes/workspaces/) · [Docker's Playwright kit](https://hub.docker.com/r/sbx/playwright) · [Python Playwright](https://playwright.dev/python/)
