"""Table optimization agent — improves LaTeX table formatting and presentation."""

from __future__ import annotations

from typing import Optional

from core.latex_parser import Table
from core.llm_router import call_llm

_SYSTEM_PROMPT = (
    "You are an expert academic typesetter specializing in LaTeX tables. "
    "Optimize the given LaTeX table for publication quality.\n\n"
    "Requirements:\n"
    "- Use booktabs package (\\toprule, \\midrule, \\bottomrule) instead of \\hline\n"
    "- Ensure proper column alignment\n"
    "- Add \\small or \\footnotesize if the table is too wide\n"
    "- Use siunitx for number alignment where appropriate\n"
    "- Bold the best results in comparison tables\n"
    "- Ensure the caption is descriptive and placed correctly\n"
    "- PRESERVE the label exactly as-is\n"
    "- Return ONLY the complete table environment LaTeX code, no explanations"
)


def optimize_table(
    table: Table,
    context: str = "",
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """Optimize a LaTeX table for publication quality.

    Args:
        table: parsed Table object
        context: surrounding text for understanding the table's purpose
    """
    prompt = f"Optimize this LaTeX table:\n\n```latex\n{table.raw_latex}\n```"
    if context:
        prompt += f"\n\nContext: {context}"

    result = call_llm(
        prompt=prompt,
        system_prompt=_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )
    return _clean_output(result)


def generate_table_from_data(
    data_description: str,
    data_content: str,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """Generate a new LaTeX table from data description and content."""
    prompt = (
        f"Create a publication-quality LaTeX table.\n\n"
        f"Description: {data_description}\n\n"
        f"Data:\n{data_content}"
    )
    result = call_llm(
        prompt=prompt,
        system_prompt=_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )
    return _clean_output(result)


def _clean_output(text: str) -> str:
    text = text.strip()
    if text.startswith("```latex"):
        text = text[len("```latex"):]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()
