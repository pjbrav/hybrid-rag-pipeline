# Hybrid RAG v22 – Single‑Pipeline Edition

A fast, focused Hybrid RAG system that combines **TF‑IDF** and a **Knowledge Graph** to answer technical questions from uploaded research papers.  
This version runs **only the Hybrid RAG pipeline** (1 API call per question), removes the provider‑credit display, and defaults to a clean, minimal UI.

---

## ✨ Features

- **Hybrid retrieval** – fuses lexical search (TF‑IDF) with an entity‑based knowledge graph (co‑occurrence, concepts) via Reciprocal Rank Fusion (RRF).
- **Single‑pipeline** – answers are generated from one retrieval pass (no extra Standard RAG or Direct AI runs), cutting API costs and latency.
- **Fast on CPU** – the heavy embedding model (`sentence-transformers`) is **optional**; remove it for instant retrieval on CPU.
- **Multi‑format ingestion** – supports `.pdf`, `.txt`, `.md`, `.py`, `.js`, `.ipynb`, and `.zip` archives.
- **Provider‑agnostic** – works with Claude, Gemini, OpenAI, or any OpenAI‑compatible endpoint.
- **Persisted corpus** – SQLite (or PostgreSQL) stores chunks and usage logs across restarts.

---

## 📦 Installation (from GitHub)

Open a terminal (PowerShell on Windows) and run these commands **exactly**:

```powershell
# 1. Clone the repository
git clone https://github.com/pjbrav/hybrid-rag-pipeline.git

# 2. Enter the project folder
cd hybrid-rag-pipeline

# 3. Create a Python virtual environment (requires Python 3.11)
python -m venv .venv

# 4. Activate the virtual environment
.\.venv\Scripts\activate      # Windows
# source .venv/bin/activate   # macOS / Linux

# 5. Install dependencies
pip install -r requirements.txt

# 6. (Optional but recommended for CPU) Remove the heavy embedding model
pip uninstall sentence-transformers

# 7. Set your API key – copy the template and edit it
cp .env.template .env
# Open .env in a text editor and add at least one provider key, e.g.:
# ANTHROPIC_API_KEY=sk-...
# or OPENAI_API_KEY=sk-...
# or GEMINI_API_KEY=...