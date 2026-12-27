# Beyond Containers: Exploring Docker Sandboxes for AI Agents

Run an AI agent inside Docker Sandboxes. Give it a goal and watch NVIDIA Nemotron use Playwright to update a task board, verify the result, and create a downloadable Markdown handoff.

![The task board, agent activity, and release handoff download](docs/dashboard.png)

## Getting started

**1. Install Docker Sandboxes.** Use these commands on an Apple silicon Mac with Homebrew.

```bash
brew trust docker/tap
brew install docker/tap/sbx
sbx login
sbx policy init balanced
```

Run the policy command on a fresh install. For other platforms, follow the [Docker Sandboxes installation guide](https://docs.docker.com/sandboxes-cli/install/).

**2. Open the project in your terminal.** If you need a local copy, clone the repo.

```bash
git clone https://github.com/LondheShubham153/docker-sandbox-agent-lab.git
cd docker-sandbox-agent-lab
```

Create a local `.env` file containing `NVIDIA_API_KEY=your_key_here`. Get your key from [NVIDIA Build](https://build.nvidia.com/). Then run:

```bash
bash scripts/run-taskboard.sh --app
```

The first start can take a few minutes while the sandbox installs Chromium. Once the terminal prints the URL, open [the task board](http://127.0.0.1:8090/) and click **Run agent**. Follow **Agent activity**, then select **Download release handoff**. Try the **Check release logs** preset next. Each run starts with an empty board. Press Ctrl+C to stop the app and remove the sandbox.

## Explore the sandbox

Open **Beyond Containers** in the app to compare the two runtimes. A standard Linux container shares the Docker host’s kernel. A local Docker Sandbox runs in a microVM with its own Linux kernel and Docker Engine. [Docker containers](https://docs.docker.com/learn/content/what-is-a-container/) · [Docker Sandbox isolation](https://docs.docker.com/sandboxes/security/isolation/)

![How containers and Docker Sandboxes handle isolation, files, credentials, and network access](docs/beyond-containers.png)

The sandbox receives a temporary workspace and an NVIDIA key placeholder. Docker’s host proxy uses the real key for matching HTTPS requests to NVIDIA. This lab uses Docker’s experimental `sbx secret set-custom` command. Chromium works offline on the practice board. The Python app sends the goal and tool results to NVIDIA, and marking a card done updates board status. [Docker custom secrets](https://docs.docker.com/sandboxes-cli/configuration/credentials/custom-secrets/)

## Run the checks

```bash
python3 -m unittest discover -s tests -v
bash scripts/run-taskboard.sh --check
bash scripts/run-taskboard.sh --agentic-check
```

Use `--check` without an NVIDIA key to test browser actions, workspace access, and the outbound deny rule for `example.org`. Use `--agentic-check` to also run both goals with NVIDIA and verify the downloaded handoff. Find the results in `artifacts/`. Open `verification.txt` for the checks that passed in that run.

## Run on GitHub Actions

Set these values under **Settings → Secrets and variables → Actions** on your copy of the repo.

| Name | Set it as |
| --- | --- |
| `DOCKER_USERNAME` | Variable or secret containing your Docker ID |
| `DOCKER_PAT` | Secret containing a Docker access token with at least Read scope |
| `NVIDIA_API_KEY` | Secret for the live agent checks |

Open **Actions → Task-board Assistant → Run workflow** on the default branch. Enable `agentic` for the live model checks. The sandbox job checks for KVM before installing `sbx`. It has been tested on GitHub-hosted Ubuntu, where GitHub offers no guarantee for nested virtualization. When it finishes, download **task-board-evidence** for the dashboard, tool traces from live runs, and sandbox check results. This lab verifies the listed demo behaviors and the deny rule for one destination. [Docker sign-in for CI](https://docs.docker.com/sandboxes-cli/workflows/automation/) · [GitHub-hosted runner support](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners#runner-images)

If you're getting started with DevOps, the [TrainWithShubham DevOps Bootcamp](https://www.trainwithshubham.com/courses/devops-bootcamp-2027-6ae8663330526bd6fd2eb7c9) includes live sessions.
