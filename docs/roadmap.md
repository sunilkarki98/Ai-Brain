# Roadmap

## Milestone 1 — Conversation archive

- [x] Initialize the repository and record the module-selection decisions.
- [x] Add a provider-neutral conversation model.
- [x] Add ChatGPT export ZIP and conversations.json parsing.
- [x] Preserve raw source versions in local SQLite.
- [x] Add idempotent import and FTS5 search.
- [ ] Run the automated test suite on a clean Ubuntu/Python 3.11+ environment.
- [ ] Validate against a real, user-provided ChatGPT export without committing it.

Acceptance: repeated import does not duplicate content; changed exports preserve previous raw versions; original conversation metadata and message-tree references remain recoverable.

## Milestone 2 — Shared memory

- [ ] Verify the MemU beta package in a clean virtual environment.
- [ ] Use MemU's maintained Hermes adapter and keep its source database read-only.
- [ ] Configure memory/embedding provider explicitly; no hidden cloud calls.
- [ ] Import selected ChatGPT conversations into the same memory workflow.
- [ ] Add source references and a human review step before memories become trusted.

Acceptance: extracted memory records identify their supporting provider, conversation, and message; user edits and rejection are respected on later runs.

## Milestone 3 — Personal AI interface

- [ ] Add a small local dashboard for archive browsing, search, memory review, and source inspection.
- [ ] Add local configuration and provider status screens.
- [ ] Add read-only MCP tools for approved memories and source-backed conversation search.
- [ ] Test connections with Hermes and at least one other MCP client.

Acceptance: the user can search old work and an MCP-compatible agent can retrieve approved context without sending the entire archive into every prompt.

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
