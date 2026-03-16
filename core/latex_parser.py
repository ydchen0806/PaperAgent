"""Parse LaTeX documents to extract sections, figures, tables, and bibliography."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class Section:
    level: str  # "section", "subsection", "subsubsection"
    title: str
    content: str  # raw LaTeX content of this section (body only)
    line_start: int
    line_end: int

    @property
    def is_empty(self) -> bool:
        """True if this section has no meaningful text (just a heading container)."""
        return len(self.content.strip()) == 0


@dataclass
class Figure:
    caption: str
    label: str
    image_paths: list[str]
    raw_latex: str
    line_start: int
    line_end: int


@dataclass
class Table:
    caption: str
    label: str
    raw_latex: str
    line_start: int
    line_end: int


@dataclass
class Citation:
    key: str
    context: str  # surrounding text


@dataclass
class DocumentStructure:
    title: str = ""
    abstract: str = ""
    sections: list[Section] = field(default_factory=list)
    figures: list[Figure] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    raw_content: str = ""
    resolved_content: str = ""
    file_path: Optional[Path] = None


def _strip_comments(content: str) -> str:
    """Remove LaTeX comment lines and inline comments (preserving \\%)."""
    out = []
    for line in content.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("%"):
            out.append("")
            continue
        # Remove inline comments: unescaped % not preceded by backslash
        cleaned = re.sub(r"(?<!\\)%.*$", "", line)
        out.append(cleaned)
    return "\n".join(out)


def _extract_braced_arg(text: str, start: int) -> str:
    """Extract content inside braces starting at position `start` (which should be '{').
    Handles nested braces correctly."""
    if start >= len(text) or text[start] != "{":
        return ""
    depth = 0
    i = start
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
        i += 1
    return text[start + 1:]


def _resolve_inputs(content: str, base_dir: Path) -> str:
    """Recursively resolve \\input{} and \\include{} directives.

    Replaces each directive with the contents of the referenced file.
    Handles .tex extension being optional.
    """
    def _replace_input(m: re.Match) -> str:
        filename = m.group(1).strip()
        if not filename.endswith(".tex"):
            filename += ".tex"
        filepath = base_dir / filename
        if filepath.exists():
            sub_content = filepath.read_text(encoding="utf-8", errors="ignore")
            return _resolve_inputs(sub_content, filepath.parent)
        return m.group(0)

    content = re.sub(r"\\input\{([^}]+)\}", _replace_input, content)
    content = re.sub(r"\\include\{([^}]+)\}", _replace_input, content)
    return content


def parse_tex_file(tex_path: Path) -> DocumentStructure:
    """Parse a .tex file and extract its structure.

    Only counts elements that are *active* in the document — anything inside
    LaTeX comments (full-line ``%`` or inline ``%``) is excluded from figures,
    tables, and citation counts.
    """
    raw_content = tex_path.read_text(encoding="utf-8", errors="ignore")
    resolved_content = _resolve_inputs(raw_content, tex_path.parent)
    content = _strip_comments(resolved_content)
    lines = content.split("\n")

    doc = DocumentStructure(raw_content=raw_content, resolved_content=resolved_content, file_path=tex_path)
    doc.title = _extract_title(content)
    doc.abstract = _extract_abstract(content)
    doc.sections = _extract_sections(content, lines)
    doc.figures = _extract_figures(content, lines)
    doc.tables = _extract_tables(content, lines)
    doc.citations = _extract_citations(content)
    return doc


def _extract_title(content: str) -> str:
    m = re.search(r"\\title\{", content)
    if m:
        return _extract_braced_arg(content, m.end() - 1).strip()
    m = re.search(r"\\title\[.*?\]\{", content)
    if m:
        return _extract_braced_arg(content, m.end() - 1).strip()
    return ""


def _extract_abstract(content: str) -> str:
    m = re.search(
        r"\\begin\{abstract\}(.*?)\\end\{abstract\}", content, re.DOTALL
    )
    return m.group(1).strip() if m else ""


def _extract_sections(content: str, lines: list[str]) -> list[Section]:
    """Extract sections with their content."""
    section_pattern = re.compile(
        r"\\(section|subsection|subsubsection)\*?\{([^}]*)\}"
    )

    section_starts: list[tuple[int, str, str]] = []
    for i, line in enumerate(lines):
        for m in section_pattern.finditer(line):
            section_starts.append((i, m.group(1), m.group(2)))

    sections = []
    for idx, (line_num, level, title) in enumerate(section_starts):
        start = line_num
        end = section_starts[idx + 1][0] - 1 if idx + 1 < len(section_starts) else len(lines) - 1

        # Trim to before \end{document} if present
        body_lines = lines[start + 1 : end + 1]
        body = "\n".join(body_lines)
        end_doc = body.find(r"\end{document}")
        if end_doc != -1:
            body = body[:end_doc]
            end = start + body.count("\n") + 1

        sections.append(Section(
            level=level,
            title=title,
            content=body.strip(),
            line_start=start,
            line_end=end,
        ))
    return sections


def _extract_figures(content: str, lines: list[str]) -> list[Figure]:
    """Extract figure environments."""
    figures = []
    fig_pattern = re.compile(
        r"\\begin\{figure\*?\}(.*?)\\end\{figure\*?\}", re.DOTALL
    )
    for m in fig_pattern.finditer(content):
        body = m.group(1)
        start_pos = m.start()
        end_pos = m.end()

        line_start = content[:start_pos].count("\n")
        line_end = content[:end_pos].count("\n")

        caption = ""
        cap_m = re.search(r"\\caption\{", body)
        if cap_m:
            caption = _extract_braced_arg(body, cap_m.end() - 1)

        label = ""
        lab_m = re.search(r"\\label\{", body)
        if lab_m:
            label = _extract_braced_arg(body, lab_m.end() - 1)

        image_paths = re.findall(r"\\includegraphics(?:\[.*?\])?\{([^}]*)\}", body)

        figures.append(Figure(
            caption=caption,
            label=label,
            image_paths=image_paths,
            raw_latex=m.group(0),
            line_start=line_start,
            line_end=line_end,
        ))
    return figures


def _extract_tables(content: str, lines: list[str]) -> list[Table]:
    """Extract table environments."""
    tables = []
    tbl_pattern = re.compile(
        r"\\begin\{table\*?\}(.*?)\\end\{table\*?\}", re.DOTALL
    )
    for m in tbl_pattern.finditer(content):
        body = m.group(1)
        start_pos = m.start()
        end_pos = m.end()

        line_start = content[:start_pos].count("\n")
        line_end = content[:end_pos].count("\n")

        caption = ""
        cap_m = re.search(r"\\caption\{", body)
        if cap_m:
            caption = _extract_braced_arg(body, cap_m.end() - 1)

        label = ""
        lab_m = re.search(r"\\label\{", body)
        if lab_m:
            label = _extract_braced_arg(body, lab_m.end() - 1)

        tables.append(Table(
            caption=caption,
            label=label,
            raw_latex=m.group(0),
            line_start=line_start,
            line_end=line_end,
        ))
    return tables


def _extract_citations(content: str) -> list[Citation]:
    """Extract citation keys and their surrounding context."""
    citations = []
    cite_pattern = re.compile(r"\\(?:cite|citep|citet|citeauthor)\{([^}]*)\}")
    for m in cite_pattern.finditer(content):
        keys_str = m.group(1)
        start = max(0, m.start() - 80)
        end = min(len(content), m.end() + 80)
        context = content[start:end].replace("\n", " ").strip()
        for key in keys_str.split(","):
            key = key.strip()
            if key:
                citations.append(Citation(key=key, context=context))
    return citations


def get_section_for_polishing(section: Section) -> str:
    """Return the section header + content for polishing, preserving LaTeX structure."""
    header = f"\\{section.level}{{{section.title}}}"
    return f"{header}\n{section.content}"


def replace_section_content(
    full_content: str, section: Section, new_body: str
) -> str:
    """Replace a section's body in the full document content."""
    lines = full_content.split("\n")
    # Keep the section header line, replace the body
    before = lines[: section.line_start + 1]
    after = lines[section.line_end + 1 :]
    return "\n".join(before + new_body.split("\n") + after)
