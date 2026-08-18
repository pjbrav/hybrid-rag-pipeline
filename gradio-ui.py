"""Gradio UI for Hybrid RAG v22: ZIP ingestion and persisted credit status."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Iterable

import gradio as gr

from v22 import ComparisonEngine, DatabaseManager, DocumentProcessor


db = DatabaseManager()
processor = DocumentProcessor(db)

PROVIDER_ENV = {
    "claude": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


def _set_api_key(provider: str, api_key: str) -> tuple[str, str | None]:
    """Temporarily use a UI key without writing secrets to .env or the database."""
    env_var = PROVIDER_ENV[provider]
    old = os.environ.get(env_var)
    if api_key.strip():
        os.environ[env_var] = api_key.strip()
    return env_var, old


def _restore_api_key(env_var: str, old_value: str | None) -> None:
    if old_value is None:
        os.environ.pop(env_var, None)
    else:
        os.environ[env_var] = old_value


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
    summary = processor.process_uploads(paths)
    status = summary.as_markdown() + f"\n\nCorpus: **{len(processor.chunk_texts):,} chunks**."
    return status, _credit_markdown()


def validate_key(provider: str, api_key: str) -> tuple[str, str]:
    if not api_key.strip():
        return "Enter an API key to validate it.", _credit_markdown()
    env_var, old = _set_api_key(provider, api_key)
    try:
        engine = ComparisonEngine(processor, db, provider=provider)
        if not engine.provider_configs:
            return f"**{provider.title()} is unavailable.** Check the key and installed provider package.", _credit_markdown()
        answer = engine._generate_answer("Reply with exactly: OK", "", "connection test")
        info = engine.last_generation_info
        if info.get("provider"):
            return f"**Connected through {info['provider'].title()}.** This validation used {info.get('input_tokens', 0):,} input and {info.get('output_tokens', 0):,} output tokens.", _credit_markdown()
        return f"**Validation did not reach a provider.** {info.get('notice', answer[:180])}", _credit_markdown()
    except Exception as exc:
        return f"**Validation error:** `{exc}`", _credit_markdown()
    finally:
        _restore_api_key(env_var, old)


def ask_question(question: str, provider: str, api_key: str) -> tuple[str, str, str, str, str]:
    if not question.strip():
        return "", "", "", "Enter a question.", _credit_markdown()
    env_var, old = _set_api_key(provider, api_key)
    try:
        engine = ComparisonEngine(processor, db, provider=provider)
        results = engine.compare(question.strip())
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
    finally:
        _restore_api_key(env_var, old)


with gr.Blocks(title="Hybrid RAG v22") as demo:
    gr.Markdown("# Hybrid RAG v22\nProduction-ready Hybrid RAG with ZIP ingestion, persisted usage monitoring, and SQLite/PostgreSQL support.")
    with gr.Row():
        with gr.Column(scale=1):
            provider = gr.Dropdown(["claude", "gemini", "openai"], value="claude", label="Preferred provider")
            api_key = gr.Textbox(label="API key (used only for this browser session)", type="password", placeholder="Optional if the key is already in .env")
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

    validate_button.click(validate_key, [provider, api_key], [validation_output, credit_output])
    refresh_button.click(refresh_credits, outputs=[credit_output])
    ask_button.click(ask_question, [question, provider, api_key], [comparison_output, answer_output, source_output, generation_output, credit_output])
    upload_button.click(upload_files, [file_input], [upload_output, credit_output])


if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860, theme=gr.themes.Soft())
