# AI Brain

A local-first Personal AI Knowledge Hub that keeps your AI conversations useful beyond a single chat.

AI Brain is designed to collect conversations from AI tools, preserve the original source material, extract reusable knowledge with provenance, and make approved knowledge available to compatible assistants through MCP.

## Product goals

- **One archive:** keep original conversations from supported AI tools.
- **One memory:** make reusable preferences, project context, decisions, solutions, prompts, and skills available across assistants.
- **Source-backed knowledge:** every extracted item links back to the conversation that supports it.
- **Human control:** extracted memories are reviewable, editable, and removable.
- **Local first:** conversation data and the memory database stay on the user's machine by default.
- **Composable:** reuse mature open-source components where their license, maintenance, and architecture fit.

## Current integration direction

- [MemU](https://github.com/NevaMind-AI/memU) — candidate memory engine and host adapters, including Hermes session processing. Apache-2.0.
- ChatGPT export importer — an AI Brain adapter that preserves imported source conversations before memory extraction.
- Hermes — use the supported local session database integration; never write to or modify Hermes's database.
- [MemU](https://github.com/NevaMind-AI/memU) — optional, pinned memory engine with a maintained Hermes integration. Install the pinned upstream source extra with `python -m pip install -e ".[memory]"` (requires Git).
- MCP — expose approved knowledge and searchable conversation context to other compatible AI clients.

See the architecture, open-source review, and roadmap in the docs directory.

## Privacy and safety

**Do not put personal conversation exports, databases, API keys, tokens, or private memory files in this Git repository.** Runtime data belongs in a local data directory excluded from version control.

The initial repository is only application code and documentation. No conversation data is included.

## Status

Early project foundation. Integrations are being evaluated and will be added incrementally with tests. No integration is considered complete until import idempotency, provenance, read-only access, and recovery behavior are verified.

## License

AI Brain's original code is intended to use the MIT License. Third-party components retain their own licenses and notices. See the open-source review.
