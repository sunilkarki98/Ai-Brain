# Local dashboard

AI Brain's dashboard is an optional local web interface over the existing SQLite archive. It does not introduce a hosted database, a login service, a cloud sync process, or a network-facing API.

## Install

From the AI Brain checkout:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[web]"
```

The `web` extra installs FastAPI, Uvicorn and multipart upload support. The archive CLI continues to work without it.

## Start

```bash
aibrain dashboard
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Stop the server with `Ctrl+C`.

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

1. Prepare a batch from the archive:

   ```bash
   aibrain memory prepare --limit 10
   ```

2. Run the returned executor prompt in Hermes and let it finish the generated jobs.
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
- Hermes import is explicit/incremental; it is not an automatic capture watcher.
- Memory extraction still runs in Hermes using the chat model configured there.
- The dashboard does not edit or delete the original archive conversations.
- Use AI Brain's explicit import/review route or MemU's native Hermes end-of-session hook for a given session set, not both; duplicate processing can create duplicate derived memories.
