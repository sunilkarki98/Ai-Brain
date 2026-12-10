# Local dashboard

AI Brain's dashboard is a local web interface over the existing SQLite archive. It does not introduce a hosted database, a login service, a cloud sync process, or a network-facing API.

## Ubuntu desktop setup

From the AI Brain repository folder, run the installer once:

```bash
bash scripts/install-desktop.sh
```

The installer:

- Creates a project-local `.venv` using Python 3.11 or newer.
- Installs the editable AI Brain package with its `web` extra (FastAPI, Uvicorn, multipart upload support).
- Adds **AI Brain** and **Stop AI Brain** shortcuts to the current user's Applications menu.

After setup, open **AI Brain** from the Applications menu to start the dashboard and open your browser. Use **Stop AI Brain** to stop the dashboard. It does not start automatically when you log in.

The desktop launcher writes its log to `~/.local/state/ai-brain/dashboard.log`, or `$XDG_STATE_HOME/ai-brain/dashboard.log` when that environment variable is set. The runtime directory is restricted to the current user.

The installer intentionally does not install MemU, alter Hermes configuration, or add Hermes hooks. Those are separate optional integrations and must be configured deliberately. The `Prepare memories` action requires MemU to be installed and configured for local SQLite storage.

If the repository is moved to another folder, rerun `bash scripts/install-desktop.sh` from the new location so the desktop shortcuts point to the correct scripts.

## Manual install and start

The desktop setup above is recommended for routine use. To install or run the dashboard manually instead:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[web]"
aibrain dashboard
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Stop a manually started server with `Ctrl+C`.

Choose a different local port when needed:

```bash
aibrain dashboard --port 8766
```

To use a non-default archive location, put the global option before the dashboard command:

```bash
aibrain --db "$HOME/Private/ai-brain/archive.sqlite3" dashboard
```

The server binds to `127.0.0.1` only. It rejects non-local Host headers, cross-origin mutation requests and mutation requests without a same-origin CSRF token. It intentionally has no option to bind to a LAN or public interface. Do not put it behind a tunnel or reverse proxy.

## What the dashboard does

### Overview and import status

- Shows archived conversation/message counts and preserved source-version counts.
- Shows the number of imported conversations by provider and the latest import date.
- Lists recent conversations.
- Imports a downloaded ChatGPT ZIP or `conversations.json` file (maximum 512 MB).
- Imports the active messages from the local Hermes `state.db` in read-only mode.

The import status panel is based on what currently exists in the archive. It is not a background watcher or a record of every past import attempt.

### Conversation archive

- Browse conversations by source.
- Search the normalized user/assistant conversation text with SQLite FTS5.
- Open the selected conversation and inspect its messages and original provider message IDs.

Raw source export payloads, Hermes system prompts/reasoning sidecars, and Hermes tool payloads are not exposed in the dashboard transcript view. Tool-call/result rows remain in the private local archive for future explicit audit tooling.

### Memory review

The dashboard reviews MemU files from an AI Brain-managed preparation run. It does not run an LLM or create memories by itself.

1. Choose **Prepare memories** in the Memory review page. AI Brain creates source-linked preparation jobs and returns an executor prompt; it does not launch Hermes.
2. Copy that prompt into Hermes and let it finish the generated jobs.
3. Return to Memory review and refresh the dashboard.
4. Open each generated Markdown file. Inspect its source conversations, edit the text if needed, then approve or reject it.
5. Commit only after every generated file has a decision. The server sends approved files to the local MemU backend; rejected files are retained under the private AI Brain data directory at `memu-runs/<run-id>/rejected/`.

Edits reset a file's decision to pending. The dashboard refuses to commit while any file is pending, or when no files are approved. If a MemU commit has an ambiguous result (for example, a process stops after the backend may have accepted the commit), the run is blocked for inspection instead of being retried automatically.

The archive remains the canonical conversation source. MemU is a separate, optional derived-memory store; configure its local database and embedding provider as documented in [local Ollama embeddings](local-embeddings-ollama.md).

## Data locations and privacy

By default:

- Archive database: `~/.local/share/ai-brain/archive.sqlite3`
- Uploaded-import staging: `~/.local/share/ai-brain/.imports/` (temporary files are removed after a successful or failed request)
- Memory provenance and rejected drafts: `~/.local/share/ai-brain/memu-runs/`
- MemU's own prepared workspaces: `~/.memu/developer/runs/`

An explicit `--db` path changes the archive-side locations to directories next to that database.

The dashboard is local, but text you send to a connected LLM through Hermes may still be processed by the model provider configured in Hermes. The dashboard itself makes no external model calls.

## Limitations

- The dashboard has been tested with synthetic export fixtures in CI, not yet with the user's actual ChatGPT export or Hermes database.
- The desktop shortcuts are Linux desktop entries and are not currently tested on desktop environments other than Ubuntu/GNOME.
- Hermes import is explicit/incremental; it is not an automatic capture watcher.
- Memory extraction still runs in Hermes using the chat model configured there.
- The dashboard does not edit or delete the original archive conversations.
- Use AI Brain's explicit import/review route or MemU's native Hermes end-of-session hook for a given session set, not both; duplicate processing can create duplicate derived memories.
