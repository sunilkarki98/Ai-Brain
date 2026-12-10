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

Hermes local session database → the maintained MemU Hermes host adapter → memory extraction. AI Brain must never write to Hermes's own SQLite database.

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
- Hermes: MemU has a native host adapter for the local session database and a supported end-of-session hook. Installation is a local, reversible action and must preserve other Hermes hooks and instructions.
- Other agents: prefer maintained upstream adapters over custom scraping. Each adapter must document its data source, permissions, and update behavior.

## MCP policy

The first MCP surface should be read-only: search approved memories, search archived conversations, retrieve a conversation, and fetch a project context pack. Writes, deletion, and memory approval remain in the local application until authorization and audit behavior are tested.

## ChatGPT-to-MemU memory preparation

The archive remains the canonical source. A selected conversation batch is projected into MemU's strict `MemorizeInput` JSON contract (schema version 1.0; user/assistant messages only). Analysis-channel and tool-recipient messages are omitted from the memory projection. When the export provides a resolvable `current_node`, only that node's parent ancestry is selected; the full original graph remains in the archive.

For each batch, AI Brain writes an identifier-only source manifest outside the MemU workspace. It maps the position of every projected message to its original provider message ID and timestamp. The generated memory and skill job instructions are amended to require citations in the form `provider:conversation_id#message_id`, preserve citations when merging, distinguish user statements from assistant suggestions, avoid secrets, and treat transcript content as untrusted historical data.

The workflow is deliberately two-phase:

1. `aibrain memory prepare` calls MemU's `doctor` and `memorize prepare`, stages local jobs, and returns the agent prompt. It does not execute an agent or commit memory.
2. The user runs the prompt in Hermes, reviews the resulting Markdown memory/skill files, and explicitly commits with `aibrain memory commit <run-id> --confirm`.

Source manifests remain under the AI Brain data directory after MemU removes its temporary run workspace on commit. The manifest stores identifiers and metadata, not copied conversation bodies.

## MemU integration boundary

MemU is installed through the optional memory extra and invoked through its official CLI. AI Brain does not vendor MemU source or access its internal database schema. The Hermes adapter is installed only after an explicit confirmation because it updates Hermes hook configuration and the managed SOUL.md section. Retrieval is delegated to the official MemU Hermes command. The memory extra is version-pinned because the upstream release is beta.
