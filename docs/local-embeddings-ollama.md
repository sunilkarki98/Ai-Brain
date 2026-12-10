# Local embeddings with Ollama

AI Brain's conversation archive and FTS5 keyword search need no model or API key. Semantic retrieval is optional.

MemU's local memory store still needs an embedding provider. Ollama can provide embeddings through its OpenAI-compatible local endpoint, so the embedding model can stay on the device rather than using a paid embedding API. Ollama documents `/v1/embeddings` support and uses a placeholder API key (`ollama`) that its local server ignores.

## 1. Install Ollama and download an embedding-only model

Install Ollama using its official Linux instructions, start the service, then run:

```bash
ollama pull nomic-embed-text
```

The Ollama library currently lists this model at 274 MB and describes it as an embeddings-only text encoder. It does not generate conversational answers. On a CPU-only laptop, indexing can take longer than on a GPU; start with a small test batch.

## 2. Configure MemU to use its local SQLite store and Ollama embeddings

Use the MemU host binary that AI Brain wraps:

```bash
memu-hermes config --local \
  --db "$HOME/.memu/memu.sqlite3" \
  --embed-provider openai \
  --embed-model nomic-embed-text \
  --embed-api-key ollama \
  --embed-base-url http://localhost:11434/v1
```

This selects MemU's OpenAI-compatible transport and points it at Ollama running on the same machine. The database path must be persistent and local. Do not use a PostgreSQL URL, a cloud URL, or `:memory:` with AI Brain's local-only import pipeline.

Check the configuration and the live backend:

```bash
memu-hermes config show
memu-hermes doctor
```

The configured embedding model and provider become part of the memory index. Do not change them after creating memories unless you plan a deliberate full re-index; otherwise new vectors may not be comparable to old ones.

## 3. Turn off MemU telemetry for the Hermes background hook

MemU's upstream template has telemetry enabled by default. Its event code says the events contain counts and operational metadata rather than transcripts or memory contents, but they are still outbound requests.

For this private local setup, open `~/.memu/config.toml` and set the existing telemetry section to:

```toml
[telemetry]
enabled = false
```

Preserve the rest of your config file. AI Brain's own MemU CLI subprocesses also set `MEMU_TELEMETRY=0` by default; the persistent setting above covers later Hermes background hook processes too.

## 4. Important distinction: embeddings are not memory extraction

Ollama `nomic-embed-text` creates vectors for semantic search only. It does not read conversations and decide which facts should become memories.

The AI Brain memory workflow prepares source-linked jobs. You run the printed job prompt in Hermes, and Hermes uses its configured chat model to perform the memory/skill extraction. That chat model may be a hosted provider depending on your Hermes configuration. This is a separate setting from MemU's embedding endpoint.

For a truly offline end-to-end workflow, both the embedding model and Hermes's chat model must run locally. That can be slower on an 8 GB CPU-only laptop; do not download a large chat model without checking available memory and disk space first.

## 5. Test retrieval quality before importing your full history

Start with a few conversations and compare:
- Exact keyword search in AI Brain's SQLite FTS5 archive.
- Semantic retrieval through MemU with English and Nepali/Romanized Nepali queries.
- Whether returned memories preserve the original message source references.

Keep FTS5 available as a reliable fallback. Do not assume an embedding model handles Nepali or mixed-language searches well until it passes your own test queries.

## References

- [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility) — local `/v1/embeddings` support and local client configuration.
- [Ollama nomic-embed-text model](https://ollama.com/library/nomic-embed-text) — model details and download command.
- [MemU](https://github.com/NevaMind-AI/memU) — upstream memory engine and host adapters.
