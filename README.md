# Beyond Containers: Exploring Docker Sandboxes for AI Agents

Give a browser agent a release goal and watch it update a task board, verify both columns, and produce a Markdown handoff. The demo uses NVIDIA Nemotron for decisions and Playwright for browser actions. Docker Sandboxes controls which files, credentials, and network destinations the agent can use.

![Presentation view with the completed task board, seven browser and handoff actions, and the report download](docs/dashboard.png)

## Run the demo

1. Install `sbx` for your OS and run `sbx login`. On a fresh installation, run `sbx policy init balanced` before using the launcher. [Docker Sandboxes installation](https://docs.docker.com/sandboxes-cli/install/) · [Network presets](https://docs.docker.com/ai-governance/local/network-rules/)
2. Set `NVIDIA_API_KEY` in a local `.env` in this repo or its parent folder, or export it in your shell. The launcher also accepts a path in `NVIDIA_ENV_FILE`.
3. Start the app and open [Presentation view](http://127.0.0.1:8090/#present).

   ```bash
   bash scripts/run-taskboard.sh --app
   ```

Wait for the URL in the terminal before opening the page. The first launch provisions the browser and can take a few minutes. Press Ctrl+C in the launcher terminal to stop and remove the demo sandbox.

## Present it in three minutes

| Time | What to show | What to say |
| --- | --- | --- |
| 0:00 | Open **Beyond Containers** in the app header. | “A container packages and isolates a process. This sandbox gives the agent a separate Linux VM and a place to set rules for the task.” |
| 0:45 | Close the comparison and click **Run agent**. | “The model sees the board and decides which tools to call. Watch it read the board, add cards, and verify the result.” |
| 1:45 | Click **Download release handoff** and open the Markdown file. | “The agent produced a checklist from the board it just verified. A completed card records board status. The demo doesn't run a deployment smoke test.” |
| 2:15 | Open the GitHub run's `workspace-check.txt` and `network-log.txt`. | “The shared board was readable and the host-only file was outside the mount. The policy log shows Docker denying the test request to `example.org`.” |

![On-screen comparison of a standard Docker container and a Docker Sandbox](docs/beyond-containers.png)

For a second run, select **Check release logs**. It starts with a fresh board and asks for a different outcome. Keep a downloaded artifact handy if the network is slow during the talk.

## What the sandbox adds

A standard Linux container shares the Docker host's Linux kernel. With Docker Desktop, that kernel is already in a Linux VM. A local Docker Sandbox gives **each sandbox** its own Linux kernel and Docker Engine. Both setups can use narrow mounts, network controls, and an external credential proxy. The comparison shows where those controls are configured for this lab. [Docker containers](https://docs.docker.com/learn/content/what-is-a-container/) · [Docker Sandbox isolation](https://docs.docker.com/sandboxes/security/isolation/)

The launcher shares a temporary project directory and keeps the host key outside it. The app sends a placeholder to NVIDIA. Docker's host proxy substitutes the actual key for matching requests to `integrate.api.nvidia.com`. The Python app makes the inference request while Chromium works offline on a practice board. The model receives the goal and tool results, and the demo tests a specific outbound deny rule. [Docker custom secrets](https://docs.docker.com/sandboxes-cli/configuration/credentials/custom-secrets/) · [NVIDIA model API](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference)

## Run the checks

```bash
python3 -m unittest discover -s tests -v
bash scripts/run-taskboard.sh --check
bash scripts/run-taskboard.sh --agentic-check
```

`--check` runs a scripted browser check without an NVIDIA key. It checks the final board, that repeating the plan makes no changes, and that the file and network boundaries behave as expected. `--agentic-check` also runs both goals through the live dashboard and checks the downloaded handoff against the verified board.

For GitHub Actions, go to **Actions → Task-board Assistant → Run workflow** on `main` and turn on `agentic` for the live model tests. The workflow uses GitHub-hosted Ubuntu, checks KVM availability, and installs `sbx`. Pushes and pull requests run the Python checks. [GitHub-hosted runner capabilities](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners) · [Docker sign-in for CI](https://docs.docker.com/sandboxes-cli/workflows/automation/)

| Actions setting | Where it goes |
| --- | --- |
| `DOCKER_USERNAME` | Variable or secret containing your Docker ID |
| `DOCKER_PAT` | Secret with a Docker token that has at least Read scope |
| `NVIDIA_API_KEY` | Secret used when `agentic` is enabled |

Download **task-board-evidence** from the completed run. Open `task-board.html` offline, or use `board.png` and `beyond-containers.png` as slides. Live runs include `release-handoff.md` and two JSON tool traces. Local runs write the same evidence under `artifacts/`.

## Handover

| To change | Start here |
| --- | --- |
| Demo goals, task tools, or report | [agentic.py](agentic.py) |
| Dashboard or on-screen comparison | [app.html](app.html), [app.js](app.js), and [app.css](app.css) |
| Test a release or refresh the screenshots | [capture_dashboard.py](capture_dashboard.py) and the launcher |
| Workspace, credentials, and network rules | [scripts/run-taskboard.sh](scripts/run-taskboard.sh) |
| GitHub runner setup | [.github/workflows/ci.yml](.github/workflows/ci.yml) |

To refresh the screenshots, run `--agentic-check` and copy `artifacts/board.png` to `docs/dashboard.png` and `artifacts/beyond-containers.png` to `docs/beyond-containers.png`.

If port 8090 is busy, set `TASKBOARD_PORT=8091` when starting the app and open the printed URL. If the model returns 401 or 403, check your NVIDIA key and model access. If GitHub reports missing KVM, the assigned runner could not start the sandbox VM. Use the saved artifact for the talk and rerun the workflow later.
