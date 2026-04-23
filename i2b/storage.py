from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from i2b.models import Opportunity, RawSignal, TrendCard


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


@dataclass
class Storage:
    data_dir: Path
    run_id: str

    def __post_init__(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.run_dir = self.data_dir / "runs" / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "i2b.sqlite3"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self) -> None:
        with self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS raw_signals (
                  id TEXT PRIMARY KEY,
                  source TEXT NOT NULL,
                  title TEXT NOT NULL,
                  text TEXT,
                  url TEXT,
                  created_at TEXT NOT NULL,
                  language_hint TEXT,
                  region_hint TEXT,
                  metadata_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trend_cards (
                  id TEXT PRIMARY KEY,
                  payload_json TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  total_score REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS opportunities (
                  id TEXT PRIMARY KEY,
                  trend_card_id TEXT NOT NULL,
                  payload_json TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  total_score REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS runs (
                  run_id TEXT PRIMARY KEY,
                  started_at TEXT NOT NULL,
                  finished_at TEXT,
                  counts_json TEXT NOT NULL
                );
                """
            )

    def upsert_signals(self, signals: Iterable[RawSignal]) -> int:
        n = 0
        with self._connect() as con:
            for s in signals:
                con.execute(
                    """
                    INSERT INTO raw_signals (id, source, title, text, url, created_at, language_hint, region_hint, metadata_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                      title=excluded.title,
                      text=excluded.text,
                      url=excluded.url,
                      metadata_json=excluded.metadata_json
                    """,
                    (
                        s.id,
                        s.source,
                        s.title,
                        s.text,
                        s.url,
                        s.created_at.isoformat(),
                        s.language_hint,
                        s.region_hint,
                        _json_dumps(s.metadata),
                    ),
                )
                n += 1
            con.commit()
        return n

    def append_run_jsonl(self, name: str, obj: dict[str, Any]) -> None:
        path = self.run_dir / f"{name}.jsonl"
        with path.open("a", encoding="utf-8") as f:
            f.write(_json_dumps(obj) + "\n")

    def save_trend_cards(self, cards: Iterable[TrendCard]) -> None:
        with self._connect() as con:
            for c in cards:
                payload = c.model_dump(mode="json")
                con.execute(
                    """
                    INSERT INTO trend_cards (id, payload_json, created_at, total_score)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                      payload_json=excluded.payload_json,
                      total_score=excluded.total_score
                    """,
                    (c.id, _json_dumps(payload), c.created_at.isoformat(), c.total_score),
                )
                self.append_run_jsonl("trend_cards", payload)
            con.commit()

    def save_opportunities(self, items: Iterable[Opportunity]) -> None:
        with self._connect() as con:
            for o in items:
                payload = o.model_dump(mode="json")
                con.execute(
                    """
                    INSERT INTO opportunities (id, trend_card_id, payload_json, created_at, total_score)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                      payload_json=excluded.payload_json,
                      total_score=excluded.total_score
                    """,
                    (o.id, o.trend_card_id, _json_dumps(payload), o.created_at.isoformat(), o.total_score),
                )
                self.append_run_jsonl("opportunities", payload)
            con.commit()

    def record_run(self, run_id: str, started_at: datetime, finished_at: datetime | None, counts: dict[str, int]) -> None:
        with self._connect() as con:
            con.execute(
                """
                INSERT INTO runs (run_id, started_at, finished_at, counts_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                  finished_at=excluded.finished_at,
                  counts_json=excluded.counts_json
                """,
                (run_id, started_at.isoformat(), finished_at.isoformat() if finished_at else None, _json_dumps(counts)),
            )
            con.commit()


def new_run_id() -> str:
    return str(uuid.uuid4())
