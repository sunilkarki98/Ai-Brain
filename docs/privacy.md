# Privacy and data handling

AI Brain is designed for one person's private archive.

## Rules

- Keep source exports, archive databases, extracted memories, and backups on the local machine by default.
- Never commit conversation exports, SQLite databases, secrets, access tokens, or generated memory files.
- Read provider-owned session databases in read-only mode only.
- Make external model, embedding, sync, and telemetry behavior visible and opt-in.
- Keep a source reference on every extracted memory.
- Provide an explicit way to inspect, correct, reject, and delete derived memories.
- Do not treat an LLM summary as evidence that the underlying claim is true.

## Current limitations

The first ChatGPT integration reads a user-downloaded export. An optional browser extension is a future task and must clearly explain what it captures and where it sends data.

The Hermes integration is based on MemU's supported host adapter. Installing its hook changes local Hermes configuration and instructions; it must be inspectable and removable. The adapter must not write to Hermes's state database.

## Local memory preparation

- The archive is stored at the configured AI Brain SQLite path (default: `~/.local/share/ai-brain/archive.sqlite3`).
- Temporary MemU input JSON files are created in a private temporary directory under the AI Brain data directory and removed after preparation.
- MemU's generated transcripts and job files remain under `~/.memu/developer/runs/<run-id>/` until MemU commit/discard.
- An identifier-only provenance manifest is retained under `<AI Brain data directory>/memu-runs/<run-id>/sources.json`.
- Memory preparation is rejected when MemU is configured for cloud mode. Its local embedding provider still needs to be configured and may contact an external embedding service depending on provider settings; choose a local provider for fully local embedding.
- Running the printed job prompt in Hermes may use whichever LLM provider Hermes is configured to use. No agent is launched automatically by AI Brain.

## Git hygiene

The repository contains application code and documentation only. Before publishing a commit, inspect staged files and confirm no local runtime data is included.
