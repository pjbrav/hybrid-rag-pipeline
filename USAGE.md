USAGE

One-line local Python Run command: # Local Python(for powershell)
git clone https://github.com/pjbrav/hybrid-rag-pipeline.git; cd hybrid-rag-pipeline; python -m venv venv; .\venv\Scripts\Activate; pip install -r requirements.txt; copy .env.template .env; python gradio-ui.py

HOW TO OPEN VIA GITHUB DIRECTLY(NO DOCKER)(DOCKER ISN'T WORKING AS OF 16th August 2026)
# 1. Clone the repository
git clone https://github.com/pjbrav/hybrid-rag-pipeline.git
cd hybrid-rag-pipeline

# 2. Create and activate a virtual environment
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Mac/Linux:
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create .env file from template
copy .env.template .env   # Windows
# cp .env.template .env   # Mac/Linux

# 5. Edit .env with your API keys (use any text editor)
# Open .env and fill in your keys (Claude, OpenAI, or Gemini)
# Notepad .env   (Windows)
# nano .env      (Mac/Linux)

# 6. Run the app
python gradio-ui.py

# 7. Open http://localhost:7860 in your browser


Day-to-day operation of Hybrid RAG v22: uploading papers (including ZIPs), reading the credit display, resetting a provider's balance, and switching database backends when you already have data in one of them.

1. Starting the app
bash
source .venv/bin/activate        # if you installed with git + pip
python gradio-ui.py

or, via Docker:

bash
docker run --rm -p 7860:7860 --env-file .env -v rag-data:/app/uploads hybrid-rag-v22

Open http://localhost:7860. The console/log output on startup tells you which database backend is active (SQLite or PostgreSQL + pgvector) and whether pgvector's native index was created — check this first if search results seem off after a config change.

2. Uploading papers
Single files

Use the file upload control and pick one or more .pdf, .txt, .md, .py, .js, or .ipynb files directly. Each is classified into a domain partition automatically as it's ingested.

ZIP archives

Upload a .zip the same way — it's detected by extension and handled differently from a single document:

The archive is extracted into uploads/<archive-name>_<hash>/, so re-uploading the same archive later doesn't collide with the first extraction.
Every member is checked against the supported extension list (.pdf .txt .md .py .js .ipynb) — anything else (.exe, .jpg, .docx, ...) is skipped automatically, not ingested and not an error.
Any member larger than MAX_ZIP_MEMBER_BYTES (default 25 MB) is skipped with the same "skipped" reporting, not a failure.
Archives with more members than MAX_ZIP_FILES (default 250) are rejected outright with an explanation, before extraction proceeds.
Path traversal inside the archive (e.g. a member trying to write outside its extraction folder) is rejected per-member.

After ingestion you get a summary like:

Ingestion complete: 12 file(s) indexed.
Partitions: transformer_2017: 7, resnet_2016: 5
Duplicates ignored: bert.pdf (same as attention_is_all_you_need.pdf)
Unsupported/skipped: notes.docx (unsupported .docx), diagram.png (unsupported .png)

Duplicate detection is by file content hash, not filename — re-uploading an identical file (even renamed, even repackaged into a different ZIP) is recognized and skipped rather than re-indexed.

3. Choosing a provider per question

The UI's provider dropdown selects Claude / Gemini / OpenAI / a configured compatible endpoint for that request. The engine still falls back through the remaining configured providers automatically if your chosen one fails, is unavailable, or is out of credits — you don't need to manually retry with a different provider.

The API key field in the UI is a per-request override: typing a key there uses it for that call only and restores whatever was in the environment immediately afterward. It is never persisted to .env, the database, or disk.

4. Reading the credit display

For each provider with a configured opening balance, the UI shows:

Remaining balance in USD
Remaining balance in tokens (input + output combined)

Both are computed as opening_balance − sum(usage table entries for that provider), so the figure is accurate immediately after every call and survives an app restart.

A provider with no _CREDITS_USD / _CREDITS_TOKENS set in .env shows as unlimited — it still logs usage (so you can review spend later) but never blocks a call for insufficient credit.

When a provider's credits run out:

Further calls to that provider are skipped before any API request is made (you are not charged for a call that gets refused).
The engine automatically tries the next configured provider in the fallback order.
If no provider has remaining credit, you get a local extract from the retrieved context instead of a generated answer, with a message indicating this is why.
5. Resetting a provider's balance for a new period

The opening balance is only written to the credit_accounts table once per provider — changing CLAUDE_CREDITS_USD in .env after that point has no effect on the stored balance, by design (otherwise every restart would silently top up your credits). To start a new period with a fresh balance:

SQLite:

bash
sqlite3 hybrid_rag_v22.db "DELETE FROM credit_accounts WHERE provider = 'claude'; DELETE FROM usage WHERE provider = 'claude';"

PostgreSQL:

bash
psql "$DATABASE_URL" -c "DELETE FROM credit_accounts WHERE provider = 'claude'; DELETE FROM usage WHERE provider = 'claude';"

Then restart the app (or start a new Gradio session) with the new CLAUDE_CREDITS_USD / CLAUDE_CREDITS_TOKENS values in .env — the next read will re-seed credit_accounts from those values. Substitute openai or gemini for a different provider. Deleting usage rows for that provider is optional but recommended if you want spend history to reflect only the new period.

6. Switching database backends when you already have data

Switching DATABASE_URL on or off (see the README's Choosing SQLite vs. PostgreSQL section for the exact commands) does not migrate existing documents, chunks, comparisons, or usage history between backends — each store is independent. If you've been running on SQLite and want to move to PostgreSQL without re-uploading every paper:

Start the app with DATABASE_URL set to your PostgreSQL instance (this creates the empty schema there).
Re-upload your existing papers (or re-point them from uploads/ — the files themselves aren't deleted by switching backends, only the SQLite database's index of them stops being read).
Credit and usage history does not carry over automatically; if you want continuity, re-run the reset commands in section 5 against the new backend with the same opening-balance environment variables, and treat any usage already recorded in SQLite as a separate historical record.

There is no built-in migration command in v22 — this is a manual re-ingestion step, not a data copy.

7. Checking which backend and pgvector status are active

On startup, v22.py prints (and the Gradio process log shows) one of:

PostgreSQL + pgvector active, HNSW index created
pgvector unavailable; storing embeddings as JSON: <reason>
SQLite active

If you expected pgvector's native vector search and instead see the JSON fallback message, your database role likely lacks CREATE EXTENSION privileges — ask your database administrator to run CREATE EXTENSION vector; once as a superuser, then restart the app so it can create the HNSW index.
