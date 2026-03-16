"""Journal recommendation agent — suggests target journals based on paper content."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional

from core.latex_parser import DocumentStructure
from core.llm_router import call_llm


@dataclass
class JournalSuggestion:
    name: str
    publisher: str
    impact_factor: str
    quartile: str
    reason: str
    fit_score: int  # 1-10


_SYSTEM_PROMPT = """\
You are an expert academic advisor who helps researchers choose the best journal \
for their manuscripts. Given a paper's title, abstract, and key sections, recommend \
suitable journals for submission.

Output a JSON array of 5-8 journal recommendations. Each entry:
{
    "name": "Full journal name",
    "publisher": "Publisher name",
    "impact_factor": "approximate IF or 'N/A'",
    "quartile": "Q1/Q2/Q3/Q4 or conference tier",
    "reason": "1-2 sentence explanation of why this journal fits",
    "fit_score": 8
}

Consider:
- Paper topic and keywords
- Methodology type (empirical, theoretical, survey, etc.)
- Target audience
- Reference venues (where the cited papers were published)
- Include a mix of reach journals and safe options
- For CS/AI papers, include top conferences (NeurIPS, ICML, CVPR, etc.) if appropriate

Return ONLY the JSON array, no other text.
"""


def recommend_journals(
    doc: DocumentStructure,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> list[JournalSuggestion]:
    """Ask the LLM to recommend target journals based on paper content."""
    context_parts = []
    if doc.title:
        context_parts.append(f"Title: {doc.title}")
    if doc.abstract:
        context_parts.append(f"Abstract:\n{doc.abstract[:1500]}")

    section_titles = [s.title for s in doc.sections if s.level == "section"]
    if section_titles:
        context_parts.append(f"Section structure: {' → '.join(section_titles)}")

    cite_venues = set()
    for c in doc.citations[:30]:
        if c.context:
            cite_venues.add(c.context[:50])

    intro = ""
    for s in doc.sections:
        if "introduction" in s.title.lower():
            intro = s.content[:2000]
            break

    if intro:
        context_parts.append(f"Introduction excerpt:\n{intro}")

    method_text = ""
    for s in doc.sections:
        if any(kw in s.title.lower() for kw in ["method", "approach", "model", "framework"]):
            method_text = s.content[:1500]
            break
    if method_text:
        context_parts.append(f"Methodology excerpt:\n{method_text}")

    prompt = (
        "Based on the following paper content, recommend suitable journals/conferences:\n\n"
        + "\n\n".join(context_parts)
    )

    result = call_llm(
        prompt=prompt,
        system_prompt=_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.3,
        max_tokens=4096,
    )

    return _parse_recommendations(result)


def _parse_recommendations(text: str) -> list[JournalSuggestion]:
    """Parse JSON array from LLM response."""
    text = text.strip()
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1:
        return []
    try:
        items = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return []

    suggestions = []
    for item in items:
        try:
            suggestions.append(JournalSuggestion(
                name=item.get("name", "Unknown"),
                publisher=item.get("publisher", ""),
                impact_factor=str(item.get("impact_factor", "N/A")),
                quartile=item.get("quartile", ""),
                reason=item.get("reason", ""),
                fit_score=int(item.get("fit_score", 5)),
            ))
        except (ValueError, TypeError):
            pass

    suggestions.sort(key=lambda s: s.fit_score, reverse=True)
    return suggestions
