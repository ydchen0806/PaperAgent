"""Text polishing agent with 4-tier quality levels mapped to journal quartiles."""

from __future__ import annotations

import concurrent.futures
from typing import Optional

from config.settings import POLISH_LEVELS, POLISH_MODES, ALL_POLISH_OPTIONS, PolishLevel
from core.latex_parser import Section, get_section_for_polishing
from core.llm_router import call_llm, call_llm_stream


def get_polish_level(tier: int) -> PolishLevel:
    """Get the polish level config for a given tier."""
    for level in ALL_POLISH_OPTIONS:
        if level.tier == tier:
            return level
    return POLISH_LEVELS[1]  # fallback to tier 2


def polish_section(
    section: Section,
    tier: int = 2,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    extra_instructions: str = "",
) -> str:
    """Polish a single section according to the specified tier.

    Returns the polished LaTeX text (body only, without the section header).
    """
    level = get_polish_level(tier)
    section_text = get_section_for_polishing(section)

    prompt = f"Polish the following LaTeX section:\n\n```latex\n{section_text}\n```"
    if extra_instructions:
        prompt += f"\n\nAdditional instructions: {extra_instructions}"

    result = call_llm(
        prompt=prompt,
        system_prompt=level.system_prompt,
        model=model,
        provider=provider,
        temperature=0.3,
        max_tokens=4096,
    )
    return _clean_llm_output(result)


def polish_section_stream(
    section: Section,
    tier: int = 2,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    extra_instructions: str = "",
):
    """Streaming variant of polish_section — yields text chunks."""
    level = get_polish_level(tier)
    section_text = get_section_for_polishing(section)

    prompt = f"Polish the following LaTeX section:\n\n```latex\n{section_text}\n```"
    if extra_instructions:
        prompt += f"\n\nAdditional instructions: {extra_instructions}"

    for chunk in call_llm_stream(
        prompt=prompt,
        system_prompt=level.system_prompt,
        model=model,
        provider=provider,
        temperature=0.3,
        max_tokens=4096,
    ):
        yield chunk


def polish_abstract(
    abstract: str,
    tier: int = 2,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
) -> str:
    """Polish the abstract specifically."""
    level = get_polish_level(tier)
    prompt = (
        "Polish the following LaTeX abstract. Keep it concise and impactful.\n\n"
        f"```latex\n{abstract}\n```"
    )
    result = call_llm(
        prompt=prompt,
        system_prompt=level.system_prompt,
        model=model,
        provider=provider,
    )
    return _clean_llm_output(result)


def _section_key(idx: int, title: str) -> str:
    """Generate a unique key for a section: ``idx:title``."""
    return f"{idx}:{title}"


def polish_full_document(
    sections: list[Section],
    abstract: str = "",
    tier: int = 2,
    model: str = "gpt-4o",
    provider: Optional[str] = None,
    progress_callback=None,
    max_workers: int = 3,
    request_interval: float = 1.5,
) -> dict[str, str]:
    """Polish all sections and abstract **concurrently** with rate limiting.

    Keys in the returned dict use ``idx:title`` format to avoid collisions
    when multiple sections share the same title.

    progress_callback(current, total, section_title) is called after each section.
    """
    import threading

    from core.rate_limiter import global_limiter

    results: dict[str, str] = {}
    non_empty = [s for s in sections if not s.is_empty]
    total = len(non_empty) + (1 if abstract else 0)
    completed = 0
    _lock = threading.Lock()

    def _rate_limited_polish(key: str, fn, *args):
        global_limiter.acquire()
        return key, fn(*args)

    futures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        if abstract:
            futures.append(pool.submit(_rate_limited_polish, "__abstract__", polish_abstract, abstract, tier, model, provider))

        for idx, section in enumerate(sections):
            if section.is_empty:
                continue
            key = _section_key(idx, section.title)
            futures.append(pool.submit(_rate_limited_polish, key, polish_section, section, tier, model, provider))

        errors: list[str] = []
        for future in concurrent.futures.as_completed(futures):
            try:
                key, polished = future.result()
                results[key] = polished
            except Exception as e:
                errors.append(str(e))
            with _lock:
                completed += 1
                if progress_callback:
                    display = key.split(":", 1)[-1] if ":" in key else key
                    progress_callback(completed, total, display)

    if not results and errors:
        raise RuntimeError(f"所有章节润色均失败: {errors[0]}")

    return results


def _clean_llm_output(text: str) -> str:
    """Remove markdown code fences, preamble, and section headers the LLM added."""
    import re

    text = text.strip()

    fence_pattern = re.compile(
        r"```(?:latex|tex)?\s*\n(.*?)```", re.DOTALL
    )
    matches = list(fence_pattern.finditer(text))
    if matches:
        text = matches[-1].group(1).strip()
    else:
        for prefix in ("```latex", "```tex", "```"):
            if text.startswith(prefix):
                text = text[len(prefix):]
                break
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

    # LLM sometimes echoes back the section header — strip it
    text = re.sub(
        r"^\s*\\(?:section|subsection|subsubsection|paragraph)\s*\{[^}]*\}\s*\n?",
        "",
        text,
    ).strip()

    return text
