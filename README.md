# Task-board Assistant

Give an AI agent a goal in plain English and watch it work a browser board. An NVIDIA-hosted Nemotron model reads the board, chooses which task to add or move, and checks what actually changed. The app streams those actions as they happen. Docker injects the NVIDIA API key into requests outside the sandbox. The app sees a placeholder.

## Run the live demo

1. Install [Docker Sandboxes](https://docs.docker.com/sandboxes-cli/install/) and run `sbx login`.
2. Put `NVIDIA_API_KEY=...` into a host-side `.env` in the project or its parent directory. You can also export the variable or set `NVIDIA_ENV_FILE` to an explicit file.
3. Start the app.

   ```bash
   bash scripts/run-taskboard.sh --app
   ```

4. Open [Task Board Agent](http://127.0.0.1:8090/) and click **Run agent**. Installation on a fresh sandbox may take a few minutes. Press Ctrl+C in the launcher terminal to stop and clean up.

The default model is `nvidia/nemotron-3.5-super-vl-120b-a12b`. Set `NVIDIA_MODEL` if you want another NVIDIA-hosted model that supports tool calls. Prompts and tool results are sent to NVIDIA for inference. [NVIDIA API reference](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/apireference)

Try the default goal, then replace it with **Add “Check release logs” and leave it in To do**. Every run starts with a fresh board. Follow the on-screen trace. After the default goal completes, select **Download release handoff (.md)** to save the agent's report. Use **Presentation view** to enlarge the controls, board, and action text for screen sharing. Use **Expand** for a single-panel view, and press Escape to return.

| Step | What students can see |
| --- | --- |
| Observe | The model calls `read_board`. Playwright reads the current columns in Chromium. |
| Decide | The model sees the current board and selects `add_task` or `set_done` with arguments. |
| Act | The Python tool clicks or types in Chromium and returns the resulting columns. |
| Verify | The model reads the board again and reports the result. The loop requires a fresh read after each batch of changes before it will accept a final answer. |
| Deliver | When asked, the model calls `create_handoff`. The app generates a Markdown checklist from the verified board and displays a download link. |

## What Docker Sandboxes controls

```mermaid
flowchart LR
    Student["Student's browser"] -->|Local port| App
    subgraph VM["Docker Sandbox"]
        App["Python app and tool loop"] -->|Three board tools| Chromium["Offline Chromium"]
    end
    App -->|Request with placeholder| Proxy["Docker credential proxy"]
    Proxy -->|HTTPS with NVIDIA credential| Model["NVIDIA-hosted Nemotron"]
    Key["Host-side NVIDIA key"] --> Proxy
```

- The sandbox mounts a fresh staging folder with the code, dependency lock, and demo board. The Git checkout and dummy key stay outside the mount. The launcher confirms from inside the VM that the key path is absent. It disables shared skills and MCP servers and clears the host SSH agent variable.
- The launcher pins the shell kit by digest, uses a versioned browser kit, and installs Python dependencies with hashes. It revokes the temporary registry permissions and denies the two registry hosts before the demo runs.
- Chromium runs offline. The Python app has a sandbox-scoped HTTPS rule for `integrate.api.nvidia.com:443`. Docker binds the key to that hostname and the `Authorization` header. The launcher registers the secret over stdin and removes the mapping when it exits. The launcher publishes the app on host loopback. The model can use the board tools and create a Markdown handoff from the verified board. [Docker custom secrets](https://docs.docker.com/sandboxes-cli/configuration/credentials/custom-secrets/)
- Use the integration check below to show Docker denying the sample destination `example.org` and recording the decision. The denial test covers that specific host.

## Check locally and in GitHub Actions

```bash
python3 -m unittest discover -s tests -v
bash scripts/run-taskboard.sh --check
bash scripts/run-taskboard.sh --agentic-check
```

`--check` runs a repeatable browser test from the checked-in JSON plan and verifies the sandbox boundary. `--agentic-check` also runs both demo goals against the real model and asserts the final columns. It needs the same NVIDIA credential setup as the app. Both commands clean up the sandbox and save their evidence in `artifacts/`.

Pushes and pull requests run Python checks on GitHub-hosted Ubuntu. For the sandbox job, use **Actions → Task-board Assistant → Run workflow** on the default branch. Both jobs use GitHub-hosted runners. The sandbox job validates KVM by creating a VM before it installs `sbx`. GitHub's hosted runner fleet can change, so the workflow fails with a diagnostic if the assigned runner cannot create a KVM VM. [GitHub-hosted runner capabilities](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners) · [Docker Sandbox installation](https://docs.docker.com/sandboxes-cli/install/)

In **Settings → Secrets and variables → Actions**, configure:

| Setting | Where | Purpose |
| --- | --- | --- |
| `DOCKER_USERNAME` | Variable or secret | Docker ID used to sign in to Docker Sandboxes |
| `DOCKER_PAT` | Secret | Docker personal access token with at least Read scope for headless sign-in |
| `NVIDIA_API_KEY` | Secret | NVIDIA inference credential when the live model input is selected |

The launcher passes the NVIDIA key to Docker’s host-side credential proxy. The published artifact contains the current presentation dashboard as a standalone HTML snapshot (`task-board.html`) and a screenshot (`board.png`), plus the sandbox checks. With the live model input, the screenshot captures the handoff goal executed through the UI, `release-handoff.md` is the file downloaded from the dashboard, and `agentic-run.json` and `agentic-release.json` contain the real model's tool calls and final boards. With the input off, the dashboard shows results from the scripted browser check. The workflow uses read-only repository permissions and disables checkout credential persistence. [Docker headless sign-in](https://docs.docker.com/sandboxes-cli/workflows/automation/)
