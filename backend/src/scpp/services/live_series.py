# chart points from the live sensors

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from scpp.domain.models import DataOrigin, SensorStation
from scpp.persistence import SQLiteDatabase, TelemetryRepository
from scpp.services.explore import pairs

_EDGE, _BASE, _HUB = SensorStation.COLLECTOR_PERIMETER, SensorStation.CHIMNEY_BASE, SensorStation.TURBINE_HUB
# variable -> (station, stored field)
VARIABLES = {
    "power_kw": (_HUB, "power_kw"), "turbine_rpm": (_HUB, "turbine_rpm"), "air_speed_ms": (_BASE, "air_speed_ms"),
    "base_temp_c": (_BASE, "temperature_c"), "pressure_pa": (_BASE, "pressure_drop_pa"),
    "air_temp_c": (_EDGE, "temperature_c"), "irradiance": (_EDGE, "irradiance_w_m2"),
    "wind_ms": (_EDGE, "wind_speed_ms"), "humidity_pct": (_EDGE, "relative_humidity_pct"),
}
RISE = "delta_t_k"  # chimney base minus outside air
MAX_MINUTES = 60
TARGET_POINTS = 300


class LiveSeriesService:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.readings = TelemetryRepository(database)

    def series(self, *, kind: str, variables: list[str], minutes: int, now: datetime | None = None) -> dict[str, Any]:
        if kind not in ("time", "pairs", "values"):
            raise ValueError("Sensor readings can be shown over time, as pairs or as values")
        for name in variables:
            if name != RISE and name not in VARIABLES:
                raise ValueError(f"Sensors do not measure '{name}'. Choose from: {', '.join([*VARIABLES, RISE])}")
        if not variables or (kind == "pairs" and len(variables) != 2) or (kind == "values" and len(variables) != 1):
            raise ValueError("Give two variables for pairs, one for values and at least one for time")
        end = now or datetime.now(UTC)
        begin = end - timedelta(minutes=minutes)
        readings = self.readings.since(begin.isoformat(timespec="milliseconds"))
        site = readings[-1]["site_id"] if readings else None  # never mix two plants
        readings = [item for item in readings if item["site_id"] == site]
        simulated = any(item["simulated"] for item in readings)
        step = max(1, round(minutes * 60 / TARGET_POINTS))
        rows = self._joined(readings, variables, step)
        base = {
            "source": "sensors", "kind": kind, "variables": variables, "minutes": minutes, "step_seconds": step,
            "site_id": site, "simulated": simulated if readings else None,
            "data_origin": (DataOrigin.SYNTHETIC if simulated or not readings else DataOrigin.REAL).value,
        }
        if kind == "time":
            return base | {"axis": "time", "points": self._with_gaps(rows, variables, step)}
        complete = [row for row in rows if all(row[name] is not None for name in variables)]
        if kind == "values":
            return base | {"values": [row[variables[0]] for row in complete]}
        x, y = variables
        return base | pairs([{"id": row["label"], "x": row[x], "y": row[y]} for row in complete])

    @staticmethod
    def _joined(readings: list[dict[str, Any]], variables: list[str], step: int) -> list[dict[str, Any]]:
        wanted = {name for name in variables if name != RISE}
        if RISE in variables:
            wanted |= {"base_temp_c", "air_temp_c"}
        buckets: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for item in readings:
            bucket = int(datetime.fromisoformat(item["observed_at"]).timestamp()) // step * step
            for name in wanted:
                station, field = VARIABLES[name]
                if item["station"] == station and item[field] is not None:
                    buckets[bucket][name].append(item[field])
        rows = []
        for bucket in sorted(buckets):
            means = {name: sum(v) / len(v) for name, v in buckets[bucket].items()}
            if "base_temp_c" in means and "air_temp_c" in means:
                means[RISE] = means["base_temp_c"] - means["air_temp_c"]
            label = datetime.fromtimestamp(bucket, UTC).isoformat().replace("+00:00", "Z")
            rows.append({"at": bucket, "label": label, **{
                name: round(means[name], 3) if name in means else None for name in variables}})
        return rows

    # adds an empty point where the sensors were silent
    @staticmethod
    def _with_gaps(rows: list[dict[str, Any]], variables: list[str], step: int) -> list[dict[str, Any]]:
        points: list[dict[str, Any]] = []
        for row in rows:
            if points and row["at"] - points[-1]["at"] > max(5, 3 * step):
                points.append({"at": points[-1]["at"] + step, "label": points[-1]["label"],
                               **dict.fromkeys(variables)})
            points.append(row)
        return points
