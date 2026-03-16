"""Bibliography checking agent — validates citations and suggests improvements."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from core.latex_parser import Citation
from core.llm_router import call_llm

_SYSTEM_PROMPT = (
    "You are an academic bibliography expert. Analyze the provided citation list "
    "and bibliography entries for issues.\n\n"
    "Check for:\n"
    "- Inconsistent formatting (e.g., mixed author name styles)\n"
    "- Missing fields (year, journal/conference, pages)\n"
    "- Duplicate entries with different keys\n"
    "- Potentially outdated references that could be updated\n"
    "- Self-citations that might be excessive\n\n"
    "Return a structured analysis in this format:\n"
    "## Issues Found\n"
    "- [SEVERITY: high/medium/low] Description of issue\n\n"
    "## Suggestions\n"
    "- Suggestion text\n\n"
    "## Fixed BibTeX (if applicable)\n"
    "```bibtex\n...\n```"
)


@dataclass
class BibIssue:
    severity: str  # "high", "medium", "low"
    description: str
    key: str = ""


@dataclass
class BibReport:
    issues: list[BibIssue] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    fixed_bib: str = ""
    raw_analysis: str = ""


def check_bibliography(
    bib_content: str,
    citations: list[Citation],
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> BibReport:
    """Analyze bibliography entries and citations for issues."""
    cite_keys = list({c.key for c in citations})

    prompt = (
        f"Analyze this BibTeX bibliography and citation usage:\n\n"
        f"## BibTeX entries:\n```bibtex\n{bib_content[:8000]}\n```\n\n"
        f"## Citation keys used in the paper:\n{', '.join(cite_keys[:100])}\n\n"
        f"Total citations: {len(cite_keys)}"
    )

    result = call_llm(
        prompt=prompt,
        system_prompt=_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )

    return _parse_report(result)


def find_bib_files(project_dir: Path) -> list[Path]:
    """Find all .bib files in the project."""
    return sorted(project_dir.rglob("*.bib"))


def read_bib_content(project_dir: Path) -> str:
    """Read and concatenate all .bib files."""
    bib_files = find_bib_files(project_dir)
    parts = []
    for bf in bib_files:
        try:
            parts.append(bf.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
    return "\n\n".join(parts)


def find_unused_citations(
    bib_content: str, used_keys: set[str]
) -> list[str]:
    """Find bibliography entries that are never cited."""
    bib_keys = set(re.findall(r"@\w+\{(\w+),", bib_content))
    return sorted(bib_keys - used_keys)


def find_missing_citations(
    bib_content: str, used_keys: set[str]
) -> list[str]:
    """Find citation keys used in the paper but not in the .bib file."""
    bib_keys = set(re.findall(r"@\w+\{(\w+),", bib_content))
    return sorted(used_keys - bib_keys)


def _parse_report(raw: str) -> BibReport:
    """Parse the LLM's structured analysis into a BibReport."""
    report = BibReport(raw_analysis=raw)

    issue_pattern = re.compile(
        r"\[SEVERITY:\s*(high|medium|low)\]\s*(.+)", re.IGNORECASE
    )
    for m in issue_pattern.finditer(raw):
        report.issues.append(BibIssue(severity=m.group(1).lower(), description=m.group(2).strip()))

    sugg_section = re.search(r"## Suggestions\n(.*?)(?=\n##|\Z)", raw, re.DOTALL)
    if sugg_section:
        for line in sugg_section.group(1).strip().split("\n"):
            line = line.strip().lstrip("- ")
            if line:
                report.suggestions.append(line)

    bib_match = re.search(r"```bibtex\n(.*?)```", raw, re.DOTALL)
    if bib_match:
        report.fixed_bib = bib_match.group(1).strip()

    return report
