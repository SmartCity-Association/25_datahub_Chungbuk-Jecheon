"""Read deployment-managed prompt assets from a read-only directory."""

from __future__ import annotations

import os
from pathlib import Path


def prompt_directory() -> Path:
    return Path(os.environ.get("SMARTCITY_PROMPT_DIR") or "/run/smartcity/prompts")


def read_prompt_file(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Missing external prompt: {path} (SMARTCITY_PROMPT_DIR)") from exc
    if not text.strip():
        raise ValueError(f"Empty external prompt: {path}")
    return text
