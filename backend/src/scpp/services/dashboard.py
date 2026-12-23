# summary numbers for one run

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from scpp.domain.models import Eligibility, NotFoundError
from scpp.persistence import SimulationRepository, SQLiteDatabase

METRIC = {"metric": "mean_power_kw", "label": "Mean power", "unit": "kW"}
SEASONS = (
    ("Winter (Dec-Feb)", (12, 1, 2)), ("Spring (Mar-May)", (3, 4, 5)),
    ("Summer (Jun-Aug)", (6, 7, 8)), ("Autumn (Sep-Nov)", (9, 10, 11)),
)


# sums are done in sql to save memory
class DashboardService:

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database
        self.runs = SimulationRepository(database)

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        return [_with_progress(run) for run in self.runs.list_runs(limit)]

    def run(self, run_id: str) -> dict[str, Any]:
        run = _with_progress(self._require(run_id))
        run["kpis"] = None if run["status"] == "running" else self._kpis(run_id)
        return run

    def daily(self, run_id: str) -> dict[str, Any]:
        return self._result(run_id, days=self._query(
            """SELECT substr(timestamp,1,10) AS day, AVG(net_scpp_output_kw) AS mean_power_kw,
               AVG(collector_dt_k) AS collector_dt_k, AVG(wind_speed_ms) AS wind_speed_ms,
               COUNT(*) AS samples
               FROM site_results WHERE run_id=? AND eligibility_status='eligible'
                 AND net_scpp_output_kw IS NOT NULL
               GROUP BY day ORDER BY day""", run_id))

    def monthly(self, run_id: str, window: int = 12) -> dict[str, Any]:
        buckets = self._by_month(run_id)
        months = sorted({month for _, month in buckets})[-window:]
        sites = sorted({site for site, month in buckets if month in months})
        values = [[buckets.get((site, month)) for month in months] for site in sites]
        return self._result(run_id, sites=sites, months=months, values=values)

    # average of the 3 months
    def seasonal(self, run_id: str) -> dict[str, Any]:
        grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
        for (site, month), power in self._by_month(run_id).items():
            season = next(label for label, members in SEASONS if int(month[5:7]) in members)
            grouped[(site, season)].append(power)
        seasons = [label for label, _ in SEASONS if any(key[1] == label for key in grouped)]
        sites = sorted({site for site, _ in grouped})
        values = [
            [sum(cell) / len(cell) if (cell := grouped.get((site, season))) else None for season in seasons]
            for site in sites
        ]
        return self._result(run_id, sites=sites, seasons=seasons, values=values)

    def rankings(self, run_id: str) -> dict[str, Any]:
        rows = self.runs.get_rankings(run_id)
        for row in rows:
            del row["ranking_id"], row["run_id"]
        return self._result(run_id, rankings=rows)

    def sites(self, run_id: str) -> dict[str, Any]:
        rows = self._query(
            """SELECT site_id, AVG(latitude) AS latitude, AVG(longitude) AS longitude,
               AVG(slope_deg) AS slope_deg,
               AVG(grid_distance_dataset_km) AS grid_distance_dataset_km,
               AVG(grid_distance_computed_km) AS grid_distance_computed_km,
               MAX(grid_rule_conflict) AS grid_rule_conflict,
               COUNT(*) AS total_observations,
               SUM(eligibility_status='eligible') AS eligible_observations,
               SUM(eligibility_status='excluded') AS excluded_observations,
               AVG(CASE WHEN eligibility_status='eligible' THEN net_scpp_output_kw END) AS mean_power_kw
               FROM site_results WHERE run_id=? GROUP BY site_id ORDER BY site_id""", run_id)
        reasons: dict[str, set[str]] = defaultdict(set)
        missing: dict[str, set[str]] = defaultdict(set)
        for row in self._query(
            """SELECT DISTINCT site_id, exclusion_reasons_json, missing_inputs_json FROM site_results
               WHERE run_id=? AND eligibility_status!='eligible'""", run_id):
            reasons[row["site_id"]].update(json.loads(row["exclusion_reasons_json"]))
            missing[row["site_id"]].update(json.loads(row["missing_inputs_json"]))
        for row in rows:
            excluded = row.pop("excluded_observations")
            row["status"] = (
                Eligibility.ELIGIBLE if row["eligible_observations"]
                else Eligibility.EXCLUDED if excluded else Eligibility.UNKNOWN
            ).value
            row["exclusion_reasons"] = sorted(reasons[row["site_id"]])
            row["missing_inputs"] = sorted(missing[row["site_id"]])
            conflict = row["grid_rule_conflict"]
            row["grid_rule_conflict"] = None if conflict is None else bool(conflict)
        return self._result(run_id, sites=rows)

    def _require(self, run_id: str) -> dict[str, Any]:
        run = self.runs.get_run(run_id)
        if run is None:
            raise NotFoundError(f"Unknown run '{run_id}'")
        return run

    def _result(self, run_id: str, **content: Any) -> dict[str, Any]:
        run = self._require(run_id)
        return {
            "run_id": run_id, "run_status": run["status"], "data_origin": run["data_origin"],
            "model_id": run["model_id"], **METRIC, **content,
        }

    def _query(self, sql: str, run_id: str) -> list[dict[str, Any]]:
        with self.database.connect() as db:
            return [dict(row) for row in db.execute(sql, (run_id,))]

    def _by_month(self, run_id: str) -> dict[tuple[str, str], float]:
        rows = self._query(
            """SELECT site_id, substr(timestamp,1,7) AS month, AVG(net_scpp_output_kw) AS power_kw
               FROM site_results WHERE run_id=? AND eligibility_status='eligible'
                 AND net_scpp_output_kw IS NOT NULL
               GROUP BY site_id, month""", run_id)
        return {(row["site_id"], row["month"]): row["power_kw"] for row in rows}

    def _kpis(self, run_id: str) -> dict[str, Any]:
        row = self._query(
            """SELECT COUNT(*) AS observations, COUNT(DISTINCT site_id) AS sites,
               COUNT(DISTINCT CASE WHEN eligibility_status='eligible' THEN site_id END) AS eligible_sites,
               AVG(CASE WHEN eligibility_status='eligible' THEN net_scpp_output_kw END) AS mean_power_kw,
               MAX(CASE WHEN eligibility_status='eligible' THEN net_scpp_output_kw END) AS peak_power_kw,
               SUM(net_scpp_output_kw IS NULL) AS rows_without_result
               FROM site_results WHERE run_id=?""", run_id)[0]
        row["rows_without_result"] = row["rows_without_result"] or 0
        return row


def _with_progress(run: dict[str, Any]) -> dict[str, Any]:
    total, handled = run["rows_total"], run.pop("rows_handled")
    if run["status"] == "completed":
        run["progress"] = 1.0
    else:
        run["progress"] = round(min(1.0, handled / total), 4) if total else 0.0
    return run
