"""Citation quality checker — detects potentially problematic references."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from core.latex_parser import DocumentStructure


@dataclass
class CiteIssue:
    key: str
    issue_type: str  # "old", "self_cite_high", "predatory_suspect", "missing_venue", "duplicate"
    severity: str    # "error", "warning", "info"
    message: str
    suggestion: str = ""


def check_citation_quality(
    doc: DocumentStructure,
    bib_content: str = "",
    max_age_years: int = 10,
) -> list[CiteIssue]:
    """Check citation quality and return issues found."""
    issues: list[CiteIssue] = []

    entries = _parse_bib_entries(bib_content) if bib_content else {}
    cited_keys = set(c.key for c in doc.citations)
    current_year = datetime.now().year

    # --- Check age distribution ---
    old_refs = []
    years = []
    for key in cited_keys:
        entry = entries.get(key, {})
        year_str = entry.get("year", "")
        try:
            year = int(year_str)
            years.append(year)
            if current_year - year > max_age_years:
                old_refs.append((key, year))
        except ValueError:
            pass

    if old_refs:
        old_ratio = len(old_refs) / max(len(cited_keys), 1) * 100
        if old_ratio > 50:
            issues.append(CiteIssue(
                key="__overall__",
                issue_type="old",
                severity="warning",
                message=f"引用中 {old_ratio:.0f}% 超过 {max_age_years} 年（{len(old_refs)}/{len(cited_keys)}），可能显得过时",
                suggestion="建议补充最近 3-5 年的相关文献",
            ))
        for key, year in old_refs[:5]:
            issues.append(CiteIssue(
                key=key,
                issue_type="old",
                severity="info",
                message=f"引用 {key} 发表于 {year} 年（{current_year - year} 年前）",
            ))

    if years:
        avg_year = sum(years) / len(years)
        if current_year - avg_year > 7:
            issues.append(CiteIssue(
                key="__overall__",
                issue_type="old",
                severity="warning",
                message=f"引用平均年份为 {avg_year:.0f}，建议引用更多近期文献",
                suggestion="审稿人可能认为文献综述不够充分",
            ))

    # --- Check for missing venues ---
    for key in cited_keys:
        entry = entries.get(key, {})
        venue = entry.get("journal", "") or entry.get("booktitle", "")
        if not venue and key in entries:
            issues.append(CiteIssue(
                key=key,
                issue_type="missing_venue",
                severity="info",
                message=f"引用 {key} 缺少期刊/会议信息",
                suggestion="补充发表venue信息，确保参考文献格式完整",
            ))

    # --- Check known predatory publisher patterns ---
    predatory_patterns = [
        r"MDPI", r"Hindawi", r"Frontiers",
        r"Scientific\s+Reports", r"PLOS\s+ONE",
    ]
    for key in cited_keys:
        entry = entries.get(key, {})
        venue = entry.get("journal", "") or entry.get("booktitle", "")
        publisher = entry.get("publisher", "")
        combined = f"{venue} {publisher}"
        for pattern in predatory_patterns:
            if re.search(pattern, combined, re.IGNORECASE):
                issues.append(CiteIssue(
                    key=key,
                    issue_type="predatory_suspect",
                    severity="info",
                    message=f"引用 {key} 发表于 {venue}，该期刊/出版商有争议",
                    suggestion="非必需则考虑替换为更权威的来源",
                ))
                break

    # --- Check for duplicate titles ---
    titles_seen: dict[str, str] = {}
    for key in cited_keys:
        entry = entries.get(key, {})
        title = entry.get("title", "").lower().strip()
        if title and title in titles_seen:
            issues.append(CiteIssue(
                key=key,
                issue_type="duplicate",
                severity="warning",
                message=f"引用 {key} 与 {titles_seen[title]} 标题重复",
                suggestion="检查是否为重复条目，合并或删除多余的",
            ))
        elif title:
            titles_seen[title] = key

    return issues


def _parse_bib_entries(bib_content: str) -> dict[str, dict[str, str]]:
    """Parse BibTeX content into a dict of key -> {field: value}."""
    entries = {}
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,]+)\s*,", bib_content):
        key = m.group(2).strip()
        start = m.end()
        depth = 1
        i = m.start()
        while i < len(bib_content) and bib_content[i] != "{":
            i += 1
        i += 1
        depth = 1
        while i < len(bib_content) and depth > 0:
            if bib_content[i] == "{":
                depth += 1
            elif bib_content[i] == "}":
                depth -= 1
            i += 1
        body = bib_content[start:i-1] if depth == 0 else bib_content[start:]

        fields = {}
        for fm in re.finditer(r"(\w+)\s*=\s*\{", body):
            field_key = fm.group(1).lower()
            fs = fm.end()
            fd = 1
            fi = fs
            while fi < len(body) and fd > 0:
                if body[fi] == "{":
                    fd += 1
                elif body[fi] == "}":
                    fd -= 1
                fi += 1
            if fd == 0:
                fields[field_key] = body[fs:fi-1].strip()
        entries[key] = fields

    return entries
