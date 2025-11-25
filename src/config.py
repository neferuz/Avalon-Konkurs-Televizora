from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise RuntimeError(f"Environment variable '{key}' is not set")
    return value


def get_bot_token() -> str:
    return _require("TELEGRAM_BOT_TOKEN")


def get_required_channels() -> list[str]:
    channels = _require("REQUIRED_CHANNELS")
    normalized: list[str] = []
    for item in channels.split(","):
        channel = _normalize_channel(item)
        if channel:
            normalized.append(channel)
    if not normalized:
        raise RuntimeError("REQUIRED_CHANNELS must contain at least one channel")
    return normalized


def get_database_path() -> Path:
    path = Path(os.getenv("DATABASE_PATH", "./data/contest.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_greeting_video_path() -> Path:
    path = Path(os.getenv("GREETING_VIDEO_PATH", "./video2.mp4"))
    if not path.is_file():
        raise FileNotFoundError(
            f"Greeting video not found at '{path.resolve()}'. Update GREETING_VIDEO_PATH."
        )
    return path


def get_rules_message() -> str:
    return (
        "1. Kanallarga obuna bo‘ling\n"
        "2. «Obunani tekshirish» tugmasini bosing\n"
        "3. Kontakt yuboring\n"
        "4. Ishtirokchi raqamini oling"
    )


def send_greeting_as_document() -> bool:
    value = os.getenv("SEND_GREETING_AS_DOCUMENT", "false")
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_excel_output_path() -> Path:
    path = Path(os.getenv("EXCEL_EXPORT_PATH", "./data/participants.xlsx"))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_export_chat_ids() -> list[int]:
    raw_value = os.getenv("EXPORT_CHAT_IDS", "-5072933108")
    chat_ids: list[int] = []
    for item in raw_value.split(","):
        stripped = item.strip()
        if not stripped:
            continue
        try:
            chat_ids.append(int(stripped))
        except ValueError as exc:
            raise RuntimeError(f"EXPORT_CHAT_IDS contains non-integer value: {stripped}") from exc
    if not chat_ids:
        raise RuntimeError("EXPORT_CHAT_IDS must contain at least one chat id")
    return chat_ids


def _normalize_channel(value: str) -> str:
    value = value.strip()
    if not value:
        return ""

    if value.startswith(("http://", "https://")):
        stripped = value.rstrip("/").split("/")[-1]
    elif value.startswith("t.me/"):
        stripped = value.split("/", 1)[-1]
    else:
        stripped = value

    if stripped.startswith("@"):
        stripped = stripped[1:]

    stripped = stripped.strip()
    if not stripped:
        return ""

    return f"@{stripped}"
