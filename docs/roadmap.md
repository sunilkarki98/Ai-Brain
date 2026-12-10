# Roadmap

## Milestone 1 — Conversation archive

- [x] Initialize the repository and record the module-selection decisions.
- [x] Add a provider-neutral conversation model.
- [x] Add ChatGPT export ZIP and conversations.json parsing.
- [x] Preserve raw source versions in local SQLite.
- [x] Add idempotent import and FTS5 search.
- [x] Add a read-only Hermes state.db importer with active-generation filtering.
- [x] Run the automated test suite on clean GitHub-hosted Ubuntu runners (Python 3.11, 3.12, and 3.13).
- [ ] Validate against a real, user-provided ChatGPT export and Hermes state.db without committing either source file.

Acceptance: repeated import does not duplicate content; changed exports preserve previous raw versions; original conversation metadata and message-tree references remain recoverable.

## Milestone 2 — Shared memory

- [x] Verify installation of the pinned MemU beta Git tag and its Hermes CLI entry point in CI.
- [ ] Perform a user-machine Hermes MemU-hook integration smoke test; keep the source database read-only.
- [x] Add a documented local Ollama embedding configuration and disable telemetry for AI Brain-managed MemU subprocesses.
- [ ] Validate local embedding quality with English and Nepali/Romanized Nepali queries.
- [x] Add a source-aware ChatGPT-to-MemU preparation pipeline.
- [x] Add source-reference requirements and an explicit reviewed-commit command.
- [ ] Validate the end-to-end flow with a real, user-provided export and local MemU configuration.

Acceptance: extracted memory records identify their supporting provider, conversation, and message; user edits and rejection are respected on later runs.

## Milestone 3 — Personal AI interface

- [x] Add a small loopback-only dashboard for archive browsing, search, memory review, and source inspection.
- [x] Add local source/import status and dashboard import actions.
- [x] Add a dashboard action to prepare source-linked memory batches and copy the executor prompt into Hermes.
- [ ] Verify the dashboard on the user's laptop with a real ChatGPT export and Hermes database.
- [x] Add read-only MCP tools for source-backed conversation search and archive inspection.
- [x] Test the MCP server with the official Python SDK's in-memory client/server transport in CI.
- [ ] Connect the local server to the user's Hermes installation and verify a real session.
- [ ] Add approved-memory retrieval to MCP after the memory review workflow has been exercised end-to-end.

Acceptance: the user can import conversations, prepare memory drafts, review/approve them, and search old work from the dashboard without routine terminal commands. An MCP-compatible agent can retrieve approved context without sending the entire archive into every prompt.

## Milestone 4 — Additional capture

- [ ] Add more maintained host adapters through MemU where supported.
- [ ] Evaluate an opt-in ChatGPT browser extension for future sessions.
- [ ] Add incremental sync, duplicate detection, and conflict reporting.
- [ ] Add export and verified backup/restore.

Acceptance: each capture path is documented, reversible, and tested against real format fixtures.

## Explicit non-goals for the MVP

- No paid hosted database.
- No always-on cloud synchronization.
- No default local LLM or GPU requirement.
- No automatic deletion or rewriting of original conversation data.
- No unreviewed memory write that silently becomes a trusted user fact.
