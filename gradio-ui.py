"""Gradio UI for Hybrid RAG v22: ZIP ingestion and persisted credit status.

Concurrency notes (many simultaneous users):
- One ComparisonEngine (the expensive retrieval index: TF-IDF, entity graph,
  embeddings, cross-encoder) is built once and shared by every user. Building
  it is what takes minutes; it is read-only once built, so sharing it across
  concurrent requests is safe.
- Per-request state -- which provider a user picked, the API key they typed
  -- is NEVER stored on the shared engine. It's passed as explicit arguments
  into engine.compare(...) / engine.test_provider_connection(...) for each
  call, and results are returned values, not attributes. That's what makes
  it safe for many overlapping requests: there's nothing shared to race on.
  (v22.py's ComparisonEngine was refactored the same way, for the same
  reason -- see its class docstring.)
- API keys are passed straight through as function arguments; they are never
  written into os.environ. Mutating os.environ was the old approach and is
  NOT safe with concurrent requests (env vars are process-global, so two
  overlapping requests could clobber each other's key).
- threading.Lock guards building the engine (so 200 simultaneous first
  requests don't all try to build it at once) and guards uploads (so two
  concurrent uploads can't interleave while mutating the shared corpus).
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Iterable

import gradio as gr

from v22 import ComparisonEngine, DatabaseManager, DocumentProcessor


db = DatabaseManager()
processor = DocumentProcessor(db)

# --- Shared, cached engine -------------------------------------------------
# Built once (lazily, on first use) and reused by every user. Only rebuilt
# when the corpus changes (a new upload) via _invalidate_engine().
_engine: ComparisonEngine | None = None
_engine_lock = threading.Lock()
# Guards processor.process_uploads() + the resulting invalidation together,
# so two concurrent uploads can't interleave their writes to the shared
# processor/db state.
_corpus_lock = threading.Lock()


def _get_engine() -> ComparisonEngine:
    """Return the cached engine, building it at most once.

    Double-checked locking: the fast path (engine already built) takes no
    lock at all, so concurrent questions don't serialize on this. Only the
    (rare) build/rebuild path is serialized, so 200 simultaneous requests
    arriving right after startup or right after an upload don't all try to
    build the index at once.

    Building doesn't need a provider or API key -- the index (embeddings,
    TF-IDF, cross-encoder) doesn't depend on which LLM provider will
    eventually be used to generate an answer, so we build with no default
    provider here and pass provider/api_key explicitly at call time instead
    (see ask_question/validate_key below).
    """
    global _engine
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is None:
            _engine = ComparisonEngine(processor, db, provider="auto")
    return _engine


def _invalidate_engine() -> None:
    """Force the next _get_engine() call to rebuild from scratch.

    Call this whenever the underlying corpus changes (i.e. after a
    successful upload) so the embedding index / TF-IDF index / entity graph
    reflect the new documents. This is the only place the expensive rebuild
    should happen -- never on a plain question or key validation.
    """
    global _engine
    with _engine_lock:
        _engine = None


def _credit_markdown() -> str:
    lines = ["### Provider credits", f"Database: **{db.backend_name}**"]
    for status in db.get_all_credit_statuses():
        provider = status["provider"].title()
        if not status["configured"]:
            lines.append(f"- **{provider}:** credit limit not configured (usage is still recorded).")
            continue
        lines.append(
            f"- **{provider}:** **${status['remaining_usd']:.4f}** remaining "
            f"of ${status['initial_usd']:.4f}; **{status['remaining_tokens']:,} tokens** "
            f"remaining of {status['initial_tokens']:,}. "
            f"Used: ${status['used_usd']:.4f} / {status['used_tokens']:,} tokens."
        )
    return "\n".join(lines)


def refresh_credits() -> str:
    return _credit_markdown()


def _file_paths(files: Iterable[Any] | None) -> list[str]:
    if not files:
        return []
    return [str(getattr(item, "name", item)) for item in files]


def upload_files(files: Iterable[Any] | None) -> tuple[str, str]:
    paths = _file_paths(files)
    if not paths:
        return "No files selected.", _credit_markdown()
    with _corpus_lock:
        summary = processor.process_uploads(paths)
        _invalidate_engine()  # corpus changed -- next question/validate rebuilds the index once
    status = summary.as_markdown() + f"\n\nCorpus: **{len(processor.chunk_texts):,} chunks**."
    return status, _credit_markdown()


def validate_key(provider: str, api_key: str) -> tuple[str, str]:
    """Validate a provider/key. A key typed here is used for THIS call only
    (passed straight through, never written to .env, the database, or any
    shared state) -- if left blank, the provider's key is read from the
    environment (.env) instead, exactly as before. See
    v22.available_provider_configs for the exact precedence.
    """
    try:
        engine = _get_engine()
        answer, info = engine.test_provider_connection(provider, api_key=(api_key.strip() or None))
        if info.get("provider"):
            return f"**Connected through {info['provider'].title()}.** This validation used {info.get('input_tokens', 0):,} input and {info.get('output_tokens', 0):,} output tokens.", _credit_markdown()
        return f"**Validation did not reach a provider.** {info.get('notice', answer[:180])}", _credit_markdown()
    except Exception as exc:
        return f"**Validation error:** `{exc}`", _credit_markdown()


def ask_question(question: str, provider: str, api_key: str) -> tuple[str, str, str, str, str]:
    if not question.strip():
        return "", "", "", "Enter a question.", _credit_markdown()
    try:
        engine = _get_engine()
        # provider/api_key are passed straight into compare() and resolved
        # fresh for this call only -- a typed key is used if present,
        # otherwise .env is used as the fallback. Nothing here is written to
        # the shared engine, so concurrent users with different
        # providers/keys never interfere with each other.
        results = engine.compare(question.strip(), provider=provider, api_key=(api_key.strip() or None))
        headers = ["Method", "Latency", "Context", "Chunks", "Chunk relevance", "Answer relevance", "Confidence", "Evidence"]
        rows = []
        for label, key in (("Hybrid RAG", "hybrid_rag"), ("Standard RAG", "standard_rag"), ("Direct AI", "direct_ai")):
            result = results[key]
            rows.append([label, f"{result['latency']:.2f}s", f"{result['tokens_used']:,}", result["chunks_retrieved"], f"{result['relevance_score']:.1f}%", f"{result.get('answer_relevance', 0):.1f}%", f"{result['confidence_score']:.2f}", "Pass" if result["quality_validated"] else "Not validated"])
        table = "| " + " | ".join(headers) + " |\n| " + " | ".join(["---"] * len(headers)) + " |\n" + "\n".join("| " + " | ".join(map(str, row)) + " |" for row in rows)

        answers = "\n\n".join(f"### {label}\n{results[key]['answer']}" for label, key in (("Hybrid RAG", "hybrid_rag"), ("Standard RAG", "standard_rag"), ("Direct AI", "direct_ai")))
        sources = ["### Retrieved sources"]
        calls = ["### Generation usage"]
        for label, key in (("Hybrid RAG", "hybrid_rag"), ("Standard RAG", "standard_rag"), ("Direct AI", "direct_ai")):
            result = results[key]
            sources.append(f"**{label}:** " + ("; ".join(result.get("sources", [])) or "No retrieved chunks."))
            generation = result.get("generation", {})
            if generation.get("provider"):
                calls.append(f"- **{label}:** {generation['provider'].title()} — {generation.get('input_tokens', 0):,} input + {generation.get('output_tokens', 0):,} output tokens; ${generation.get('cost_usd', 0):.6f}.")
            elif generation.get("notice"):
                calls.append(f"- **{label}:** local fallback — {generation['notice']}")
        return table, answers, "\n".join(sources), "\n".join(calls), _credit_markdown()
    except Exception as exc:
        return "", "", "", f"**Question failed:** `{exc}`", _credit_markdown()


with gr.Blocks(title="Hybrid RAG v22") as demo:
    gr.Markdown("# Hybrid RAG v22\nProduction-ready Hybrid RAG with ZIP ingestion, persisted usage monitoring, and SQLite/PostgreSQL support.")
    with gr.Row():
        with gr.Column(scale=1):
            provider = gr.Dropdown(["claude", "gemini", "openai"], value="claude", label="Preferred provider")
            api_key = gr.Textbox(label="API key (used only for this request)", type="password", placeholder="Optional if the key is already in .env")
            validate_button = gr.Button("Validate key")
            validation_output = gr.Markdown()
        with gr.Column(scale=2):
            question = gr.Textbox(label="Question", lines=4, placeholder="Ask about the indexed papers…")
            ask_button = gr.Button("Ask and compare", variant="primary")
            run_status = gr.Markdown()

    with gr.Row():
        credit_output = gr.Markdown(_credit_markdown())
        refresh_button = gr.Button("Refresh credits")

    with gr.Row():
        comparison_output = gr.Markdown("### Comparison")
        source_output = gr.Markdown("### Retrieved sources")
    answer_output = gr.Markdown("### Answers")
    generation_output = gr.Markdown("### Generation usage")

    gr.Markdown("## Add papers\nUpload PDFs, TXT, Markdown, Python, JavaScript, Jupyter notebooks, or a ZIP containing any mix of those. Unsupported archive members are ignored and reported.")
    file_input = gr.File(file_count="multiple", file_types=[".pdf", ".txt", ".md", ".py", ".js", ".ipynb", ".zip"], label="Papers or ZIP archive")
    upload_button = gr.Button("Upload and ingest")
    upload_output = gr.Markdown()

    # concurrency_limit=None lets each of these run on any free worker
    # thread instead of Gradio's per-event default of 1-at-a-time -- needed
    # so many users can validate/ask/upload in parallel. Actual parallelism
    # is bounded by max_threads passed to launch() below.
    validate_button.click(validate_key, [provider, api_key], [validation_output, credit_output], concurrency_limit=None)
    refresh_button.click(refresh_credits, outputs=[credit_output], concurrency_limit=None)
    ask_button.click(ask_question, [question, provider, api_key], [comparison_output, answer_output, source_output, generation_output, credit_output], concurrency_limit=None)
    upload_button.click(upload_files, [file_input], [upload_output, credit_output], concurrency_limit=None)


if __name__ == "__main__":
    # default_concurrency_limit + max_threads: raise Gradio's worker pool so
    # ~200 simultaneous users don't queue behind each other. Tune these to
    # your machine's CPU/RAM -- each in-flight request holds a torch
    # forward pass (query embedding + cross-encoder rerank) plus an LLM API
    # call, so headroom matters more than raw thread count. Start here and
    # watch memory/CPU under real load before raising further.
    #
    # Also see the SQLite note in v22.py's DatabaseManager: the default
    # SQLite backend serializes writes and will become a bottleneck for
    # usage/credit logging at this concurrency. For real 200-concurrent-user
    # deployment, set DATABASE_URL to a PostgreSQL instance (already
    # supported by DatabaseManager) rather than relying on the SQLite
    # default.
    demo.queue(default_concurrency_limit=64).launch(
        server_name="0.0.0.0", server_port=7860, theme=gr.themes.Soft(), max_threads=200
    )
