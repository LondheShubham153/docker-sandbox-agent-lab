# What can an AI agent see?

A beginner lab for Docker Sandboxes and GitHub Actions. A small Python agent checks its workspace and writes an audit report. It follows a fixed set of steps, so everyone gets the same exercise without a model account or inference credits.

## What you will see

| Check | Expected evidence |
| --- | --- |
| Execution environment | The Mac or CI runner starts a Docker Sandbox. The command inside it reports Linux. |
| Filesystem | The agent reads the shared project, reports that a fake API key outside the mount is unavailable, and writes a report visible to the runner. |
| Network | One sandbox-scoped rule allows example.com. Another denies example.org. The sandbox log records both requests. |
| Managed credential | In Actions, an anonymous request to the private repo returns 404. A request using a placeholder returns 200 because Docker's proxy supplies the job's read-only GitHub token. |

The fake API key is generated for every run and discarded. The agent checks only whether its file path is visible. The GitHub credential is the short-lived job token that Actions creates automatically. CI sends it to the host-side secret store on stdin and gives the sandbox a placeholder.

## Run on your Mac or Linux machine

Install and sign in to [Docker Sandboxes](https://docs.docker.com/sandboxes-cli/install/), then run from the repo:

    python3 -m unittest discover -s tests -v
    bash scripts/run-sandbox-demo.sh

The local command checks Linux, workspace access, and network rules. The Actions-only credential check uses the private repository and the automatically generated job token. The script removes its own sandbox and leaves the evidence under artifacts/.

## Open the run explorer

Download the **sandbox-evidence** artifact from a successful live job and open its dashboard.html file. Use **Replay checks** to step through the recorded run or select a check to read its evidence. The page works offline and links back to the Actions run that produced it.

To build the same view from a local run:

    python3 scripts/build-dashboard.py artifacts artifacts/dashboard.html

The local dashboard marks the GitHub credential check as **Not recorded** when there is no credential evidence.

## Run on GitHub Actions

Pushes and pull requests run the unit tests on GitHub's hosted Ubuntu runner. To run the real sandbox check, keep this repository private and connect a repository-scoped runner with label sbx-demo. The runner needs Python 3 and a signed-in sbx on its PATH. A Mac is sufficient. A Linux runner needs a supported Ubuntu release and working KVM.

Use an [ephemeral self-hosted runner](https://docs.github.com/en/actions/reference/runners/self-hosted-runners#ephemeral-runners-for-autoscaling) for rehearsal. Then open **Actions → Sandbox agent lab → Run workflow** on the default branch. The live job runs only on manual dispatch from that branch. The sandbox mounts a temporary workspace containing a copy of agent.py and a sample project file.

Open the live job and download **sandbox-evidence**. It contains the kernel name, agent report, network log, and proof of the 404-to-200 credential check. Artifact upload is the delivery step for this demo. There is no application deployment.

References: [Docker Sandboxes in CI](https://docs.docker.com/sandboxes-cli/workflows/automation/) · [Workspace model](https://docs.docker.com/sandboxes/workspaces/) · [Credential injection](https://docs.docker.com/sandboxes/credentials/injection/) · [Local network policy](https://docs.docker.com/ai-governance/local/try-it-out/)
