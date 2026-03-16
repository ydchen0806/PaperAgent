"""Tools for compiling LaTeX, cleaning for arXiv, and packaging submissions.

Includes: compile, .bbl generation, metadata extraction, package sanitization,
\\input/\\include flattening, arXiv packaging, and Playwright-based auto-upload.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import Any, Optional

_log = logging.getLogger("paperagent.arxiv")

# ---------------------------------------------------------------------------
# LaTeX compilation
# ---------------------------------------------------------------------------


def compile_latex(
    tex_path: Path,
    output_dir: Optional[Path] = None,
    engine: str = "pdflatex",
    timeout: int = 120,
) -> tuple[bool, str, Optional[Path]]:
    """Compile a .tex file to PDF.

    Returns (success, log_output, pdf_path).
    """
    tex_path = Path(tex_path)
    if output_dir is None:
        output_dir = tex_path.parent

    latexmk = shutil.which("latexmk")
    if latexmk:
        cmd = [
            latexmk, f"-{engine}", "-interaction=nonstopmode",
            "-file-line-error", f"-outdir={output_dir}",
            str(tex_path),
        ]
    else:
        cmd = [
            engine, "-interaction=nonstopmode",
            "-file-line-error", f"-output-directory={output_dir}",
            str(tex_path),
        ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True, text=True,
            timeout=timeout,
            cwd=str(tex_path.parent),
        )
        log = result.stdout + "\n" + result.stderr

        pdf_name = tex_path.stem + ".pdf"
        pdf_path = output_dir / pdf_name
        if pdf_path.exists():
            return True, log, pdf_path

        for _ in range(2):
            subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=str(tex_path.parent))
        if pdf_path.exists():
            return True, log, pdf_path

        return False, log, None
    except FileNotFoundError:
        return False, f"编译器未找到: {engine}。请安装 TeX Live 或 MiKTeX。", None
    except subprocess.TimeoutExpired:
        return False, f"编译超时（{timeout}s）。请检查 .tex 文件是否有死循环。", None


def check_latex_installation() -> dict[str, bool]:
    """Check which LaTeX tools are available."""
    tools = {}
    for name in ["pdflatex", "xelatex", "lualatex", "latexmk", "bibtex", "biber"]:
        tools[name] = shutil.which(name) is not None
    return tools


# ---------------------------------------------------------------------------
# .bbl generation  (Task 2)
# ---------------------------------------------------------------------------


def detect_bib_backend(tex_content: str) -> str:
    """Detect bibliography backend from tex content.

    Returns 'biber', 'bibtex', or 'none'.
    """
    if re.search(r"\\addbibresource\s*\{", tex_content):
        return "biber"
    if re.search(r"\\bibliography\s*\{", tex_content):
        return "bibtex"
    if re.search(r"\\begin\{thebibliography\}", tex_content):
        return "none"
    bib_match = re.search(r"\\usepackage(\[[^\]]*\])?\{biblatex\}", tex_content)
    if bib_match:
        return "biber"
    return "bibtex"


def generate_bbl(
    tex_path: Path,
    engine: str = "pdflatex",
    timeout: int = 180,
) -> tuple[bool, str, Optional[Path]]:
    """Run the full compile chain to produce a .bbl file.

    Executes: engine -> bibtex/biber -> engine -> engine.
    Returns (success, log, bbl_path).
    """
    tex_path = Path(tex_path)
    content = tex_path.read_text(encoding="utf-8", errors="ignore")
    backend = detect_bib_backend(content)

    if backend == "none":
        return True, "文档使用 thebibliography 环境，无需生成 .bbl。", None

    bib_tool = backend
    if shutil.which(bib_tool) is None:
        return False, f"未找到 {bib_tool}，请安装 TeX Live。", None
    if shutil.which(engine) is None:
        return False, f"未找到 {engine}，请安装 TeX Live。", None

    cwd = str(tex_path.parent)
    stem = tex_path.stem
    logs: list[str] = []

    def _run(cmd: list[str], label: str) -> bool:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
            logs.append(f"--- {label} ---\n{r.stdout}\n{r.stderr}")
            return r.returncode == 0
        except subprocess.TimeoutExpired:
            logs.append(f"--- {label} ---\nTimeout ({timeout}s)")
            return False
        except FileNotFoundError as e:
            logs.append(f"--- {label} ---\n{e}")
            return False

    engine_cmd = [engine, "-interaction=nonstopmode", "-file-line-error", str(tex_path)]
    bib_cmd = [bib_tool, stem]

    _run(engine_cmd, f"{engine} (1st pass)")
    _run(bib_cmd, bib_tool)
    _run(engine_cmd, f"{engine} (2nd pass)")
    _run(engine_cmd, f"{engine} (3rd pass)")

    bbl_path = tex_path.parent / f"{stem}.bbl"
    full_log = "\n".join(logs)

    if bbl_path.exists() and bbl_path.stat().st_size > 0:
        return True, full_log, bbl_path
    return False, full_log, None


# ---------------------------------------------------------------------------
# Metadata extraction  (Task 1)
# ---------------------------------------------------------------------------

ARXIV_CATEGORIES = [
    "cs.CV", "cs.AI", "cs.CL", "cs.LG", "cs.RO", "cs.SE", "cs.NE", "cs.IR",
    "cs.MM", "cs.HC", "cs.CR", "cs.DC", "cs.DS", "cs.GT", "cs.IT", "cs.MA",
    "cs.NI", "cs.PL", "cs.SY", "cs.DB",
    "eess.IV", "eess.SP", "eess.AS", "eess.SY",
    "stat.ML", "stat.ME", "stat.TH",
    "math.OC", "math.ST", "math.NA",
    "physics.comp-ph", "physics.data-an",
    "q-bio.QM", "q-fin.ST",
]


def _extract_authors_from_tex(content: str) -> str:
    """Extract author names from \\author{...} command (plain string)."""
    authors_list = extract_author_list(content)
    return ", ".join(
        f"{a.get('first_name', '')} {a.get('last_name', '')}".strip() or a.get("full_name", "")
        for a in authors_list
    ) if authors_list else ""


def _extract_braced(content: str, start: int) -> tuple[str, int]:
    """Extract content of balanced braces starting at start. Returns (content, end_pos)."""
    if start >= len(content) or content[start] != "{":
        return "", start
    depth = 1
    i = start + 1
    while i < len(content) and depth > 0:
        if content[i] == "{":
            depth += 1
        elif content[i] == "}":
            depth -= 1
        i += 1
    return content[start + 1 : i - 1], i


def _parse_name_to_first_last(name: str) -> tuple[str, str]:
    """Split 'Zhenyu Yu' -> (Zhenyu, Yu), 'Yu, Zhenyu' -> (Zhenyu, Yu)."""
    name = name.strip()
    if not name:
        return "", ""
    if "," in name:
        p = name.split(",", 1)
        return (p[1].strip(), p[0].strip()) if len(p) > 1 else (p[0].strip(), "")
    parts = name.split()
    if len(parts) >= 2:
        return " ".join(parts[:-1]), parts[-1]
    return name, ""


def _make_author(fn: str, ln: str, email: str = "", orcid: str = "",
                  affiliation: str = "", country: str = "",
                  corresponding: bool = False) -> dict[str, Any]:
    return {
        "first_name": fn, "last_name": ln,
        "full_name": f"{fn} {ln}".strip(),
        "email": email, "orcid": orcid,
        "affiliation": affiliation, "country": country,
        "corresponding": corresponding,
    }


def _clean_name(raw: str) -> str:
    """Strip LaTeX decorators from a name string."""
    s = re.sub(r"\\textsuperscript\s*\{[^}]*\}", "", raw)
    s = re.sub(r"\\footnote\s*\{[^}]*\}", "", s)
    s = re.sub(r"\\thanks\s*\{[^}]*\}", "", s)
    s = re.sub(r"\\[a-zA-Z]+\s*\{[^}]*\}", "", s)
    s = re.sub(r"[{}\\~^]", " ", s)
    s = re.sub(r"\*", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _extract_kv_field(block: str, key: str) -> str:
    """Extract value for key=... or key={...} from a LaTeX options block."""
    m = re.search(rf"{key}\s*=\s*\{{([^}}]*)\}}", block)
    if m:
        return m.group(1).strip()
    m = re.search(rf"{key}\s*=\s*([^,}}]+)", block)
    return m.group(1).strip() if m else ""


def _extract_ieee_authors(content: str) -> list[dict[str, Any]]:
    """Parse IEEE format: IEEEauthorblockN + IEEEauthorblockA + IEEEauthorrefmark."""
    authors: list[dict[str, Any]] = []
    ref_to_aff: dict[str, str] = {}
    ref_to_email: dict[str, str] = {}

    for aff_m in re.finditer(r"\\IEEEauthorblockA\s*\{", content):
        block, _ = _extract_braced(content, aff_m.end() - 1)
        ref_m = re.search(r"\\IEEEauthorrefmark\s*\{(\d+)\}", block)
        ref = ref_m.group(1).strip() if ref_m else ""
        rest = re.sub(r"\\IEEEauthorrefmark\s*\{\d+\}", "", block).strip()
        email_m = re.search(r"[Ee]mail:\s*([^\s,}]+@[^\s,}]+)", rest)
        if email_m:
            ref_to_email[ref] = email_m.group(1).strip()
            rest = re.sub(r",?\s*[Ee]mail:\s*[^\s,}]+@[^\s,}]+", "", rest).strip()
        rest = re.sub(r"\\\\", " ", rest)
        rest = re.sub(r"\\[a-zA-Z]+\s*(\{[^}]*\})*", "", rest)
        rest = re.sub(r"[{}]", "", rest)
        rest = re.sub(r"\s+", " ", rest).strip().strip(",; ")
        if rest:
            ref_to_aff[ref] = rest

    name_refs: list[tuple[str, str]] = []
    for nb_m in re.finditer(r"\\IEEEauthorblockN\s*\{", content):
        inner, _ = _extract_braced(content, nb_m.end() - 1)
        segments = re.split(r",\s*(?=[A-Z])", inner)
        for seg in segments:
            seg = seg.strip()
            if not seg:
                continue
            ref_m = re.search(r"\\IEEEauthorrefmark\s*\{(\d+)\}", seg)
            ref = ref_m.group(1).strip() if ref_m else ""
            name_part = _clean_name(re.sub(r"\\IEEEauthorrefmark\s*\{\d+\}", "", seg))
            if name_part and len(name_part) > 1:
                name_refs.append((name_part, ref))

    seen: set[str] = set()
    for name, ref in name_refs:
        if not name or name in seen:
            continue
        seen.add(name)
        fn, ln = _parse_name_to_first_last(name)
        authors.append(_make_author(fn, ln,
                                    email=ref_to_email.get(ref, ""),
                                    affiliation=ref_to_aff.get(ref, ""),
                                    corresponding=False))
    return authors


def _extract_elsevier_authors(content: str) -> list[dict[str, Any]]:
    r"""Parse Elsevier/numbered format: \author[N]{Name} + \affiliation[N]{organization=...}
    Also handles \cortext, \corref, \ead{email}."""
    authors: list[dict[str, Any]] = []

    aff_map: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"\\affiliation\s*\[([^\]]*)\]\s*\{", content):
        label = m.group(1).strip()
        body, _ = _extract_braced(content, m.end() - 1)
        aff_map[label] = {
            "organization": _extract_kv_field(body, "organization"),
            "city": _extract_kv_field(body, "city"),
            "country": _extract_kv_field(body, "country"),
            "addressline": _extract_kv_field(body, "addressline"),
            "state": _extract_kv_field(body, "state"),
        }

    cor_emails: dict[str, str] = {}
    for m in re.finditer(r"\\cortext\s*\[([^\]]*)\]\s*\{", content):
        label = m.group(1).strip()
        body, _ = _extract_braced(content, m.end() - 1)
        email_m = re.search(r"[\w.+-]+@[\w.-]+\.\w+", body)
        if email_m:
            cor_emails[label] = email_m.group(0)

    ead_list: list[str] = []
    for m in re.finditer(r"\\ead\s*\{([^}]*)\}", content):
        ead_list.append(m.group(1).strip())
    ead_idx = 0

    for m in re.finditer(r"\\author\s*(?:\[([^\]]*)\])?\s*\{", content):
        label = (m.group(1) or "").strip()
        name_raw, end_pos = _extract_braced(content, m.end() - 1)
        is_corresponding = "\\corref" in name_raw or "*" in name_raw
        name = _clean_name(name_raw)
        if not name or len(name) < 2:
            continue

        fn, ln = _parse_name_to_first_last(name)
        aff_info = aff_map.get(label, {})
        org = aff_info.get("organization", "")
        city = aff_info.get("city", "")
        country = aff_info.get("country", "")
        aff_parts = [p for p in [org, city] if p]
        affiliation = ", ".join(aff_parts)

        email = ""
        if is_corresponding:
            for cl, ce in cor_emails.items():
                email = ce
                break
        if not email and ead_idx < len(ead_list):
            email = ead_list[ead_idx]
            ead_idx += 1

        authors.append(_make_author(fn, ln, email=email,
                                    affiliation=affiliation,
                                    country=country,
                                    corresponding=is_corresponding))
    return authors


def _extract_authblk_authors(content: str) -> list[dict[str, Any]]:
    r"""Parse authblk format: \author[N]{Name} + \affil[N]{text}."""
    authors: list[dict[str, Any]] = []

    affil_map: dict[str, str] = {}
    for m in re.finditer(r"\\affil\s*(?:\[([^\]]*)\])?\s*\{", content):
        label = (m.group(1) or str(len(affil_map) + 1)).strip()
        body, _ = _extract_braced(content, m.end() - 1)
        body = re.sub(r"\\[a-zA-Z]+\s*(\{[^}]*\})?", "", body)
        body = re.sub(r"[{}]", "", body)
        affil_map[label] = re.sub(r"\s+", " ", body).strip()

    for m in re.finditer(r"\\author\s*(?:\[([^\]]*)\])?\s*\{", content):
        labels = [l.strip() for l in (m.group(1) or "").split(",") if l.strip()]
        name_raw, _ = _extract_braced(content, m.end() - 1)
        is_corresponding = "*" in name_raw or "\\corref" in name_raw
        name = _clean_name(name_raw)
        if not name or len(name) < 2:
            continue
        fn, ln = _parse_name_to_first_last(name)
        aff = "; ".join(affil_map.get(l, "") for l in labels if affil_map.get(l))
        authors.append(_make_author(fn, ln, affiliation=aff,
                                    corresponding=is_corresponding))
    return authors


def _extract_acm_authors(content: str) -> list[dict[str, Any]]:
    r"""Parse ACM format: \author{Name} \authornote{} \affiliation{\institution{}} \email{}."""
    authors: list[dict[str, Any]] = []
    pattern = r"\\author\s*\{"
    positions = [(m.start(), m.end()) for m in re.finditer(pattern, content)]
    if not positions:
        return authors

    for idx, (start, end) in enumerate(positions):
        name_raw, name_end = _extract_braced(content, end - 1)
        name = _clean_name(name_raw)
        if not name or len(name) < 2:
            continue

        boundary = positions[idx + 1][0] if idx + 1 < len(positions) else min(name_end + 2000, len(content))
        region = content[name_end:boundary]

        email = ""
        email_m = re.search(r"\\email\s*\{([^}]*)\}", region)
        if email_m:
            email = email_m.group(1).strip()

        orcid = ""
        orcid_m = re.search(r"\\orcid\s*\{([^}]*)\}", region)
        if orcid_m:
            orcid = orcid_m.group(1).strip()

        affiliation = ""
        country = ""
        aff_m = re.search(r"\\affiliation\s*\{", region)
        if aff_m:
            aff_body, _ = _extract_braced(region, aff_m.end() - 1)
            inst_m = re.search(r"\\institution\s*\{([^}]*)\}", aff_body)
            if inst_m:
                affiliation = inst_m.group(1).strip()
            country_m = re.search(r"\\country\s*\{([^}]*)\}", aff_body)
            if country_m:
                country = country_m.group(1).strip()

        corresponding = "\\authornote" in region and "corresponding" in region.lower()
        fn, ln = _parse_name_to_first_last(name)
        authors.append(_make_author(fn, ln, email=email, orcid=orcid,
                                    affiliation=affiliation, country=country,
                                    corresponding=corresponding))
    return authors


def _extract_standard_authors(content: str) -> list[dict[str, Any]]:
    r"""Parse standard format: \author{Name1 \and Name2} with \thanks, \inst, \institute."""
    authors: list[dict[str, Any]] = []
    m = re.search(r"\\author\s*\{", content)
    if not m:
        return authors
    raw, _ = _extract_braced(content, m.end() - 1)
    raw_flat = raw.replace("\n", " ")

    institutes: dict[str, str] = {}
    for inst_m in re.finditer(r"\\institute\s*\{", content):
        body, _ = _extract_braced(content, inst_m.end() - 1)
        parts = re.split(r"\\and\b", body)
        for i, p in enumerate(parts, 1):
            p = re.sub(r"\\[a-zA-Z]+\s*(\{[^}]*\})?", "", p)
            p = re.sub(r"[{}]", "", p)
            institutes[str(i)] = re.sub(r"\s+", " ", p).strip()

    author_blocks = re.split(r"\\and\b", raw_flat)
    for block in author_blocks:
        block = block.strip()
        if not block:
            continue

        email, orcid, affiliation, corresponding = "", "", "", False

        thanks = re.findall(r"\\thanks\s*\{([^}]*)\}", block)
        for t in thanks:
            t = t.strip()
            if "corresponding" in t.lower() or "通讯" in t:
                corresponding = True
            em = re.search(r"[\w.+-]+@[\w.-]+\.\w+", t)
            if em:
                email = em.group(0)

        email_m = re.search(r"\\email\s*\{([^}]*)\}", block)
        if email_m:
            email = email_m.group(1).strip()
        orcid_m = re.search(r"\\orcid\s*\{([^}]*)\}", block)
        if orcid_m:
            orcid = orcid_m.group(1).strip()
        inst_refs = re.findall(r"\\inst\s*\{([^}]*)\}", block)
        if inst_refs:
            affiliation = "; ".join(institutes.get(r, "") for r in inst_refs if institutes.get(r))

        name = _clean_name(block)
        if not name:
            continue
        fn, ln = _parse_name_to_first_last(name)
        authors.append(_make_author(fn, ln, email=email, orcid=orcid,
                                    affiliation=affiliation,
                                    corresponding=corresponding))
    return authors


def extract_author_list(content: str) -> list[dict[str, Any]]:
    """Extract structured author info from LaTeX source.

    Supports: IEEE, Elsevier, authblk, ACM, standard \\and formats.
    """
    if "IEEEauthorblock" in content:
        result = _extract_ieee_authors(content)
        if result:
            return result

    has_affiliation_cmd = bool(re.search(r"\\affiliation\s*\[", content))
    has_affil_cmd = bool(re.search(r"\\affil\s*\[", content))
    has_multiple_author = len(re.findall(r"\\author\s*(?:\[[^\]]*\])?\s*\{", content)) > 1

    if has_affiliation_cmd and has_multiple_author:
        result = _extract_elsevier_authors(content)
        if result:
            return result

    if has_affil_cmd:
        result = _extract_authblk_authors(content)
        if result:
            return result

    acm_signals = ("\\affiliation" in content and "\\institution" in content) or "\\authornote" in content
    if acm_signals and has_multiple_author:
        result = _extract_acm_authors(content)
        if result:
            return result

    return _extract_standard_authors(content)


def _extract_keywords_from_tex(content: str) -> str:
    """Extract keywords from various LaTeX keyword formats."""
    from agents.checklist_agent import extract_keywords_from_tex
    kws = extract_keywords_from_tex(content)
    return ", ".join(kws) if kws else ""


def extract_arxiv_metadata(
    doc: Any,
    tex_content: str,
    model: str = "",
    provider: Optional[str] = None,
) -> dict[str, Any]:
    """Extract arXiv submission metadata from a parsed document.

    Pulls title, abstract, authors from the tex source. If *model* is provided,
    uses AI to recommend an arXiv category.
    """
    title = getattr(doc, "title", "") or ""
    abstract = getattr(doc, "abstract", "") or ""
    authors = _extract_authors_from_tex(tex_content)
    keywords = _extract_keywords_from_tex(tex_content)

    category = ""
    ai_categories: list[str] = []
    if model and (title or abstract):
        try:
            from core.llm_router import call_llm

            combined_prompt_parts = []

            combined_prompt_parts.append(
                f"Given the following paper title and abstract, suggest the top 3 most "
                f"appropriate arXiv categories from this list:\n"
                f"{', '.join(ARXIV_CATEGORIES)}\n\n"
                f"Title: {title}\n"
                f"Abstract: {abstract[:1500]}\n\n"
            )

            if not keywords:
                combined_prompt_parts.append(
                    f"Also extract 5 academic keywords from this paper.\n\n"
                )

            combined_prompt_parts.append(
                "Reply in this exact format:\n"
                "CATEGORIES: cs.CV, cs.AI, cs.LG\n"
                "KEYWORDS: keyword1, keyword2, keyword3, keyword4, keyword5\n\n"
                "If keywords were not requested, omit the KEYWORDS line."
            )

            resp = call_llm(
                "".join(combined_prompt_parts),
                model=model, provider=provider, max_tokens=200, temperature=0.1,
            )

            for line in resp.strip().split("\n"):
                line = line.strip()
                if line.upper().startswith("CATEGORIES:"):
                    cats = [c.strip() for c in line.split(":", 1)[1].split(",")]
                    ai_categories = [c for c in cats if c in ARXIV_CATEGORIES]
                    if ai_categories:
                        category = ai_categories[0]
                elif line.upper().startswith("KEYWORDS:") and not keywords:
                    keywords = line.split(":", 1)[1].strip()

        except Exception as e:
            _log.warning("AI metadata extraction failed: %s", e)

    if not category:
        lower = (title + " " + abstract).lower()
        if any(kw in lower for kw in ("vision", "image", "visual", "detection", "segmentation")):
            category = "cs.CV"
        elif any(kw in lower for kw in ("language", "nlp", "text", "translation", "llm")):
            category = "cs.CL"
        elif any(kw in lower for kw in ("reinforcement", "robot", "control", "manipulation")):
            category = "cs.RO"
        elif any(kw in lower for kw in ("learn", "neural", "deep", "network")):
            category = "cs.LG"
        else:
            category = "cs.AI"

    author_list = extract_author_list(tex_content)

    return {
        "title": title,
        "abstract": abstract[:5000],
        "authors": authors,
        "author_list": author_list,
        "keywords": keywords,
        "category": category,
        "ai_categories": ai_categories,
    }


# ---------------------------------------------------------------------------
# Package sanitization  (Task 3)
# ---------------------------------------------------------------------------

ARXIV_PROBLEMATIC_PACKAGES: dict[str, str] = {
    "fontspec": "pdflatex 不支持，仅 XeLaTeX/LuaLaTeX 使用",
    "unicode-math": "pdflatex 不支持",
    "tikz-externalize": "arXiv 不支持外部化",
    "minted": "arXiv 不支持 shell-escape",
    "pstricks": "与 pdflatex 不兼容",
    "auto-pst-pdf": "需要 shell-escape",
    "epstopdf": "arXiv 自动处理 EPS 转换",
    "lua-visual-debug": "调试包，不应出现在提交版本",
    "showframe": "调试包，不应出现在提交版本",
    "lineno": "行号包，通常不用于最终提交",
    "todonotes": "TODO 标注包，不应出现在最终版本",
    "draftwatermark": "水印包，不应出现在最终版本",
    "ifdraft": "草稿判断包，最终版本不需要",
}

ARXIV_OPTION_FIXES: dict[str, dict[str, Any]] = {
    "hyperref": {"remove_options": ["draft"]},
    "graphicx": {"remove_options": ["draft"]},
}

_USEPACKAGE_RE = re.compile(
    r"^(\s*)(\\usepackage\s*(?:\[([^\]]*)\])?\s*\{([^}]+)\})",
    re.MULTILINE,
)


def sanitize_packages(
    content: str,
    engine: str = "pdflatex",
) -> tuple[str, list[str]]:
    """Check and fix arXiv-incompatible packages.

    Returns (modified_content, list_of_change_descriptions).
    """
    changes: list[str] = []
    lines = content.split("\n")
    new_lines: list[str] = []

    for line in lines:
        m = _USEPACKAGE_RE.match(line)
        if not m:
            new_lines.append(line)
            continue

        indent = m.group(1)
        full_cmd = m.group(2)
        options_str = m.group(3) or ""
        packages_str = m.group(4)

        pkg_names = [p.strip() for p in packages_str.split(",")]
        removed: list[str] = []
        kept: list[str] = []

        for pkg in pkg_names:
            if pkg in ARXIV_PROBLEMATIC_PACKAGES:
                reason = ARXIV_PROBLEMATIC_PACKAGES[pkg]
                changes.append(f"移除 \\usepackage{{{pkg}}}：{reason}")
                removed.append(pkg)
            else:
                kept.append(pkg)

        if removed and not kept:
            new_lines.append(f"{indent}% [PaperAgent] 已移除: {full_cmd}")
            continue

        if removed:
            new_pkg_str = ", ".join(kept)
            opt_part = f"[{options_str}]" if options_str else ""
            new_lines.append(f"{indent}\\usepackage{opt_part}{{{new_pkg_str}}}")
            continue

        if kept and len(kept) == 1 and kept[0] in ARXIV_OPTION_FIXES:
            fix = ARXIV_OPTION_FIXES[kept[0]]
            bad_opts = set(fix.get("remove_options", []))
            if options_str:
                orig_opts = [o.strip() for o in options_str.split(",")]
                new_opts = [o for o in orig_opts if o not in bad_opts]
                if len(new_opts) != len(orig_opts):
                    removed_opts = bad_opts & set(orig_opts)
                    changes.append(
                        f"\\usepackage{{{kept[0]}}}：移除选项 {', '.join(removed_opts)}"
                    )
                    opt_part = f"[{', '.join(new_opts)}]" if new_opts else ""
                    new_lines.append(f"{indent}\\usepackage{opt_part}{{{kept[0]}}}")
                    continue

        new_lines.append(line)

    doc_class_m = re.search(r"\\documentclass\s*\[([^\]]*)\]", content)
    if doc_class_m:
        dc_opts = doc_class_m.group(1)
        if "draft" in dc_opts:
            old_dc = doc_class_m.group(0)
            new_opts = ", ".join(o.strip() for o in dc_opts.split(",") if o.strip() != "draft")
            joined = "\n".join(new_lines)
            if new_opts:
                joined = joined.replace(old_dc, old_dc.replace(dc_opts, new_opts), 1)
            else:
                joined = joined.replace(f"[{dc_opts}]", "", 1)
            changes.append("\\documentclass：移除 draft 选项")
            new_lines = joined.split("\n")

    return "\n".join(new_lines), changes


# ---------------------------------------------------------------------------
# Flatten \\input/\\include  (Task 4)
# ---------------------------------------------------------------------------


def flatten_tex(
    main_tex: Path,
    inline_bbl: bool = False,
) -> str:
    """Recursively expand \\input{} and \\include{} into a single string.

    If *inline_bbl* is True and a .bbl file exists, replaces the
    \\bibliography{...} command with the .bbl contents.
    """
    main_tex = Path(main_tex)
    base_dir = main_tex.parent
    content = main_tex.read_text(encoding="utf-8", errors="ignore")

    def _replace_include(m: re.Match) -> str:
        filename = m.group(1).strip()
        if not filename.endswith(".tex"):
            filename += ".tex"
        filepath = base_dir / filename
        if filepath.exists():
            sub = filepath.read_text(encoding="utf-8", errors="ignore")
            sub = _expand_recursive(sub, filepath.parent)
            return f"\\clearpage\n{sub}\n\\clearpage"
        return m.group(0)

    def _replace_input(m: re.Match) -> str:
        filename = m.group(1).strip()
        if not filename.endswith(".tex"):
            filename += ".tex"
        filepath = base_dir / filename
        if filepath.exists():
            sub = filepath.read_text(encoding="utf-8", errors="ignore")
            return _expand_recursive(sub, filepath.parent)
        return m.group(0)

    def _expand_recursive(text: str, bdir: Path) -> str:
        nonlocal base_dir
        old_base = base_dir
        base_dir = bdir
        text = re.sub(r"\\include\{([^}]+)\}", _replace_include, text)
        text = re.sub(r"\\input\{([^}]+)\}", _replace_input, text)
        base_dir = old_base
        return text

    content = _expand_recursive(content, base_dir)

    if inline_bbl:
        bbl_path = main_tex.parent / f"{main_tex.stem}.bbl"
        if bbl_path.exists():
            bbl_content = bbl_path.read_text(encoding="utf-8", errors="ignore")
            content = re.sub(
                r"\\bibliography\s*\{[^}]*\}",
                bbl_content,
                content,
            )

    return content


# ---------------------------------------------------------------------------
# arXiv cleaning & packaging  (enhanced Task 5)
# ---------------------------------------------------------------------------

_STRIP_COMMENT_RE = re.compile(r"(?<!\\)%.*$", re.MULTILINE)


def strip_tex_comments(content: str) -> str:
    """Remove LaTeX comments (preserving \\%)."""
    lines = []
    for line in content.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("%"):
            continue
        cleaned = _STRIP_COMMENT_RE.sub("", line)
        if cleaned.strip():
            lines.append(cleaned)
        else:
            lines.append("")
    return "\n".join(lines)


def collect_project_files(project_dir: Path) -> list[Path]:
    """Collect all files needed for arXiv submission."""
    project_dir = Path(project_dir)
    needed = []
    skip_dirs = {".git", "__pycache__", "generated_figures", ".arxiv_package", "node_modules"}
    skip_exts = {".aux", ".log", ".out", ".toc", ".lof", ".lot", ".fls",
                 ".fdb_latexmk", ".synctex.gz", ".blg", ".nav", ".snm", ".vrb"}

    for f in sorted(project_dir.rglob("*")):
        if f.is_dir():
            continue
        if any(part in skip_dirs for part in f.parts):
            continue
        if f.suffix.lower() in skip_exts:
            continue
        if f.name.startswith("."):
            continue
        needed.append(f)
    return needed


def package_for_arxiv(
    project_dir: Path,
    main_tex: Path,
    output_path: Optional[Path] = None,
    strip_comments: bool = True,
    do_flatten: bool = False,
    do_sanitize: bool = False,
    use_final_tex: Optional[Path] = None,
    inline_bbl: bool = False,
) -> tuple[bool, Path, str, list[str]]:
    """Package a LaTeX project for arXiv submission.

    Creates a .tar.gz with cleaned .tex files and all necessary assets.

    New options:
        do_flatten:    Expand \\input/\\include into a single .tex file.
        do_sanitize:   Remove arXiv-incompatible packages.
        use_final_tex: Path to a polished/cited .tex to use instead of the original main.
        inline_bbl:    Inline the .bbl content into the .tex (requires do_flatten).

    Returns (success, archive_path, message, change_log).
    """
    project_dir = Path(project_dir)
    main_tex = Path(main_tex)
    change_log: list[str] = []

    if output_path is None:
        output_path = project_dir / f"{main_tex.stem}_arxiv.tar.gz"
    output_path = Path(output_path)

    staging = Path(tempfile.mkdtemp(prefix="arxiv_"))

    try:
        files = collect_project_files(project_dir)
        file_count = 0

        main_rel = main_tex.relative_to(project_dir)
        final_content: Optional[str] = None

        if use_final_tex and use_final_tex.exists():
            final_content = use_final_tex.read_text(encoding="utf-8", errors="ignore")
            change_log.append(f"使用润色后文件: {use_final_tex.name}")
        elif do_flatten:
            final_content = flatten_tex(main_tex, inline_bbl=inline_bbl)
            change_log.append("已展开所有 \\input/\\include 为单文件")
            if inline_bbl:
                change_log.append("已将 .bbl 内容内联到文档中")

        if final_content and do_sanitize:
            final_content, pkg_changes = sanitize_packages(final_content)
            change_log.extend(pkg_changes)

        if final_content and strip_comments:
            final_content = strip_tex_comments(final_content)

        for f in files:
            rel = f.relative_to(project_dir)
            dest = staging / rel
            dest.parent.mkdir(parents=True, exist_ok=True)

            if final_content and rel == main_rel:
                dest.write_text(final_content, encoding="utf-8")
            elif do_flatten and f.suffix.lower() == ".tex" and rel != main_rel:
                pass
            elif strip_comments and f.suffix.lower() == ".tex":
                content = f.read_text(encoding="utf-8", errors="ignore")
                cleaned = strip_tex_comments(content)
                if do_sanitize:
                    cleaned, sc = sanitize_packages(cleaned)
                    change_log.extend(sc)
                dest.write_text(cleaned, encoding="utf-8")
            else:
                shutil.copy2(f, dest)
            file_count += 1

        bbl_path = main_tex.parent / (main_tex.stem + ".bbl")
        if bbl_path.exists() and not inline_bbl:
            dest_bbl = staging / bbl_path.relative_to(project_dir)
            if not dest_bbl.exists():
                shutil.copy2(bbl_path, dest_bbl)
                file_count += 1

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(output_path, "w:gz") as tar:
            for item in sorted(staging.rglob("*")):
                if item.is_file():
                    arcname = item.relative_to(staging)
                    tar.add(item, arcname=arcname)

        size_kb = output_path.stat().st_size / 1024
        msg = f"打包成功！{file_count} 个文件，{size_kb:.0f} KB"
        return True, output_path, msg, change_log

    except Exception as e:
        return False, output_path, f"打包失败: {e}", change_log
    finally:
        shutil.rmtree(staging, ignore_errors=True)


# ---------------------------------------------------------------------------
# Presubmission checks
# ---------------------------------------------------------------------------


def run_presubmission_checks(
    project_dir: Path,
    main_tex: Path,
    tex_content: str,
) -> list[dict[str, str]]:
    """Run arXiv-specific submission checks.

    Returns list of {level: 'ok'|'warn'|'error', item: str, detail: str}.
    """
    results: list[dict[str, str]] = []
    project_dir = Path(project_dir)
    main_tex = Path(main_tex)

    if r"\documentclass" in tex_content:
        results.append({"level": "ok", "item": "主文件", "detail": f"`{main_tex.name}` 包含 \\documentclass"})
    else:
        results.append({"level": "error", "item": "主文件", "detail": "未找到 \\documentclass 命令"})

    bbl = main_tex.parent / f"{main_tex.stem}.bbl"
    backend = detect_bib_backend(tex_content)
    if backend == "none":
        results.append({"level": "ok", "item": ".bbl 文件", "detail": "使用 thebibliography 环境（无需 .bbl）"})
    elif bbl.exists():
        size = bbl.stat().st_size
        results.append({"level": "ok", "item": ".bbl 文件", "detail": f"已存在（{size / 1024:.1f} KB）"})
    else:
        results.append({"level": "error", "item": ".bbl 文件", "detail": f"未找到 `{bbl.name}`，需先编译生成"})

    fig_exts = {".png", ".jpg", ".jpeg", ".pdf", ".eps", ".svg"}
    figures = [f for f in project_dir.rglob("*") if f.suffix.lower() in fig_exts and ".git" not in str(f)]
    total_fig_mb = sum(f.stat().st_size for f in figures) / (1024 * 1024)
    if total_fig_mb > 50:
        results.append({"level": "error", "item": "图片大小",
                        "detail": f"总计 {total_fig_mb:.1f} MB，超出 arXiv 50MB 限制"})
    elif total_fig_mb > 30:
        results.append({"level": "warn", "item": "图片大小",
                        "detail": f"总计 {total_fig_mb:.1f} MB，接近 50MB 限制"})
    else:
        results.append({"level": "ok", "item": "图片大小", "detail": f"总计 {total_fig_mb:.1f} MB"})

    content_for_pkg = tex_content
    bad_pkgs = []
    for pkg in ARXIV_PROBLEMATIC_PACKAGES:
        if re.search(rf"\\usepackage(\[[^\]]*\])?\{{[^}}]*\b{re.escape(pkg)}\b", content_for_pkg):
            bad_pkgs.append(pkg)
    if bad_pkgs:
        results.append({"level": "warn", "item": "不兼容包",
                        "detail": f"发现: {', '.join(bad_pkgs)}（可在打包时自动修复）"})
    else:
        results.append({"level": "ok", "item": "包兼容性", "detail": "未发现已知不兼容包"})

    input_count = len(re.findall(r"\\input\{", tex_content)) + len(re.findall(r"\\include\{", tex_content))
    if input_count > 0:
        results.append({"level": "warn", "item": "多文件结构",
                        "detail": f"包含 {input_count} 个 \\input/\\include（建议打包时展开为单文件）"})
    else:
        results.append({"level": "ok", "item": "文件结构", "detail": "单文件结构"})

    if re.search(r"\\documentclass\s*\[[^\]]*draft", tex_content):
        results.append({"level": "warn", "item": "Draft 模式", "detail": "documentclass 包含 draft 选项"})

    pdf_path = main_tex.parent / f"{main_tex.stem}.pdf"
    if pdf_path.exists():
        results.append({"level": "ok", "item": "PDF 编译", "detail": f"`{pdf_path.name}` 已存在"})
    else:
        results.append({"level": "warn", "item": "PDF 编译", "detail": "建议先编译确认无错误"})

    return results


# ---------------------------------------------------------------------------
# arXiv upload helpers  (Task 6)
# ---------------------------------------------------------------------------

PREPRINT_PLATFORMS = {
    "arXiv": {
        "url": "https://arxiv.org/submit",
        "help": "https://info.arxiv.org/help/submit/index.html",
        "notes": "最主流的预印本平台。需要注册账号，首次提交需要 endorsement。",
        "auto_support": True,
    },
    "bioRxiv": {
        "url": "https://submit.biorxiv.org/",
        "help": "https://www.biorxiv.org/submit-a-manuscript",
        "notes": "生物学预印本平台。",
        "auto_support": False,
    },
    "medRxiv": {
        "url": "https://submit.medrxiv.org/",
        "help": "https://www.medrxiv.org/submit-a-manuscript",
        "notes": "医学预印本平台。",
        "auto_support": False,
    },
    "TechRxiv": {
        "url": "https://www.techrxiv.org/",
        "help": "https://www.techrxiv.org/submit",
        "notes": "IEEE 旗下工程/技术预印本平台。",
        "auto_support": False,
    },
    "SSRN": {
        "url": "https://www.ssrn.com/",
        "help": "https://www.ssrn.com/index.cfm/en/",
        "notes": "社会科学/经济学预印本平台（Elsevier 旗下）。",
        "auto_support": False,
    },
}


def save_arxiv_credentials(
    username: str = "",
    password: str = "",
    cookie: str = "",
) -> None:
    """Save arXiv credentials to persistence store."""
    from core.persistence import load_config, save_config
    data = load_config()
    arxiv_creds = data.get("arxiv_credentials", {})
    if username:
        arxiv_creds["username"] = username
    if password:
        import base64
        arxiv_creds["password"] = base64.b64encode(password.encode()).decode()
    if cookie:
        arxiv_creds["cookie"] = cookie
    data["arxiv_credentials"] = arxiv_creds
    save_config(data)


def load_arxiv_credentials() -> dict[str, str]:
    """Load saved arXiv credentials."""
    from core.persistence import load_config
    data = load_config()
    creds = data.get("arxiv_credentials", {})
    if creds.get("password"):
        import base64
        try:
            creds["password"] = base64.b64decode(creds["password"].encode()).decode()
        except Exception:
            creds["password"] = ""
    return creds


def arxiv_auto_submit(
    archive_path: Path,
    metadata: dict[str, str],
    credentials: dict[str, str],
    screenshot_dir: Optional[Path] = None,
    progress_callback: Optional[Any] = None,
) -> dict[str, Any]:
    """Automated arXiv submission via Playwright.

    Args:
        archive_path: Path to the .tar.gz submission package.
        metadata: Dict with keys: title, abstract, authors, category, comments.
        credentials: Dict with 'username'+'password' OR 'cookie'.
        screenshot_dir: Where to save step screenshots (optional).
        progress_callback: Callable(step: int, total: int, msg: str).

    Returns dict with: success, submission_id, message, screenshots.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {
            "success": False,
            "message": "Playwright 未安装。请运行：pip install playwright && playwright install chromium",
            "submission_id": "",
            "screenshots": [],
        }

    archive_path = Path(archive_path)
    if not archive_path.exists():
        return {"success": False, "message": f"文件不存在: {archive_path}", "submission_id": "", "screenshots": []}

    if screenshot_dir:
        screenshot_dir = Path(screenshot_dir)
        screenshot_dir.mkdir(parents=True, exist_ok=True)
    screenshots: list[str] = []

    def _progress(step: int, total: int, msg: str) -> None:
        if progress_callback:
            progress_callback(step, total, msg)
        _log.info("arXiv upload [%d/%d]: %s", step, total, msg)

    def _screenshot(page: Any, name: str) -> None:
        if screenshot_dir:
            path = screenshot_dir / f"{name}.png"
            try:
                page.screenshot(path=str(path))
                screenshots.append(str(path))
            except Exception:
                pass

    total_steps = 6
    result: dict[str, Any] = {"success": False, "message": "", "submission_id": "", "screenshots": []}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        try:
            _progress(1, total_steps, "正在连接 arXiv...")

            cookie_str = credentials.get("cookie", "")
            if cookie_str:
                cookies = []
                for part in cookie_str.split(";"):
                    part = part.strip()
                    if "=" in part:
                        name, val = part.split("=", 1)
                        cookies.append({
                            "name": name.strip(),
                            "value": val.strip(),
                            "domain": ".arxiv.org",
                            "path": "/",
                        })
                if cookies:
                    context.add_cookies(cookies)
                    _progress(2, total_steps, "Cookie 登录中...")
                    page.goto("https://arxiv.org/user", wait_until="networkidle", timeout=30000)
                    _screenshot(page, "01_after_cookie_login")
            else:
                username = credentials.get("username", "")
                password = credentials.get("password", "")
                if not username or not password:
                    result["message"] = "需要提供 arXiv 用户名和密码，或 Cookie"
                    return result

                _progress(2, total_steps, "正在登录...")
                page.goto("https://arxiv.org/login", wait_until="networkidle", timeout=30000)
                page.fill("input[name='username'], input[name='email'], #username", username)
                page.fill("input[name='password'], #password", password)
                page.click("button[type='submit'], input[type='submit']")
                page.wait_for_load_state("networkidle", timeout=15000)
                _screenshot(page, "02_after_login")

                if "login" in page.url.lower():
                    result["message"] = "登录失败，请检查用户名和密码"
                    _screenshot(page, "02_login_failed")
                    return result

            _progress(3, total_steps, "进入提交页面...")
            page.goto("https://arxiv.org/submit", wait_until="networkidle", timeout=30000)
            _screenshot(page, "03_submit_page")

            _progress(4, total_steps, "上传提交包...")
            file_input = page.query_selector("input[type='file']")
            if file_input:
                file_input.set_input_files(str(archive_path))
                page.wait_for_timeout(5000)
                _screenshot(page, "04_after_upload")
            else:
                _screenshot(page, "04_no_file_input")
                result["message"] = "未找到文件上传入口。arXiv 页面结构可能已变更。"
                return result

            _progress(5, total_steps, "填写元数据...")
            _try_fill(page, metadata)
            _screenshot(page, "05_metadata_filled")

            _progress(6, total_steps, "上传完成！")
            sub_id = _extract_submission_id(page)
            result["success"] = True
            result["submission_id"] = sub_id
            result["message"] = f"文件已上传成功！{f'Submission ID: {sub_id}' if sub_id else '请在浏览器中确认并完成剩余步骤。'}"
            result["screenshots"] = screenshots

        except Exception as e:
            _screenshot(page, "error")
            result["message"] = f"自动提交失败: {e}"
            result["screenshots"] = screenshots
            _log.error("arXiv auto-submit error: %s", e, exc_info=True)
        finally:
            browser.close()

    return result


def _try_fill(page: Any, metadata: dict[str, str]) -> None:
    """Best-effort metadata fill — arXiv UI may change."""
    for selector, key in [
        ("#title, input[name='title']", "title"),
        ("#abstract, textarea[name='abstract']", "abstract"),
        ("#authors, input[name='authors']", "authors"),
        ("#comments, input[name='comments']", "comments"),
    ]:
        val = metadata.get(key, "")
        if not val:
            continue
        try:
            el = page.query_selector(selector)
            if el:
                el.fill(val)
        except Exception:
            pass

    cat = metadata.get("category", "")
    if cat:
        try:
            page.select_option("select[name='category'], #category", value=cat)
        except Exception:
            try:
                page.select_option("select[name='category'], #category", label=cat)
            except Exception:
                pass


def _extract_submission_id(page: Any) -> str:
    """Try to find the submission ID on the current page."""
    try:
        text = page.inner_text("body")
        m = re.search(r"submit/(\d+)", text)
        if m:
            return m.group(1)
        m = re.search(r"Submission\s+(\d+)", text)
        if m:
            return m.group(1)
    except Exception:
        pass
    return ""


def generate_arxiv_upload_script(
    archive_path: Path,
    metadata: dict,
) -> str:
    """Generate a helper script for automated arXiv upload via Selenium (legacy)."""
    title = metadata.get("title", "")
    abstract = metadata.get("abstract", "")
    authors = metadata.get("authors", "")
    category = metadata.get("category", "cs.CV")

    return f'''#!/usr/bin/env python3
"""Auto-upload to arXiv via Selenium. Run this script locally with Chrome installed."""

import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

ARCHIVE_PATH = r"{archive_path}"
TITLE = {repr(title)}
ABSTRACT = {repr(abstract)}
AUTHORS = {repr(authors)}
CATEGORY = "{category}"

def main():
    options = webdriver.ChromeOptions()
    driver = webdriver.Chrome(options=options)
    wait = WebDriverWait(driver, 30)

    try:
        # Step 1: Login
        driver.get("https://arxiv.org/login")
        print("请在浏览器中登录 arXiv 账号...")
        input("登录完成后按 Enter 继续...")

        # Step 2: Start new submission
        driver.get("https://arxiv.org/submit")
        time.sleep(2)

        # Step 3: Upload file
        print(f"正在上传: {{ARCHIVE_PATH}}")
        file_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']")))
        file_input.send_keys(ARCHIVE_PATH)
        time.sleep(3)

        print("文件已上传！请在浏览器中完成以下步骤：")
        print("  1. 确认文件处理结果")
        print("  2. 填写元数据（标题、摘要、作者、分类）")
        print("  3. 预览并提交")
        print()
        print(f"建议填写的信息：")
        print(f"  Title: {{TITLE}}")
        print(f"  Category: {{CATEGORY}}")
        print(f"  Authors: {{AUTHORS}}")
        print()
        input("全部完成后按 Enter 关闭浏览器...")

    finally:
        driver.quit()

if __name__ == "__main__":
    main()
'''
