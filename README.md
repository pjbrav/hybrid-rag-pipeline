Hybrid RAG v22

Hybrid RAG v22 is a multi-domain research-paper RAG application. It combines TF-IDF, an entity/concept knowledge graph, optional sentence-embedding retrieval, a cross-encoder reranker, reciprocal-rank fusion, a cheap-first router, and per-domain allocation for cross-domain questions, with Claude / Gemini / OpenAI / OpenAI-compatible generation and automatic fallback. v22 adds safe ZIP ingestion, persisted per-provider credit and usage tracking, and an optional PostgreSQL + pgvector backend alongside the zero-config SQLite default.

Repo: https://github.com/pjbrav/hybrid-rag-pipeline

Contents
Requirements
Run it with git + pip
Run it with Docker
Choosing SQLite vs. PostgreSQL
Switching commands, quick reference
Configuring providers
Credit / usage accounting
ZIP upload and file support
Data and persistence
Project files
Requirements
Python 3.11 (the Docker image is pinned to python:3.11-slim)
One provider API key (Claude, Gemini, or OpenAI) if you want generated answers — the app still runs and returns local extracts without one
Optional: a PostgreSQL 14+ instance with the vector extension available, if you want the PostgreSQL backend instead of SQLite
Run it with git + pip
bash
git clone https://github.com/pjbrav/hybrid-rag-pipeline.git
cd hybrid-rag-pipeline

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.template .env
# open .env and add at least one provider API key

python gradio-ui.py

Open http://localhost:7860. SQLite is used automatically — there is nothing else to configure for a local run.

Run it with Docker

Build the image and run it, pointing --env-file at your .env:

bash
git clone https://github.com/pjbrav/hybrid-rag-pipeline.git
cd hybrid-rag-pipeline
cp .env.template .env
# edit .env: add a provider key, leave DATABASE_URL blank for SQLite

docker build -t hybrid-rag-v22 .

docker run --rm -p 7860:7860 \
  --env-file .env \
  -v rag-data:/app/uploads \
  hybrid-rag-v22

Open http://localhost:7860.

Notes:

The -v rag-data:/app/uploads volume preserves ZIP-extracted source files across container restarts. It does not by itself preserve the SQLite database file, which the Dockerfile does not place under /app/uploads.
To persist the SQLite database across docker run invocations, either mount a volume at the path SQLITE_DATABASE_PATH resolves to, or point SQLITE_DATABASE_PATH at a path inside a mounted volume, e.g.:
bash
  docker run --rm -p 7860:7860 \
    --env-file .env \
    -e SQLITE_DATABASE_PATH=/app/uploads/hybrid_rag_v22.db \
    -v rag-data:/app/uploads \
    hybrid-rag-v22
If you point DATABASE_URL at PostgreSQL instead (see below), the container needs no database file persistence of its own — the data lives in your PostgreSQL server, and only /app/uploads (extracted ZIP source files) benefits from a mounted volume.
Choosing SQLite vs. PostgreSQL

The DatabaseManager in v22.py picks its backend from a single environment variable, DATABASE_URL:

DATABASE_URL unset or blank → SQLite. The file is hybrid_rag_v22.db in the working directory by default, or wherever SQLITE_DATABASE_PATH points if you set it. Nothing else to install.
DATABASE_URL set → PostgreSQL. The app connects with psycopg2, creates its tables if they don't exist, and attempts CREATE EXTENSION IF NOT EXISTS vector. If your database role is allowed to create extensions, chunk embeddings are stored in a native VECTOR column with an HNSW index for fast similarity search. If it isn't allowed (common on some managed Postgres services), the app does not fail — it logs that pgvector is unavailable and stores embeddings as JSON text instead, so the rest of PostgreSQL support still works; ask your database administrator to grant CREATE EXTENSION if you want pgvector indexing.

There is no separate "mode" flag or CLI switch — the presence of DATABASE_URL is the switch. psycopg2-binary must be installed for the PostgreSQL path to work (it's already in requirements.txt); if DATABASE_URL is set but psycopg2 isn't importable, the app raises a clear error at startup rather than silently falling back to SQLite. This is intentional: a production deployment should never write to a local SQLite file just because a package was missing.

Switching commands, quick reference

Use SQLite (default):

bash
# in .env
SQLITE_DATABASE_PATH=hybrid_rag_v22.db
# DATABASE_URL=            <- leave commented out or blank
bash
python gradio-ui.py

Switch to PostgreSQL:

bash
# in .env
DATABASE_URL=postgresql://rag_user:strong-password@db-host:5432/hybrid_rag
PGVECTOR_DIMENSIONS=384     # optional, matches the default embedding model
bash
python gradio-ui.py

Switch back to SQLite: comment out or delete the DATABASE_URL line in .env (or set it to an empty string) and restart the app. SQLite and PostgreSQL are independent stores — switching back does not merge or copy data from one to the other; each backend keeps its own documents, chunks, comparisons, and usage/credit history.

Same switch, via Docker (no .env edit needed):

bash
# SQLite (default) — omit DATABASE_URL entirely
docker run --rm -p 7860:7860 --env-file .env -v rag-data:/app/uploads hybrid-rag-v22

# PostgreSQL — pass DATABASE_URL as an override on top of --env-file
docker run --rm -p 7860:7860 --env-file .env \
  -e DATABASE_URL=postgresql://rag_user:strong-password@db-host:5432/hybrid_rag \
  -v rag-data:/app/uploads \
  hybrid-rag-v22

Local PostgreSQL for testing, via Docker Compose (not included in the repo — a convenience snippet if you want a disposable local Postgres alongside the app; save as docker-compose.yml in the repo root):

yaml
services:
  db:
    image: pgvector/pgvector:pg16
    restart: unless-stopped
    environment:
      POSTGRES_USER: rag_user
      POSTGRES_PASSWORD: strong-password
      POSTGRES_DB: hybrid_rag
    volumes:
      - pg-data:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  app:
    build: .
    restart: unless-stopped
    depends_on:
      - db
    env_file: .env
    environment:
      DATABASE_URL: postgresql://rag_user:strong-password@db:5432/hybrid_rag
    ports:
      - "7860:7860"
    volumes:
      - rag-uploads:/app/uploads

volumes:
  pg-data:
  rag-uploads:
bash
docker compose up --build

Using the official pgvector/pgvector image means the vector extension is already installable, and the default rag_user role can create it — no manual CREATE EXTENSION step needed.

For a real production deployment, use a managed PostgreSQL service with pgvector enabled, a dedicated least-privilege database user, persistent storage, and a private DATABASE_URL injected through your deployment's secret manager rather than a checked-in .env file. The application itself does not add authentication or multi-user accounts — put it behind whatever access control your environment requires.

Configuring providers

Copy .env.template to .env and fill in the provider(s) you want:

Provider	Key	Model variable	Default model
Claude	ANTHROPIC_API_KEY	ANTHROPIC_MODEL	claude-haiku-4-5-20251001
OpenAI	OPENAI_API_KEY	OPENAI_MODEL	gpt-5.6-luna
Gemini	GEMINI_API_KEY	GEMINI_MODEL	gemini-2.5-flash
OpenAI-compatible	COMPATIBLE_API_KEY + COMPATIBLE_BASE_URL	COMPATIBLE_MODEL	none (all three required)

In the Gradio UI you pick which provider to try first. The engine's "auto" fallback order is Claude → Gemini → OpenAI → the compatible endpoint; a provider with no key, an unavailable SDK, a failed request, or exhausted credits (see below) is skipped automatically. If every provider is unavailable, you still get an answer — a labelled local extract built directly from the retrieved chunks, not an API call.

The UI's own API-key field only overrides the key for that one request; it is never written to .env or the database.

Credit / usage accounting

Set an opening balance per provider in .env:

bash
CLAUDE_CREDITS_USD=5.67
CLAUDE_CREDITS_TOKENS=1234567
CLAUDE_INPUT_PRICE=0.80
CLAUDE_OUTPUT_PRICE=2.40

Prices are USD per 1,000,000 tokens. The first time a provider's opening balance is read, it's written once into the credit_accounts table; every successful generation call is then logged in usage with the provider's reported input/output token counts and its exact cost at the configured price. Remaining balance is therefore accurate across restarts even if you later change the .env values — the opening balance is only read once per provider, not re-applied on every launch.

Leave both _USD and _TOKENS blank for a provider to track usage without enforcing any limit.
Set both to 0 to block that provider outright.
If either limit would be exceeded by an estimated call, that provider is skipped before the API is called (not billed and then refused).

See USAGE.md for how to read the credit display and reset a provider's balance for a new billing period.

ZIP upload and file support

The Gradio UI accepts direct files (.pdf, .txt, .md, .py, .js, .ipynb) and .zip archives. A ZIP is extracted into uploads/ under a content-hashed subfolder, each member is checked against the supported extension list and a max-size limit (MAX_ZIP_MEMBER_BYTES, default 25 MB) before ingestion, and archive path traversal is rejected. Unsupported members (.exe, .jpg, etc.) are skipped, not ingested, and reported back to you in a clear per-file summary — you never need to manually clean a ZIP before uploading it. MAX_ZIP_FILES (default 250) caps how many members a single archive may contain.

Each ingested file is automatically classified into a domain partition using the same _classify_document logic regardless of whether it arrived as a loose file or from inside a ZIP.

Data and persistence

The database is not part of the repository — it's created fresh on first run (SQLite) or expected to already exist as an empty PostgreSQL database (Postgres). To seed the corpus, either upload through the Gradio UI or drop files into uploads/ (git-ignored) before starting the app.

Project files
File	Purpose
v22.py	Retrieval engine, database layer (SQLite/PostgreSQL), ingestion, credit accounting
gradio-ui.py	Web UI: file/ZIP upload, provider + API key selection, Q&A comparison view
requirements.txt	Python dependencies, including psycopg2-binary for PostgreSQL
Dockerfile	Container build (python:3.11-slim, exposes port 7860)
.env.template	All configurable environment variables, documented inline
USAGE.md	How to use ZIP upload and credit monitoring day-to-day

License: MIT.