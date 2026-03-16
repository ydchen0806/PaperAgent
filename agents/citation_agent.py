"""Citation insertion agent — intelligently inserts references into LaTeX documents."""

from __future__ import annotations

import concurrent.futures
import re
from dataclasses import dataclass, field
from typing import Optional

from core.llm_router import call_llm


@dataclass
class BibEntry:
    key: str
    entry_type: str  # article, inproceedings, etc.
    title: str
    authors: str
    year: str
    venue: str
    raw: str

    @property
    def short_desc(self) -> str:
        first_author = self.authors.split(" and ")[0].split(",")[0].strip()
        return f"{first_author} et al., {self.year} — {self.title[:60]}"


@dataclass
class InsertionPlan:
    """One planned citation insertion."""
    cite_key: str
    target_section: str
    position_description: str
    surrounding_context: str
    rationale: str


@dataclass
class InsertionResult:
    """Result of applying one insertion."""
    cite_key: str
    section_title: str
    original_snippet: str
    modified_snippet: str
    success: bool


def _extract_bib_fields(body: str) -> dict[str, str]:
    """Extract BibTeX fields, handling nested braces."""
    fields: dict[str, str] = {}
    for m in re.finditer(r"(\w+)\s*=\s*\{", body):
        key = m.group(1).lower()
        start = m.end()
        depth = 1
        i = start
        while i < len(body) and depth > 0:
            if body[i] == "{":
                depth += 1
            elif body[i] == "}":
                depth -= 1
            i += 1
        if depth == 0:
            fields[key] = body[start:i-1].strip()
    return fields


def parse_bibtex(bib_text: str) -> list[BibEntry]:
    """Parse BibTeX text into a list of BibEntry objects."""
    entries = []
    pattern = re.compile(
        r"@(\w+)\s*\{\s*([^,]+)\s*,(.*?)\n\s*\}",
        re.DOTALL,
    )
    for m in pattern.finditer(bib_text):
        entry_type = m.group(1).lower()
        key = m.group(2).strip()
        body = m.group(3)

        fields = _extract_bib_fields(body)

        entries.append(BibEntry(
            key=key,
            entry_type=entry_type,
            title=fields.get("title", ""),
            authors=fields.get("author", ""),
            year=fields.get("year", ""),
            venue=fields.get("booktitle", "") or fields.get("journal", ""),
            raw=m.group(0),
        ))
    return entries


_PLAN_SYSTEM_PROMPT = """\
You are an expert academic writer. Given a LaTeX paper and a set of BibTeX references, \
determine WHERE and HOW to insert citations naturally.

Rules:
- Only insert citations where they genuinely fit the content
- Prefer inserting in Introduction and Related Work sections
- Citations should support claims, comparisons, or context
- Use \\cite{key} or \\citep{key} format
- You may add a brief phrase to introduce the citation naturally
- Do NOT fabricate content — only add minimal bridging text around the citation
- Return a JSON array of insertion plans

Output format (strict JSON array):
[
  {
    "cite_key": "chen2023self",
    "target_section": "Related Work",
    "insert_after_text": "exact text from the paper after which to insert",
    "new_text": "the new sentence or phrase containing \\\\cite{chen2023self}",
    "rationale": "why this citation fits here"
  }
]
"""

_INSERT_SYSTEM_PROMPT = """\
You are an expert academic writer. Insert the given citation into the LaTeX section \
at the most appropriate position.

Rules:
- Insert the citation naturally — add a brief connecting phrase if needed
- Do NOT remove or significantly alter existing text
- Use \\cite{key} format
- PRESERVE all existing LaTeX commands, labels, and citations
- Return ONLY the modified LaTeX section text, no explanations
"""


_LATEX_CMD_RE = re.compile(r"\\[a-zA-Z]+\{[^}]*\}")


def _escape_latex_special(text: str) -> str:
    """Escape &, #, % in plain text regions, skip inside LaTeX commands."""
    protected: list[tuple[int, int, str]] = []
    for m in _LATEX_CMD_RE.finditer(text):
        protected.append((m.start(), m.end(), m.group()))

    def _esc_chunk(s: str) -> str:
        s = re.sub(r"(?<!\\)&", r"\\&", s)
        s = re.sub(r"(?<!\\)#", r"\\#", s)
        s = re.sub(r"(?<!\\)%", r"\\%", s)
        return s

    parts = []
    prev = 0
    for start, end, original in sorted(protected):
        parts.append(_esc_chunk(text[prev:start]))
        parts.append(original)
        prev = end
    parts.append(_esc_chunk(text[prev:]))

    return "".join(parts)


def _find_best_match(content: str, needle: str) -> int:
    """Find the best matching position for needle in content.

    Tries exact match first, then progressively relaxed matching.
    Returns the index in content, or -1 if not found.
    """
    idx = content.find(needle)
    if idx != -1:
        return idx

    needle_stripped = " ".join(needle.split())
    content_stripped = " ".join(content.split())
    idx_s = content_stripped.find(needle_stripped)
    if idx_s != -1:
        approx_pos = 0
        chars_seen = 0
        for i, ch in enumerate(content):
            if ch.strip():
                chars_seen += 1
            if chars_seen >= idx_s:
                approx_pos = i
                break
        return approx_pos

    if len(needle) > 40:
        half = len(needle) // 2
        front = needle[:half].strip()
        idx_f = content.find(front)
        if idx_f != -1:
            return idx_f

    return -1


def plan_insertions(
    sections_text: dict[str, str],
    bib_entries: list[BibEntry],
    max_citations: int = 5,
    target_sections: Optional[list[str]] = None,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    forced_keys: Optional[set[str]] = None,
) -> list[dict]:
    """Ask the LLM to plan where to insert citations.

    Args:
        sections_text: dict of section_title -> section LaTeX content
        bib_entries: list of BibEntry to potentially insert
        max_citations: maximum number of citations to insert
        target_sections: if set, only consider these sections
        forced_keys: cite keys that MUST be inserted regardless of fit

    Returns a list of insertion plan dicts from the LLM.
    """
    forced_keys = forced_keys or set()

    bib_summaries = "\n".join(
        f"- \\cite{{{e.key}}}: {e.title} ({e.authors}, {e.year}, {e.venue})"
        f"{' [MANDATORY — must be inserted]' if e.key in forced_keys else ''}"
        for e in bib_entries
    )

    if target_sections:
        filtered = {k: v for k, v in sections_text.items() if k in target_sections}
    else:
        filtered = sections_text

    sections_dump = ""
    for title, content in filtered.items():
        sections_dump += f"\n### Section: {title}\n{content[:3000]}\n"

    forced_instruction = ""
    n_forced = len(forced_keys)
    total_limit = max_citations + n_forced
    if forced_keys:
        forced_list = ", ".join(f"\\cite{{{k}}}" for k in forced_keys)
        forced_instruction = (
            f"\n\nIMPORTANT: The following {n_forced} citations are MANDATORY and MUST ALL "
            f"be included in your plan: {forced_list}. Find the best position for each. "
            f"These do NOT count towards the {max_citations} limit. "
            f"For the remaining (non-mandatory) citations, select up to {max_citations} "
            f"most relevant ones."
        )

    prompt = (
        f"Here is the paper content:\n{sections_dump}\n\n"
        f"Here are the references to insert:\n{bib_summaries}\n\n"
        f"Plan up to {total_limit} citation insertions"
        f"{f' ({n_forced} mandatory + up to {max_citations} auto-selected)' if n_forced else ''}. "
        f"Return a JSON array as specified."
        f"{forced_instruction}"
    )

    result = call_llm(
        prompt=prompt,
        system_prompt=_PLAN_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )

    return _parse_plan_json(result)


def insert_citation_into_section(
    section_content: str,
    cite_key: str,
    bib_entry: BibEntry,
    plan_item: Optional[dict] = None,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """Insert a single citation into a section's LaTeX content.

    Returns the modified section content.
    """
    context = ""
    if plan_item:
        context = (
            f"\nPlanned insertion point: after \"{plan_item.get('insert_after_text', '')}\"\n"
            f"Suggested new text: {plan_item.get('new_text', '')}\n"
            f"Rationale: {plan_item.get('rationale', '')}"
        )

    prompt = (
        f"Insert \\cite{{{cite_key}}} into this LaTeX section.\n\n"
        f"Reference: {bib_entry.title} ({bib_entry.authors}, {bib_entry.year})\n"
        f"{context}\n\n"
        f"Section content:\n```latex\n{section_content}\n```"
    )

    result = call_llm(
        prompt=prompt,
        system_prompt=_INSERT_SYSTEM_PROMPT,
        model=model,
        provider=provider,
        temperature=0.2,
        max_tokens=4096,
    )
    return _clean_output(result)


def batch_insert_citations(
    full_content: str,
    sections_text: dict[str, str],
    bib_entries: list[BibEntry],
    max_citations: int = 5,
    target_sections: Optional[list[str]] = None,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    progress_callback=None,
    max_workers: int = 4,
    forced_keys: Optional[set[str]] = None,
) -> tuple[str, list[InsertionResult]]:
    """Plan citation insertions, then apply them as precise text replacements.

    Uses the plan's ``insert_after_text`` / ``new_text`` to do surgical
    insertions — no LLM rewrite of full sections, preserving document structure.

    Returns (modified_full_content, list_of_results).
    """
    import logging
    log = logging.getLogger("paperagent.citation")

    bib_map = {e.key: e for e in bib_entries}

    if progress_callback:
        progress_callback(0, 1, "AI 正在规划插入位置...")

    plan = plan_insertions(
        sections_text, bib_entries, max_citations, target_sections, model, provider,
        forced_keys=forced_keys,
    )

    valid_items = [
        item for item in plan
        if item.get("cite_key", "") in bib_map and item.get("target_section", "") in sections_text
    ]

    if not valid_items:
        return full_content, []

    all_results: list[InsertionResult] = []
    modified = full_content
    total = len(valid_items)

    for i, item in enumerate(valid_items):
        cite_key = item["cite_key"]
        section_title = item["target_section"]
        insert_after = item.get("insert_after_text", "").strip()
        new_text = item.get("new_text", "").strip()

        if progress_callback:
            progress_callback(i, total, f"\\cite{{{cite_key}}} → {section_title}")

        if not insert_after or not new_text:
            log.warning("Skipping %s: missing insert_after_text or new_text", cite_key)
            continue

        cite_tag = f"\\cite{{{cite_key}}}"
        if cite_tag not in new_text:
            new_text = new_text.rstrip() + " " + cite_tag

        new_text = _escape_latex_special(new_text)

        pos = _find_best_match(modified, insert_after)
        if pos == -1:
            log.warning("Could not locate insert_after_text for %s in section '%s'",
                        cite_key, section_title)
            all_results.append(InsertionResult(
                cite_key=cite_key, section_title=section_title,
                original_snippet=insert_after, modified_snippet=insert_after,
                success=False,
            ))
            continue

        end_pos = pos + len(insert_after)
        exact_match = modified[pos:end_pos]

        if exact_match != insert_after:
            end_search = min(pos + len(insert_after) + 50, len(modified))
            period_pos = modified.find(".", pos, end_search)
            if period_pos != -1:
                end_pos = period_pos + 1
                exact_match = modified[pos:end_pos]
            else:
                end_pos = pos + len(insert_after)
                exact_match = modified[pos:end_pos]

        original_snippet = exact_match
        modified = modified[:pos] + new_text + modified[end_pos:]

        all_results.append(InsertionResult(
            cite_key=cite_key,
            section_title=section_title,
            original_snippet=original_snippet,
            modified_snippet=new_text,
            success=True,
        ))

    if progress_callback:
        progress_callback(total, total, "插入完成")

    return modified, all_results


class BibMode:
    """Detected bibliography mode for a LaTeX project."""
    EXTERNAL_BIB = "bib"           # \bibliography{refs} + .bib file
    INLINE_THEBIB = "thebibliography"  # \begin{thebibliography}...\end{thebibliography}
    UNKNOWN = "unknown"


def detect_bib_mode(tex_content: str, project_dir) -> tuple[str, Optional[str]]:
    """Detect whether the paper uses .bib files or inline thebibliography.

    Returns (mode, detail) where:
      - mode is BibMode.EXTERNAL_BIB, BibMode.INLINE_THEBIB, or BibMode.UNKNOWN
      - detail is the .bib filename or None
    """
    from pathlib import Path

    if re.search(r"\\begin\{thebibliography\}", tex_content):
        return BibMode.INLINE_THEBIB, None

    bib_match = re.search(r"\\bibliography\{([^}]+)\}", tex_content)
    if bib_match:
        bib_name = bib_match.group(1).strip()
        if not bib_name.endswith(".bib"):
            bib_name += ".bib"
        return BibMode.EXTERNAL_BIB, bib_name

    bib_files = sorted(Path(project_dir).rglob("*.bib"))
    if bib_files:
        return BibMode.EXTERNAL_BIB, bib_files[0].name

    return BibMode.UNKNOWN, None


def _sanitize_bib_raw(raw: str) -> str:
    """Escape unprotected & # % inside BibTeX field values.

    Only touches text inside field = {...} values, not keys or structure.
    """
    def _esc_field_value(m: re.Match) -> str:
        prefix = m.group(1)
        value = m.group(2)
        value = re.sub(r"(?<!\\)&", r"\\&", value)
        value = re.sub(r"(?<!\\)#", r"\\#", value)
        return f"{prefix}{{{value}}}"

    return re.sub(
        r"((?:title|booktitle|journal|author|publisher|organization|note)\s*=\s*)\{((?:[^{}]|\{[^{}]*\})*)\}",
        _esc_field_value,
        raw,
        flags=re.IGNORECASE,
    )


def append_bib_entries_to_file(
    bib_file_path: str,
    new_entries: list[BibEntry],
) -> list[str]:
    """Append new BibTeX entries to a .bib file, skipping duplicates.

    Returns list of keys that were actually added.
    """
    from pathlib import Path
    bib_path = Path(bib_file_path)

    existing = ""
    if bib_path.exists():
        existing = bib_path.read_text(encoding="utf-8", errors="ignore")

    existing_keys = set(re.findall(r"@\w+\{(\w+),", existing))
    added = []

    with open(bib_path, "a", encoding="utf-8") as f:
        for entry in new_entries:
            if entry.key not in existing_keys:
                raw = _sanitize_bib_raw(entry.raw)
                f.write(f"\n\n{raw}")
                added.append(entry.key)

    return added


def _abbreviate_author(full_name: str) -> str:
    """Convert 'Chen, Yinda' -> 'Y. Chen', 'Yinda Chen' -> 'Y. Chen'."""
    full_name = full_name.strip().rstrip(",")
    if not full_name:
        return full_name
    if "," in full_name:
        parts = full_name.split(",", 1)
        last = parts[0].strip()
        firsts = parts[1].strip()
    else:
        tokens = full_name.split()
        if len(tokens) <= 1:
            return full_name
        last = tokens[-1]
        firsts = " ".join(tokens[:-1])
    initials = []
    for part in firsts.split():
        p = part.strip().strip("{}")
        if p:
            initials.append(p[0].upper() + ".")
    return " ".join(initials) + " " + last if initials else last


def _format_authors_abbreviated(raw_authors: str) -> str:
    """Convert BibTeX author string to abbreviated format matching IEEE style.

    'Chen, Yinda and Liu, Che and He, Zhihai' -> 'Y. Chen, C. Liu, and Z. He'
    """
    authors = [a.strip() for a in raw_authors.replace("\n", " ").split(" and ") if a.strip()]
    abbr = [_abbreviate_author(a) for a in authors]
    if len(abbr) == 0:
        return raw_authors
    if len(abbr) == 1:
        return abbr[0]
    if len(abbr) == 2:
        return f"{abbr[0]} and {abbr[1]}"
    if len(abbr) > 6:
        return f"{abbr[0]} \\emph{{et~al.}}"
    return ", ".join(abbr[:-1]) + ", and " + abbr[-1]


def _detect_bib_style(tex_content: str) -> str:
    """Detect the author format style used in existing bibitems.

    Returns 'abbreviated' if most use 'X. Last' style, else 'full'.
    """
    bibitems = re.findall(r"\\bibitem\{[^}]+\}\s*\n(.+?)(?:\n\\newblock|\n\\bibitem|\n\\end)", tex_content, re.DOTALL)
    if not bibitems:
        return "abbreviated"
    abbr_count = 0
    for author_line in bibitems[:10]:
        if re.search(r"[A-Z]\.\s+[A-Z]", author_line):
            abbr_count += 1
    return "abbreviated" if abbr_count >= len(bibitems[:10]) // 2 else "full"


def _build_bibitem_text(entry: BibEntry, style: str) -> str:
    """Format a single BibEntry as a \\bibitem string matching the detected style."""
    if style == "abbreviated":
        _authors = _escape_latex_special(_format_authors_abbreviated(entry.authors))
    else:
        _authors = _escape_latex_special(entry.authors)

    _title = _escape_latex_special(entry.title)
    _venue = _escape_latex_special(entry.venue) if entry.venue else ""

    if _venue:
        return (
            f"\\bibitem{{{entry.key}}}\n"
            f"{_authors},\n"
            f"``{_title},''\n"
            f"{{\\em {_venue}}}, {entry.year}."
        )
    return (
        f"\\bibitem{{{entry.key}}}\n"
        f"{_authors},\n"
        f"``{_title},''\n"
        f"{entry.year}."
    )


def _get_cite_order(tex_content: str) -> list[str]:
    """Extract the order in which cite keys appear in the document body.

    Returns a deduplicated list preserving first-occurrence order.
    """
    bib_start = tex_content.find(r"\begin{thebibliography}")
    body = tex_content[:bib_start] if bib_start != -1 else tex_content

    seen: set[str] = set()
    ordered: list[str] = []
    for m in re.finditer(r"\\cite[tp]?\{([^}]+)\}", body):
        for key in m.group(1).split(","):
            k = key.strip()
            if k and k not in seen:
                seen.add(k)
                ordered.append(k)
    return ordered


def append_bib_entries_to_thebibliography(
    tex_content: str,
    new_entries: list[BibEntry],
) -> tuple[str, list[str]]:
    r"""Insert \bibitem entries into \begin{thebibliography} at correct positions.

    Determines where each new entry should go based on the order its \cite{key}
    appears in the document body, then inserts the \bibitem right after the
    preceding reference's \bibitem block.

    Returns (modified_tex_content, list_of_added_keys).
    """
    existing_keys = set(re.findall(r"\\bibitem\{([^}]+)\}", tex_content))
    style = _detect_bib_style(tex_content)

    to_add: dict[str, str] = {}
    added_keys: list[str] = []
    for entry in new_entries:
        if entry.key in existing_keys:
            continue
        to_add[entry.key] = _build_bibitem_text(entry, style)
        added_keys.append(entry.key)

    if not to_add:
        return tex_content, []

    cite_order = _get_cite_order(tex_content)

    bibitem_positions = list(re.finditer(r"\\bibitem\{([^}]+)\}", tex_content))
    bibitem_key_to_pos: dict[str, int] = {}
    for m in bibitem_positions:
        bibitem_key_to_pos[m.group(1)] = m.start()

    existing_ordered = [m.group(1) for m in bibitem_positions]

    insertions: list[tuple[int, str]] = []

    for new_key in added_keys:
        bibitem_text = to_add[new_key]

        if new_key not in cite_order:
            marker = r"\end{thebibliography}"
            pos = tex_content.find(marker)
            if pos != -1:
                insertions.append((pos, bibitem_text))
            continue

        cite_idx = cite_order.index(new_key)

        preceding_keys = cite_order[:cite_idx]
        insert_after_key = None
        for pk in reversed(preceding_keys):
            if pk in bibitem_key_to_pos:
                insert_after_key = pk
                break

        if insert_after_key:
            after_pos = bibitem_key_to_pos[insert_after_key]
            after_idx = None
            for i, m in enumerate(bibitem_positions):
                if m.group(1) == insert_after_key:
                    after_idx = i
                    break

            if after_idx is not None and after_idx + 1 < len(bibitem_positions):
                insert_pos = bibitem_positions[after_idx + 1].start()
            else:
                marker = r"\end{thebibliography}"
                insert_pos = tex_content.find(marker)
                if insert_pos == -1:
                    insert_pos = len(tex_content)

            insertions.append((insert_pos, bibitem_text))
        else:
            if bibitem_positions:
                insert_pos = bibitem_positions[0].start()
            else:
                bib_begin = tex_content.find(r"\begin{thebibliography}")
                if bib_begin != -1:
                    nl = tex_content.find("\n", bib_begin)
                    insert_pos = nl + 1 if nl != -1 else bib_begin + 30
                else:
                    insert_pos = len(tex_content)
            insertions.append((insert_pos, bibitem_text))

    insertions.sort(key=lambda x: x[0], reverse=True)

    modified = tex_content
    for pos, text in insertions:
        modified = modified[:pos] + "\n" + text + "\n\n" + modified[pos:]

    return modified, added_keys


def _parse_plan_json(text: str) -> list[dict]:
    """Extract JSON array from LLM response."""
    import json
    text = text.strip()
    # Find JSON array in the response
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass
    return []


def _clean_output(text: str) -> str:
    text = text.strip()
    if text.startswith("```latex"):
        text = text[len("```latex"):]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()
