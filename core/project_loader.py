"""Load LaTeX projects from local ZIP, Overleaf cookie, Overleaf URL, or Overleaf Git."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

import requests

from config.settings import WORKSPACE_DIR

_BASE = Path(__file__).resolve().parent.parent / WORKSPACE_DIR


def _ensure_workspace() -> Path:
    _BASE.mkdir(parents=True, exist_ok=True)
    return _BASE


def _extract_zip(zip_path: Path, project_name: str) -> Path:
    dest = _ensure_workspace() / project_name
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest)

    # If the zip contained a single top-level directory, flatten it
    children = list(dest.iterdir())
    if len(children) == 1 and children[0].is_dir():
        inner = children[0]
        for item in inner.iterdir():
            shutil.move(str(item), str(dest / item.name))
        inner.rmdir()

    return dest


def load_from_zip(zip_bytes: bytes, filename: str = "project.zip") -> Path:
    """Load a project from uploaded ZIP bytes."""
    project_name = Path(filename).stem
    tmp = Path(tempfile.mktemp(suffix=".zip"))
    tmp.write_bytes(zip_bytes)
    try:
        return _extract_zip(tmp, project_name)
    finally:
        tmp.unlink(missing_ok=True)


def load_from_zip_path(zip_path: str | Path) -> Path:
    """Load a project from a local ZIP file path."""
    zip_path = Path(zip_path)
    project_name = zip_path.stem
    return _extract_zip(zip_path, project_name)


def _parse_overleaf_project_id(url: str) -> str:
    """Extract project ID from an Overleaf URL like https://www.overleaf.com/project/abc123."""
    m = re.search(r"/project/([a-f0-9]+)", url)
    if m:
        return m.group(1)
    m = re.search(r"overleaf\.com/([a-f0-9]{24})", url)
    if m:
        return m.group(1)
    raise ValueError(f"Cannot extract Overleaf project ID from URL: {url}")


def load_from_overleaf_cookie(
    project_id: str,
    session_cookie: str,
    overleaf_host: str = "https://www.overleaf.com",
) -> Path:
    """Download an Overleaf project ZIP using a session cookie."""
    url = f"{overleaf_host}/project/{project_id}/download/zip"
    cookies = {"overleaf_session2": session_cookie}
    resp = requests.get(url, cookies=cookies, timeout=120, stream=True)
    resp.raise_for_status()

    tmp = Path(tempfile.mktemp(suffix=".zip"))
    with open(tmp, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)
    try:
        return _extract_zip(tmp, project_id)
    finally:
        tmp.unlink(missing_ok=True)


def load_from_overleaf_url(
    url: str,
    session_cookie: str,
    overleaf_host: str = "https://www.overleaf.com",
) -> Path:
    """Download an Overleaf project by its share/project URL + session cookie."""
    project_id = _parse_overleaf_project_id(url)
    return load_from_overleaf_cookie(project_id, session_cookie, overleaf_host)


def load_from_overleaf_git(
    git_url: str,
    token: Optional[str] = None,
    project_name: Optional[str] = None,
) -> Path:
    """Clone an Overleaf project via its Git integration URL.

    git_url example: https://git.overleaf.com/abc123
    token: Overleaf Git authentication token
    """
    if not project_name:
        project_name = git_url.rstrip("/").split("/")[-1]

    dest = _ensure_workspace() / project_name
    if dest.exists():
        shutil.rmtree(dest)

    clone_url = git_url
    if token:
        # Insert token into URL for authentication
        clone_url = git_url.replace("https://", f"https://git:{token}@")

    subprocess.run(
        ["git", "clone", "--depth", "1", clone_url, str(dest)],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return dest


def _score_tex_candidate(tex_file: Path, project_dir: Path) -> tuple[int, str]:
    """Score a .tex file on how likely it is to be the main document.

    Returns (score, reason) — higher score = more likely to be main file.
    """
    try:
        content = tex_file.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return (0, "unreadable")

    score = 0
    reasons = []

    name_lower = tex_file.stem.lower()
    if name_lower in ("main", "paper", "manuscript", "article"):
        score += 50
        reasons.append(f"common name '{tex_file.name}'")

    if r"\documentclass" in content:
        score += 40
        reasons.append("has \\documentclass")

    if r"\begin{document}" in content:
        score += 30
        reasons.append("has \\begin{document}")

    if r"\maketitle" in content:
        score += 10
        reasons.append("has \\maketitle")

    if r"\begin{abstract}" in content:
        score += 10
        reasons.append("has abstract")

    input_count = content.count(r"\input{") + content.count(r"\include{")
    if input_count > 0:
        score += min(input_count * 5, 20)
        reasons.append(f"includes {input_count} sub-files")

    if tex_file.parent == project_dir:
        score += 5
        reasons.append("root-level")

    return (score, "; ".join(reasons) if reasons else "no signals")


def rank_tex_candidates(project_dir: Path) -> list[tuple[Path, int, str]]:
    """Return all .tex files ranked by likelihood of being the main document.

    Each entry is (path, score, reason_string).
    """
    tex_files = sorted(project_dir.rglob("*.tex"))
    scored = []
    for f in tex_files:
        s, r = _score_tex_candidate(f, project_dir)
        scored.append((f, s, r))
    scored.sort(key=lambda x: -x[1])
    return scored


def find_main_tex(project_dir: Path) -> Optional[Path]:
    """Find the most likely main .tex file in a project directory."""
    ranked = rank_tex_candidates(project_dir)
    if not ranked:
        return None
    return ranked[0][0]


def list_tex_files(project_dir: Path) -> list[Path]:
    """List all .tex files in the project."""
    return sorted(project_dir.rglob("*.tex"))


def list_image_files(project_dir: Path) -> list[Path]:
    """List all image files in the project."""
    exts = {".png", ".jpg", ".jpeg", ".pdf", ".eps", ".svg", ".tikz"}
    results = []
    for f in sorted(project_dir.rglob("*")):
        if f.suffix.lower() in exts and f.is_file():
            results.append(f)
    return results
