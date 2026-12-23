# tests for map, data, charts and material endpoints

import csv
import io
import json
import shutil

import numpy as np
import pytest

from scpp.api import create_app
from scpp.config import Settings
from scpp.domain.datasets import DEFAULT_DATASET_ID, GRID_DATASET_ID
from scpp.gridfetch.build import GRID_FILE, assemble
from scpp.gridfetch.radiation import DAYS, RadiationCache
from scpp.services.container import Services
from scpp.spatial.regions import load_regions, region_of

NODES = [(28.5, 33.9), (29.5, 33.8), (30.0, 32.5), (30.6, 32.3), (30.9, 33.5), (29.0, 34.4)]
STEEP = "cell-28.50-33.90"


@pytest.fixture(scope="module")
def grid(tmp_path_factory, data_dir):
    folder = tmp_path_factory.mktemp("grid")
    shutil.copytree(data_dir / "regions", folder / "data" / "regions")
    shutil.copytree(data_dir / "weather", folder / "data" / "weather", ignore=shutil.ignore_patterns("satellite*"))
    cache = RadiationCache(folder / "none.jsonl")
    shape = np.maximum(0, np.sin((np.arange(24) - 5) / 12 * np.pi))
    for place, node in enumerate(NODES):
        for month in range(1, 13):
            peak = 600 + 30 * min(month, 12 - month) + 10 * place
            cache.values[2025, month, node] = np.tile(peak * shape, DAYS).tolist()
    temperature = {(month, node): np.full(24, 15.0 + month) for month in range(1, 13) for node in NODES}
    terrain = {node: (100.0 * place, 11.3 if place == 0 else 0.5) for place, node in enumerate(NODES)}
    frame, _ = assemble(NODES, cache, 2025, temperature, terrain, dict.fromkeys(NODES, 60))
    frame.to_csv(folder / "data" / GRID_FILE, index=False)
    services = Services.build(Settings(
        data_dir=folder / "data", database_path=folder / "x.sqlite3", worker_processes=1, api_port=0,
        telemetry_port=0))
    client = create_app(services).test_client()
    runs = {}
    for dataset in (GRID_DATASET_ID, DEFAULT_DATASET_ID):
        response = client.post("/api/runs", json={"dataset_id": dataset, "model_id": "manzanares_chimney_v1"})
        assert response.status_code == 202, response.json
        assert services.runs.wait(60)
        runs[dataset] = response.json["run_id"]
        assert client.get(f"/api/runs/{runs[dataset]}").json["status"] == "completed"
    return client, runs[GRID_DATASET_ID], runs[DEFAULT_DATASET_ID]


def ok(client, path, **query):
    response = client.get(path, query_string=query)
    assert response.status_code == 200, response.json
    return response.json


def refused(client, path, status=400, **query):
    response = client.get(path, query_string=query)
    assert response.status_code == status and response.json["error"]["message"]
    return response.json["error"]["message"]


def test_regions_have_outlines_and_a_source(grid):
    body = ok(grid[0], "/api/map/regions")
    assert {region["id"] for region in body["regions"]} == {"port_said", "ismailia", "suez", "sinai"}
    assert "OpenStreetMap" in json.dumps(body["attribution"])


def test_a_region_shows_only_its_own_cells(grid, data_dir):
    client, run, _ = grid
    whole = ok(client, "/api/map/cells", run_id=run)
    assert len(whole["cells"]) == len(NODES) and whole["cell_size_deg"] == 0.1 and len(whole["breaks"]["all"]) == 7
    outlines, seen = load_regions(data_dir)["regions"], 0
    for region in ("port_said", "ismailia", "suez", "sinai"):
        body = ok(client, "/api/map/cells", run_id=run, region=region)
        seen += len(body["cells"])
        assert body["breaks"]["all"] == whole["breaks"]["all"]
        for cell in body["cells"]:
            assert region_of(outlines, np.array([cell["latitude"]]), np.array([cell["longitude"]]))[0] == region
    assert seen == len(NODES)


def test_steep_cells_are_excluded_with_the_reason(grid):
    cells = {c["cell_id"]: c for c in ok(grid[0], "/api/map/cells", run_id=grid[1])["cells"]}
    assert cells[STEEP]["status"] == "excluded"
    assert any("slope" in rule.lower() for rule in cells[STEEP]["failed_rules"])


def test_month_scales_match_between_months(grid):
    client, run, _ = grid
    january, june = (ok(client, "/api/map/cells", run_id=run, metric="irradiance", period=p) for p in (1, 6))
    assert january["breaks"]["all"] == june["breaks"]["all"]
    assert january["cells"][0]["value"] < june["cells"][0]["value"]


def test_the_dataset_name_means_its_newest_run_and_nasa_has_no_cells(grid):
    client, run, _ = grid
    assert ok(client, "/api/map/cells", run_id=GRID_DATASET_ID)["run_id"] == run
    nasa = ok(client, "/api/map/cells", run_id=DEFAULT_DATASET_ID)
    assert nasa["cells"] == [] and nasa["cell_size_deg"] is None


def test_one_value_is_the_same_on_the_map_in_the_table_and_in_the_csv(grid):
    client, run, _ = grid
    for period in ("annual", "7"):
        on_map = {c["cell_id"]: c["value"] for c in ok(client, "/api/map/cells", run_id=run, period=period)["cells"]}
        table = {r["cell_id"]: r["power_kw"] for r in ok(client, f"/api/data/{run}", period=period)["rows"]}
        text = client.get(f"/api/data/{run}/export?period={period}&columns=cell_id,power_kw").text
        exported = {row[0]: float(row[1]) for row in list(csv.reader(io.StringIO(text)))[1:]}
        assert on_map == table == exported


def test_midday_matches_the_input(grid):
    body = ok(grid[0], "/api/map/midday", run_id=grid[1], cell="cell-29.50-33.80", month=6)
    # 11:00 means 10:00 to 11:00
    assert (body["hour_utc"], body["G_irrad"], body["T_air_c"]) == (10, 790.0, 21.0)
    refused(grid[0], "/api/map/midday", 404, run_id=grid[1], cell="nowhere", month=6)
    refused(grid[0], "/api/map/midday", run_id=grid[1], cell=STEEP, month="annual")


def test_table_sorts_filters_and_pages(grid):
    client, run, _ = grid
    path = f"/api/data/{run}"
    values = [row["power_kw"] for row in ok(client, path, sort="-power_kw")["rows"]]
    assert values == sorted(values, reverse=True)
    page = ok(client, path, page=2, page_size=4)
    assert page["total"] == 6 and len(page["rows"]) == 2
    steep = ok(client, path, filter=json.dumps([{"column": "slope_deg", "min": 5}]))
    assert [row["cell_id"] for row in steep["rows"]] == [STEEP]
    both = json.dumps([{"column": "status", "values": ["excluded"]}, {"search": "28.50"}])
    assert ok(client, path, filter=both)["total"] == 1
    assert ok(client, path, filter=json.dumps([{"search": "no such cell"}]))["total"] == 0


def test_table_says_which_columns_are_missing_or_assumed(grid):
    client, run, nasa = grid
    satellite = {c["id"]: c for c in ok(client, f"/api/data/{run}")["columns"]}
    assert not satellite["humidity_pct"]["available"] and satellite["irradiance"]["available"]
    assert satellite["in_reserve"]["assumed"] and not satellite["land_cover"]["assumed"]
    stations = {c["id"]: c for c in ok(client, f"/api/data/{nasa}")["columns"]}
    assert stations["humidity_pct"]["available"] and stations["land_cover"]["assumed"]


@pytest.mark.parametrize("query", [
    {"filter": "{"}, {"filter": '{"a": 1}'}, {"filter": '[{"column": "password"}]'}, {"sort": "run_id"},
    {"filter": '[{"column": "region", "min": 1}]'}, {"filter": '[{"column": "power_kw", "min": "1"}]'},
    {"filter": '[{"column": "status", "values": 1}]'}, {"filter": "[1]"}, {"period": "13"}, {"region": "cairo"},
    {"page": "0"}, {"page_size": "5000"},
])
def test_bad_table_requests_are_refused(grid, query):
    refused(grid[0], f"/api/data/{grid[1]}", **query)


def test_year_month_and_day_series(grid):
    client, run, nasa = grid
    year = ok(client, "/api/charts/series", source=run, variables="power_kw,irradiance")
    assert year["axis"] == "month" and len(year["points"]) == 12
    june = ok(client, "/api/charts/series", source=run, variables="irradiance", period=6, cell="cell-29.50-33.80")
    assert june["axis"] == "hour" and len(june["points"]) == 24
    assert max(june["points"], key=lambda p: p["irradiance"]) == {"label": "10:00", "irradiance": 790.0}
    days = ok(client, "/api/charts/series", source=nasa, variables="power_kw", period=6)
    assert days["axis"] == "day" and len(days["points"]) == 30


def test_pairs_values_and_groups(grid):
    client, run, _ = grid
    both = ok(client, "/api/charts/series", source=run, kind="pairs", variables="irradiance,power_kw")
    assert both["total"] == 6 and both["fit"]["slope"] > 0 and not both["sampled"]
    assert len(ok(client, "/api/charts/series", source=run, kind="values", variables="power_kw")["values"]) == 6
    for group in ("power_class", "status"):
        parts = ok(client, "/api/charts/series", source=run, kind="groups", group_by=group)["groups"]
        assert sum(part["count"] for part in parts) == 6
    reasons = ok(client, "/api/charts/series", source=run, kind="groups", group_by="reason")["groups"]
    excluded = [c for c in ok(client, "/api/map/cells", run_id=run)["cells"] if c["status"] == "excluded"]
    assert sum(part["count"] for part in reasons) == len(excluded) >= 1


@pytest.mark.parametrize("query", [
    {"kind": "pie"}, {"kind": "pairs", "variables": "power_kw"}, {"kind": "time"}, {"variables": "slope_deg"},
    {"kind": "groups"}, {"kind": "values", "variables": "secret"},
])
def test_bad_chart_requests_are_refused(grid, query):
    refused(grid[0], "/api/charts/series", source=grid[1], **query)


def test_unknown_sources_say_what_to_do(grid, services_without_runs):
    assert "Choose another" in refused(grid[0], "/api/data/nope", 404)
    assert "Start one first" in refused(services_without_runs, "/api/map/cells", 404, run_id=GRID_DATASET_ID)


@pytest.fixture
def services_without_runs(settings):
    return create_app(Services.build(settings)).test_client()


def test_live_series_without_sensors(grid):
    body = ok(grid[0], "/api/charts/series", source="sensors", variables="power_kw", minutes=5)
    assert body["points"] == []
    refused(grid[0], "/api/charts/series", source="sensors", variables="power_kw", minutes=600)


def test_appendix_model_is_refused_on_the_grid(grid):
    response = grid[0].post("/api/runs", json={"dataset_id": GRID_DATASET_ID, "model_id": "appendix"})
    assert response.status_code == 400 and "Choose a Manzanares model" in response.json["error"]["message"]


def test_materials_and_a_single_solve(grid):
    client = grid[0]
    body = ok(client, "/api/materials")
    assert body["default"] and "note" in body
    answer = client.post("/api/models/solve", json={
        "model_id": "manzanares_chimney_v1", "chimney_material": "steel", "roof_cover": "glass",
        "weather": {"G_irrad": 1000, "T_air_c": 20}})
    assert answer.status_code == 200, answer.json
    assert answer.json["result"]["net_scpp_output_kw"] == pytest.approx(52.95, rel=0.005)
    for bad in ({"chimney_material": "gold"}, {"model_id": "manzanares", "roof_cover": "etfe"}):
        payload = {"model_id": "manzanares_chimney_v1", "weather": {"G_irrad": 1000, "T_air_c": 20}, **bad}
        assert client.post("/api/models/solve", json=payload).status_code == 400
