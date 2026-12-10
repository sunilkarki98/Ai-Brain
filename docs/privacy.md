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

## Git hygiene

The repository contains application code and documentation only. Before publishing a commit, inspect staged files and confirm no local runtime data is included.
