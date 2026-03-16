"""Generate methodology/architecture diagrams via PaperBanana (PaperVizAgent) or fallback to LLM+TikZ."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from core.llm_router import call_llm

if TYPE_CHECKING:
    from core.latex_parser import DocumentStructure

_TIKZ_SYSTEM_PROMPT = (
    "You are an expert at creating academic methodology diagrams using LaTeX TikZ. "
    "Generate clean, publication-ready TikZ code for the described diagram.\n\n"
    "Requirements:\n"
    "- Output ONLY the TikZ code (starting with \\begin{tikzpicture})\n"
    "- Use a clean, professional style with rounded rectangles and arrows\n"
    "- Use appropriate colors (blue, teal, orange — not too saturated)\n"
    "- Include clear labels for all components\n"
    "- Make the diagram flow logically (top-to-bottom or left-to-right)\n"
    "- Keep it readable at typical paper column width"
)

_PROMPT_GEN_SYSTEM = (
    "You are an expert academic figure designer. Given the title, abstract, and "
    "methodology sections of a research paper, produce a concise English description "
    "of the overall methodology/architecture diagram that should appear in the paper.\n\n"
    "Your output must:\n"
    "1. Be a single, self-contained paragraph in English (150-300 words).\n"
    "2. Describe the key components, their relationships, and the data/information flow.\n"
    "3. Mention specific module names, input/output, and important arrows/connections.\n"
    "4. Be written as an instruction to a diagram generator (e.g. 'The diagram should show…').\n"
    "5. Do NOT include any LaTeX code or TikZ — just a natural-language description.\n"
    "6. If the paper has multiple stages/phases, describe them in order."
)


def auto_generate_prompt(
    doc: "DocumentStructure",
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """Automatically extract methodology info from the paper and generate an English
    diagram description prompt via LLM.

    Collects the title, abstract, and content from sections whose names suggest
    methodology (Method, Approach, Architecture, Framework, Model, Pipeline, etc.),
    then asks the LLM to synthesize a concise diagram description.
    """
    method_keywords = {
        "method", "approach", "architecture", "framework", "model",
        "pipeline", "system", "overview", "proposed", "design",
    }

    method_sections: list[str] = []
    for sec in doc.sections:
        title_lower = sec.title.lower()
        if any(kw in title_lower for kw in method_keywords):
            method_sections.append(f"### {sec.title}\n{sec.content[:1500]}")

    if not method_sections:
        for sec in doc.sections:
            if sec.level == "section":
                method_sections.append(f"### {sec.title}\n{sec.content[:800]}")
            if len(method_sections) >= 3:
                break

    context_parts = []
    if doc.title:
        context_parts.append(f"Paper title: {doc.title}")
    if doc.abstract:
        context_parts.append(f"Abstract:\n{doc.abstract[:1000]}")
    if method_sections:
        context_parts.append("Relevant sections:\n" + "\n\n".join(method_sections))

    if not context_parts:
        return ""

    user_prompt = (
        "Based on the following paper content, generate a concise English description "
        "of the methodology/architecture diagram:\n\n"
        + "\n\n".join(context_parts)
    )

    return call_llm(
        prompt=user_prompt,
        system_prompt=_PROMPT_GEN_SYSTEM,
        model=model,
        provider=provider,
        temperature=0.3,
        max_tokens=1024,
    )


def generate_diagram_paperbanana(
    description: str,
    output_path: str | Path,
    gemini_api_key: Optional[str] = None,
) -> tuple[bool, str]:
    """Try to generate a diagram using the paperbanana package.

    Returns (success, error_message).
    """
    try:
        import paperbanana  # noqa: F401
    except ImportError:
        return False, (
            "paperbanana package not installed. "
            "Install with: pip install paperbanana"
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    _desc_repr = repr(description)
    _key_repr = repr(gemini_api_key or '')
    _out_repr = repr(str(output_path))
    code = f"""
import os
os.environ["GEMINI_API_KEY"] = {_key_repr}
from paperbanana import generate_diagram
result = generate_diagram({_desc_repr})
if result and hasattr(result, 'save'):
    result.save({_out_repr})
elif isinstance(result, str):
    with open({_out_repr}, "w") as f:
        f.write(result)
"""
    tmp = Path(tempfile.mktemp(suffix=".py"))
    tmp.write_text(code, encoding="utf-8")

    try:
        result = subprocess.run(
            [sys.executable, str(tmp)],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode != 0:
            return False, result.stderr
        if output_path.exists():
            return True, ""
        return False, "PaperBanana ran but no output file was created."
    except subprocess.TimeoutExpired:
        return False, "PaperBanana timed out (300s limit)."
    except Exception as e:
        return False, str(e)
    finally:
        tmp.unlink(missing_ok=True)


def generate_diagram_tikz(
    description: str,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """Generate a TikZ diagram using LLM as fallback.

    Returns the TikZ code string.
    """
    prompt = (
        f"Create a TikZ methodology diagram for:\n\n{description}\n\n"
        "Output ONLY the TikZ code."
    )
    result = call_llm(
        prompt=prompt,
        system_prompt=_TIKZ_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )
    return _clean_tikz(result)


def generate_diagram(
    description: str,
    output_path: str | Path,
    method: str = "auto",
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
) -> tuple[bool, str, str]:
    """Generate a methodology diagram.

    Args:
        method: "paperbanana", "tikz", or "auto" (try paperbanana first, fallback to tikz)

    Returns (success, content_or_path, error_message).
    """
    if method in ("paperbanana", "auto"):
        success, error = generate_diagram_paperbanana(
            description, output_path, gemini_api_key
        )
        if success:
            return True, str(output_path), ""
        if method == "paperbanana":
            return False, "", error

    tikz_code = generate_diagram_tikz(description, model, provider)
    return True, tikz_code, ""


def _clean_tikz(text: str) -> str:
    """Remove markdown fences from LLM output."""
    text = text.strip()
    for prefix in ("```latex", "```tikz", "```tex", "```"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()
