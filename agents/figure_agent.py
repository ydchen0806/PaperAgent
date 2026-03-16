"""Figure analysis and regeneration agent — coordinates matplotlib and PaperBanana."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from core.latex_parser import Figure, DocumentStructure
from core.llm_router import call_llm
from figures.matplotlib_gen import generate_and_execute, generate_figure_code
from figures.paperbanana_gen import generate_diagram

# ---------------------------------------------------------------------------
# Deep analysis prompt — classifies figure type and generates actionable plan
# ---------------------------------------------------------------------------
_DEEP_ANALYSIS_PROMPT = """\
You are an expert academic figure reviewer and data visualization scientist.

Given a figure's caption, label, surrounding paper context, and (optionally) a textual
description of the image, perform a **deep analysis** and return a structured report.

Your report MUST follow this exact format (keep the tags):

[TYPE]
data_plot | diagram | photo | table_figure | other
[/TYPE]

[SUBTYPE]
For data_plot: bar | grouped_bar | stacked_bar | line | multi_line | scatter | heatmap | box | violin | radar | pie | area | histogram | other
For diagram: architecture | pipeline | flowchart | block_diagram | network | comparison | timeline | other
[/SUBTYPE]

[ASSESSMENT]
2-4 sentences evaluating the figure quality, readability, and academic suitability.
Point out specific issues (font size, color scheme, label clarity, resolution, etc.).
[/ASSESSMENT]

[SUGGESTIONS]
A bullet list of 3-6 concrete, actionable improvement suggestions.
Each bullet should be specific enough to implement.
[/SUGGESTIONS]

[DESCRIPTION]
A detailed English description (150-250 words) that could be used to regenerate
this figure from scratch. Include layout, axes, data series, colors, annotations.
[/DESCRIPTION]

[DATA_ESTIMATE]
ONLY for data_plot type: attempt to reconstruct the approximate data values visible
in the figure. Output as a markdown table or CSV. If you cannot estimate, write "N/A".
[/DATA_ESTIMATE]

[REGEN_PLAN]
For data_plot: "matplotlib" — describe the exact chart type and style to use.
For diagram: "tikz" or "paperbanana" — describe the layout, components, and flow.
[/REGEN_PLAN]
"""

_NUMERIC_CODE_PROMPT = """\
You are an expert data visualization scientist specializing in publication-quality
academic figures. Generate matplotlib/seaborn Python code that recreates the described
figure as closely as possible.

Requirements:
- Output ONLY valid Python code, no explanations
- The code must save the figure to the path in variable `output_path` (already defined)
- Use the estimated data values provided (reconstruct if approximate)
- Academic style: seaborn whitegrid/ticks, proper fonts (serif preferred), legible labels
- Figure size for two-column paper: width 3.5 or 7 inches
- 300 DPI, PDF or PNG output
- Proper axis labels, title, legend, grid
- Use colorblind-friendly palettes when possible
- Import all libraries at the top
- Add hatching patterns for bar charts if many categories
"""

_DIAGRAM_PROMPT_GEN = """\
You are an expert academic diagram designer. Given paper context and a figure description,
generate a VERY DETAILED English prompt for creating a methodology/architecture diagram.

Your prompt must:
1. Be 200-400 words, highly specific and visual.
2. Describe EVERY component box, arrow, connection, and their spatial arrangement.
3. Specify colors for different component types (e.g., blue for input, green for processing).
4. Emphasize: MANY visual elements (boxes, arrows, icons, sub-components), MINIMAL text labels.
5. Describe the information flow direction (left-to-right or top-to-bottom).
6. Include specific module names from the paper.
7. Mention grouping (dashed boxes for stages/phases).
8. Describe any mathematical notation or symbols to include.
9. The prompt should be self-contained — someone with no knowledge of the paper should be
   able to draw the diagram from your description alone.

Output ONLY the diagram description prompt, nothing else.
"""


def analyze_figure_deep(
    figure: Figure,
    doc: Optional[DocumentStructure] = None,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> dict:
    """Deep analysis: classify type, assess quality, estimate data, plan regeneration."""
    context_parts = []
    if figure.caption:
        context_parts.append(f"Caption: {figure.caption}")
    if figure.label:
        context_parts.append(f"Label: {figure.label}")
    context_parts.append(f"Image files: {', '.join(figure.image_paths)}")

    if doc:
        for sec in doc.sections:
            if figure.label and figure.label in sec.content:
                context_parts.append(
                    f"Referenced in section '{sec.title}':\n{sec.content[:2000]}"
                )
                break

    prompt = (
        "Analyze this academic figure in depth:\n\n"
        + "\n".join(context_parts)
    )

    result = call_llm(
        prompt=prompt,
        system_prompt=_DEEP_ANALYSIS_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )
    return _parse_deep_analysis(result)


def generate_numeric_figure_code(
    analysis: dict,
    figure: Figure,
    doc: Optional[DocumentStructure] = None,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """For data_plot figures: generate matplotlib code using estimated data."""
    data_estimate = analysis.get("data_estimate", "")
    description = analysis.get("description", figure.caption)
    subtype = analysis.get("subtype", "bar")
    suggestions = analysis.get("suggestions", "")

    context = ""
    if doc:
        for sec in doc.sections:
            if figure.label and figure.label in sec.content:
                context = sec.content[:2000]
                break

    prompt = (
        f"Generate a publication-quality {subtype} chart.\n\n"
        f"Figure description: {description}\n\n"
        f"Caption: {figure.caption}\n\n"
    )
    if data_estimate and data_estimate.strip().upper() != "N/A":
        prompt += f"Estimated data from the original figure:\n{data_estimate}\n\n"
    if context:
        prompt += f"Paper context (for understanding data):\n{context[:1500]}\n\n"
    if suggestions:
        prompt += f"Improvements to apply:\n{suggestions}\n\n"
    prompt += (
        "The code must save the figure to `output_path` (already defined). "
        "Reconstruct the data as accurately as possible."
    )

    return call_llm(
        prompt=prompt,
        system_prompt=_NUMERIC_CODE_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )


def generate_diagram_prompt_from_context(
    figure: Figure,
    doc: Optional[DocumentStructure] = None,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """For diagram figures: generate a detailed visual prompt from paper context."""
    context_parts = []
    if doc:
        if doc.title:
            context_parts.append(f"Paper title: {doc.title}")
        if doc.abstract:
            context_parts.append(f"Abstract: {doc.abstract[:800]}")

        method_kw = {"method", "approach", "architecture", "framework", "model",
                     "pipeline", "system", "overview", "proposed", "design"}
        for sec in doc.sections:
            if any(kw in sec.title.lower() for kw in method_kw):
                context_parts.append(f"Section '{sec.title}':\n{sec.content[:2000]}")

    context_parts.append(f"Figure caption: {figure.caption}")
    context_parts.append(f"Figure label: {figure.label}")

    prompt = (
        "Based on the following paper content and figure info, generate a VERY DETAILED "
        "diagram description prompt. The diagram should have MANY visual elements "
        "(boxes, arrows, icons, sub-modules) and MINIMAL text.\n\n"
        + "\n\n".join(context_parts)
    )

    return call_llm(
        prompt=prompt,
        system_prompt=_DIAGRAM_PROMPT_GEN,
        model=model,
        provider=provider,
        temperature=0.3,
        max_tokens=2048,
    )


def regenerate_figure(
    figure: Figure,
    output_dir: Path,
    analysis: Optional[dict] = None,
    data_context: str = "",
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
) -> tuple[bool, str, str]:
    """Regenerate a figure based on analysis.

    Returns (success, output_path_or_code, error_message).
    """
    if analysis is None:
        analysis = analyze_figure_deep(figure, model=model, provider=provider)

    fig_type = analysis.get("type", "data_plot")
    description = analysis.get("description", figure.caption)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if fig_type == "diagram":
        output_path = output_dir / f"{figure.label or 'diagram'}.png"
        return generate_diagram(
            description=description,
            output_path=output_path,
            method="auto",
            model=model,
            provider=provider,
            gemini_api_key=gemini_api_key,
        )
    else:
        output_path = output_dir / f"{figure.label or 'figure'}.pdf"
        full_desc = f"Caption: {figure.caption}\n\nDetailed: {description}"
        if data_context:
            full_desc += f"\n\nData:\n{data_context}"
        return generate_and_execute(
            description=full_desc,
            output_path=output_path,
            data_context=data_context,
            model=model,
            provider=provider,
        )


def _parse_deep_analysis(text: str) -> dict:
    """Parse the structured deep analysis response."""
    result = {
        "type": "data_plot",
        "subtype": "",
        "assessment": "",
        "suggestions": "",
        "description": "",
        "data_estimate": "",
        "regen_plan": "",
    }

    tag_map = {
        "TYPE": "type",
        "SUBTYPE": "subtype",
        "ASSESSMENT": "assessment",
        "SUGGESTIONS": "suggestions",
        "DESCRIPTION": "description",
        "DATA_ESTIMATE": "data_estimate",
        "REGEN_PLAN": "regen_plan",
    }

    for tag, key in tag_map.items():
        pattern = rf"\[{tag}\]\s*(.*?)\s*\[/{tag}\]"
        m = re.search(pattern, text, re.DOTALL)
        if m:
            val = m.group(1).strip()
            result[key] = val

    t = result["type"].lower().strip()
    if "diagram" in t:
        result["type"] = "diagram"
    elif "photo" in t:
        result["type"] = "photo"
    elif "table" in t:
        result["type"] = "table_figure"
    else:
        result["type"] = "data_plot"

    return result
