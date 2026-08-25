"""Gradio UI for Hybrid RAG v22 – stripped‑down single‑pipeline version."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Iterable

import gradio as gr

from v22 import ComparisonEngine, DatabaseManager, DocumentProcessor


db = DatabaseManager()
processor = DocumentProcessor(db)

# --- Shared, cached engine -------------------------------------------------
_engine: ComparisonEngine | None = None
_engine_lock = threading.Lock()
_corpus_lock = threading.Lock()


def _get_engine() -> ComparisonEngine:
    global _engine
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is None:
            _engine = ComparisonEngine(processor, db, provider="auto")
    return _engine


def _invalidate_engine() -> None:
    global _engine
    with _engine_lock:
        _engine = None


def _file_paths(files: Iterable[Any] | None) -> list[str]:
    if not files:
        return []
    return [str(getattr(item, "name", item)) for item in files]


def upload_files(files: Iterable[Any] | None) -> str:
    paths = _file_paths(files)
    if not paths:
        return "No files selected."
    with _corpus_lock:
        summary = processor.process_uploads(paths)
        _invalidate_engine()
    return summary.as_markdown() + f"\n\nCorpus: **{len(processor.chunk_texts):,} chunks**."


def validate_key(provider: str, api_key: str) -> str:
    try:
        engine = _get_engine()
        answer, info = engine.test_provider_connection(provider, api_key=(api_key.strip() or None))
        if info.get("provider"):
            return f"**Connected through {info['provider'].title()}.** This validation used {info.get('input_tokens', 0):,} input and {info.get('output_tokens', 0):,} output tokens."
        return f"**Validation did not reach a provider.** {info.get('notice', answer[:180])}"
    except Exception as exc:
        return f"**Validation error:** `{exc}`"


def ask_question(question: str, provider: str, api_key: str) -> tuple[str, str, str, str]:
    if not question.strip():
        return "", "", "", "Enter a question."
    try:
        engine = _get_engine()
        result = engine.compare_single(
            question.strip(),
            method="hybrid_rag",
            provider=provider,
            api_key=(api_key.strip() or None)
        )

        # Table: Method, Latency, Tokens, Chunks, Relevance
        headers = ["Method", "Latency", "Tokens", "Chunks", "Relevance"]
        row = [
            "Hybrid RAG",
            f"{result['latency']:.2f}s",
            f"{result['tokens_used']:,}",
            result["chunks_retrieved"],
            f"{result['relevance_score']:.1f}%",
        ]
        table = "| " + " | ".join(headers) + " |\n| " + " | ".join(["---"] * len(headers)) + " |\n| " + " | ".join(map(str, row)) + " |"

        answer_text = f"### Hybrid RAG\n{result['answer']}"
        source_text = "### Retrieved sources\n" + ("; ".join(result.get("sources", [])) or "No retrieved chunks.")

        gen = result.get("generation", {})
        if gen.get("provider"):
            call_text = f"- **Hybrid:** {gen['provider'].title()} — {gen.get('input_tokens', 0):,} input + {gen.get('output_tokens', 0):,} output tokens; ${gen.get('cost_usd', 0):.6f}."
        else:
            call_text = f"- **Hybrid:** local fallback — {gen.get('notice', '')}"

        return table, answer_text, source_text, call_text

    except Exception as exc:
        return "", "", "", f"**Question failed:** `{exc}`"


# --- UI Layout ------------------------------------------------------------
with gr.Blocks(title="Hybrid RAG v22") as demo:
    gr.Markdown("# Hybrid RAG v22\nSingle‑pipeline Hybrid RAG (fast, no credit display).")

    with gr.Row():
        with gr.Column(scale=1):
            provider = gr.Dropdown(["claude", "gemini", "openai"], value="claude", label="Preferred provider")
            api_key = gr.Textbox(label="API key (used only for this request)", type="password", placeholder="Optional if the key is already in .env")
            validate_button = gr.Button("Validate key")
            validation_output = gr.Markdown()
        with gr.Column(scale=2):
            question = gr.Textbox(label="Question", lines=4, placeholder="Ask about the indexed papers…")
            ask_button = gr.Button("Ask and compare", variant="primary")

    with gr.Row():
        comparison_output = gr.Markdown("### Comparison")
        source_output = gr.Markdown("### Retrieved sources")
    answer_output = gr.Markdown("### Answers")
    generation_output = gr.Markdown("### Generation usage")

    gr.Markdown("## Add papers\nUpload PDFs, TXT, Markdown, Python, JavaScript, Jupyter notebooks, or a ZIP containing any mix of those. Unsupported archive members are ignored and reported.")
    file_input = gr.File(file_count="multiple", file_types=[".pdf", ".txt", ".md", ".py", ".js", ".ipynb", ".zip"], label="Papers or ZIP archive")
    upload_button = gr.Button("Upload and ingest")
    upload_output = gr.Markdown()

    # Event handlers – no credit outputs anymore
    validate_button.click(validate_key, [provider, api_key], validation_output, concurrency_limit=None)
    ask_button.click(ask_question, [question, provider, api_key], [comparison_output, answer_output, source_output, generation_output], concurrency_limit=None)
    upload_button.click(upload_files, [file_input], upload_output, concurrency_limit=None)


if __name__ == "__main__":
    demo.queue(default_concurrency_limit=64).launch(
        server_name="0.0.0.0", server_port=7860, theme=gr.themes.Soft(), max_threads=200
    )