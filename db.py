import sqlite3
from datetime import date
from typing import Dict, List, Optional

from mountains import MOUNTAINS


def init_db(db_path: str) -> sqlite3.Connection:
    """Open (or create) the SQLite database, apply schema, seed mountains."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS mountains (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    UNIQUE NOT NULL,
            latitude    REAL    NOT NULL,
            longitude   REAL    NOT NULL,
            elevation_m REAL
        );

        CREATE TABLE IF NOT EXISTS observations (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            mountain_id           INTEGER NOT NULL REFERENCES mountains(id),
            mountain_name         TEXT    NOT NULL,
            timestamp             TEXT    NOT NULL,
            temperature_c         REAL,
            windspeed_10m_kts     REAL,
            winddirection_10m_deg REAL,
            windgusts_10m_kts     REAL,
            precipitation_mm      REAL,
            snowfall_cm           REAL,
            snow_depth_m          REAL,
            cloud_cover_pct       REAL,
            weather_code          INTEGER,
            weather_description   TEXT,
            UNIQUE(mountain_id, timestamp)
        );
    """)

    conn.executemany(
        "INSERT OR IGNORE INTO mountains (name, latitude, longitude, elevation_m) VALUES (?, ?, ?, ?)",
        [
            (name, info["lat"], info["lon"], info["elevation_m"])
            for name, info in MOUNTAINS.items()
        ],
    )
    conn.commit()
    return conn


def get_mountain_id(conn: sqlite3.Connection, name: str) -> Optional[int]:
    row = conn.execute("SELECT id FROM mountains WHERE name = ?", (name,)).fetchone()
    return row[0] if row else None


def has_data(conn: sqlite3.Connection, mountain_id: int, start_date: str, end_date: str) -> bool:
    """Return True if every calendar day in [start_date, end_date] already has rows."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    expected_days = (end - start).days + 1
    row = conn.execute(
        """
        SELECT COUNT(DISTINCT DATE(timestamp))
          FROM observations
         WHERE mountain_id = ?
           AND DATE(timestamp) >= ?
           AND DATE(timestamp) <= ?
        """,
        (mountain_id, start_date, end_date),
    ).fetchone()
    return row[0] >= expected_days


def insert_observations(
    conn: sqlite3.Connection, mountain_id: int, mountain_name: str, records: List[dict]
) -> int:
    """Insert records, silently skipping duplicates. Returns count of newly inserted rows."""
    before = conn.execute(
        "SELECT COUNT(*) FROM observations WHERE mountain_id = ?", (mountain_id,)
    ).fetchone()[0]

    conn.executemany(
        """
        INSERT OR IGNORE INTO observations
            (mountain_id, mountain_name, timestamp, temperature_c, windspeed_10m_kts,
             winddirection_10m_deg, windgusts_10m_kts, precipitation_mm,
             snowfall_cm, snow_depth_m, cloud_cover_pct, weather_code, weather_description)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                mountain_id,
                mountain_name,
                r["timestamp"],
                r.get("temperature_c"),
                r.get("windspeed_10m_kts"),
                r.get("winddirection_10m_deg"),
                r.get("windgusts_10m_kts"),
                r.get("precipitation_mm"),
                r.get("snowfall_cm"),
                r.get("snow_depth_m"),
                r.get("cloud_cover_pct"),
                r.get("weather_code"),
                r.get("weather_description"),
            )
            for r in records
        ],
    )
    conn.commit()

    after = conn.execute(
        "SELECT COUNT(*) FROM observations WHERE mountain_id = ?", (mountain_id,)
    ).fetchone()[0]
    return after - before
