"""Persist user preferences (API keys, model selection, etc.) to a local JSON file.

The saved file lives at ~/.paperagent/config.json and is never committed to git.
All values are stored in plaintext — this is a convenience feature for personal use,
not a security vault.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Optional

_file_lock = threading.Lock()

_CONFIG_DIR = Path.home() / ".paperagent"
_CONFIG_FILE = _CONFIG_DIR / "config.json"


def _ensure_dir() -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> dict[str, Any]:
    """Load saved configuration. Returns empty dict if nothing saved yet."""
    with _file_lock:
        if not _CONFIG_FILE.exists():
            return {}
        try:
            return json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}


def save_config(data: dict[str, Any]) -> None:
    """Save configuration to disk."""
    with _file_lock:
        _ensure_dir()
        _CONFIG_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def save_preferences(
    api_keys: dict[str, str],
    selected_provider: str = "",
    selected_model: str = "",
    polish_tier: int = 2,
    preset_choice: str = "",
    preset_key: str = "",
    custom_base_url: str = "",
    custom_model: str = "",
) -> None:
    """Save all user preferences in one call."""
    data = load_config()
    # Only store non-empty keys
    data["api_keys"] = {k: v for k, v in api_keys.items() if v}
    data["selected_provider"] = selected_provider
    data["selected_model"] = selected_model
    data["polish_tier"] = polish_tier
    data["preset_choice"] = preset_choice
    data["preset_key"] = preset_key
    data["custom_base_url"] = custom_base_url
    data["custom_model"] = custom_model
    save_config(data)


def clear_saved_preferences() -> None:
    """Delete the saved config file."""
    if _CONFIG_FILE.exists():
        _CONFIG_FILE.unlink()


def get_config_path() -> str:
    """Return the path to the config file (for display purposes)."""
    return str(_CONFIG_FILE)


# ---------------------------------------------------------------------------
# Citation memory — persists BibTeX entries across sessions
# ---------------------------------------------------------------------------
_CITE_MEMORY_FILE = _CONFIG_DIR / "cite_memory.json"


def load_cite_memory() -> list[dict]:
    """Load saved citation entries. Returns empty list if nothing saved."""
    with _file_lock:
        if not _CITE_MEMORY_FILE.exists():
            return []
        try:
            return json.loads(_CITE_MEMORY_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []


def save_cite_memory(entries: list[dict]) -> None:
    """Save citation entries to disk."""
    with _file_lock:
        _ensure_dir()
        _CITE_MEMORY_FILE.write_text(
            json.dumps(entries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def clear_cite_memory() -> None:
    """Delete the citation memory file."""
    with _file_lock:
        if _CITE_MEMORY_FILE.exists():
            _CITE_MEMORY_FILE.unlink()
