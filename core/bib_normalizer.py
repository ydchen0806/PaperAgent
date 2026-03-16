"""BibTeX normalizer -- standardize author markers, venue names, entry types, etc.

Handles:
  - Co-first author markers (*, dagger, etc.) -> cleaned or moved to note field
  - Oral / spotlight / best paper tags in venue -> moved to note field
  - Corresponding author markers -> moved to note field
  - Venue name standardization (abbreviations -> full names)
  - Entry type correction (article with booktitle -> inproceedings, etc.)
  - arXiv preprint detection and cleanup
  - Missing field warnings
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Venue database: abbreviation -> (full_name, entry_type)
# ---------------------------------------------------------------------------

VENUE_DB: dict[str, tuple[str, str]] = {
    # --- Top ML/AI Conferences ---
    "neurips": ("Advances in Neural Information Processing Systems (NeurIPS)", "inproceedings"),
    "nips": ("Advances in Neural Information Processing Systems (NeurIPS)", "inproceedings"),
    "icml": ("International Conference on Machine Learning (ICML)", "inproceedings"),
    "iclr": ("International Conference on Learning Representations (ICLR)", "inproceedings"),
    "aaai": ("AAAI Conference on Artificial Intelligence (AAAI)", "inproceedings"),
    "ijcai": ("International Joint Conference on Artificial Intelligence (IJCAI)", "inproceedings"),
    # --- CV ---
    "cvpr": ("IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)", "inproceedings"),
    "iccv": ("IEEE/CVF International Conference on Computer Vision (ICCV)", "inproceedings"),
    "eccv": ("European Conference on Computer Vision (ECCV)", "inproceedings"),
    "wacv": ("IEEE/CVF Winter Conference on Applications of Computer Vision (WACV)", "inproceedings"),
    # --- NLP ---
    "acl": ("Annual Meeting of the Association for Computational Linguistics (ACL)", "inproceedings"),
    "emnlp": ("Conference on Empirical Methods in Natural Language Processing (EMNLP)", "inproceedings"),
    "naacl": ("Annual Conference of the North American Chapter of the ACL (NAACL)", "inproceedings"),
    "coling": ("International Conference on Computational Linguistics (COLING)", "inproceedings"),
    # --- Medical ---
    "miccai": ("Medical Image Computing and Computer Assisted Intervention (MICCAI)", "inproceedings"),
    "ipmi": ("Information Processing in Medical Imaging (IPMI)", "inproceedings"),
    "isbi": ("IEEE International Symposium on Biomedical Imaging (ISBI)", "inproceedings"),
    # --- Signal / Speech ---
    "icassp": ("IEEE International Conference on Acoustics, Speech and Signal Processing (ICASSP)", "inproceedings"),
    "interspeech": ("Annual Conference of the International Speech Communication Association (INTERSPEECH)", "inproceedings"),
    # --- Robotics ---
    "icra": ("IEEE International Conference on Robotics and Automation (ICRA)", "inproceedings"),
    "iros": ("IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS)", "inproceedings"),
    "corl": ("Conference on Robot Learning (CoRL)", "inproceedings"),
    "rss": ("Robotics: Science and Systems (RSS)", "inproceedings"),
    # --- Systems / Data ---
    "sigmod": ("ACM SIGMOD International Conference on Management of Data", "inproceedings"),
    "vldb": ("International Conference on Very Large Data Bases (VLDB)", "inproceedings"),
    "kdd": ("ACM SIGKDD Conference on Knowledge Discovery and Data Mining (KDD)", "inproceedings"),
    "www": ("The Web Conference (WWW)", "inproceedings"),
    "sigir": ("ACM SIGIR Conference on Research and Development in Information Retrieval", "inproceedings"),
    # --- Graphics / Multimedia ---
    "siggraph": ("ACM SIGGRAPH Conference", "inproceedings"),
    "acm mm": ("ACM International Conference on Multimedia (ACM MM)", "inproceedings"),
    "mm": ("ACM International Conference on Multimedia (ACM MM)", "inproceedings"),
    # --- Software Engineering ---
    "icse": ("IEEE/ACM International Conference on Software Engineering (ICSE)", "inproceedings"),
    "fse": ("ACM SIGSOFT Symposium on the Foundations of Software Engineering (FSE)", "inproceedings"),
    # --- Top Journals ---
    "tpami": ("IEEE Transactions on Pattern Analysis and Machine Intelligence", "article"),
    "ieee tpami": ("IEEE Transactions on Pattern Analysis and Machine Intelligence", "article"),
    "ijcv": ("International Journal of Computer Vision", "article"),
    "tmlr": ("Transactions on Machine Learning Research", "article"),
    "jmlr": ("Journal of Machine Learning Research", "article"),
    "nature": ("Nature", "article"),
    "science": ("Science", "article"),
    "nature medicine": ("Nature Medicine", "article"),
    "nature methods": ("Nature Methods", "article"),
    "lancet": ("The Lancet", "article"),
    "tmm": ("IEEE Transactions on Multimedia", "article"),
    "tmi": ("IEEE Transactions on Medical Imaging", "article"),
    "ieee tmi": ("IEEE Transactions on Medical Imaging", "article"),
    "media": ("Medical Image Analysis", "article"),
    "medical image analysis": ("Medical Image Analysis", "article"),
    "tip": ("IEEE Transactions on Image Processing", "article"),
    "ieee tip": ("IEEE Transactions on Image Processing", "article"),
    "tcsvt": ("IEEE Transactions on Circuits and Systems for Video Technology", "article"),
    "tnnls": ("IEEE Transactions on Neural Networks and Learning Systems", "article"),
    "pr": ("Pattern Recognition", "article"),
    "pattern recognition": ("Pattern Recognition", "article"),
    "neurocomputing": ("Neurocomputing", "article"),
    "ieee jbhi": ("IEEE Journal of Biomedical and Health Informatics", "article"),
    # --- Findings / Workshop variants ---
    "acl findings": ("Findings of the Association for Computational Linguistics: ACL", "inproceedings"),
    "emnlp findings": ("Findings of the Association for Computational Linguistics: EMNLP", "inproceedings"),
    "naacl findings": ("Findings of the Association for Computational Linguistics: NAACL", "inproceedings"),
}

_VENUE_TAG_RE = re.compile(
    r"\s*[\(\[]\s*(oral|spotlight|best paper|best student paper|"
    r"honorable mention|award|poster|findings|late-breaking)"
    r"\s*[\)\]]\s*",
    re.IGNORECASE,
)

_AUTHOR_MARKER_RE = re.compile(
    r"(\*+|\\textsuperscript\{[^}]*\}|\\thanks\{[^}]*\}|\\footnote\{[^}]*\})",
)

_ARXIV_RE = re.compile(r"arxiv\s+preprint\s+arxiv[:\s]*(\d{4}\.\d+)", re.IGNORECASE)
_ARXIV_JOURNAL_RE = re.compile(r"arxiv\s+preprint", re.IGNORECASE)


@dataclass
class NormChange:
    """One normalization change applied to a bib entry."""
    key: str
    field_name: str
    old_value: str
    new_value: str
    reason: str


@dataclass
class NormResult:
    """Result of normalizing a complete .bib file."""
    normalized_bib: str
    changes: list[NormChange] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def changed_count(self) -> int:
        return len(set(c.key for c in self.changes))


@dataclass
class NormOptions:
    """Per-feature toggles for normalization."""
    clean_author_markers: bool = True
    extract_venue_tags: bool = True
    expand_venues: bool = True
    fix_entry_types: bool = True
    standardize_arxiv: bool = True
    fix_tech_report: bool = True


def normalize_bib(
    bib_text: str,
    expand_venues: bool = True,
    options: Optional[NormOptions] = None,
) -> NormResult:
    """Normalize a full .bib file string. Returns NormResult."""
    if options is None:
        options = NormOptions(expand_venues=expand_venues)
    else:
        options.expand_venues = expand_venues if options.expand_venues else False

    result = NormResult(normalized_bib="", changes=[], warnings=[])
    entries: list[str] = []
    raw_entries = _split_bib_entries(bib_text)

    for raw_entry in raw_entries:
        normalized, changes, warnings = _normalize_entry(raw_entry, options)
        entries.append(normalized)
        result.changes.extend(changes)
        result.warnings.extend(warnings)

    result.normalized_bib = "\n\n".join(entries) + "\n"
    return result


def _split_bib_entries(bib_text: str) -> list[str]:
    """Split bib text into individual entry strings."""
    entries: list[str] = []
    current: list[str] = []
    depth = 0
    in_entry = False

    for line in bib_text.split("\n"):
        if re.match(r"^\s*@\w+\s*\{", line) and not in_entry:
            if current and not in_entry:
                preamble = "\n".join(current).strip()
                if preamble:
                    entries.append(preamble)
                current = []
            in_entry = True
            depth = 0

        if in_entry:
            current.append(line)
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                entries.append("\n".join(current))
                current = []
                in_entry = False
        else:
            current.append(line)

    if current:
        tail = "\n".join(current).strip()
        if tail:
            entries.append(tail)

    return entries


def _normalize_entry(raw: str, opts: NormOptions) -> tuple[str, list[NormChange], list[str]]:
    """Normalize a single bib entry."""
    changes: list[NormChange] = []
    warnings: list[str] = []

    header_m = re.match(r"^\s*@(\w+)\s*\{\s*([^,\s]+)\s*,", raw)
    if not header_m:
        return raw, changes, warnings

    entry_type = header_m.group(1).lower()
    key = header_m.group(2)
    fields = _parse_fields(raw)

    # 1. Clean author markers
    if opts.clean_author_markers and "author" in fields:
        cleaned_author, markers = _clean_author_field(fields["author"])
        if markers:
            changes.append(NormChange(
                key=key, field_name="author",
                old_value=fields["author"], new_value=cleaned_author,
                reason="移除作者标记: " + ", ".join(markers),
            ))
            fields["author"] = cleaned_author
            marker_note = _build_marker_note(markers)
            if marker_note:
                existing_note = fields.get("note", "")
                fields["note"] = (existing_note + ". " + marker_note).strip(". ")

    # 2. Extract venue tags (oral, spotlight, etc.)
    if opts.extract_venue_tags:
        for venue_field in ("journal", "booktitle"):
            if venue_field in fields:
                cleaned_venue, tags = _extract_venue_tags(fields[venue_field])
                if tags:
                    changes.append(NormChange(
                        key=key, field_name=venue_field,
                        old_value=fields[venue_field], new_value=cleaned_venue,
                        reason="提取标签到 note: " + ", ".join(tags),
                    ))
                    fields[venue_field] = cleaned_venue
                    tag_str = ", ".join(t.capitalize() for t in tags)
                    existing_note = fields.get("note", "")
                    fields["note"] = (existing_note + ". " + tag_str).strip(". ")

    # 3. Standardize venue names
    if opts.expand_venues:
        for venue_field in ("journal", "booktitle"):
            if venue_field in fields:
                std_venue, std_type = _standardize_venue(fields[venue_field])
                if std_venue and std_venue != fields[venue_field]:
                    changes.append(NormChange(
                        key=key, field_name=venue_field,
                        old_value=fields[venue_field], new_value=std_venue,
                        reason="标准化会议/期刊名称",
                    ))
                    fields[venue_field] = std_venue
                    if std_type and std_type != entry_type:
                        changes.append(NormChange(
                            key=key, field_name="entry_type",
                            old_value=entry_type, new_value=std_type,
                            reason="修正条目类型: @" + entry_type + " -> @" + std_type,
                        ))
                        entry_type = std_type

    # 4. Fix entry type / field mismatches
    if opts.fix_entry_types:
        entry_type, fields, et_changes, et_warns = _fix_entry_type(
            entry_type, key, fields, opts.standardize_arxiv, opts.fix_tech_report,
        )
        changes.extend(et_changes)
        warnings.extend(et_warns)

    # 5. Check missing fields
    if entry_type == "article" and "journal" not in fields:
        warnings.append("[" + key + "] @article 缺少 journal 字段")
    if entry_type == "inproceedings" and "booktitle" not in fields:
        warnings.append("[" + key + "] @inproceedings 缺少 booktitle 字段")
    if "year" not in fields:
        warnings.append("[" + key + "] 缺少 year 字段")

    normalized = _rebuild_entry(entry_type, key, fields)
    return normalized, changes, warnings


def _fix_entry_type(
    entry_type: str, key: str, fields: dict[str, str],
    do_arxiv: bool = True, do_techreport: bool = True,
) -> tuple[str, dict[str, str], list[NormChange], list[str]]:
    """Fix entry type / field mismatches."""
    changes: list[NormChange] = []
    warnings: list[str] = []

    # article with booktitle but no journal -> inproceedings
    if entry_type == "article" and "booktitle" in fields and "journal" not in fields:
        changes.append(NormChange(
            key=key, field_name="entry_type",
            old_value="article", new_value="inproceedings",
            reason="article 使用 booktitle -> 修正为 inproceedings",
        ))
        entry_type = "inproceedings"

    # article with journal that is actually a conference
    if entry_type == "article" and "journal" in fields:
        journal_lower = fields["journal"].lower().strip()

        # arXiv preprint
        if do_arxiv and _ARXIV_JOURNAL_RE.search(journal_lower):
            arxiv_m = _ARXIV_RE.search(fields["journal"])
            if arxiv_m:
                fields["eprint"] = arxiv_m.group(1)
                fields["archiveprefix"] = "arXiv"
                changes.append(NormChange(
                    key=key, field_name="journal",
                    old_value=fields["journal"], new_value="arXiv preprint",
                    reason="标准化 arXiv 预印本格式",
                ))
                fields["journal"] = "arXiv preprint"

        # Technical Report
        if do_techreport and journal_lower in ("technical report", "tech report", "tech. report"):
            changes.append(NormChange(
                key=key, field_name="entry_type",
                old_value=entry_type, new_value="techreport",
                reason="Technical Report -> @techreport",
            ))
            entry_type = "techreport"
            del fields["journal"]

        # Conference name used as journal
        for abbr, (full_name, expected_type) in VENUE_DB.items():
            if journal_lower == abbr and expected_type == "inproceedings":
                changes.append(NormChange(
                    key=key, field_name="entry_type",
                    old_value="article", new_value="inproceedings",
                    reason="期刊名 " + fields["journal"] + " 实际是会议 -> 修正",
                ))
                entry_type = "inproceedings"
                fields["booktitle"] = full_name
                del fields["journal"]
                break

    # inproceedings with journal but no booktitle
    if entry_type == "inproceedings" and "journal" in fields and "booktitle" not in fields:
        changes.append(NormChange(
            key=key, field_name="field_rename",
            old_value="journal", new_value="booktitle",
            reason="inproceedings 应使用 booktitle 而非 journal",
        ))
        fields["booktitle"] = fields.pop("journal")

    return entry_type, fields, changes, warnings


def _parse_fields(raw: str) -> dict[str, str]:
    """Parse BibTeX fields from a raw entry string, handling nested braces."""
    fields: dict[str, str] = {}
    body_m = re.search(r"@\w+\s*\{[^,]*,(.*)$", raw, re.DOTALL)
    if not body_m:
        return fields

    body = body_m.group(1)
    for m in re.finditer(r"(\w+)\s*=\s*\{", body):
        fname = m.group(1).lower()
        start = m.end()
        depth = 1
        i = start
        while i < len(body) and depth > 0:
            if body[i] == "{":
                depth += 1
            elif body[i] == "}":
                depth -= 1
            i += 1
        fields[fname] = body[start:i - 1].strip()
    return fields


def _clean_author_field(author: str) -> tuple[str, list[str]]:
    """Remove co-first / corresponding markers from author field."""
    found = _AUTHOR_MARKER_RE.findall(author)
    if found:
        markers = list(set(found))
        cleaned = _AUTHOR_MARKER_RE.sub("", author)
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        cleaned = re.sub(r"\s+,", ",", cleaned)
        cleaned = cleaned.strip()
        return cleaned, markers
    return author, []


def _build_marker_note(markers: list[str]) -> str:
    """Build a note string explaining author contributions."""
    parts: list[str] = []
    if any("*" in m for m in markers):
        parts.append("Equal contribution")
    for m in markers:
        if "dagger" in m.lower() or m in ("\u2020", "\u2021"):
            parts.append("Corresponding author")
            break
    return ". ".join(parts)


def _extract_venue_tags(venue: str) -> tuple[str, list[str]]:
    """Extract (oral), (spotlight) etc. from venue string."""
    tags: list[str] = []
    for m in _VENUE_TAG_RE.finditer(venue):
        tags.append(m.group(1).strip())
    cleaned = _VENUE_TAG_RE.sub("", venue).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned, tags


def _standardize_venue(venue: str) -> tuple[Optional[str], Optional[str]]:
    """Look up venue in the database. Returns (full_name, entry_type) or (None, None)."""
    lookup = venue.strip().lower()
    lookup = re.sub(r"\s+", " ", lookup)
    lookup = re.sub(r"\b(proceedings of( the)?|proc\.|in)\b", "", lookup).strip()
    lookup = re.sub(r"[{}]", "", lookup).strip()
    lookup = re.sub(r"\d{4}\s*$", "", lookup).strip()

    if lookup in VENUE_DB:
        return VENUE_DB[lookup]

    for abbr, (full_name, etype) in VENUE_DB.items():
        if lookup == abbr or lookup == abbr.replace(" ", ""):
            return full_name, etype

    for abbr, (full_name, etype) in VENUE_DB.items():
        if re.search(r"\b" + re.escape(abbr) + r"\b", lookup, re.IGNORECASE):
            if "workshop" in lookup and "workshop" not in abbr:
                return None, None
            if "findings" in lookup and "findings" not in abbr:
                fk = abbr + " findings"
                if fk in VENUE_DB:
                    return VENUE_DB[fk]
                return None, None
            return full_name, etype

    return None, None


def _rebuild_entry(entry_type: str, key: str, fields: dict[str, str]) -> str:
    """Rebuild a formatted BibTeX entry from parsed components."""
    field_order = [
        "title", "author", "journal", "booktitle", "year",
        "volume", "number", "pages", "publisher", "organization",
        "doi", "url", "eprint", "archiveprefix", "primaryclass",
        "note",
    ]
    lines = ["@" + entry_type + "{" + key + ","]

    ordered_keys: list[str] = []
    for f in field_order:
        if f in fields:
            ordered_keys.append(f)
    for f in sorted(fields.keys()):
        if f not in ordered_keys:
            ordered_keys.append(f)

    for i, fname in enumerate(ordered_keys):
        val = fields[fname]
        if not val and fname not in ("title", "author", "year"):
            continue
        comma = "," if i < len(ordered_keys) - 1 else ""
        lines.append("  " + fname + " = {" + val + "}" + comma)

    lines.append("}")
    return "\n".join(lines)


def normalize_bib_file(
    bib_path: str,
    expand_venues: bool = True,
    options: Optional[NormOptions] = None,
) -> NormResult:
    """Read, normalize, and overwrite a .bib file. Returns NormResult."""
    from pathlib import Path
    p = Path(bib_path)
    content = p.read_text(encoding="utf-8", errors="ignore")
    result = normalize_bib(content, expand_venues=expand_venues, options=options)
    p.write_text(result.normalized_bib, encoding="utf-8")
    return result
