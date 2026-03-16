"""Batch processing engine for handling 50+ papers in parallel."""

from __future__ import annotations

import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, Future
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional


class DocStatus(Enum):
    QUEUED = "queued"
    PARSING = "parsing"
    POLISHING = "polishing"
    CITING = "citing"
    EXPORTING = "exporting"
    PACKAGING = "packaging"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class DocTask:
    """State for one document in a batch."""
    doc_id: str
    source_path: Path
    status: DocStatus = DocStatus.QUEUED
    progress: float = 0.0
    message: str = ""
    error: Optional[str] = None
    result_path: Optional[Path] = None
    archive_path: Optional[Path] = None
    sections_count: int = 0
    polished_count: int = 0
    cited_count: int = 0
    started_at: float = 0.0
    finished_at: float = 0.0

    @property
    def elapsed(self) -> float:
        if self.finished_at:
            return self.finished_at - self.started_at
        if self.started_at:
            return time.time() - self.started_at
        return 0.0


@dataclass
class BatchJob:
    """Represents a batch processing job."""
    job_id: str
    docs: dict[str, DocTask] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    started_at: float = 0.0
    finished_at: float = 0.0
    cancel_event: threading.Event = field(default_factory=threading.Event)

    @property
    def total(self) -> int:
        return len(self.docs)

    @property
    def completed_count(self) -> int:
        return sum(1 for d in self.docs.values() if d.status == DocStatus.COMPLETED)

    @property
    def failed_count(self) -> int:
        return sum(1 for d in self.docs.values() if d.status == DocStatus.FAILED)

    @property
    def progress(self) -> float:
        if not self.docs:
            return 0.0
        return (self.completed_count + self.failed_count) / self.total

    @property
    def is_done(self) -> bool:
        return all(
            d.status in (DocStatus.COMPLETED, DocStatus.FAILED)
            for d in self.docs.values()
        )

    @property
    def elapsed(self) -> float:
        if self.finished_at:
            return self.finished_at - self.started_at
        if self.started_at:
            return time.time() - self.started_at
        return 0.0


_jobs: dict[str, BatchJob] = {}
_lock = threading.Lock()


def _find_main_tex(project_dir: Path) -> Optional[Path]:
    """Find the main .tex file in a project directory."""
    tex_files = sorted(project_dir.glob("*.tex"))
    for tf in tex_files:
        content = tf.read_text(encoding="utf-8", errors="ignore")
        if r"\documentclass" in content:
            return tf
    return tex_files[0] if tex_files else None


def _process_single_doc(
    doc: DocTask,
    config: dict[str, Any],
    cancel_event: threading.Event,
) -> None:
    """Process a single document through the full pipeline."""
    from core.latex_parser import parse_tex_file, replace_section_content
    from agents.polish_agent import polish_full_document, _section_key
    from core.rate_limiter import global_limiter

    model = config.get("model", "deepseek/deepseek-chat")
    provider = config.get("provider", "自定义中转站")
    tier = config.get("tier", 2)
    do_polish = config.get("polish", True)
    do_cite = config.get("cite", False)
    max_citations = config.get("max_citations", 5)

    doc.started_at = time.time()

    try:
        if cancel_event.is_set():
            doc.status = DocStatus.FAILED
            doc.error = "已取消"
            return

        # --- Parse ---
        doc.status = DocStatus.PARSING
        doc.message = "解析文档结构..."

        tex_path = _find_main_tex(doc.source_path)
        if not tex_path:
            raise FileNotFoundError(f"未找到 .tex 文件: {doc.source_path}")

        doc_struct = parse_tex_file(tex_path)
        doc.sections_count = len(doc_struct.sections)
        doc.progress = 0.1

        content = tex_path.read_text(encoding="utf-8", errors="ignore")

        # --- Polish ---
        if do_polish and doc_struct.sections:
            if cancel_event.is_set():
                doc.status = DocStatus.FAILED
                doc.error = "已取消"
                return

            doc.status = DocStatus.POLISHING
            doc.message = "AI 润色中..."

            def _progress_cb(cur, tot, title):
                doc.progress = 0.1 + 0.7 * (cur / max(tot, 1))
                doc.message = f"润色: {title} ({cur}/{tot})"
                doc.polished_count = cur

            polished = polish_full_document(
                sections=doc_struct.sections,
                abstract=doc_struct.abstract,
                tier=tier,
                model=model,
                provider=provider,
                progress_callback=_progress_cb,
                max_workers=2,
            )

            if "__abstract__" in polished and doc_struct.abstract:
                abs_start = content.find(r"\begin{abstract}")
                abs_end = content.find(r"\end{abstract}")
                if abs_start != -1 and abs_end != -1:
                    content = (
                        content[:abs_start + len(r"\begin{abstract}")]
                        + "\n" + polished["__abstract__"] + "\n"
                        + content[abs_end:]
                    )

            sorted_sections = sorted(
                [(idx, s) for idx, s in enumerate(doc_struct.sections)
                 if _section_key(idx, s.title) in polished],
                key=lambda t: t[1].line_start,
                reverse=True,
            )
            for idx, section in sorted_sections:
                content = replace_section_content(
                    content, section, polished[_section_key(idx, section.title)]
                )

            doc.polished_count = len(polished)
            doc.progress = 0.8

        # --- Cite ---
        if do_cite and config.get("bib_entries"):
            if cancel_event.is_set():
                doc.status = DocStatus.FAILED
                doc.error = "已取消"
                return

            doc.status = DocStatus.CITING
            doc.message = "插入引用..."

            from agents.citation_agent import batch_insert_citations

            sections_text = {s.title: s.content for s in doc_struct.sections}
            content, cite_results = batch_insert_citations(
                full_content=content,
                sections_text=sections_text,
                bib_entries=config["bib_entries"],
                max_citations=max_citations,
                model=model,
                provider=provider,
            )
            doc.cited_count = len(cite_results)
            doc.progress = 0.9

        # --- Export ---
        doc.status = DocStatus.EXPORTING
        doc.message = "导出结果..."

        out_path = tex_path.parent / f"{tex_path.stem}_final{tex_path.suffix}"
        out_path.write_text(content, encoding="utf-8")
        doc.result_path = out_path
        doc.progress = 0.92

        # --- arXiv Packaging (optional) ---
        do_package = config.get("arxiv_package", False)
        if do_package and not cancel_event.is_set():
            doc.status = DocStatus.PACKAGING
            doc.message = "arXiv 打包中..."
            doc.progress = 0.93

            from core.arxiv_tools import generate_bbl, package_for_arxiv

            if config.get("auto_bbl", True):
                bbl_ok, _bbl_log, _bbl_path = generate_bbl(tex_path, engine=config.get("engine", "pdflatex"))
                if bbl_ok and _bbl_path:
                    doc.message = "已生成 .bbl，正在打包..."
                doc.progress = 0.95

            archive_out = tex_path.parent / f"{tex_path.stem}_arxiv.tar.gz"
            success, archive_path, _msg, _changes = package_for_arxiv(
                project_dir=doc.source_path,
                main_tex=tex_path,
                output_path=archive_out,
                strip_comments=True,
                do_flatten=config.get("flatten", True),
                do_sanitize=config.get("sanitize", True),
                use_final_tex=out_path,
                inline_bbl=config.get("inline_bbl", False),
            )
            if success:
                doc.archive_path = archive_path
                doc.message = f"arXiv 包: {archive_path.name}"
            doc.progress = 0.98

        doc.progress = 1.0
        doc.status = DocStatus.COMPLETED
        doc.message = "完成"

    except Exception as e:
        doc.status = DocStatus.FAILED
        doc.error = f"{type(e).__name__}: {e}"
        doc.message = f"失败: {doc.error}"
        traceback.print_exc()
    finally:
        doc.finished_at = time.time()


def submit_batch(
    job_id: str,
    project_dirs: list[Path],
    config: dict[str, Any],
    max_concurrent: int = 3,
) -> BatchJob:
    """Submit a batch of documents for processing.

    Args:
        job_id: Unique identifier for this batch.
        project_dirs: List of directories, each containing a LaTeX project.
        config: Shared config dict with keys: model, provider, tier, polish, cite, etc.
        max_concurrent: Max documents to process in parallel.

    Returns the BatchJob for tracking.
    """
    with _lock:
        existing = _jobs.get(job_id)
        if existing and not existing.is_done:
            return existing

    job = BatchJob(job_id=job_id, config=config, started_at=time.time())
    for i, pdir in enumerate(project_dirs):
        doc_id = f"doc_{i}_{pdir.name}"
        job.docs[doc_id] = DocTask(doc_id=doc_id, source_path=pdir)

    with _lock:
        _jobs[job_id] = job

    def _run_batch():
        from core.background import _snapshot_llm_config, _restore_llm_config
        snapshot = _snapshot_llm_config()

        with ThreadPoolExecutor(max_workers=max_concurrent) as pool:
            futures: list[Future] = []
            for doc in job.docs.values():
                def _worker(d=doc):
                    _restore_llm_config(snapshot)
                    _process_single_doc(d, config, job.cancel_event)
                futures.append(pool.submit(_worker))

            for f in futures:
                f.result()

        job.finished_at = time.time()

    t = threading.Thread(target=_run_batch, daemon=True, name=f"batch-{job_id}")
    t.start()
    return job


def get_batch(job_id: str) -> Optional[BatchJob]:
    """Get current state of a batch job."""
    return _jobs.get(job_id)


def cancel_batch(job_id: str) -> None:
    """Cancel a running batch job."""
    job = _jobs.get(job_id)
    if job:
        job.cancel_event.set()


def clear_batch(job_id: str) -> None:
    """Remove a finished batch job."""
    with _lock:
        job = _jobs.get(job_id)
        if job:
            job.cancel_event.set()
        _jobs.pop(job_id, None)
