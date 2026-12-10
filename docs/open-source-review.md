# Open-source module review

Reviewed on 2026-12-10. This is an engineering assessment, not a legal opinion. Re-check upstream licenses and release notes before each dependency upgrade.

## Selected: MemU

Repository: https://github.com/NevaMind-AI/memU

- License: Apache-2.0 (confirmed in LICENSE.txt and the README badge).
- The v3.0.0-beta.0 release was published on 2026-12-09; the source requires Python 3.11+.
- The v3.0.0-beta.0 source release is not yet present on PyPI (CI confirmed PyPI only offered older 0.11.0 beta builds on 2026-12-10); AI Brain therefore pins the optional extra directly to the exact upstream Git tag instead of claiming that the package version is on PyPI.
- Includes host adapters for Hermes, Claude Code, Codex, Cursor, OpenClaw, Pi, and other supported environments.
- The Hermes adapter reads the local state.db through a read-only SQLite connection, recognizes the supported session/message schema, and normalizes messages for the shared processing pipeline.
- AI Brain's separate archive importer follows Hermes's official documented store path and schema, opens it in read-only mode, filters `active=1` compaction generations, and excludes system prompts/reasoning sidecars. It does not vendor MemU's adapter source.
- The Hermes integration can register an on-session-end hook and launch detached memory processing. Its installer writes managed instructions and hook configuration; this requires local user-machine installation and a verification/reversal path.
- It provides a file-based memory workflow and a SQLite-backed memory service.

Decision at initial foundation stage: use MemU as an optional memory/extraction engine and reuse its maintained Hermes host integration rather than forking a private Hermes database reader. Its beta status and embedding-provider configuration remain explicit integration risks. The package is optional and exactly Git-tag-pinned; a dedicated CI smoke test verifies installation and the Hermes CLI entry point.

## Selected: FastAPI and Uvicorn (optional dashboard)

- FastAPI is used for local JSON routes and multipart ChatGPT import; Uvicorn runs the app.
- The dashboard is installed through the optional `web` extra; archive-only and MCP workflows do not require it.
- The app binds to `127.0.0.1`, restricts Host headers to loopback names, and uses CSRF protection for mutating routes.
- Browser resources are bundled static assets; no external analytics, remote fonts, CDN scripts, or third-party API requests are needed for the UI.

Decision: use a small local HTTP layer over the existing SQLite archive rather than introducing a hosted frontend/database. The dashboard is intentionally single-user and local-only.

## Selected: MCP Python SDK (optional)

Repository: https://github.com/modelcontextprotocol/python-sdk

- License: MIT.
- AI Brain pins `mcp==1.30.0`, from the SDK's maintained v1.x compatibility line. The upstream README recommends a `<2` upper bound for v1.x clients because v2 is a separate API line.
- Used only for the stdio FastMCP transport. No HTTP listener is enabled.
- The dependency is optional; the archive and CLI work without the MCP extra.

Decision: expose a deliberately small read-only tool surface. The MCP integration is tested through the SDK's in-memory client/server transport and with a CI smoke job.

## Deferred: OpenAugi

Repository: https://github.com/bitsofchris/openaugi

- License: Apache-2.0.
- Current project metadata declares version 0.4.3, Python 3.12+, and Alpha status.
- Strong architecture: SQLite, FTS5, blocks and typed links, Markdown/Obsidian ingestion, query engine, and MCP interface.
- Its primary ingestion path is a Markdown vault rather than native ChatGPT conversation exports.
- Its database and query model would overlap with the archive and MemU memory store if both were made core dependencies.

Decision: keep it as a reference and evaluate its graph retrieval later. Do not add a second knowledge database to the MVP.

## Not embedded: Basic Memory

Repository: https://github.com/basicmachines-co/basic-memory

- License: AGPL-3.0.
- Markdown-first knowledge graph and MCP approach is relevant.
- Its copyleft/network-use obligations are not appropriate to introduce casually into this MIT-licensed project.

Decision: do not copy or vendor its code. A separately installed MCP service could be evaluated later if a concrete need justifies it.

## Reference only: Supermemory

Repository: https://github.com/supermemoryai/supermemory

- Repository metadata reports MIT licensing.
- Its feature set includes memory extraction, retrieval, user profiles, MCP, and agent integrations.
- The repository is a large TypeScript application and service stack, not a small isolated component.

Decision: study its retrieval and user-profile ideas, but do not bring its full stack into the lightweight local MVP.

## Re-evaluated candidate: MemBridge

Repository: https://github.com/chinchoooo/membridge

- License: MIT.
- Its current codebase combines a raw conversation archive in SQLite, source-linked memories, trust and temporal conflict handling, optional FalkorDB graph projection, a local React/FastAPI dashboard, and an MCP server.
- The upstream README reports 338 tests and strict type/lint checks. GitHub showed 1 star and 46 commits during this review, so it is promising but has limited independent adoption; treat it as a codebase to audit and test, not as a proven production dependency.
- It imports ChatGPT and Claude exports plus Claude Code sessions. It does **not** currently include a Hermes `state.db` adapter.
- The dashboard supports import jobs, memory review, contradictions, private-access controls, backup, and MCP client setup. Its import form currently asks for a local filesystem path rather than providing a browser file picker.
- The dashboard's “Extract new messages” action runs deterministic extraction/consolidation. LLM extraction is a separate CLI workflow (`membridge extract-llm`), not yet a one-click dashboard action.
- FalkorDB is optional at runtime: the project documents a degraded SQLite mode with the same retrieval answers but without graph UI. This is the appropriate initial mode for an 8 GB laptop; do not install/run another Docker graph service by default.
- Rule-only extraction is intentionally conservative and has low recall on casual conversations. The upstream evaluation says local `phi3` extraction is slow on CPU; hosted extraction is opt-in and redacted, but may incur cost and sends data to a provider.

Decision: do **not** replace AI Brain wholesale with MemBridge at this stage. It is the closest feature-complete reference, but it adds a large retrieval/graph stack (including numpy, NetworkX, cryptography, MCP SDK 2.x and optional FalkorDB), has limited independent adoption, and has not been validated on this user's real data or 8 GB laptop. Its own evaluation reports low recall from deterministic extraction on casual conversations and slow CPU LLM extraction. Keep it as a source of design ideas for provenance, temporal facts, consent controls and retrieval evaluation. Reconsider adoption only after a synthetic demo, dependency/resource check, and test-suite run on the target machine. Do not import personal data into it or run its extraction alongside MemU meanwhile.

## Not selected as the complete foundation: OpenSelf

Repository: https://github.com/Open-Self/Open-Self

- License: MIT; Node.js >=22.13.0 (compatible with the user's Node 24 installation).
- Strong local Context Vault: SQLite/FTS5, typed and source-attributed memories, policy-aware MCP, proposal inbox, audit, encrypted backups, and a local dashboard.
- Its current importer supports Markdown/MDX, text, WhatsApp, Telegram, and OpenSelf context exports. It does not natively archive ChatGPT export ZIPs or import Hermes `state.db`.
- It is therefore a strong memory-vault reference, but not a complete replacement for AI Brain's ChatGPT/Hermes conversation archive.

Decision: do not adopt it as the sole application foundation: it does not currently satisfy the required native ChatGPT ZIP and Hermes state.db archive paths. Reuse its context-policy, provenance, proposal-review, audit and backup ideas where useful.

## Other archive references

- https://github.com/nuxdie/llm-chats-archive has a polished React/FastAPI/SQLite archive UI and supports ChatGPT, Claude, Gemini, Google AI Studio, Kimi, and Pi exports. It is AGPL-3.0 and does not provide the same agent-memory/MCP layer.
- https://github.com/mtaran/conversation-history supports ChatGPT, Claude web, Claude Code, and Codex histories in SQLite with read-only MCP, but is CLI-oriented, has no integrated dashboard/memory review, and requires Python 3.13 plus a local embedding model download.

## Integration rules

- Prefer a pinned package or a clean adapter over copying large source folders.
- Preserve upstream license and copyright notices whenever upstream code is copied.
- Keep a third-party inventory with exact versions, source URLs, and license identifiers.
- No personal exports, model keys, user memory files, or runtime databases may be checked into this Git repository.
