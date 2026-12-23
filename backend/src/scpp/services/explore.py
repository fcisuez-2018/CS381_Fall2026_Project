# numbers for the map, data and charts pages

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from scpp.domain.datasets import DATASETS, Dataset
from scpp.domain.geography import LAND_COVER_CLASSES
from scpp.domain.models import NotFoundError, RunStatus
from scpp.persistence import SimulationRepository, SQLiteDatabase
from scpp.services.statistics import color_breaks, linear_fit
from scpp.services.summaries import SummaryService
from scpp.spatial.regions import REGION_IDS, load_regions

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
# metric -> (unit, digits of its breaks)
METRICS = {
    "power_kw": ("kW", 2), "irradiance": ("W/m²", 1), "air_temp_c": ("°C", 1), "delta_t_k": ("K", 2),
    "slope_deg": ("°", 1),
}
OVER_TIME = ("power_kw", "irradiance", "air_temp_c", "delta_t_k", "air_speed_ms")
VARIABLES = (*OVER_TIME, "slope_deg", "elevation_m", "grid_distance_km")
KINDS = ("time", "pairs", "values", "groups")
GROUPS = ("power_class", "status", "reason")
MAX_POINTS = 2_000
MAX_PAGE_SIZE = 1_000

_INPUTS, _SITE, _OUT = "Satellite and weather inputs", "Site factors", "Outputs"


def _column(name: str, label: str, group: str, unit: str = "", digits: int | None = 1) -> dict[str, Any]:
    kind = "text" if digits is None else "number"
    return {"id": name, "label": label, "group": group, "unit": unit, "type": kind, "digits": digits}


COLUMNS = (
    _column("cell_id", "Site or cell", "Location", digits=None),
    _column("region", "Region", "Location", digits=None),
    _column("latitude", "Latitude", "Location", "° N", 2),
    _column("longitude", "Longitude", "Location", "° E", 2),
    _column("time", "Time", "Location", digits=None),
    _column("irradiance", "Solar radiation", _INPUTS, "W/m²", 0),
    _column("air_temp_c", "Air temperature", _INPUTS, "°C"),
    _column("wind_ms", "Wind", _INPUTS, "m/s"),
    _column("humidity_pct", "Humidity", _INPUTS, "%", 0),
    _column("aerosol", "Aerosol", _INPUTS, "depth", 2),
    _column("source", "Source", _INPUTS, digits=None),
    _column("elevation_m", "Elevation", _SITE, "m", 0),
    _column("slope_deg", "Slope", _SITE, "°"),
    _column("land_cover", "Land cover", _SITE, digits=None),
    _column("grid_distance_km", "Grid distance", _SITE, "km"),
    _column("in_reserve", "In reserve", _SITE, digits=None),
    _column("delta_t_k", "Temperature rise", _OUT, "K"),
    _column("air_speed_ms", "Air speed", _OUT, "m/s", 2),
    _column("power_kw", "Average power", _OUT, "kW"),
    _column("status", "Suitability", _OUT, digits=None),
    _column("failed_rules", "Reason if excluded", _OUT, digits=None),
)
_BY_ID = {column["id"]: column for column in COLUMNS}
_CATEGORIES = ("status", "land_cover", "in_reserve")
_ASSUMED = {
    "land_cover_class": "land_cover", "is_protected": "in_reserve", "distance_to_hv_line_km": "grid_distance_km",
}
_SOURCES = {"NASA_POWER/HOURLY": "NASA POWER", "EUMETSAT_SARAH3 + ERA5_LAND": "SARAH3 satellite, ERA5-Land"}
_STORED = {
    "irradiance": "irradiance_w_m2", "air_temp_c": "air_temp_c", "delta_t_k": "collector_dt_k",
    "power_kw": "net_scpp_output_kw", "air_speed_ms": "air_velocity_m_s",
}


# annual is 0, months are 1 to 12
def parse_period(value: Any) -> int:
    if value in (None, "annual"):
        return 0
    if str(value).isdigit() and 1 <= int(value) <= 12:
        return int(value)
    raise ValueError("period must be 'annual' or a month from 1 to 12")


def _one_of(name: str, value: Any, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise ValueError(f"{name} must be one of: {', '.join(allowed)}")
    return value


class ExploreService:
    def __init__(self, database: SQLiteDatabase, data_dir: Path, summaries: SummaryService) -> None:
        self.database, self.data_dir, self.summaries = database, data_dir, summaries
        self.runs = SimulationRepository(database)

    def regions(self) -> dict[str, Any]:
        content = load_regions(self.data_dir)
        return {"attribution": content["attribution"], "regions": content["regions"]}

    def cells(self, source: str, region: str, metric: str, period: Any) -> dict[str, Any]:
        run, dataset = self._run(source)
        _one_of("metric", metric, tuple(METRICS))
        number = parse_period(period)
        unit, digits = METRICS[metric]
        is_grid = dataset is not None and dataset.cell_size_deg is not None
        # same colors for all months and regions. slope doesnt change in the year
        periods = (0,) if metric == "slope_deg" or number == 0 else tuple(range(1, 13))
        everything = self._rows(run, periods) if is_grid else []
        shown = 0 if metric == "slope_deg" else number
        cells = [row for row in everything if row["period"] == shown and self._in_region(row, region)]
        return {
            "run_id": run["run_id"], "data_origin": run["data_origin"], "region": region, "metric": metric,
            "period": "annual" if number == 0 else str(number), "unit": unit,
            "limitations": list(dataset.limitations) if dataset else [],
            "attribution": dataset.attribution if dataset else "",
            "cell_size_deg": dataset.cell_size_deg if is_grid else None,
            "breaks": {
                "all": color_breaks(_floats(everything, metric), digits),
                "region": color_breaks(_floats(cells, metric), digits),
            },
            "cells": [
                {"cell_id": row["cell_id"], "latitude": row["latitude"], "longitude": row["longitude"],
                 "value": row[metric], "status": row["status"], "failed_rules": row["failed_rules"]}
                for row in cells
            ],
        }

    # sunniest hour of the month
    def midday(self, source: str, cell: str, month: Any) -> dict[str, Any]:
        run, _ = self._run(source)
        number = parse_period(month)
        if number == 0:
            raise ValueError("month must be a number from 1 to 12")
        with self.database.connect() as db:
            row = db.execute(
                """SELECT substr(timestamp, 12, 2) AS hour, AVG(irradiance_w_m2) AS sun, AVG(air_temp_c) AS air
                   FROM site_results WHERE run_id=? AND site_id=? AND CAST(substr(timestamp, 6, 2) AS INTEGER)=?
                   GROUP BY hour HAVING sun IS NOT NULL AND air IS NOT NULL ORDER BY sun DESC LIMIT 1""",
                (run["run_id"], cell, number),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"There is no weather for '{cell}' in {MONTHS[number - 1]}")
        return {
            "run_id": run["run_id"], "data_origin": run["data_origin"], "cell_id": cell, "month": number,
            "hour_utc": int(row["hour"]), "G_irrad": round(row["sun"], 1), "T_air_c": round(row["air"], 1),
        }

    def data(self, source: str, *, period: Any = None, region: str = "all", sort: str | None = None,
             filters: Any = None, page: int = 1, page_size: int = 200) -> dict[str, Any]:
        run, dataset = self._run(source)
        everything, rows = self._selected(run, dataset, period, region, sort, filters)
        start = (page - 1) * page_size
        assumed = self._assumed(run, dataset)
        columns = []
        for column in COLUMNS:
            name = column["id"]
            values = {row[name] for row in everything if name != "failed_rules" and row[name] is not None}
            columns.append({
                **column, "available": bool(values) or name == "failed_rules", "assumed": name in assumed,
                "categories": sorted(values) if name in _CATEGORIES else None,
            })
        return {
            "id": run["run_id"], "data_origin": run["data_origin"], "page": page, "page_size": page_size,
            "total": len(rows), "columns": columns, "rows": rows[start:start + page_size],
        }

    # csv line by line
    def export(self, source: str, *, period: Any = None, region: str = "all", sort: str | None = None,
               filters: Any = None, columns: list[str] | None = None) -> Iterator[str]:
        run, dataset = self._run(source)
        for name in columns or ():
            _one_of("columns", name, tuple(_BY_ID))
        _, rows = self._selected(run, dataset, period, region, sort, filters)
        chosen = [column for column in COLUMNS if not columns or column["id"] in columns]

        def line(values: list[Any]) -> str:
            buffer = io.StringIO()
            csv.writer(buffer).writerow(values)
            return buffer.getvalue()

        def lines() -> Iterator[str]:
            yield "\ufeff" + line([f"{c['label']} ({c['unit']})" if c["unit"] else c["label"] for c in chosen])
            for row in rows:
                yield line([_csv_value(row[column["id"]]) for column in chosen])

        return lines()

    def series(self, source: str, *, kind: str, variables: list[str], region: str = "all", period: Any = None,
               cell: str | None = None, group_by: str | None = None) -> dict[str, Any]:
        run, dataset = self._run(source)
        _one_of("kind", kind, KINDS)
        number = parse_period(period)
        base = {
            "source": run["run_id"], "data_origin": run["data_origin"], "kind": kind, "variables": variables,
            "region": region, "period": "annual" if number == 0 else str(number),
        }
        if kind == "groups":
            return base | self._groups(run, region, number, _one_of("group_by", group_by, GROUPS))
        for name in variables:
            _one_of("variables", name, OVER_TIME if kind == "time" else VARIABLES)
        if not variables or (kind == "pairs" and len(variables) != 2) or (kind == "values" and len(variables) != 1):
            raise ValueError("Give two variables for pairs, one for values and at least one for time")
        if kind == "time":
            if number:
                return base | self._within_month(run, dataset, variables, region, number, cell)
            return base | {"axis": "month", "points": self._by_month(run, variables, region, cell)}
        rows = [row for row in self._rows(run, (number,)) if self._in_region(row, region)]
        rows = [row for row in rows if all(row[name] is not None for name in variables)]
        if kind == "values":
            return base | {"values": [row[variables[0]] for row in rows]}
        points = [{"id": row["cell_id"], "x": row[variables[0]], "y": row[variables[1]]} for row in rows]
        return base | pairs(points)

    def _by_month(self, run: dict[str, Any], variables: list[str], region: str, cell: str | None) -> list[dict]:
        rows = [
            row for row in self._rows(run, tuple(range(1, 13)))
            if (row["cell_id"] == cell if cell else self._in_region(row, region))
        ]
        points = []
        for month in range(1, 13):
            here = [row for row in rows if row["period"] == month]
            points.append({"label": MONTHS[month - 1], **{name: _mean(here, name) for name in variables}})
        return points

    # hours if the data has a typical day, else days
    def _within_month(self, run: dict[str, Any], dataset: Dataset | None, variables: list[str], region: str,
                      month: int, cell: str | None) -> dict[str, Any]:
        hourly = dataset is not None and dataset.typical_day
        part = "substr(r.timestamp, 12, 2)" if hourly else "substr(r.timestamp, 9, 2)"
        averages = ", ".join(f"AVG(r.{_STORED[name]}) AS {name}" for name in variables)
        where, values = ("p.site_id=?", [cell]) if cell else ("1", [])
        if not cell and region != "all":
            where, values = "p.region=?", [_one_of("region", region, REGION_IDS)]
        with self.database.connect() as db:
            rows = {int(row["part"]): dict(row) for row in db.execute(
                f"""SELECT {part} AS part, {averages} FROM site_periods p
                    JOIN site_results r ON r.run_id=p.run_id AND r.site_id=p.site_id
                      AND r.timestamp GLOB '????-{month:02d}-*'
                    WHERE p.run_id=? AND p.period=0 AND {where} GROUP BY part ORDER BY part""",
                (run["run_id"], *values))}
        parts = range(24) if hourly else range(1, max(rows, default=0) + 1)
        points = [
            {"label": f"{part:02d}:00" if hourly else str(part),
             **{name: rows.get(part, {}).get(name) for name in variables}}
            for part in parts
        ]
        return {"axis": "hour" if hourly else "day", "points": points}

    def _groups(self, run: dict[str, Any], region: str, number: int, group_by: str) -> dict[str, Any]:
        everything = self._rows(run, (0,) if number == 0 else tuple(range(1, 13)))
        rows = [row for row in everything if row["period"] == number and self._in_region(row, region)]
        breaks = color_breaks(_floats(everything, "power_kw"), METRICS["power_kw"][1])
        counts: Counter[Any] = Counter()
        for row in rows:
            if group_by == "status":
                counts[row["status"]] += 1
            elif group_by == "power_class":
                counts["none" if row["power_kw"] is None else power_class(row["power_kw"], breaks)] += 1
            elif row["status"] == "excluded":
                counts[row["failed_rules"][0] if len(row["failed_rules"]) == 1 else "several"] += 1
        return {"group_by": group_by, "breaks": breaks,
                "groups": [{"key": key, "count": count} for key, count in counts.items()]}

    # given run or the newest one
    def _run(self, source: str) -> tuple[dict[str, Any], Dataset | None]:
        by_id = {dataset.dataset_id: dataset for dataset in DATASETS}
        if source in by_id:
            run = next((run for run in self.runs.list_runs(1_000) if run["status"] == RunStatus.COMPLETED
                        and run["config"].get("dataset_id") == source), None)
            if run is None:
                raise NotFoundError(f"There is no finished run of '{by_id[source].title}' yet. Start one first.")
        else:
            run = self.runs.get_run(source or "")
            if run is None:
                raise NotFoundError(f"There is no run called '{source}'. Choose another one from the list.")
        if run["status"] == RunStatus.RUNNING:
            raise NotFoundError("This run has not finished yet. Try again in a moment.")
        self.summaries.ensure(run["run_id"])
        return run, by_id.get(run["config"].get("dataset_id"))

    def _rows(self, run: dict[str, Any], periods: tuple[int, ...]) -> list[dict[str, Any]]:
        distance = f"grid_distance_{run['config'].get('grid_distance_source', 'dataset')}_km"
        with self.database.connect() as db:
            rows = [dict(row) for row in db.execute(
                f"SELECT * FROM site_periods WHERE run_id=? AND period IN ({', '.join('?' * len(periods))}) "
                "ORDER BY period, site_id", (run["run_id"], *periods))]
        for row in rows:
            row["cell_id"] = row.pop("site_id")
            row["failed_rules"] = json.loads(row.pop("failed_rules_json"))
            row["grid_distance_km"] = row[distance]
            row["in_reserve"] = {None: None, 0: "No", 1: "Yes"}[row["in_reserve"]]
            row["grid_rule_conflict"] = bool(row["grid_rule_conflict"])
            code = row["land_cover_class"]
            row["land_cover"] = None if code is None else LAND_COVER_CLASSES.get(code, f"class {code}").capitalize()
            row["source"] = _SOURCES.get(row["source"], row["source"])
        return rows

    def _selected(self, run: dict[str, Any], dataset: Dataset | None, period: Any, region: str, sort: str | None,
                  filters: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        number = parse_period(period)
        everything = [row for row in self._rows(run, (number,)) if self._in_region(row, region)]
        words = "Whole year" if number == 0 else MONTHS[number - 1]
        if number and dataset is not None and dataset.typical_day:
            words += ", typical day"
        for row in everything:
            row["time"] = words
        checks = [_filter(item) for item in _filter_list(filters)]
        rows = [row for row in everything if all(check(row) for check in checks)]
        if sort:
            name = _one_of("sort", sort.removeprefix("-"), tuple(_BY_ID))
            present = [row for row in rows if row[name] is not None]
            missing = [row for row in rows if row[name] is None]  # last in both directions
            rows = sorted(present, key=lambda row: row[name], reverse=sort.startswith("-")) + missing
        return everything, rows

    @staticmethod
    def _in_region(row: dict[str, Any], region: str) -> bool:
        return region == "all" or row["region"] == _one_of("region", region, ("all", *REGION_IDS))

    @staticmethod
    def _assumed(run: dict[str, Any], dataset: Dataset | None) -> set[str]:
        return {_ASSUMED[name] for name in (dataset.assumed_columns if dataset else ()) if name in _ASSUMED}


# max 2000 random points + a fitted line
def pairs(points: list[dict[str, Any]]) -> dict[str, Any]:
    fit = linear_fit(np.array([p["x"] for p in points]), np.array([p["y"] for p in points]))
    sampled = len(points) > MAX_POINTS
    if sampled:
        chosen = np.sort(np.random.default_rng(0).choice(len(points), MAX_POINTS, replace=False))
        return {"points": [points[i] for i in chosen], "total": len(points), "sampled": True, "fit": fit}
    return {"points": points, "total": len(points), "sampled": False, "fit": fit}


# class 1 to 8, same as the map
def power_class(value: float, breaks: list[float]) -> int:
    if not breaks:
        return 1
    return 8 if value > breaks[-1] else 1 + sum(value >= edge for edge in breaks[:-1])


def _floats(rows: list[dict[str, Any]], name: str) -> np.ndarray:
    return np.array([row[name] for row in rows], dtype=float)


def _mean(rows: list[dict[str, Any]], name: str) -> float | None:
    values = [row[name] for row in rows if row[name] is not None]
    return sum(values) / len(values) if values else None


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, list):
        value = "; ".join(value)
    # stops excel from running text as a formula
    return f"'{value}" if isinstance(value, str) and value[:1] in tuple("=+-@\t\r") else value


def _filter_list(filters: Any) -> list[Any]:
    if filters in (None, ""):
        return []
    if isinstance(filters, str):
        try:
            filters = json.loads(filters)
        except json.JSONDecodeError:
            raise ValueError("filter must be a JSON list") from None
    if not isinstance(filters, list):
        raise ValueError("filter must be a JSON list")
    return filters


def _filter(item: Any):
    if not isinstance(item, dict):
        raise ValueError("Each filter must be an object")
    if "search" in item:
        words = str(item["search"]).lower()
        return lambda row: any(words in str(row[name] or "").lower().replace("_", " ")
                               for name in ("cell_id", "region", "status", "source", "land_cover"))
    name = _one_of("filter column", item.get("column"), tuple(_BY_ID))
    if "values" in item:
        if not isinstance(item["values"], list):
            raise ValueError("filter values must be a list")
        return lambda row: row[name] in item["values"]
    low, high = item.get("min"), item.get("max")
    if _BY_ID[name]["type"] != "number" or any(
        isinstance(v, bool) or not isinstance(v, (int, float, type(None))) for v in (low, high)
    ):
        raise ValueError("min and max must be numbers and need a number column")
    return lambda row: row[name] is not None and (low is None or row[name] >= low) and (
        high is None or row[name] <= high)
