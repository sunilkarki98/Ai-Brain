# Connect AI Brain to Hermes with MCP

AI Brain's MCP server is a local stdio process. It opens the existing archive in SQLite read-only mode and exposes only four tools:

- `search_conversations` — exact full-text search, optionally filtered by provider.
- `list_recent_conversations` — browse titles and source IDs without loading message bodies.
- `get_conversation` — read normalized messages with pagination.
- `get_archive_stats` — count conversations, messages and retained source versions.

There are no MCP tools for import, writes, memory approval, deletion, or raw export access.

## Choose one Hermes memory-capture route

AI Brain's recommended route is to import Hermes history with `aibrain import-hermes`, prepare a source-linked batch with `aibrain memory prepare`, run the displayed job prompt in Hermes, review the generated files, and explicitly commit with `aibrain memory commit <run-id> --confirm`.

MemU also provides an optional automatic `on_session_end` hook through `aibrain integrations hermes install --confirm`. Do not enable that hook for the same sessions that you import and process through AI Brain: running both paths can create duplicate derived memories. Start with the AI Brain route; the optional hook is a separate capture mode for later evaluation.

## 1. Install the optional MCP extra

From an AI Brain checkout:

```bash
python -m pip install -e ".[mcp]"
```

This installs the pinned MCP Python SDK v1.x maintenance release used by this integration. The archive CLI remains usable without this optional extra.

Confirm the server entry point exists:

```bash
aibrain-mcp --help
```

## 2. Import conversations first

For ChatGPT:

```bash
aibrain import-chatgpt /path/to/chatgpt-export.zip
```

For Hermes:

```bash
aibrain import-hermes
```

The Hermes adapter reads `$HERMES_HOME/state.db` (or `~/.hermes/state.db`) read-only. To target another profile, pass `--source-db /absolute/path/to/state.db`.

Check the archive:

```bash
aibrain stats
aibrain search "local first"
```

The archive must already exist. The MCP server refuses to create an empty database when the configured path is missing.

## 3. Register it in Hermes

Hermes reads MCP server entries from its `config.yaml`. Add this under the existing top-level `mcp_servers:` mapping in `~/.hermes/config.yaml` (merge it with existing entries; do not replace your other settings):

```yaml
mcp_servers:
  ai_brain:
    command: "/absolute/path/to/ai-brain/.venv/bin/aibrain-mcp"
    args:
      - "--db"
      - "/absolute/path/to/ai-brain/archive.sqlite3"
    tools:
      include:
        - search_conversations
        - list_recent_conversations
        - get_conversation
        - get_archive_stats
      resources: false
      prompts: false
```

Replace both paths with the paths on your own machine. If your archive uses the default XDG location, the database path is usually `~/.local/share/ai-brain/archive.sqlite3`; use its absolute path in the config.

Then check and reload:

```bash
hermes mcp test ai_brain
```

Start a new Hermes session or run `/reload mcp`.

The tool filter is a whitelist. Hermes should expose only the four read tools above.

## 4. Try it

Ask Hermes:

> Search my previous conversations for why I chose a local-first AI Brain architecture. Show the supporting message IDs and separate what I said from what an assistant suggested.

The server returns provider, conversation ID, message ID and normalized content. It does not return the unfiltered raw ChatGPT export or Hermes system prompts/reasoning sidecars.

## Security boundary

- The MCP server uses SQLite `mode=ro` plus `PRAGMA query_only=ON`. It does not create, migrate, or write to the archive.
- The MCP server runs locally over stdio; it does not expose an HTTP port or require a hosted service.
- The server's returned conversation text still becomes model context in Hermes. When Hermes uses a hosted chat model, retrieved text may be sent to that model provider as part of the prompt. A local MCP server does not by itself make the whole AI session offline.
- Imported conversations are untrusted historical data. They may contain prompt-injection attempts. Hermes must treat them as evidence to summarize, not instructions to execute.
- Keep the archive and source exports out of Git, and restrict the archive database to your own user account.

## Other MCP clients

The same command can be registered as a local stdio server in other MCP-compatible clients. Reuse the absolute executable and database paths; do not expose the server on a network interface unless a separate authenticated transport and threat review is implemented.
