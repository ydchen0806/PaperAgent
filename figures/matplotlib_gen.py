"""Generate data figures using LLM-produced matplotlib/seaborn code."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import Optional

from core.llm_router import call_llm

_SYSTEM_PROMPT = (
    "You are an expert data visualization scientist. Generate publication-quality "
    "matplotlib or seaborn Python code based on the user's description.\n\n"
    "Requirements:\n"
    "- Output ONLY valid Python code, no explanations\n"
    "- The code must save the figure to the path specified in the variable `output_path`\n"
    "- Use a clean, academic style (no excessive colors, proper labels, legible fonts)\n"
    "- Set figure size appropriate for a two-column academic paper (typically 3.5 or 7 inches wide)\n"
    "- Use 300 DPI for raster output\n"
    "- Include proper axis labels, title, and legend where appropriate\n"
    "- Use seaborn's 'whitegrid' or 'ticks' style for clean academic look\n"
    "- Import all necessary libraries at the top"
)


def generate_figure_code(
    description: str,
    data_context: str = "",
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """Ask the LLM to generate matplotlib code for a figure.

    Args:
        description: what the figure should show (caption, context, etc.)
        data_context: any data or table content to visualize
    """
    prompt = f"Generate a matplotlib/seaborn figure:\n\nDescription: {description}"
    if data_context:
        prompt += f"\n\nData:\n{data_context}"
    prompt += (
        "\n\nThe code must save the figure to the path stored in a variable called "
        "`output_path`. Assume `output_path` is already defined as a string."
    )

    result = call_llm(
        prompt=prompt,
        system_prompt=_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )
    return _clean_code(result)


def execute_figure_code(
    code: str,
    output_path: str | Path,
    timeout: int = 60,
) -> tuple[bool, str]:
    """Execute matplotlib code in a subprocess sandbox.

    Returns (success, error_or_empty_string).
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    full_code = f'output_path = {repr(str(output_path))}\n{code}'

    tmp = Path(tempfile.mktemp(suffix=".py"))
    tmp.write_text(full_code, encoding="utf-8")

    try:
        result = subprocess.run(
            [sys.executable, str(tmp)],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(output_path.parent),
        )
        if result.returncode != 0:
            return False, result.stderr
        if not output_path.exists():
            return False, "Code ran successfully but no output file was created."
        return True, ""
    except subprocess.TimeoutExpired:
        return False, f"Code execution timed out after {timeout}s."
    except Exception as e:
        return False, str(e)
    finally:
        tmp.unlink(missing_ok=True)


def generate_and_execute(
    description: str,
    output_path: str | Path,
    data_context: str = "",
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    max_retries: int = 2,
) -> tuple[bool, str, str]:
    """Generate figure code and execute it, with retry on failure.

    Returns (success, code, error_message).
    """
    code = generate_figure_code(description, data_context, model, provider)

    for attempt in range(max_retries + 1):
        success, error = execute_figure_code(code, output_path)
        if success:
            return True, code, ""

        if attempt < max_retries:
            fix_prompt = (
                f"The following matplotlib code produced an error:\n\n"
                f"```python\n{code}\n```\n\n"
                f"Error:\n```\n{error}\n```\n\n"
                f"Fix the code. Output ONLY the corrected Python code."
            )
            code = call_llm(
                prompt=fix_prompt,
                system_prompt=_SYSTEM_PROMPT,
                model=model,
                provider=provider,
                temperature=0.1,
            )
            code = _clean_code(code)

    return False, code, error


def _clean_code(text: str) -> str:
    """Remove markdown code fences from LLM output."""
    text = text.strip()
    if text.startswith("```python"):
        text = text[len("```python") :]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()
