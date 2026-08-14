# Hybrid RAG v22

Hybrid RAG v22 is a five-domain research-paper RAG application. It retains TF-IDF, entity-graph retrieval, embeddings, cross-encoder reranking, reciprocal-rank fusion, a cheap-first router, cross-domain allocation, and Claude/Gemini/OpenAI fallback. v22 adds safe ZIP ingestion, persisted provider usage/credits, and an optional PostgreSQL + pgvector backend.

## Quick start: SQLite

1. Create and activate a virtual environment.
2. Install dependencies: `pip install -r requirements.txt`.
3. Copy `.env.template` to `.env` and add at least one provider API key.
4. Start the app: `python gradio-ui.py`.
5. Open `http://localhost:7860`.

SQLite is used automatically when `DATABASE_URL` is empty. Its database is `hybrid_rag_v22.db` by default. The `uploads/` directory retains safely extracted ZIP members so their document provenance remains valid after ingestion.

## PostgreSQL + pgvector

Set `DATABASE_URL` to a PostgreSQL connection string before starting the app:

```text
DATABASE_URL=postgresql://rag_user:strong-password@db-host:5432/hybrid_rag
```

The application creates its own tables and attempts `CREATE EXTENSION vector`. When your database account can create extensions, chunk embeddings are stored in a pgvector column and an HNSW index is created. If your managed database does not allow that extension, PostgreSQL remains usable and embeddings are stored as JSON; ask the database administrator to enable `vector` to activate pgvector indexing.

For production, use a managed PostgreSQL service with pgvector enabled, a dedicated least-privilege database user, persistent storage, and a private `DATABASE_URL` injected through your deployment secrets. The application itself does not add authentication or multi-user accounts.

## Providers and fallback

The UI lets you choose the first provider. The engine then follows this fallback order when configured: Claude, Gemini, OpenAI, then an OpenAI-compatible endpoint. A provider without a key, an unavailable SDK, a failed request, or insufficient configured credits is skipped. If all providers are unavailable, the system returns a labelled local extract from retrieved context instead of issuing an API call.

Environment variables:

- Claude: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`
- OpenAI: `OPENAI_API_KEY`, `OPENAI_MODEL`
- Gemini: `GEMINI_API_KEY`, `GEMINI_MODEL`
- Compatible provider: `COMPATIBLE_API_KEY`, `COMPATIBLE_MODEL`, `COMPATIBLE_BASE_URL`

The UI key field changes a key only for the current request; it never writes a secret to `.env` or the database.

## Credit accounting

Set an initial provider balance in `.env`:

```text
CLAUDE_CREDITS_USD=5.67
CLAUDE_CREDITS_TOKENS=1234567
CLAUDE_INPUT_PRICE=0.80
CLAUDE_OUTPUT_PRICE=2.40
```

Prices are USD per million input/output tokens. On first start with a provider's balance configured, v22 persists that starting balance in `credit_accounts`; every successful call is recorded in `usage` with provider-reported token counts and its exact configured cost. Remaining credits therefore remain accurate after restarting the app, even if environment variables are not reloaded. If either credit limit cannot cover an estimated call, the provider is not called.

Leave both balance variables blank to record usage without enforcing a hard limit. Set both to `0` to intentionally block that provider. To start a new period with different opening credits, follow the reset instructions in [USAGE.md](USAGE.md).

## Docker

```bash
docker build -t hybrid-rag-v22 .
docker run --rm -p 7860:7860 --env-file .env -v rag-data:/app/uploads hybrid-rag-v22
```

For SQLite persistence, also mount the application data directory or set `SQLITE_DATABASE_PATH` to a mounted location. PostgreSQL deployments only need durable storage for `uploads/` if you want the extracted source files preserved.


## 🗄️ Database

This system uses SQLite by default (or optional PostgreSQL). The database is **not included** in the repository because it's regenerated from your uploaded papers. On first run, the system creates an empty database. You can upload your own papers through the Gradio UI.

If you want to pre‑seed the database, you can place papers in the `uploads/` folder (ignored by Git) and the system will ingest them automatically.
