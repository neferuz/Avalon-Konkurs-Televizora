from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CACHE_PATH = Path("./data/cache.json")
CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)


def _load_cache() -> dict[str, Any]:
    if not CACHE_PATH.exists():
        return {}
    try:
        with CACHE_PATH.open("r", encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError:
        return {}


def _save_cache(data: dict[str, Any]) -> None:
    with CACHE_PATH.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def get_greeting_video_file_id(as_document: bool) -> str | None:
    entry = _load_cache().get("greeting_video")
    if isinstance(entry, dict) and entry.get("as_document") is as_document:
        return entry.get("file_id")
    return None


def set_greeting_video_file_id(file_id: str, as_document: bool) -> None:
    data = _load_cache()
    data["greeting_video"] = {"file_id": file_id, "as_document": as_document}
    _save_cache(data)


def clear_greeting_video_file_id() -> None:
    data = _load_cache()
    if "greeting_video" in data:
        data.pop("greeting_video")
        _save_cache(data)
