"""Academic paper search — Semantic Scholar API with Google Scholar fallback."""

from __future__ import annotations

import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Callable, Optional

import requests

_TIMEOUT = 8  # seconds per HTTP request — keep short for responsiveness
_S2_HEADERS = {"User-Agent": "PaperAgent/1.0 (academic-tool)"}


@dataclass
class ScholarResult:
    title: str
    authors: str
    year: str
    venue: str
    url: str
    cite_count: int


def search_author_papers(
    author_name: str,
    max_results: int = 20,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[ScholarResult]:
    """Search for papers by author name.

    Tries Semantic Scholar first (fast, free), falls back to Google Scholar scraping.
    """
    _report = progress_callback or (lambda _: None)

    _report("正在搜索 Semantic Scholar...")
    results = _search_semantic_scholar(author_name, max_results)
    if results:
        return results

    _report("Semantic Scholar 无结果，尝试 Google Scholar...")
    return _search_scholar_fallback(author_name, max_results)


def search_papers_by_query(
    query: str,
    max_results: int = 10,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[ScholarResult]:
    """Search for papers by a keyword query."""
    _report = progress_callback or (lambda _: None)
    _report("正在搜索 Semantic Scholar...")
    results = _search_semantic_scholar_query(query, max_results)
    if results:
        return results
    _report("Semantic Scholar 无结果，尝试 Google Scholar...")
    return _search_scholar_fallback_query(query, max_results)


def _parse_papers(papers: list[dict]) -> list[ScholarResult]:
    results = []
    for p in papers:
        authors_str = ", ".join(
            a.get("name", "") for a in (p.get("authors") or [])[:5]
        )
        results.append(ScholarResult(
            title=p.get("title", ""),
            authors=authors_str,
            year=str(p.get("year", "") or ""),
            venue=p.get("venue", "") or "",
            url=p.get("url", "") or "",
            cite_count=p.get("citationCount", 0) or 0,
        ))
    return results


def _search_semantic_scholar(author_name: str, max_results: int) -> list[ScholarResult]:
    """Two-step: find author ID → fetch their papers."""
    try:
        resp = requests.get(
            "https://api.semanticscholar.org/graph/v1/author/search",
            params={"query": author_name, "limit": 3},
            headers=_S2_HEADERS,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        if not data.get("data"):
            return []

        author_id = data["data"][0]["authorId"]

        resp = requests.get(
            f"https://api.semanticscholar.org/graph/v1/author/{author_id}/papers",
            params={
                "fields": "title,authors,year,venue,citationCount,url",
                "limit": max_results,
            },
            headers=_S2_HEADERS,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return _parse_papers(resp.json().get("data", []))
    except Exception as exc:
        raise RuntimeError(f"Semantic Scholar 作者搜索失败: {exc}") from exc


def _search_semantic_scholar_query(query: str, max_results: int) -> list[ScholarResult]:
    try:
        resp = requests.get(
            "https://api.semanticscholar.org/graph/v1/paper/search",
            params={
                "query": query,
                "limit": max_results,
                "fields": "title,authors,year,venue,citationCount,url",
            },
            headers=_S2_HEADERS,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return _parse_papers(resp.json().get("data", []))
    except Exception as exc:
        raise RuntimeError(f"Semantic Scholar 关键词搜索失败: {exc}") from exc


def _search_scholar_fallback(author_name: str, max_results: int) -> list[ScholarResult]:
    """Fallback: scrape Google Scholar by author."""
    return _scrape_google_scholar(
        f'author:"{author_name}"', max_results
    )


def _search_scholar_fallback_query(query: str, max_results: int) -> list[ScholarResult]:
    """Fallback: scrape Google Scholar by keyword."""
    return _scrape_google_scholar(query, max_results)


def _scrape_google_scholar(raw_query: str, max_results: int) -> list[ScholarResult]:
    try:
        encoded = urllib.parse.quote(raw_query)
        url = f"https://scholar.google.com/scholar?q={encoded}&num={max_results}"
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
        }
        resp = requests.get(url, headers=headers, timeout=_TIMEOUT)
        if resp.status_code != 200:
            return []

        results = []
        for m in re.finditer(
            r'<h3 class="gs_rt"[^>]*>.*?<a[^>]*href="([^"]*)"[^>]*>(.*?)</a>.*?'
            r'<div class="gs_a">(.*?)</div>',
            resp.text,
            re.DOTALL,
        ):
            link = m.group(1)
            title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
            meta = re.sub(r"<[^>]+>", "", m.group(3)).strip()

            year_m = re.search(r"\b(19|20)\d{2}\b", meta)
            year = year_m.group(0) if year_m else ""

            results.append(ScholarResult(
                title=title,
                authors=meta.split(" - ")[0] if " - " in meta else meta,
                year=year,
                venue="",
                url=link,
                cite_count=0,
            ))
        return results[:max_results]
    except Exception as exc:
        raise RuntimeError(f"Google Scholar 搜索失败: {exc}") from exc


def scholar_result_to_bibtex(result: ScholarResult) -> str:
    """Convert a ScholarResult to a BibTeX entry string."""
    key = _generate_cite_key(result)
    authors_bib = " and ".join(
        a.strip() for a in result.authors.split(",") if a.strip()
    )

    entry = (
        f"@article{{{key},\n"
        f"  title={{{result.title}}},\n"
        f"  author={{{authors_bib}}},\n"
        f"  year={{{result.year}}},\n"
    )
    if result.venue:
        entry += f"  journal={{{result.venue}}},\n"
    entry += "}"
    return entry


def _generate_cite_key(result: ScholarResult) -> str:
    """Generate a citation key like 'chen2023self'."""
    first_author = result.authors.split(",")[0].strip().split()[-1].lower()
    first_author = re.sub(r"[^a-z]", "", first_author)

    title_words = re.findall(r"[a-zA-Z]+", result.title)
    title_word = title_words[0].lower() if title_words else "paper"

    return f"{first_author}{result.year}{title_word}"
