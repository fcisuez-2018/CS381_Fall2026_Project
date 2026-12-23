# all sql queries

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from scpp.persistence.database import SQLiteDatabase


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json_default(value: Any) -> Any:
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"Cannot JSON-serialize {type(value).__name__}")


def _dump(value: Any) -> str:
    return json.dumps(value, default=_json_default, sort_keys=True, allow_nan=False)


# row to dict, json columns are parsed
def _decode(row: Any) -> dict[str, Any]:
    result = {}
    for key in row.keys():
        if key.endswith("_json"):
            result[key[: -len("_json")]] = json.loads(row[key])
        else:
            result[key] = row[key]
    return result


def _positive(limit: int) -> int:
    if limit <= 0:
        raise ValueError("limit must be positive")
    return limit


# runs and their results
class SimulationRepository:

    _REQUIRED = {
        "site_id", "latitude", "longitude", "timestamp", "net_scpp_output_kw", "model_status",
        "eligibility_status", "exclusion_reasons", "missing_inputs",
    }
    _FLOAT_COLUMNS = (
        "collector_dt_k", "outlet_wind_eff", "net_scpp_output_kw", "wind_speed_ms", "slope_deg",
        "grid_distance_dataset_km", "grid_distance_computed_km", "irradiance_w_m2", "air_temp_c",
        "relative_humidity_pct", "aerosol_depth", "air_velocity_m_s", "elevation_m", "land_cover_class", "in_reserve",
    )
    # our name -> name in the csv
    _INPUT_NAMES = {
        "irradiance_w_m2": "G_irrad", "air_temp_c": "T_air_c", "relative_humidity_pct": "RH", "aerosol_depth": "AOD",
    }
    _COLUMNS = (
        "run_id", "site_id", "latitude", "longitude", "timestamp", "model_status", "eligibility_status",
        "exclusion_reasons_json", "missing_inputs_json", "source_catalog", "grid_rule_conflict", *_FLOAT_COLUMNS,
    )

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def create_run(
        self, run_id: str, *, source_description: str, data_origin: str, model_id: str,
        parameter_set: str, config: dict[str, Any], rows_total: int | None = None,
    ) -> None:
        with self.database.write() as db:
            db.execute(
                """INSERT INTO simulation_runs
                (run_id, started_at, status, source_description, data_origin, model_id,
                 parameter_set, config_json, rows_total)
                VALUES (?, ?, 'running', ?, ?, ?, ?, ?, ?)""",
                (run_id, utc_now(), source_description, data_origin, model_id, parameter_set,
                 _dump(config), rows_total),
            )

    def save_observations(self, run_id: str, frame: pd.DataFrame) -> int:
        missing = sorted(self._REQUIRED - set(frame.columns))
        if missing:
            raise ValueError(f"Cannot persist observations; missing columns: {', '.join(missing)}")
        rows = list(self._observation_rows(run_id, frame))
        with self.database.write() as db:
            before = db.execute("SELECT MAX(result_id) FROM site_results").fetchone()[0] or 0
            db.executemany(
                f"""INSERT INTO site_results ({', '.join(self._COLUMNS)})
                VALUES ({', '.join('?' * len(self._COLUMNS))})
                ON CONFLICT(run_id, site_id, timestamp) DO UPDATE SET
                {', '.join(f'{name}=excluded.{name}' for name in self._COLUMNS)}""",
                rows,
            )
            # repeated rows are counted once
            db.execute(
                """UPDATE simulation_runs SET rows_handled = rows_handled + ?,
                   rows_processed = rows_processed +
                     (SELECT COUNT(*) FROM site_results WHERE result_id > ? AND run_id = ?)
                   WHERE run_id = ?""",
                (len(rows), before, run_id, run_id),
            )
        return len(rows)

    def _observation_rows(self, run_id: str, frame: pd.DataFrame) -> Iterable[tuple[Any, ...]]:
        size = len(frame)
        timestamps = pd.to_datetime(frame["timestamp"], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ").tolist()
        floats = [
            _floats(frame[source]) if (source := self._INPUT_NAMES.get(name, name)) in frame.columns else [None] * size
            for name in self._FLOAT_COLUMNS
        ]
        if "wind_speed_ms" not in frame.columns and {"u10", "v10"} <= set(frame.columns):
            floats[self._FLOAT_COLUMNS.index("wind_speed_ms")] = _floats(np.hypot(frame["u10"], frame["v10"]))
        catalog = frame["source_catalog"].tolist() if "source_catalog" in frame.columns else [None] * size
        conflict = frame["grid_rule_conflict"].tolist() if "grid_rule_conflict" in frame.columns else [None] * size
        # same reasons repeat a lot, so encode each one once
        encoded: dict[tuple[str, ...], str] = {}

        def encode(items: Iterable[str]) -> str:
            key = tuple(items)
            return encoded.setdefault(key, json.dumps(key))

        return zip(
            [run_id] * size,
            frame["site_id"].astype(str).tolist(),
            frame["latitude"].astype(float).tolist(),
            frame["longitude"].astype(float).tolist(),
            timestamps,
            frame["model_status"].tolist(),
            [str(value) for value in frame["eligibility_status"]],
            [encode(value) for value in frame["exclusion_reasons"]],
            [encode(value) for value in frame["missing_inputs"]],
            catalog,
            [None if value is None or pd.isna(value) else int(value) for value in conflict],
            *floats,
            strict=True,
        )

    def save_rankings(self, run_id: str, rankings: list[dict[str, Any]]) -> int:
        with self.database.write() as db:
            db.execute("DELETE FROM site_rankings WHERE run_id = ?", (run_id,))
            db.executemany(
                """INSERT INTO site_rankings
                (run_id, rank, site_id, mean_power_kw, eligible_observations, total_observations,
                 suitability_score, criterion_scores_json, missing_criteria_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (run_id, row["rank"], row["site_id"], row["mean_power_kw"], row["eligible_observations"],
                     row["total_observations"], row.get("suitability_score"),
                     _dump(row.get("criterion_scores", {})), _dump(row.get("missing_criteria", [])))
                    for row in rankings
                ],
            )
        return len(rankings)

    def finish_run(
        self, run_id: str, status: str = "completed", error: str | None = None, rows_read: int | None = None,
    ) -> None:
        if status not in {"completed", "failed"}:
            raise ValueError("Final status must be completed or failed")
        with self.database.write() as db:
            db.execute(
                """UPDATE simulation_runs SET finished_at=?, status=?, error_summary=?,
                   rows_read=COALESCE(?, rows_read) WHERE run_id=?""",
                (utc_now(), status, error, rows_read, run_id),
            )

    # close runs left open by a crash
    def fail_interrupted_runs(self) -> list[str]:
        with self.database.write() as db:
            ids = [row[0] for row in db.execute("SELECT run_id FROM simulation_runs WHERE status='running'")]
            db.execute(
                """UPDATE simulation_runs SET status='failed', finished_at=?,
                   error_summary='Interrupted: the server stopped before the run finished'
                   WHERE status='running'""",
                (utc_now(),),
            )
        return ids

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.database.connect() as db:
            row = db.execute("SELECT * FROM simulation_runs WHERE run_id=?", (run_id,)).fetchone()
        return _decode(row) if row else None

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM simulation_runs ORDER BY started_at DESC, rowid DESC LIMIT ?", (_positive(limit),)
            ).fetchall()
        return [_decode(row) for row in rows]

    def get_results(self, run_id: str) -> list[dict[str, Any]]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM site_results WHERE run_id=? ORDER BY timestamp, site_id", (run_id,)
            ).fetchall()
        return [_decode(row) for row in rows]

    def get_rankings(self, run_id: str) -> list[dict[str, Any]]:
        with self.database.connect() as db:
            rows = db.execute("SELECT * FROM site_rankings WHERE run_id=? ORDER BY rank", (run_id,)).fetchall()
        return [_decode(row) for row in rows]


class TelemetryRepository:
    _FIELDS = (
        "temperature_c", "pressure_drop_pa", "turbine_rpm", "wind_speed_ms", "relative_humidity_pct",
        "irradiance_w_m2", "air_speed_ms", "power_kw",
    )

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save_reading(self, reading: dict[str, Any], *, out_of_order: bool = False) -> dict[str, Any]:
        brake = reading.get("brake_engaged")
        values = (
            reading["sensor_id"], reading["site_id"], reading["station"], reading["sequence"], int(out_of_order),
            reading["timestamp"], utc_now(), *(reading.get(name) for name in self._FIELDS),
            None if brake is None else int(brake), int(bool(reading.get("simulated"))),
        )
        with self.database.write() as db:
            row = db.execute(
                f"""INSERT INTO telemetry_readings
                (sensor_id, site_id, station, sequence, out_of_order, observed_at, received_at,
                 {', '.join(self._FIELDS)}, brake_engaged, simulated)
                VALUES ({', '.join('?' * len(values))}) RETURNING *""",
                values,
            ).fetchone()
        return self._present(row)

    def recent(self, limit: int = 100, *, station: str | None = None) -> list[dict[str, Any]]:
        where, params = ("WHERE station = ?", (station,)) if station else ("", ())
        with self.database.connect() as db:
            rows = db.execute(
                f"SELECT * FROM telemetry_readings {where} ORDER BY telemetry_id DESC LIMIT ?",
                (*params, _positive(limit)),
            ).fetchall()
        return [self._present(row) for row in rows]

    # oldest first
    def since(self, moment: str) -> list[dict[str, Any]]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM telemetry_readings WHERE observed_at >= ? ORDER BY observed_at, telemetry_id", (moment,)
            ).fetchall()
        return [self._present(row) for row in rows]

    @staticmethod
    def _present(row: Any) -> dict[str, Any]:
        reading = dict(row)
        for name in ("out_of_order", "brake_engaged", "simulated"):
            reading[name] = None if reading[name] is None else bool(reading[name])
        return reading


class CommandRepository:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def record(
        self, command_id: str, *, command: str, target: str, reason: str | None, status: str,
        delivered_to: list[str], error: str | None = None,
    ) -> None:
        with self.database.write() as db:
            db.execute(
                """INSERT INTO control_commands
                (command_id, command, target, reason, issued_at, status, delivered_to_json, error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (command_id, command, target, reason, utc_now(), status, _dump(delivered_to), error),
            )

    # keeps the ack if it came first
    def set_delivery(self, command_id: str, *, delivered_to: list[str], error: str | None) -> None:
        with self.database.write() as db:
            db.execute(
                """UPDATE control_commands SET delivered_to_json=?, error=?,
                   status=CASE WHEN status='acknowledged' THEN status ELSE ? END WHERE command_id=?""",
                (_dump(delivered_to), error, "delivered" if delivered_to else "failed", command_id),
            )

    def acknowledge(self, command_id: str, sensor_id: str) -> None:
        with self.database.write() as db:
            row = db.execute(
                "SELECT acknowledged_by_json FROM control_commands WHERE command_id=?", (command_id,)
            ).fetchone()
            if row is None:
                return
            sensors = sorted({*json.loads(row[0]), sensor_id})
            db.execute(
                """UPDATE control_commands SET status='acknowledged', acknowledged_by_json=?,
                   acknowledged_at=COALESCE(acknowledged_at, ?) WHERE command_id=?""",
                (_dump(sensors), utc_now(), command_id),
            )

    def get(self, command_id: str) -> dict[str, Any] | None:
        with self.database.connect() as db:
            row = db.execute("SELECT * FROM control_commands WHERE command_id=?", (command_id,)).fetchone()
        return _decode(row) if row else None

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.database.connect() as db:
            rows = db.execute(
                "SELECT * FROM control_commands ORDER BY issued_at DESC, rowid DESC LIMIT ?", (_positive(limit),)
            ).fetchall()
        return [_decode(row) for row in rows]


# saving the same id adds a new version
class ConfigurationRepository:

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(self, config_id: str, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self.database.write() as db:
            row = db.execute(
                """INSERT INTO configurations (config_id, version, name, payload_json, created_at)
                VALUES (?, (SELECT COALESCE(MAX(version), 0) + 1 FROM configurations WHERE config_id=?), ?, ?, ?)
                RETURNING config_id, version, name, payload_json, created_at""",
                (config_id, config_id, name, _dump(payload), utc_now()),
            ).fetchone()
        return _decode(row)

    def list(self, *, config_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        where, params = ("WHERE config_id = ?", (config_id,)) if config_id else ("", ())
        with self.database.connect() as db:
            rows = db.execute(
                f"""SELECT config_id, version, name, payload_json, created_at FROM configurations
                {where} ORDER BY id DESC LIMIT ?""",
                (*params, _positive(limit)),
            ).fetchall()
        return [_decode(row) for row in rows]


class AuditRepository:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def record(
        self, event_type: str, *, actor: str = "system", entity_type: str | None = None,
        entity_id: str | None = None, severity: str = "INFO", details: dict[str, Any] | None = None,
    ) -> int:
        with self.database.write() as db:
            cursor = db.execute(
                """INSERT INTO audit_events
                (occurred_at, actor, event_type, entity_type, entity_id, severity, details_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (utc_now(), actor, event_type, entity_type, entity_id, severity, _dump(details or {})),
            )
            return int(cursor.lastrowid)

    def list_events(self, *, entity_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        where, params = ("WHERE entity_id = ?", (entity_id,)) if entity_id else ("", ())
        with self.database.connect() as db:
            rows = db.execute(
                f"SELECT * FROM audit_events {where} ORDER BY audit_id DESC LIMIT ?", (*params, _positive(limit))
            ).fetchall()
        return [_decode(row) for row in rows]


def _floats(series: pd.Series) -> list[float | None]:
    values = pd.to_numeric(series, errors="coerce").astype(float).tolist()
    return [None if value != value else value for value in values]
