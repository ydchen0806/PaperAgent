"""Background task runner for long-running AI operations.

Tasks run in daemon threads so they survive Streamlit page switches.
Results are stored in a global dict (shared across all Streamlit reruns
within the same server process).

Before spawning a thread, the runner snapshots the current LLM configuration
(API keys, base URLs) from Streamlit session_state and restores them inside
the thread, because st.session_state is inaccessible from non-main threads.
"""

from __future__ import annotations

import os
import threading
import time
import traceback
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional


class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class TaskResult:
    task_id: str
    status: TaskStatus = TaskStatus.PENDING
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: Optional[str] = None
    started_at: float = 0.0
    finished_at: float = 0.0
    cancel_event: threading.Event = field(default_factory=threading.Event)

    @property
    def elapsed(self) -> float:
        if self.finished_at:
            return self.finished_at - self.started_at
        if self.started_at:
            return time.time() - self.started_at
        return 0.0


_tasks: dict[str, TaskResult] = {}
_lock = threading.Lock()


def is_cancelled(task_id: str) -> bool:
    """Check if a task has been cancelled. Call this from within task functions."""
    task = _tasks.get(task_id)
    return task is not None and task.cancel_event.is_set()


def _snapshot_llm_config() -> dict:
    """Capture current LLM config from Streamlit session_state + env.

    Returns a dict that _restore_llm_config can use inside a background thread.
    """
    snapshot: dict = {"api_keys": {}, "base_url": None, "provider": None}
    try:
        import streamlit as st
        snapshot["api_keys"] = dict(st.session_state.get("api_keys", {}))
        snapshot["base_url"] = st.session_state.get("custom_base_url", "")
        snapshot["provider"] = st.session_state.get("selected_provider", "")
    except Exception:
        pass

    try:
        from core.llm_router import _custom_base_urls
        if _custom_base_urls:
            snapshot["_custom_base_urls"] = dict(_custom_base_urls)
    except Exception:
        pass

    for env_key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY",
                     "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY"):
        val = os.environ.get(env_key)
        if val:
            snapshot.setdefault("env", {})[env_key] = val

    return snapshot


def _restore_llm_config(snapshot: dict) -> None:
    """Restore LLM config inside a background thread (no st.session_state)."""
    for env_key, val in snapshot.get("env", {}).items():
        os.environ[env_key] = val

    api_keys = snapshot.get("api_keys", {})
    if api_keys:
        from core.llm_router import configure_api_keys
        configure_api_keys(api_keys)

    from core.llm_router import set_custom_base_url, _custom_base_urls

    saved_urls = snapshot.get("_custom_base_urls", {})
    for prov, url in saved_urls.items():
        set_custom_base_url(prov, url)

    base_url = snapshot.get("base_url")
    provider = snapshot.get("provider")
    if base_url and provider:
        set_custom_base_url(provider, base_url)


def submit_task(
    task_id: str,
    fn: Callable[..., Any],
    args: tuple = (),
    kwargs: dict | None = None,
) -> TaskResult:
    """Submit a function to run in a background thread.

    If a task with the same ID is already running, returns the existing task.
    If a previous task with the same ID completed/failed, it is replaced.

    Automatically snapshots the current LLM configuration (API keys, base URLs)
    and restores it inside the thread so AI calls work correctly.
    """
    kwargs = kwargs or {}
    llm_snapshot = _snapshot_llm_config()

    with _lock:
        existing = _tasks.get(task_id)
        if existing and existing.status == TaskStatus.RUNNING:
            return existing

        task = TaskResult(task_id=task_id, status=TaskStatus.PENDING)
        _tasks[task_id] = task

    def _run():
        _restore_llm_config(llm_snapshot)
        task.status = TaskStatus.RUNNING
        task.started_at = time.time()
        task.message = "正在执行..."
        try:
            task.result = fn(*args, **kwargs)
            task.status = TaskStatus.COMPLETED
            task.progress = 1.0
            task.message = "完成"
        except Exception as e:
            task.status = TaskStatus.FAILED
            task.error = f"{type(e).__name__}: {e}"
            task.message = f"失败: {task.error}"
            traceback.print_exc()
        finally:
            task.finished_at = time.time()

    t = threading.Thread(target=_run, daemon=True, name=f"bg-{task_id}")
    t.start()
    return task


def get_task(task_id: str) -> Optional[TaskResult]:
    """Get the current state of a background task."""
    return _tasks.get(task_id)


def update_task_progress(task_id: str, progress: float, message: str = "") -> None:
    """Update progress from within the running task function."""
    task = _tasks.get(task_id)
    if task:
        task.progress = min(progress, 1.0)
        if message:
            task.message = message


def clear_task(task_id: str) -> None:
    """Cancel and remove a task."""
    with _lock:
        task = _tasks.get(task_id)
        if task:
            task.cancel_event.set()
        _tasks.pop(task_id, None)


def cleanup_old_tasks(max_age_seconds: float = 3600) -> int:
    """Remove completed/failed tasks older than max_age_seconds. Returns count removed."""
    now = time.time()
    to_remove = []
    with _lock:
        for tid, task in _tasks.items():
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
                if task.finished_at and (now - task.finished_at) > max_age_seconds:
                    to_remove.append(tid)
        for tid in to_remove:
            _tasks.pop(tid, None)
    return len(to_remove)


def list_tasks() -> dict[str, TaskResult]:
    """Return all tasks."""
    return dict(_tasks)
