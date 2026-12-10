# AI Brain

A local-first Personal AI Knowledge Hub that keeps your AI conversations useful beyond a single chat.

AI Brain collects supported AI conversations into a local archive, preserves original source versions, prepares reusable knowledge with provenance, and exposes read-only conversation search to compatible assistants through MCP. Approved-memory retrieval through MCP remains a later milestone.

## Product goals

- **One archive:** keep original conversations from supported AI tools.
- **One memory:** make reusable preferences, project context, decisions, solutions, prompts, and skills available across assistants.
- **Source-backed knowledge:** every extracted item links back to the conversation that supports it.
- **Human control:** extracted memories are reviewable, editable, and removable.
- **Local first:** conversation data and the memory database stay on the user's machine by default.
- **Composable:** reuse mature open-source components where their license, maintenance, and architecture fit.

## Current integration direction

- ChatGPT export importer — an AI Brain adapter that preserves imported source conversations before memory extraction.
- Hermes — use the supported local session database integration; never write to or modify Hermes's database.
- [MemU](https://github.com/NevaMind-AI/memU) — optional, pinned memory engine with a maintained Hermes integration. Install the pinned upstream source extra with `python -m pip install -e ".[memory]"` (requires Git).
- MCP — expose searchable conversation context to compatible AI clients through a deliberately read-only interface.

See the architecture, open-source review, roadmap, and [local Ollama embeddings guide](docs/local-embeddings-ollama.md) in the docs directory.

## Importing Hermes history

The Hermes importer reads the active messages from the canonical local `state.db` using SQLite read-only mode. It ignores inactive compaction generations, system prompts, and reasoning sidecars; tool-call metadata is retained in the archive. Re-running the import is incremental and idempotent.

```bash
aibrain import-hermes
```

Select a specific Hermes profile database or one or more sessions:

```bash
aibrain import-hermes --source-db "$HOME/.hermes/profiles/coder/state.db"
aibrain import-hermes --session-id <session-id>
```

The importer never writes to or migrates Hermes's database. The official [Hermes session storage guide](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/developer-guide/session-storage.md) documents the current schema and profile paths.

## First memory workflow

The intended workflow is dashboard-first:

1. Import a ChatGPT export or read the local Hermes history from the Overview page.
2. Open **Memory review** and choose **Prepare memories**.
3. Copy the generated executor prompt into Hermes. AI Brain prepares source-linked jobs but does not launch an agent or run an LLM on its own.
4. Return to **Memory review**, inspect the generated files and their source conversations, edit or reject drafts, and approve only what should become long-term memory.
5. Commit only after every draft has an explicit review decision.

The CLI remains available for advanced use:

```bash
aibrain memory prepare --dry-run
aibrain memory prepare --limit 10
aibrain memory commit <run-id> --confirm
```

To select exact archive records, repeat `--conversation-id`. For ChatGPT records, AI Brain uses the export's `current_node` ancestry where available so abandoned answer branches are not treated as accepted decisions. Hermes imports contain only active messages after compaction. Each job receives a private source manifest and instructions to cite the original message IDs. MemU is configured separately; AI Brain refuses cloud mode for this initial import path.

## Local dashboard

Install the optional web interface and start the local-only dashboard:

```bash
python -m pip install -e ".[web]"
aibrain dashboard
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). It supports local archive search, ChatGPT/Hermes import, conversation detail, and per-file memory review. You can edit, approve or reject each draft; only approved files are sent to MemU after every draft has a decision. The server binds to loopback only. See [docs/dashboard.md](docs/dashboard.md) for setup and privacy boundaries.

## Connect Hermes through MCP

Install the optional MCP tools and follow the [Hermes MCP setup guide](docs/mcp-hermes-setup.md):

```bash
python -m pip install -e ".[mcp]"
aibrain-mcp --help
```

AI Brain exposes four read-only tools. The MCP server opens the existing archive with SQLite read-only mode and does not expose raw export payloads, tool payloads, or write operations. Use the AI Brain Hermes import/review route or MemU's native automatic hook for a given session set—not both, to avoid duplicate derived memories.

## Privacy and safety

**Do not put personal conversation exports, databases, API keys, tokens, or private memory files in this Git repository.** Runtime data belongs in a local data directory excluded from version control.

The initial repository is only application code and documentation. No conversation data is included.

## Status

The first local dashboard and conversation-archive foundation are implemented on the `feat/foundation-modular-core` branch. GitHub Actions currently passes all six jobs: Python 3.11, 3.12, and 3.13 unit tests, MemU integration smoke, MCP integration smoke, and dashboard integration tests.

**Still requires validation on the user's machine:** importing a real ChatGPT export and Hermes database, checking local MemU/Ollama configuration, and connecting the MCP server to the installed Hermes profile. The feature branch is under review in [Draft PR #1](https://github.com/sunilkarki98/Ai-Brain/pull/1); it has not been merged into `main`.

## License

AI Brain's original code is intended to use the MIT License. Third-party components retain their own licenses and notices. See the open-source review.
