# shared fixtures

from __future__ import annotations

from pathlib import Path

import pytest

from scpp.persistence import SQLiteDatabase

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return DATA_DIR


@pytest.fixture(scope="session")
def sample_csv() -> Path:
    return DATA_DIR / "synthetic" / "environmental_observations.csv"


@pytest.fixture
def database(tmp_path) -> SQLiteDatabase:
    db = SQLiteDatabase(tmp_path / "test.sqlite3")
    db.initialize()
    return db


@pytest.fixture
def settings(tmp_path):
    from scpp.config import Settings

    return Settings(
        data_dir=DATA_DIR, database_path=tmp_path / "test.sqlite3", worker_processes=2, api_port=0, telemetry_port=0,
    )
