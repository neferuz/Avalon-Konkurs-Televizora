from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from .config import get_database_path


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or get_database_path()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path)
        self._conn.row_factory = sqlite3.Row
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS participants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                phone TEXT,
                unique_number INTEGER UNIQUE,
                subscribed_channels TEXT,
                campaign_answer TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self._conn.commit()
        self._ensure_campaign_answer_column()

    def _ensure_campaign_answer_column(self) -> None:
        cursor = self._conn.execute("PRAGMA table_info(participants)")
        columns = {row[1] for row in cursor.fetchall()}
        if "campaign_answer" not in columns:
            self._conn.execute("ALTER TABLE participants ADD COLUMN campaign_answer TEXT")
            self._conn.commit()

    def record_participant(
        self,
        telegram_id: int,
        username: str | None,
        first_name: str | None,
        last_name: str | None,
        phone: str,
        subscribed_channels: Iterable[str],
        campaign_answer: str | None = None,
    ) -> tuple[int, bool]:
        existing = self.get_participant(telegram_id)
        if existing is not None:
            if campaign_answer:
                self.update_campaign_answer(telegram_id, campaign_answer)
            return int(existing["unique_number"]), False

        unique_number = self._next_unique_number()
        self._conn.execute(
            """
            INSERT INTO participants (
                telegram_id,
                username,
                first_name,
                last_name,
                phone,
                unique_number,
                subscribed_channels,
                campaign_answer
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                telegram_id,
                username,
                first_name,
                last_name,
                phone,
                unique_number,
                ",".join(subscribed_channels),
                campaign_answer,
            ),
        )
        self._conn.commit()
        return unique_number, True

    def get_participant(self, telegram_id: int) -> sqlite3.Row | None:
        cursor = self._conn.execute(
            """
            SELECT telegram_id, username, first_name, last_name, phone, unique_number, campaign_answer, created_at
            FROM participants
            WHERE telegram_id = ?
            """,
            (telegram_id,),
        )
        return cursor.fetchone()

    def _next_unique_number(self) -> int:
        cursor = self._conn.execute("SELECT MAX(unique_number) FROM participants")
        (current_max,) = cursor.fetchone()
        return (current_max or 0) + 1

    def fetch_all(self) -> list[sqlite3.Row]:
        cursor = self._conn.execute(
            """
            SELECT telegram_id, username, first_name, last_name, phone, unique_number, campaign_answer, created_at
            FROM participants
            """
        )
        return cursor.fetchall()

    def update_campaign_answer(self, telegram_id: int, answer: str) -> None:
        self._conn.execute(
            "UPDATE participants SET campaign_answer = ? WHERE telegram_id = ?",
            (answer, telegram_id),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


_db_instance: Database | None = None


def get_db() -> Database:
    global _db_instance
    if _db_instance is None:
        _db_instance = Database()
    return _db_instance
