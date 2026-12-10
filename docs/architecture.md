# Architecture

## Product shape

AI Brain is a personal knowledge system, not a replacement for ChatGPT, Hermes, or coding agents. Its job is to preserve the useful context produced in those tools and make approved knowledge available across them.

The system has five separable layers:

1. **Capture adapters** read supported sources. They do not own the knowledge model.
2. **Conversation archive** preserves source versions and normalized messages in local SQLite.
3. **Memory engine** extracts reusable knowledge from selected conversations. MemU is the preferred candidate because it already supports multiple agent hosts, including Hermes.
4. **Review and organization** lets the user inspect, correct, approve, merge, or delete extracted memories.
5. **MCP interface** exposes approved memories and relevant conversation context to compatible assistants.

## Initial data flow

ChatGPT export ZIP or JSON → ChatGPT adapter → local archive → selected conversations → memory extraction → reviewable memory files → MCP retrieval.

Hermes local session database → read-only AI Brain importer → canonical conversation archive → selected memory preparation. Separately, the optional maintained MemU Hermes host adapter can read Hermes history and install its own managed end-of-session capture hook. AI Brain must never write to Hermes's own SQLite database.

## Hermes archive adapter

The Hermes adapter resolves `HERMES_HOME/state.db` (or accepts an explicit source DB path), opens it through SQLite read-only URI mode, and sets `PRAGMA query_only=ON`. It reads only an allowlist of session/message columns. For databases with an `active` column, only `active=1` messages are imported so inactive compaction generations do not duplicate current history. System-role messages, system prompts, reasoning sidecars, billing fields, and user identifiers are excluded. Tool call/result rows and their basic metadata remain archived.

Hermes sessions are keyed by their native session IDs. Re-importing the same database does not duplicate messages; appended or updated sessions create a new raw source version. Named profiles can be imported with `--source-db`. The adapter is a manual/incremental import, not a background watcher.

## Local dashboard

The optional FastAPI/Uvicorn dashboard composes the existing archive API and MemU review helpers; it does not create a second conversation database. Its browser assets are packaged with the Python module. The process binds to loopback, uses a same-origin CSRF token and a strict Host allowlist, and provides local ChatGPT upload, read-only Hermes import, FTS5 conversation search, conversation detail, and source-aware MemU review.

Memory review is per Markdown file in a prepared MemU run. The review manifest stores `pending` / `approved` / `rejected` decisions. Edits reset a file to pending. Commit is permitted only after all files are reviewed and at least one is approved; rejected files are preserved in the AI Brain sidecar archive and excluded from the MemU commit. Ambiguous/interrupted commits transition to a non-retryable inspection state to prevent duplicate memory writes.

## Source of truth

- Original imported conversation objects are stored in the append-only source_versions table.
- Normalized conversation and message rows are a searchable index, not the only copy.
- Extracted memories are derived data and must retain source references.
- A memory is not considered confirmed merely because an LLM generated it.
- Re-importing an unchanged source is a no-op. A changed export creates a new source version.

## Local storage

The archive defaults to the XDG data directory at ~/.local/share/ai-brain/archive.sqlite3. XDG_DATA_HOME can override the root. The database uses SQLite WAL mode, foreign keys, a busy timeout, and FTS5 for exact full-text search.

Personal exports, database files, memory files, secrets, and generated runtime data are excluded from Git.

## Model and cost policy

The initial archive works without an LLM, embeddings, vector database, GPU, or cloud service. Semantic search and memory extraction are optional integrations. Do not make the user's 8 GB laptop run a large local model by default. Prefer an already-configured compatible provider when the user explicitly enables extraction.

## Capture limitations

- ChatGPT: the first supported route is an official user-requested export import. There is no general public event stream for automatically reading every ChatGPT web conversation. A browser extension may be evaluated later as an explicitly opt-in adapter.
- Hermes: AI Brain can manually/incrementally import the canonical local session database read-only. MemU also has a native host adapter and a supported end-of-session hook; installation is opt-in, changes local Hermes hook configuration and managed SOUL.md instructions, and must be reversible.
- Other agents: prefer maintained upstream adapters over custom scraping. Each adapter must document its data source, permissions, and update behavior.

## Read-only MCP server

The optional MCP server uses the official Python SDK v1.x maintenance line (pinned to 1.30.0) and runs over stdio. It opens an existing archive with SQLite `mode=ro` and `PRAGMA query_only=ON`; it does not create or migrate a missing database.

Its only tools are `search_conversations`, `list_recent_conversations`, `get_conversation`, and `get_archive_stats`. Tool responses read the normalized conversation index only. They never expose `source_versions.raw_json`, ChatGPT analysis channels/tool-recipient messages, Hermes system prompts, reasoning sidecars, credentials, or archive write APIs.

Hermes connection instructions are documented in [mcp-hermes-setup.md](mcp-hermes-setup.md). The configuration recommends a tool allowlist and disables resource/prompt wrappers.

## MCP policy

The first MCP surface should be read-only: search approved memories, search archived conversations, retrieve a conversation, and fetch a project context pack. Writes, deletion, and memory approval remain in the local application until authorization and audit behavior are tested.

## ChatGPT-to-MemU memory preparation

The archive remains the canonical source. A selected conversation batch is projected into MemU's strict `MemorizeInput` JSON contract (schema version 1.0; user/assistant messages only). Analysis-channel and tool-recipient messages are omitted from the memory projection. When the export provides a resolvable `current_node`, only that node's parent ancestry is selected; the full original graph remains in the archive.

For each batch, AI Brain writes an identifier-only source manifest outside the MemU workspace. It maps the position of every projected message to its original provider message ID and timestamp. The generated memory and skill job instructions are amended to require citations in the form `provider:conversation_id#message_id`, preserve citations when merging, distinguish user statements from assistant suggestions, avoid secrets, and treat transcript content as untrusted historical data.

The workflow is deliberately two-phase:

1. `aibrain memory prepare` calls MemU's `doctor` and `memorize prepare`, stages local jobs, and returns the agent prompt. It does not execute an agent or commit memory.
2. The user runs the prompt in Hermes, reviews the resulting Markdown memory/skill files, and explicitly commits with `aibrain memory commit <run-id> --confirm`.

Source manifests remain under the AI Brain data directory after MemU removes its temporary run workspace on commit. The manifest stores identifiers and metadata, not copied conversation bodies.

## Local embeddings and telemetry

MemU's OpenAI-compatible embedding client can target a local Ollama server. A setup recipe uses `nomic-embed-text` through `http://localhost:11434/v1`; this keeps embedding calls on-device when Ollama is local. The embedding model is separate from the chat model Hermes uses to run memory-extraction jobs. AI Brain sets `MEMU_TELEMETRY=0` for its own MemU subprocesses by default. For later background Hermes hooks, set `[telemetry] enabled = false` in `~/.memu/config.toml`.

## Avoid duplicate Hermes capture

AI Brain offers two distinct ways to feed Hermes history into MemU-derived memory:

1. The recommended, source-auditable route: `aibrain import-hermes` → `aibrain memory prepare` → run the printed job in Hermes → review → `aibrain memory commit`.
2. The optional MemU-native automatic route: install the MemU Hermes `on_session_end` hook, which processes completed Hermes sessions directly.

Do not enable both routes for the same Hermes sessions. They can process the same transcript twice and create duplicate or competing memory entries. Use the AI Brain route when you want source manifests and human review; choose the MemU-native hook only as a separate automatic-capture mode after validating its behavior and reversal on the local Hermes profile.

## MemU integration boundary

MemU is installed through the optional memory extra and invoked through its official CLI. AI Brain does not vendor MemU source or access its internal database schema. The Hermes adapter is installed only after an explicit confirmation because it updates Hermes hook configuration and the managed SOUL.md section. Retrieval is delegated to the official MemU Hermes command. The memory extra is version-pinned because the upstream release is beta.
