# sqlite connections, one writer at a time

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# columns added later, old databases get them on start
_ADDED_COLUMNS = {
    "site_results": (
        "irradiance_w_m2 REAL", "air_temp_c REAL", "relative_humidity_pct REAL", "aerosol_depth REAL",
        "air_velocity_m_s REAL", "elevation_m REAL", "land_cover_class INTEGER", "in_reserve INTEGER",
    ),
    "telemetry_readings": ("irradiance_w_m2 REAL", "air_speed_ms REAL", "power_kw REAL"),
}


# new connection for each operation
class SQLiteDatabase:

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        # sqlite allows one writer, this lock avoids "database is locked" errors
        self.write_lock = threading.RLock()
        self.writer_slots = threading.Semaphore(4)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")  # readers keep working during writes
            connection.executescript(schema)
            for table, columns in _ADDED_COLUMNS.items():
                present = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
                for column in columns:
                    if column.split()[0] not in present:
                        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column}")

    # holds the write lock until the transaction ends
    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        with self.writer_slots, self.write_lock, self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            yield connection

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA synchronous = NORMAL")
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
