"""Pre-submission checklist — automated checks for common issues before journal submission."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from core.latex_parser import DocumentStructure


@dataclass
class CheckResult:
    name: str
    category: str
    passed: bool
    message: str
    severity: str = "info"  # "error", "warning", "info", "pass"


def run_checklist(doc: DocumentStructure) -> list[CheckResult]:
    """Run all pre-submission checks and return results."""
    results: list[CheckResult] = []
    content = doc.resolved_content or doc.raw_content

    results.extend(_check_structure(doc))
    results.extend(_check_abstract(doc))
    results.extend(_check_keywords(doc, content))
    results.extend(_check_figures(doc, content))
    results.extend(_check_tables(doc, content))
    results.extend(_check_citations(doc, content))
    results.extend(_check_writing(doc, content))
    results.extend(_check_formatting(content))

    return results


def _check_structure(doc: DocumentStructure) -> list[CheckResult]:
    results = []
    section_titles = [s.title.lower().strip() for s in doc.sections if s.level == "section"]

    expected = ["introduction", "related work", "method", "experiment", "conclusion"]
    alt_names = {
        "introduction": ["introduction", "intro"],
        "related work": ["related work", "background", "literature review", "prior work"],
        "method": ["method", "methodology", "approach", "proposed method", "framework",
                    "model", "system", "architecture", "our approach"],
        "experiment": ["experiment", "experiments", "evaluation", "results",
                       "experimental results", "empirical evaluation"],
        "conclusion": ["conclusion", "conclusions", "concluding remarks",
                       "summary", "discussion", "conclusion and future work"],
    }

    for expected_sec, alternatives in alt_names.items():
        found = any(
            any(alt in t for alt in alternatives)
            for t in section_titles
        )
        if found:
            results.append(CheckResult(
                name=f"章节: {expected_sec.title()}",
                category="文档结构",
                passed=True,
                message=f"找到 {expected_sec.title()} 章节",
                severity="pass",
            ))
        else:
            results.append(CheckResult(
                name=f"章节: {expected_sec.title()}",
                category="文档结构",
                passed=False,
                message=f"未找到 {expected_sec.title()} 相关章节",
                severity="warning",
            ))

    if len(doc.sections) < 3:
        results.append(CheckResult(
            name="章节数量",
            category="文档结构",
            passed=False,
            message=f"仅 {len(doc.sections)} 个章节，建议至少 5 个",
            severity="warning",
        ))

    return results


def _check_abstract(doc: DocumentStructure) -> list[CheckResult]:
    results = []
    if not doc.abstract:
        results.append(CheckResult(
            name="摘要存在性",
            category="摘要",
            passed=False,
            message="未检测到摘要",
            severity="error",
        ))
        return results

    word_count = len(doc.abstract.split())
    if word_count < 100:
        results.append(CheckResult(
            name="摘要长度",
            category="摘要",
            passed=False,
            message=f"摘要仅 {word_count} 词，建议 150-300 词",
            severity="warning",
        ))
    elif word_count > 350:
        results.append(CheckResult(
            name="摘要长度",
            category="摘要",
            passed=False,
            message=f"摘要 {word_count} 词，可能过长（建议 ≤ 300 词）",
            severity="warning",
        ))
    else:
        results.append(CheckResult(
            name="摘要长度",
            category="摘要",
            passed=True,
            message=f"摘要 {word_count} 词，长度合适",
            severity="pass",
        ))

    abs_lower = doc.abstract.lower()
    has_result = any(w in abs_lower for w in ["result", "achiev", "demonstrat", "show", "outperform"])
    if not has_result:
        results.append(CheckResult(
            name="摘要内容：结果",
            category="摘要",
            passed=False,
            message="摘要中似乎缺少实验结果/成果描述",
            severity="warning",
        ))

    return results


KW_PATTERNS = [
    (r"\\keywords\{([^}]*)\}", "\\keywords"),
    (r"\\begin\{keywords\}(.*?)\\end\{keywords\}", "keywords env"),
    (r"\\begin\{IEEEkeywords\}(.*?)\\end\{IEEEkeywords\}", "IEEEkeywords env"),
    (r"\\textbf\{Keywords?\}[:\s]*([^\n]+)", "Keywords bold"),
    (r"\\textit\{Keywords?\}[:\s]*([^\n]+)", "Keywords italic"),
    (r"\\noindent\s*\\textbf\{Keywords?\}[:\s]*([^\n]+)", "Keywords noindent"),
    (r"(?:^|\n)\s*(?:Keywords?|Key\s*words?|KEYWORDS?)[:\s]+([^\n]+)", "Keywords plain"),
]


def extract_keywords_from_tex(content: str) -> list[str]:
    """Extract keywords from LaTeX content. Returns empty list if none found."""
    for pattern, _ in KW_PATTERNS:
        m = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            keywords = [k.strip() for k in re.split(r"[;,·\\\\]", raw) if k.strip()]
            keywords = [re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", k).strip() for k in keywords]
            return [k for k in keywords if k]
    return []


def _check_keywords(doc: DocumentStructure, content: str) -> list[CheckResult]:
    """Check for keywords/key terms section."""
    results = []

    found_keywords = ""
    for pattern, label in KW_PATTERNS:
        m = re.search(pattern, content, re.DOTALL | re.IGNORECASE)
        if m:
            found_keywords = m.group(1).strip()
            break

    if not found_keywords:
        results.append(CheckResult(
            name="关键词",
            category="摘要",
            passed=False,
            message="未检测到关键词（\\keywords{} 或 Keywords: ...）。大多数期刊/会议要求提供关键词。",
            severity="warning",
        ))
        return results

    keywords = [k.strip() for k in re.split(r"[;,·\\\\]", found_keywords) if k.strip()]
    keywords = [re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", k).strip() for k in keywords]
    keywords = [k for k in keywords if k]

    if len(keywords) < 3:
        results.append(CheckResult(
            name="关键词数量",
            category="摘要",
            passed=False,
            message=f"仅 {len(keywords)} 个关键词（{', '.join(keywords)}），建议 3-6 个",
            severity="warning",
        ))
    elif len(keywords) > 8:
        results.append(CheckResult(
            name="关键词数量",
            category="摘要",
            passed=False,
            message=f"有 {len(keywords)} 个关键词，可能过多（建议 3-6 个）",
            severity="info",
        ))
    else:
        results.append(CheckResult(
            name="关键词数量",
            category="摘要",
            passed=True,
            message=f"共 {len(keywords)} 个关键词，数量合适",
            severity="pass",
        ))

    results.append(CheckResult(
        name="关键词提取",
        category="摘要",
        passed=True,
        message=f"提取到关键词: **{', '.join(keywords)}**",
        severity="pass",
    ))

    too_long = [k for k in keywords if len(k.split()) > 4]
    if too_long:
        results.append(CheckResult(
            name="关键词长度",
            category="摘要",
            passed=False,
            message=f"以下关键词过长（>4 词）: {', '.join(too_long)}",
            severity="info",
        ))

    if keywords:
        abs_lower = (doc.abstract or "").lower()
        title_lower = (doc.title or "").lower()
        not_in_text = []
        for kw in keywords:
            kw_lower = kw.lower()
            if kw_lower not in abs_lower and kw_lower not in title_lower:
                body_text = " ".join(s.content.lower() for s in doc.sections[:5])
                if kw_lower not in body_text:
                    not_in_text.append(kw)
        if not_in_text:
            results.append(CheckResult(
                name="关键词相关性",
                category="摘要",
                passed=False,
                message=f"以下关键词未出现在标题/摘要/正文前5节中: {', '.join(not_in_text)}",
                severity="info",
            ))

    return results


def _check_figures(doc: DocumentStructure, content: str) -> list[CheckResult]:
    results = []

    if not doc.figures:
        results.append(CheckResult(
            name="图片数量",
            category="图表",
            passed=False,
            message="未检测到图片环境",
            severity="info",
        ))
        return results

    results.append(CheckResult(
        name="图片数量",
        category="图表",
        passed=True,
        message=f"共 {len(doc.figures)} 个图片",
        severity="pass",
    ))

    all_labels = {f.label for f in doc.figures if f.label}
    all_refs = set(re.findall(r"\\ref\{([^}]+)\}", content))
    unreferenced = all_labels - all_refs
    if unreferenced:
        results.append(CheckResult(
            name="图片引用完整性",
            category="图表",
            passed=False,
            message=f"以下图片标签未在正文中引用: {', '.join(sorted(unreferenced))}",
            severity="warning",
        ))
    else:
        results.append(CheckResult(
            name="图片引用完整性",
            category="图表",
            passed=True,
            message="所有图片均在正文中被引用",
            severity="pass",
        ))

    no_caption = [i for i, f in enumerate(doc.figures, 1) if not f.caption]
    if no_caption:
        results.append(CheckResult(
            name="图片标题",
            category="图表",
            passed=False,
            message=f"图 {', '.join(str(n) for n in no_caption)} 缺少 caption",
            severity="warning",
        ))

    return results


def _check_tables(doc: DocumentStructure, content: str) -> list[CheckResult]:
    results = []

    if not doc.tables:
        return results

    all_labels = {t.label for t in doc.tables if t.label}
    all_refs = set(re.findall(r"\\ref\{([^}]+)\}", content))
    unreferenced = all_labels - all_refs
    if unreferenced:
        results.append(CheckResult(
            name="表格引用完整性",
            category="图表",
            passed=False,
            message=f"以下表格标签未在正文中引用: {', '.join(sorted(unreferenced))}",
            severity="warning",
        ))

    no_caption = [i for i, t in enumerate(doc.tables, 1) if not t.caption]
    if no_caption:
        results.append(CheckResult(
            name="表格标题",
            category="图表",
            passed=False,
            message=f"表 {', '.join(str(n) for n in no_caption)} 缺少 caption",
            severity="warning",
        ))

    return results


def _check_citations(doc: DocumentStructure, content: str) -> list[CheckResult]:
    results = []

    if not doc.citations:
        results.append(CheckResult(
            name="引用数量",
            category="参考文献",
            passed=False,
            message="未检测到任何引用",
            severity="warning",
        ))
        return results

    unique_keys = set(c.key for c in doc.citations)
    results.append(CheckResult(
        name="引用数量",
        category="参考文献",
        passed=True,
        message=f"共 {len(unique_keys)} 个唯一引用",
        severity="pass",
    ))

    bib_keys = set(re.findall(r"\\bibitem\{([^}]+)\}", content))
    bib_match = re.search(r"\\bibliography\{([^}]+)\}", content)
    if bib_match:
        from pathlib import Path
        bib_file = bib_match.group(1).strip()
        if not bib_file.endswith(".bib"):
            bib_file += ".bib"
        if doc.file_path:
            bib_path = doc.file_path.parent / bib_file
            if bib_path.exists():
                bib_content = bib_path.read_text(encoding="utf-8", errors="ignore")
                bib_keys.update(re.findall(r"@\w+\{(\w+),", bib_content))

    undefined = unique_keys - bib_keys if bib_keys else set()
    if undefined:
        results.append(CheckResult(
            name="未定义引用",
            category="参考文献",
            passed=False,
            message=f"以下引用 key 未在参考文献中定义: {', '.join(sorted(list(undefined)[:5]))}{'...' if len(undefined) > 5 else ''}",
            severity="error",
        ))

    return results


def _check_writing(doc: DocumentStructure, content: str) -> list[CheckResult]:
    results = []

    for section in doc.sections:
        if section.is_empty:
            continue
        paragraphs = re.split(r"\n\s*\n", section.content)
        long_paras = [p for p in paragraphs if len(p.split()) > 250]
        if long_paras:
            results.append(CheckResult(
                name=f"段落长度: {section.title}",
                category="写作质量",
                passed=False,
                message=f"「{section.title}」中有 {len(long_paras)} 个超长段落（>250 词），建议拆分",
                severity="info",
            ))

    first_person = len(re.findall(r"\b(I|my|me)\b", content, re.IGNORECASE))
    if first_person > 10:
        results.append(CheckResult(
            name="第一人称使用",
            category="写作质量",
            passed=False,
            message=f"检测到 {first_person} 处第一人称单数（I/my/me），学术写作建议使用 \"we\"",
            severity="info",
        ))

    return results


def _check_formatting(content: str) -> list[CheckResult]:
    results = []

    if r"\maketitle" not in content:
        results.append(CheckResult(
            name="\\maketitle",
            category="格式",
            passed=False,
            message="未找到 \\maketitle 命令",
            severity="info",
        ))

    if r"\begin{document}" not in content:
        results.append(CheckResult(
            name="\\begin{document}",
            category="格式",
            passed=False,
            message="未找到 \\begin{document}",
            severity="error",
        ))

    double_spaces = len(re.findall(r"[^\s]  [^\s]", content))
    if double_spaces > 5:
        results.append(CheckResult(
            name="双空格",
            category="格式",
            passed=False,
            message=f"检测到 {double_spaces} 处连续双空格",
            severity="info",
        ))

    return results
