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

The AI Brain Hermes archive importer opens the canonical state.db in read-only mode, filters inactive compaction generations, and never reads system prompts or reasoning sidecars. It does not install a watcher or alter Hermes configuration. Separately, the optional MemU Hermes integration can install an on-session-end hook and managed instructions; that change is explicit and requires a local smoke test and reversibility review.

## Local memory preparation

- The archive is stored at the configured AI Brain SQLite path (default: `~/.local/share/ai-brain/archive.sqlite3`).
- Temporary MemU input JSON files are created in a private temporary directory under the AI Brain data directory and removed after preparation.
- MemU's generated transcripts and job files remain under `~/.memu/developer/runs/<run-id>/` until MemU commit/discard.
- An identifier-only provenance manifest is retained under `<AI Brain data directory>/memu-runs/<run-id>/sources.json`.
- Memory preparation is rejected when MemU is configured for cloud mode or a non-local/in-memory database. Choose a local embedding provider (for example Ollama) for fully local vector generation.
- AI Brain sets `MEMU_TELEMETRY=0` by default for its own MemU subprocess calls. MemU's background Hermes hook is a separate process; disable its persistent telemetry with `[telemetry] enabled = false` in `~/.memu/config.toml`.
- Running the printed job prompt in Hermes may use whichever LLM provider Hermes is configured to use. No agent is launched automatically by AI Brain.

## Avoid duplicate Hermes memory processing

The normal AI Brain workflow imports Hermes session history and then prepares a source-linked MemU memory run. The optional MemU Hermes end-of-session hook is a separate automatic-processing route. Do not enable both for the same sessions; they can create duplicate derived memories. The default recommendation is to use AI Brain's explicit import, source manifest, review, and commit path first.

## MCP access boundary

- The AI Brain MCP server uses stdio and a SQLite read-only connection; it exposes no write, delete, import, approval, or raw-export tools.
- It reads only the normalized searchable message index, which contains non-empty user/assistant text. It does not retrieve tool-call arguments/results, raw export payloads, Hermes system prompts, or reasoning sidecars. Tool payloads remain in the private local archive for future explicit local audit views.
- The server is local, but retrieved conversation text becomes part of the connected assistant's context. When Hermes or another client uses a hosted LLM provider, that provider may receive the text needed to answer. A local MCP server alone does not make a hosted model session offline.
- The Hermes setup guide recommends an explicit allowlist of the four read tools and disables MCP resource/prompt utility wrappers.

## Local dashboard boundary

- The optional dashboard is a local FastAPI process bound to `127.0.0.1`; it does not accept LAN/public binding.
- The browser app uses a same-origin CSRF token, an HttpOnly SameSite cookie, a restrictive Host allowlist, and no CORS policy.
- ChatGPT upload size is capped at 512 MB. The temporary staging file is created with private permissions and removed after import.
- The dashboard can edit only AI Brain-managed staged MemU Markdown files under a validated run workspace. It cannot rewrite original archived conversations.
- Memory commit is blocked until every generated Markdown file has an explicit approve/reject decision. Only approved files enter MemU; rejected files are copied to the private AI Brain rejected folder before removal from the MemU run workspace.
- If a commit is interrupted or its result is ambiguous, the review run is blocked for inspection instead of being automatically retried.
- The dashboard is designed for a trusted local user profile, not multiple users or remote access. Do not tunnel or proxy it to the public internet.

## Git hygiene

The repository contains application code and documentation only. Before publishing a commit, inspect staged files and confirm no local runtime data is included.
