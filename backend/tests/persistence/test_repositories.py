# database tests

import sqlite3
import threading

import pandas as pd
import pytest

from scpp.persistence import (
    AuditRepository,
    CommandRepository,
    ConfigurationRepository,
    SimulationRepository,
    TelemetryRepository,
)


def create_run(repo, run_id="run-1"):
    repo.create_run(run_id, source_description="fixture", data_origin="SYNTHETIC", model_id="appendix",
                    parameter_set="brief", config={"chunk_size": 2}, rows_total=4)


@pytest.fixture
def runs(database):
    repo = SimulationRepository(database)
    create_run(repo)
    return repo


def sample_frame(**changes):
    return pd.DataFrame([{
        "site_id": "site-a", "latitude": 29.9, "longitude": 32.5, "timestamp": "2026-01-01T00:00:00Z",
        "collector_dt_k": 12.5, "outlet_wind_eff": 0.9, "net_scpp_output_kw": 50.0, "model_status": "CONVERGED",
        "eligibility_status": "eligible", "exclusion_reasons": (), "missing_inputs": (),
        "source_catalog": "DEMO", "u10": 3.0, "v10": 4.0, **changes,
    }])


def test_database_initializes_schema_and_foreign_keys(database):
    with database.connect() as db:
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"simulation_runs", "site_results", "audit_events", "site_rankings", "configurations"} <= names


def test_wal_enabled(database):
    with sqlite3.connect(database.path) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_run_and_observations_round_trip(runs):
    assert runs.save_observations("run-1", sample_frame()) == 1
    run = runs.get_run("run-1")
    assert (run["rows_processed"], run["rows_handled"], run["config"]) == (1, 1, {"chunk_size": 2})
    result = runs.get_results("run-1")[0]
    assert result["eligibility_status"] == "eligible"
    assert result["exclusion_reasons"] == []
    assert result["wind_speed_ms"] == 5.0


def test_observation_upsert_does_not_duplicate_same_site_timestamp(runs):
    runs.save_observations("run-1", sample_frame())
    runs.save_observations("run-1", sample_frame())
    assert len(runs.get_results("run-1")) == 1
    assert runs.get_run("run-1")["rows_processed"] == 1  # distinct rows, not upsert attempts


def test_results_of_two_runs_stay_separate(runs):
    create_run(runs, "run-2")
    runs.save_observations("run-1", sample_frame())
    runs.save_observations("run-2", sample_frame(net_scpp_output_kw=99.0))
    assert [r["net_scpp_output_kw"] for r in runs.get_results("run-1")] == [50.0]
    assert [r["net_scpp_output_kw"] for r in runs.get_results("run-2")] == [99.0]


def test_missing_power_is_stored_as_null_with_its_status(runs):
    runs.save_observations("run-1", sample_frame(net_scpp_output_kw=float("nan"), model_status="NON_CONVERGED"))
    result = runs.get_results("run-1")[0]
    assert result["net_scpp_output_kw"] is None
    assert result["model_status"] == "NON_CONVERGED"


def test_missing_columns_rejected(runs):
    with pytest.raises(ValueError, match="missing columns"):
        runs.save_observations("run-1", pd.DataFrame([{"site_id": "x"}]))


def test_rankings_round_trip(runs):
    ranking = {"rank": 1, "site_id": "site-a", "mean_power_kw": 50.0, "eligible_observations": 2,
               "total_observations": 3, "missing_criteria": ["road_accessibility"]}
    assert runs.save_rankings("run-1", [ranking]) == 1
    stored = runs.get_rankings("run-1")[0]
    assert stored["site_id"] == "site-a"
    assert stored["missing_criteria"] == ["road_accessibility"]


def test_finish_run_sets_terminal_status(runs):
    runs.finish_run("run-1", rows_read=4)
    run = runs.get_run("run-1")
    assert run["status"] == "completed"
    assert run["rows_read"] == 4
    assert run["finished_at"]


def test_invalid_terminal_status_rejected(runs):
    with pytest.raises(ValueError):
        runs.finish_run("run-1", status="running")


def test_interrupted_runs_are_closed_as_failed(runs):
    assert runs.fail_interrupted_runs() == ["run-1"]
    assert runs.get_run("run-1")["status"] == "failed"
    assert runs.fail_interrupted_runs() == []


def test_audit_events_record_and_filter(database):
    audit = AuditRepository(database)
    audit.record("simulation.started", entity_type="simulation_run", entity_id="run-1", details={"chunk_size": 2})
    audit.record("other", entity_id="run-2")
    events = audit.list_events(entity_id="run-1")
    assert len(events) == 1
    assert events[0]["details"] == {"chunk_size": 2}


def test_audit_limit_must_be_positive(database):
    with pytest.raises(ValueError):
        AuditRepository(database).list_events(limit=0)


def test_configurations_are_versioned_not_overwritten(database):
    repo = ConfigurationRepository(database)
    assert repo.save("suez", "Suez", {"a": 1})["version"] == 1
    assert repo.save("suez", "Suez taller", {"a": 2})["version"] == 2
    assert repo.save("other", "Other", {})["version"] == 1
    assert [(c["version"], c["payload"]) for c in repo.list(config_id="suez")] == [(2, {"a": 2}), (1, {"a": 1})]


def test_command_acknowledgement_is_recorded_per_sensor(database):
    repo = CommandRepository(database)
    repo.record("c1", command="brake", target="ALL", reason=None, status="delivered", delivered_to=["a", "b"])
    assert repo.get("c1")["acknowledged_at"] is None
    repo.acknowledge("c1", "b")
    repo.acknowledge("c1", "a")
    stored = repo.get("c1")
    assert (stored["status"], stored["acknowledged_by"]) == ("acknowledged", ["a", "b"])


def test_three_writers_and_a_reader_without_corruption(database):
    repo = TelemetryRepository(database)
    errors: list[str] = []

    def writer(n: int) -> None:
        for i in range(100):
            try:
                repo.save_reading({"sensor_id": f"s{n}", "site_id": "x", "station": "chimney_base", "sequence": i,
                                   "timestamp": f"2026-12-10T10:00:{i % 60:02d}Z", "temperature_c": 30.0})
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

    def reader() -> None:
        for _ in range(100):
            try:
                repo.recent(10)
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(3)] + [threading.Thread(target=reader)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    with sqlite3.connect(database.path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM telemetry_readings").fetchone()[0] == 300
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
