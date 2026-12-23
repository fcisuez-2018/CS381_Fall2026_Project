# old databases should still open

import sqlite3

from scpp.persistence import SQLiteDatabase

NEW = {"irradiance_w_m2", "air_temp_c", "air_velocity_m_s", "in_reserve"}


def columns(path, table):
    with sqlite3.connect(path) as db:
        return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def test_old_tables_get_the_new_columns_and_keep_their_rows(tmp_path):
    path = tmp_path / "old.sqlite3"
    SQLiteDatabase(path).initialize()
    with sqlite3.connect(path) as db:
        for name in ("irradiance_w_m2", "air_speed_ms", "power_kw"):
            db.execute(f"ALTER TABLE telemetry_readings DROP COLUMN {name}")
        for name in NEW:
            db.execute(f"ALTER TABLE site_results DROP COLUMN {name}")
        db.execute("""INSERT INTO telemetry_readings (sensor_id, site_id, station, sequence, observed_at, received_at)
                      VALUES ('s', 'a', 'turbine_hub', 1, 'x', 'x')""")
    database = SQLiteDatabase(path)
    database.initialize()
    database.initialize()  # a second start changes nothing
    assert NEW <= columns(path, "site_results")
    with database.connect() as db:
        assert db.execute("SELECT sensor_id, power_kw FROM telemetry_readings").fetchone()[:] == ("s", None)
