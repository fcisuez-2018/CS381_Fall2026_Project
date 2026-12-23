# full run tests

import threading
import time

import pandas as pd
import pytest

from scpp.domain.models import ConflictError, DataOrigin
from scpp.persistence import AuditRepository
from scpp.services.benchmark import run_benchmark, write_synthetic_csv
from scpp.services.dashboard import DashboardService
from scpp.services.runs import RunRequest, RunService, RunSource
from scpp.simulation import Geometry

EXPECTED = {  # site: (appendix kW, manzanares kW)
    "site-el-tor": (122.36, 34.32), "site-abu-zenima": (121.75, 33.92), "site-suez-001": (120.19, 33.51),
    "site-ain-sokhna": (119.64, 33.67), "site-ras-sudr": (119.64, 33.67), "site-ismailia-north": (114.93, 32.60),
}


@pytest.fixture
def service(settings, database):
    return RunService(settings, database)


def source(path, origin=DataOrigin.SYNTHETIC, chunk=2):
    return RunSource(path, "fixture", origin, chunk)


@pytest.mark.parametrize("model_id,column", [("appendix", 0), ("manzanares", 1)])
def test_nasa_dataset_reproduces_the_expected_site_means(service, database, model_id, column):
    run_id = service.execute(RunRequest(model_id=model_id))
    dashboard = DashboardService(database)
    ranked = {row["site_id"]: row["mean_power_kw"] for row in dashboard.rankings(run_id)["rankings"]}
    assert ranked == {site: pytest.approx(values[column], abs=0.006) for site, values in EXPECTED.items()}

    run = dashboard.run(run_id)
    assert (run["status"], run["progress"], run["rows_processed"]) == ("completed", 1.0, 8760)
    assert run["data_origin"] == "REAL_WITH_ASSUMPTIONS"
    assert run["kpis"]["eligible_sites"] == 6
    sites = {row["site_id"]: row for row in dashboard.sites(run_id)["sites"]}
    assert sites["site-nekhel"]["exclusion_reasons"] == ["grid_distance_above_limit"]
    assert sites["site-st-katherine"]["exclusion_reasons"] == ["protected_reserve"]
    assert {name for name, row in sites.items() if row["grid_rule_conflict"]} == {
        "site-ras-sudr", "site-abu-zenima", "site-st-katherine", "site-el-tor",
    }


def test_computed_grid_distance_changes_which_sites_qualify(service, database):
    run_id = service.execute(RunRequest.from_dict({"model_id": "appendix", "grid_distance_source": "computed"}))
    ranked = {row["site_id"] for row in DashboardService(database).rankings(run_id)["rankings"]}
    assert ranked == {"site-suez-001", "site-ain-sokhna", "site-ismailia-north"}


def test_one_process_and_two_processes_store_identical_results(service):
    stored = []
    for processes in (1, 2):
        run_id = service.execute(RunRequest(dataset_id="synthetic_6_sites", model_id="appendix", processes=processes,
                                            chunk_size=1000))
        rows = service.runs.get_results(run_id)
        stored.append([{k: v for k, v in row.items() if k not in ("result_id", "run_id")} for row in rows])
    assert len(stored[0]) == 6570
    assert stored[0] == stored[1]


def test_runs_do_not_mix(service, database):
    first = service.execute(RunRequest(dataset_id="synthetic_6_sites", model_id="appendix", processes=1))
    second = service.execute(RunRequest(dataset_id="synthetic_6_sites", model_id="appendix", processes=1,
                                        geometry=Geometry(chimney_height_m=300)))
    dashboard = DashboardService(database)
    assert dashboard.run(first)["kpis"]["observations"] == dashboard.run(second)["kpis"]["observations"] == 6570
    assert dashboard.run(first)["kpis"]["mean_power_kw"] < dashboard.run(second)["kpis"]["mean_power_kw"]


def assert_failed_cleanly(service, run_id, text):
    run = service.runs.get_run(run_id)
    assert run["status"] == "failed"
    assert text in run["error_summary"]
    assert service.active_run_id is None
    assert AuditRepository(service.database).list_events()[0]["event_type"] == "simulation.failed"
    deadline = time.time() + 5
    while time.time() < deadline and any(t.name.startswith("scpp-") for t in threading.enumerate()):
        time.sleep(0.02)
    assert [t.name for t in threading.enumerate() if t.name.startswith("scpp-")] == []


def latest(service):
    return service.runs.list_runs(1)[0]["run_id"]


def test_producer_failure_ends_the_run(service, tmp_path):
    with pytest.raises(RuntimeError):
        service.execute(RunRequest(processes=2), source(tmp_path / "missing.csv"))
    assert_failed_cleanly(service, latest(service), "FileNotFoundError")


def test_bad_row_late_in_the_file_ends_the_run(service, tmp_path, sample_csv):
    frame = pd.concat([pd.read_csv(sample_csv)] * 20, ignore_index=True)
    frame.loc[55, "RH"] = 500
    path = tmp_path / "bad.csv"
    frame.to_csv(path, index=False)
    with pytest.raises(RuntimeError):
        service.execute(RunRequest(processes=2), source(path))
    assert_failed_cleanly(service, latest(service), "RH contains values above")


def test_worker_failure_ends_the_run(service, tmp_path, sample_csv):
    frame = pd.read_csv(sample_csv)
    frame["z0"] = 12.0  # passes file validation; the appendix model rejects it inside the worker
    path = tmp_path / "rough.csv"
    frame.to_csv(path, index=False)
    with pytest.raises(RuntimeError):
        service.execute(RunRequest(model_id="appendix", processes=2), source(path))
    assert_failed_cleanly(service, latest(service), "z0 must be")


def test_killed_worker_ends_the_run(service, tmp_path):
    import multiprocessing

    path = tmp_path / "long.csv"
    write_synthetic_csv(path, 60_000)
    run_id = []

    def run():
        try:
            service.execute(RunRequest(processes=2), source(path, chunk=20_000))
        except RuntimeError:
            pass
        run_id.append(latest(service))

    thread = threading.Thread(target=run)
    thread.start()
    deadline = time.time() + 10
    while time.time() < deadline and not multiprocessing.active_children():
        time.sleep(0.02)
    time.sleep(0.8)
    multiprocessing.active_children()[0].kill()
    thread.join(20)
    assert not thread.is_alive()
    assert_failed_cleanly(service, run_id[0], "WorkerCrashedError")


def test_database_failure_ends_the_run(service, sample_csv, monkeypatch):
    def broken(*args):
        raise OSError("disk full")

    monkeypatch.setattr(service.runs, "save_observations", broken)
    with pytest.raises(RuntimeError):
        service.execute(RunRequest(processes=2), source(sample_csv))
    assert_failed_cleanly(service, latest(service), "disk full")


def test_only_one_run_at_a_time(service, monkeypatch):
    release = threading.Event()
    original = service._stream
    monkeypatch.setattr(service, "_stream", lambda *args: (release.wait(10), original(*args))[1])
    request = RunRequest(dataset_id="synthetic_6_sites", model_id="appendix", processes=1)
    run_id = service.start(request)
    with pytest.raises(ConflictError):
        service.start(request)
    release.set()
    assert service.wait(20)
    assert service.runs.get_run(run_id)["status"] == "completed"
    service.execute(request)


def test_failed_rows_are_stored_but_not_averaged(service, database, monkeypatch, sample_csv):
    from scpp.services import runs as module

    def half_failed(frame, model_id, config):
        result = frame.assign(collector_dt_k=1.0, net_scpp_output_kw=100.0, model_status="CONVERGED")
        bad = result["record_id"] == "obs-0002"
        result.loc[bad, ["net_scpp_output_kw", "model_status"]] = [float("nan"), "NON_CONVERGED"]
        return result

    monkeypatch.setattr(module, "evaluate_chunk", half_failed)
    run_id = service.execute(RunRequest(processes=1), source(sample_csv, chunk=10))
    kpis = DashboardService(database).run(run_id)["kpis"]
    assert (kpis["observations"], kpis["rows_without_result"], kpis["mean_power_kw"]) == (3, 1, 100.0)
    assert DashboardService(database).rankings(run_id)["rankings"][0]["eligible_observations"] == 2


@pytest.mark.parametrize("payload", [
    {"colour": "red"}, {"processes": 0}, {"processes": 10_000}, {"chunk_size": 1.5}, {"processes": True},
    {"grid_distance_source": "guess"}, {"parameter_set": "nope"}, {"geometry": {"chimney_height_m": 1}},
    {"dataset_id": 5}, {"geometry": [1]},
])
def test_bad_run_settings_are_rejected(payload):
    with pytest.raises(ValueError):
        RunRequest.from_dict(payload)


def test_dataset_without_weather_cannot_be_simulated(service):
    with pytest.raises(ValueError, match="cannot be simulated"):
        service.start(RunRequest(dataset_id="taba_terrain"))
    assert service.active_run_id is None


def test_benchmark_checks_its_own_results():
    report = run_benchmark({"appendix": 400, "manzanares": 200}, workers=[1], chunk_size=100)
    assert [entry["mode"] for entry in report["results"]] == ["sequential, no pool", "pool"] * 2
    assert all(entry["matches_sequential"] for entry in report["results"])
