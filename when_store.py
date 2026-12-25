"""Persistence for the When time-zone planner: per-user preferences and the
read-only GeoNames place-search index built at image build time.

Preferences are keyed by the same trusted-identity actor hash `backend/app/main.py`
already derives from Authelia/OAuth headers, so this file intentionally has no
identity logic of its own.
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class WhenPlace(BaseModel):
    geonameId: int
    name: str
    region: str = ""
    country: str
    countryCode: str
    zone: str
    latitude: float
    longitude: float


class WhenDisplaySettings(BaseModel):
    showLabel: bool = True
    showRegion: bool = True
    showCountry: bool = True
    showAbbreviation: bool = True
    showIanaZone: bool = False
    showUtcOffset: bool = True
    showCurrentTime: bool = True
    showCurrentDate: bool = True


class WhenPreferences(BaseModel):
    homeZone: str = Field(min_length=1, max_length=100)
    zones: list[str] = Field(min_length=1, max_length=30)
    intervalMinutes: int = 30
    bandMode: Literal["workday", "daylight"] = "workday"
    placeByZone: dict[str, WhenPlace] = Field(default_factory=dict)
    customLabels: dict[str, str] = Field(default_factory=dict)
    display: WhenDisplaySettings = Field(default_factory=WhenDisplaySettings)

    @field_validator("intervalMinutes")
    @classmethod
    def valid_interval(cls, value: int) -> int:
        if value not in (30, 60):
            raise ValueError("intervalMinutes must be 30 or 60")
        return value

    @field_validator("customLabels")
    @classmethod
    def valid_custom_labels(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 30:
            raise ValueError("customLabels cannot contain more than 30 entries")
        cleaned = {zone: label.strip() for zone, label in value.items() if label.strip()}
        if any(len(zone) > 100 or len(label) > 60 for zone, label in cleaned.items()):
            raise ValueError("custom label keys or values are too long")
        return cleaned


class WhenStore:
    def __init__(self, data_path: Path, place_index_path: Path):
        self.data_path = data_path
        self.place_index_path = place_index_path

    @contextmanager
    def _database(self):
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.data_path)
        try:
            connection.row_factory = sqlite3.Row
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialise(self) -> None:
        with self._database() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS when_preferences (
                    user_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )

    def get_preferences(self, user_key: str) -> dict | None:
        with self._database() as connection:
            row = connection.execute(
                "SELECT payload_json FROM when_preferences WHERE user_key = ?", (user_key,)
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def put_preferences(self, user_key: str, preferences: WhenPreferences) -> None:
        payload = preferences.model_dump_json()
        with self._database() as connection:
            connection.execute(
                """INSERT INTO when_preferences (user_key, payload_json) VALUES (?, ?)
                ON CONFLICT(user_key) DO UPDATE SET payload_json=excluded.payload_json,
                updated_at=CURRENT_TIMESTAMP""",
                (user_key, payload),
            )

    def search_places(self, query: str, limit: int = 8) -> list[dict]:
        tokens = re.findall(r"[^\W_]+", query, flags=re.UNICODE)
        if not tokens or not self.place_index_path.is_file():
            return []
        match_query = " AND ".join(f'"{token.replace(chr(34), chr(34) * 2)}"*' for token in tokens)
        normalized_query = " ".join(tokens).casefold()
        connection = sqlite3.connect(f"file:{self.place_index_path}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                """SELECT p.*, bm25(place_search, 10.0, 4.0, 2.0, 1.0) AS relevance
                FROM place_search
                JOIN places p ON p.geoname_id = place_search.rowid
                WHERE place_search MATCH ?
                ORDER BY
                    CASE
                        WHEN lower(p.region) = ? THEN 0
                        WHEN lower(p.name) = ? THEN 1
                        WHEN lower(p.country) = ? THEN 2
                        ELSE 3
                    END,
                    CASE WHEN lower(p.region) = ? THEN p.population END DESC,
                    relevance,
                    p.population DESC
                LIMIT ?""",
                (match_query, normalized_query, normalized_query, normalized_query, normalized_query, limit),
            ).fetchall()
        finally:
            connection.close()
        return [{
            "geonameId": row["geoname_id"],
            "name": row["name"],
            "region": row["region"],
            "country": row["country"],
            "countryCode": row["country_code"],
            "zone": row["timezone"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
        } for row in rows]
