# api tests

import dataclasses
import json
import socket
import threading
import time
import urllib.request

import pytest

from scpp.api import create_app
from scpp.api.server import Application
from scpp.services.container import Services


@pytest.fixture
def services(settings):
    return Services.build(settings)


@pytest.fixture
def client(services):
    return create_app(services).test_client()


# one finished run shared by the tests
@pytest.fixture(scope="module")
def finished(tmp_path_factory, data_dir):
    from scpp.config import Settings

    services = Services.build(Settings(
        data_dir=data_dir, database_path=tmp_path_factory.mktemp("run") / "run.sqlite3", worker_processes=2,
        api_port=0, telemetry_port=0,
    ))
    client = create_app(services).test_client()
    response = client.post("/api/runs", json={})
    assert response.status_code == 202
    assert services.runs.wait(60)
    return client, response.json["run_id"], services


def error_code(response):
    assert set(response.json) == {"error"}
    assert set(response.json["error"]) == {"code", "message", "details"}
    return response.status_code, response.json["error"]["code"]


def test_health_reports_each_part(client, services):
    body = client.get("/api/health").json
    assert body["database"]["status"] == "ok"
    assert (body["status"], body["telemetry"]["status"]) == ("degraded", "stopped")
    services.telemetry.server.start()
    try:
        assert client.get("/api/health").json["status"] == "ok"
    finally:
        services.telemetry.server.stop()


def test_health_reports_a_broken_database(client, services, monkeypatch):
    def broken():
        raise OSError("disk gone")

    monkeypatch.setattr(services.database, "connect", broken)
    response = client.get("/api/health")
    assert response.status_code == 503 and response.json["database"]["status"] == "error"


def test_regions_and_layers(client):
    assert len(client.get("/api/regions").json["regions"]) == 25
    layers = client.get("/api/layers").json
    assert len(layers["reserves"]) == 7 and len(layers["grid_lines"]) == 4
    assert all(item["approximate"] for item in layers["reserves"] + layers["grid_lines"])


def test_terrain_filters_and_limit(client):
    everything = client.get("/api/terrain/taba?limit=3").json
    assert (everything["total"], everything["matched"], everything["returned"]) == (6363, 6363, 3)
    body = client.get("/api/terrain/taba?max_slope=5&land_cover=60&min_lat=29.4&limit=10000").json
    assert 0 < body["matched"] < 6363 and body["returned"] == body["matched"]
    for cell in body["cells"]:
        assert cell["mean_slope_deg"] <= 5 and cell["land_cover_class"] == 60 and cell["latitude"] >= 29.4
    first, second = (client.get(f"/api/terrain/taba?limit=1&offset={n}").json["cells"][0] for n in (0, 1))
    assert first["cell_id"] != second["cell_id"]


@pytest.mark.parametrize("query", ["limit=0", "limit=99999", "limit=x", "max_slope=nan", "land_cover=a", "offset=-1"])
def test_terrain_rejects_bad_filters(client, query):
    assert error_code(client.get(f"/api/terrain/taba?{query}")) == (400, "invalid_request")


def test_datasets_carry_origin_and_limitations(client):
    datasets = client.get("/api/datasets").json["datasets"]
    assert {d["data_origin"] for d in datasets} == {"REAL", "REAL_WITH_ASSUMPTIONS", "SYNTHETIC"}
    assert all(d["limitations"] for d in datasets)


def test_models_say_which_inputs_matter(client):
    body = client.get("/api/models").json
    models = {m["model_id"]: m for m in body["models"]}
    assert body["default"] == "manzanares"
    assert "collector_diameter_m" in models["manzanares"]["inputs"]["geometry"]
    assert "collector_diameter_m" in models["appendix"]["inputs"]["ignored"]
    assert body["geometry_ranges"]["chimney_height_m"] == {"min": 50, "max": 500, "unit": "m"}


WEATHER = {"G_irrad": 1000, "T_air_c": 20}


def solve(client, **body):
    return client.post("/api/models/solve", json={"weather": WEATHER, **body})


def test_solve_gives_the_reference_power(client):
    body = solve(client).json
    assert body["status"] == "CONVERGED"
    assert body["result"]["net_scpp_output_kw"] == pytest.approx(54.16, abs=0.01)


def test_solve_responds_to_geometry_and_stays_out_of_the_database(client, services, monkeypatch):
    monkeypatch.setattr(services.database, "connect", lambda: pytest.fail("solve used the database"))
    small, large = (
        solve(client, geometry={"collector_diameter_m": d}).json["result"]["net_scpp_output_kw"] for d in (150, 300)
    )
    assert large > small


def test_solve_with_the_appendix_model(client):
    weather = {"G_irrad": 900, "T_air_c": 30, "AOD": 0.2, "u10": 3, "v10": 1, "z0": 0.01, "theta_deg": 10, "RH": 30}
    outputs = [
        client.post("/api/models/solve", json={"model_id": "appendix", "weather": weather, "geometry": g})
        for g in ({}, {"collector_diameter_m": 150})
    ]
    assert outputs[0].status_code == 200
    assert outputs[0].json["result"] == outputs[1].json["result"]


def test_solve_is_fast_enough_for_sliders(client):
    solve(client)
    started = time.perf_counter()
    for _ in range(20):
        solve(client)
    assert (time.perf_counter() - started) / 20 < 0.1


@pytest.mark.parametrize("body", [
    {"weather": {"G_irrad": 1000}}, {"weather": {**WEATHER, "G_irrad": "hot"}}, {"weather": {**WEATHER, "G_irrad": -1}},
    {"weather": {**WEATHER, "sun": 1}}, {"weather": None}, {"geometry": {"collector_diameter_m": 5}},
    {"geometry": [1]}, {"parameter_set": "nope"}, {"model_id": 3}, {"extra": 1},
])
def test_solve_rejects_bad_input(client, body):
    assert error_code(client.post("/api/models/solve", json={"weather": WEATHER, **body})) == (400, "invalid_request")


def test_unknown_model_is_reported(client):
    status, _ = error_code(solve(client, model_id="modular"))
    assert status in (400, 404)


def test_parametric_sweep(client):
    body = client.post("/api/parametric", json={
        "varied_parameter": "collector_diameter_m", "values": [150, 200, 250]}).json
    powers = [p["electrical_power_kw"] for p in body["points"]]
    assert [p["x"] for p in body["points"]] == [150, 200, 250] and powers == sorted(powers)
    for bad in ({"varied_parameter": "dust"}, {"varied_parameter": []}, {"values": []}, {"values": "abc"}, {"x": 1}):
        assert error_code(client.post("/api/parametric", json=bad)) == (400, "invalid_request")


def test_run_status_and_kpis(finished):
    client, run_id, _ = finished
    run = client.get(f"/api/runs/{run_id}").json
    assert (run["status"], run["progress"], run["rows_processed"]) == ("completed", 1.0, 8760)
    assert run["data_origin"] == "REAL_WITH_ASSUMPTIONS"
    assert (run["kpis"]["eligible_sites"], run["kpis"]["sites"]) == (6, 8)
    assert [r["run_id"] for r in client.get("/api/runs").json["runs"]] == [run_id]


@pytest.mark.parametrize("view", ["daily", "monthly", "seasonal", "sites", "rankings"])
def test_run_views(finished, view):
    client, run_id, _ = finished
    body = client.get(f"/api/runs/{run_id}/{view}").json
    assert body["run_id"] == run_id and body["data_origin"] == "REAL_WITH_ASSUMPTIONS"
    text = json.dumps(body).lower()
    assert "kwh" not in text and "mwh" not in text
    assert error_code(client.get(f"/api/runs/missing/{view}")) == (404, "not_found")


def test_sites_return_both_distances_and_the_conflict(finished):
    client, run_id, _ = finished
    sites = {s["site_id"]: s for s in client.get(f"/api/runs/{run_id}/sites").json["sites"]}
    assert "grid_distance_dataset_km" in str(sites["site-el-tor"]) and "grid_distance_computed_km" in str(
        sites["site-el-tor"])
    assert len(sites) == 8


def test_runs_survive_a_restart(finished):
    _, run_id, services = finished
    reopened = create_app(Services.build(services.settings)).test_client()
    assert reopened.get(f"/api/runs/{run_id}").json["status"] == "completed"


def test_second_run_is_refused_while_one_is_active(client, services):
    first = client.post("/api/runs", json={"chunk_size": 200})
    second = client.post("/api/runs", json={})
    assert first.status_code == 202 and first.headers["Location"].endswith(first.json["run_id"])
    assert error_code(second) == (409, "conflict")
    assert services.runs.wait(60)


@pytest.mark.parametrize("body", [
    {"dataset_id": "taba_terrain"}, {"processes": 0}, {"chunk_size": "x"}, {"grid_distance_source": "guess"},
    {"geometry": {"chimney_height_m": 9999}}, {"surprise": 1},
])
def test_bad_run_settings(client, body):
    assert error_code(client.post("/api/runs", json=body)) == (400, "invalid_request")
    assert client.get("/api/runs").json["runs"] == []


def test_configurations_are_versioned_and_usable(client):
    first = client.post("/api/configurations", json={
        "config_id": "tall", "name": "Tall", "settings": {"geometry": {"chimney_height_m": 300}}})
    second = client.post("/api/configurations", json={"config_id": "tall", "name": "Tall", "settings": {}})
    assert (first.status_code, first.json["version"], second.json["version"]) == (201, 1, 2)
    rows = client.get("/api/configurations?config_id=tall").json["configurations"]
    assert {r["version"]: r["settings"]["geometry"] for r in rows}[1] == {"chimney_height_m": 300}
    for bad in ({"name": "x"}, {"name": "", "settings": {}}, {"name": "x", "settings": {"nope": 1}},
                {"name": "x", "settings": {}, "config_id": "../x"}):
        assert error_code(client.post("/api/configurations", json=bad)) == (400, "invalid_request")


def test_audit_lists_events(client):
    client.post("/api/configurations", json={"config_id": "a", "name": "A", "settings": {}})
    events = client.get("/api/audit?entity_id=a").json["events"]
    assert [e["event_type"] for e in events] == ["configuration.saved"]


def test_errors_have_one_shape(client, services, monkeypatch):
    assert error_code(client.get("/api/nothing")) == (404, "not_found")
    wrong_method = client.delete("/api/runs")
    assert error_code(wrong_method) == (405, "method_not_allowed") and "POST" in wrong_method.headers["Allow"]
    bad_json = client.post("/api/runs", data="{", content_type="application/json")
    assert error_code(bad_json) == (400, "invalid_request")
    assert client.post("/api/runs", data="{}").status_code == 415  # a plain form cannot start a run
    assert error_code(client.post("/api/runs", json=[1])) == (400, "invalid_request")

    def crash():
        raise RuntimeError("secret detail")

    monkeypatch.setattr(services.catalog, "regions", crash)
    response = client.get("/api/regions")
    assert error_code(response) == (500, "internal_error") and "secret" not in response.text


def test_cors_allows_only_the_configured_origin(client):
    allowed = client.options("/api/runs", headers={"Origin": "http://localhost:5173"})
    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "X-Command-Token" in allowed.headers["Access-Control-Allow-Headers"]
    refused = client.get("/api/regions", headers={"Origin": "http://evil.example"})
    assert "Access-Control-Allow-Origin" not in refused.headers


def test_commands_fail_clearly_without_sensors(client, services):
    assert error_code(client.post("/api/commands", json={"command": "brake"})) == (503, "unavailable")
    services.telemetry.server.start()
    try:
        assert error_code(client.post("/api/commands", json={"command": "brake"})) == (503, "unavailable")
        for bad in ({"command": "explode"}, {}, {"command": "brake", "target": 4}, {"command": "brake", "x": 1}):
            assert error_code(client.post("/api/commands", json=bad)) == (400, "invalid_request")
    finally:
        services.telemetry.server.stop()
    history = client.get("/api/commands").json["commands"]
    assert [c["status"] for c in history] == ["failed", "failed"]


def test_command_token(settings):
    services = Services.build(dataclasses.replace(settings, command_token="s3cret-token"))
    client = create_app(services).test_client()
    body = {"command": "brake"}
    assert error_code(client.post("/api/commands", json=body)) == (401, "unauthorized")
    right = client.post("/api/commands", json=body, headers={"X-Command-Token": "s3cret-token"})
    assert right.status_code == 503  # accepted, but nothing is connected
    assert "s3cret-token" not in client.get("/api/audit").text


def test_latest_readings_filter(client):
    assert client.get("/api/telemetry/latest").json == {"readings": []}
    assert error_code(client.get("/api/telemetry/latest?station=moon")) == (400, "invalid_request")


def test_stream_slots_are_limited_and_given_back(client, services):
    services.telemetry.broker.max_subscribers = 1
    first = client.get("/api/telemetry/stream")
    assert first.mimetype == "text/event-stream"
    assert error_code(client.get("/api/telemetry/stream")) == (503, "unavailable")
    first.close()
    second = client.get("/api/telemetry/stream")
    assert second.status_code == 200
    second.close()


# real server with 3 sensors
class Live:

    def __init__(self, settings):
        self.app = Application(settings, demo=True, sensor_interval=0.05)
        self.url = self.app.start()
        self.rpm: list[float] = []
        self._stream = urllib.request.urlopen(f"{self.url}/api/telemetry/stream", timeout=10)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            for line in self._stream:
                if line.startswith(b"data: "):
                    reading = json.loads(line[6:])
                    if reading["turbine_rpm"] is not None:
                        self.rpm.append(reading["turbine_rpm"])
        except (OSError, ValueError, AttributeError):
            pass

    def get(self, path):
        with urllib.request.urlopen(f"{self.url}/api/{path}", timeout=5) as response:
            return json.load(response)

    def post(self, path, body):
        request = urllib.request.Request(
            f"{self.url}/api/{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.load(response)

    def until(self, condition, timeout=15):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if condition():
                return True
            time.sleep(0.02)
        return False


@pytest.fixture
def live(settings):
    running = Live(settings)
    assert running.until(lambda: len(running.get("health")["telemetry"]["sensors"]) == 3)
    yield running
    running.app.stop()


def test_brake_and_release_show_in_the_stream(live):
    assert live.until(lambda: len(live.rpm) > 3)
    before = live.rpm[-1]
    status, command = live.post("commands", {"command": "brake", "reason": "test"})
    assert (status, command["status"]) == (200, "acknowledged")
    assert live.until(lambda: live.rpm[-1] < before * 0.2), live.rpm[-5:]
    status, command = live.post("commands", {"command": "release_brake"})
    assert (status, command["status"]) == (200, "acknowledged")
    assert live.until(lambda: live.rpm[-1] > before * 0.8), live.rpm[-5:]


def test_abrupt_disconnect_leaves_the_others_running(live):
    host, port = live.app.services.telemetry.server.host, live.app.services.telemetry.server.port
    intruder = socket.create_connection((host, port))
    intruder.sendall(b'{"type": "tele')
    intruder.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
    intruder.close()
    count = len(live.rpm)
    assert live.until(lambda: len(live.rpm) > count + 5)
    assert len(live.get("health")["telemetry"]["sensors"]) == 3


def test_health_stays_prompt_during_a_run(live):
    status, run = live.post("runs", {"chunk_size": 200})
    assert status == 202
    slowest, checks = 0.0, 0
    while live.get(f"runs/{run['run_id']}")["status"] == "running":
        started = time.perf_counter()
        live.get("health")
        slowest, checks = max(slowest, time.perf_counter() - started), checks + 1
    assert checks > 0 and slowest < 1.0
    assert live.get(f"runs/{run['run_id']}")["status"] == "completed"
