# summary tests

import pandas as pd
import pytest

from scpp.domain.models import NotFoundError
from scpp.persistence import SimulationRepository
from scpp.services.dashboard import DashboardService


@pytest.fixture
def dashboard(database):
    repo = SimulationRepository(database)
    repo.create_run("run-1", source_description="t", data_origin="SYNTHETIC", model_id="appendix",
                    parameter_set="brief", config={}, rows_total=4)
    base = {"latitude": 29.9, "longitude": 32.5, "collector_dt_k": 5.0, "model_status": "CONVERGED",
            "eligibility_status": "eligible", "exclusion_reasons": (), "missing_inputs": (), "u10": 3.0, "v10": 4.0}
    repo.save_observations("run-1", pd.DataFrame([
        {**base, "site_id": "A", "timestamp": "2026-01-01T00:00:00Z", "net_scpp_output_kw": 100.0},
        {**base, "site_id": "A", "timestamp": "2026-02-01T00:00:00Z", "net_scpp_output_kw": 120.0},
        {**base, "site_id": "A", "timestamp": "2026-07-01T00:00:00Z", "net_scpp_output_kw": 200.0},
        {**base, "site_id": "B", "timestamp": "2026-02-01T00:00:00Z", "net_scpp_output_kw": 50.0,
         "eligibility_status": "excluded", "exclusion_reasons": ("slope_above_limit",)},
    ]))
    return DashboardService(database)


def test_monthly_matrix(dashboard):
    result = dashboard.monthly("run-1")
    assert result["sites"] == ["A"]
    assert result["months"] == ["2026-01", "2026-02", "2026-07"]
    assert result["values"] == [[100.0, 120.0, 200.0]]
    assert dashboard.monthly("run-1", window=2)["months"] == ["2026-02", "2026-07"]


def test_seasonal_matrix(dashboard):
    result = dashboard.seasonal("run-1")
    assert result["seasons"] == ["Winter (Dec-Feb)", "Summer (Jun-Aug)"]
    assert result["values"] == [[110.0, 200.0]]


def test_every_result_is_labelled_mean_power_in_kw_and_carries_its_origin(dashboard):
    for name in ("daily", "monthly", "seasonal", "sites", "rankings"):
        result = getattr(dashboard, name)("run-1")
        assert (result["label"], result["unit"], result["data_origin"]) == ("Mean power", "kW", "SYNTHETIC")
        assert "kwh" not in str(result).lower()


def test_daily_excludes_excluded_sites(dashboard):
    days = dashboard.daily("run-1")["days"]
    assert [(d["day"], d["mean_power_kw"], d["samples"]) for d in days] == [
        ("2026-01-01", 100.0, 1), ("2026-02-01", 120.0, 1), ("2026-07-01", 200.0, 1)]
    assert days[0]["wind_speed_ms"] == 5.0


def test_sites_explain_their_exclusion(dashboard):
    a, b = dashboard.sites("run-1")["sites"]
    assert (a["status"], a["mean_power_kw"]) == ("eligible", 140.0)
    assert (b["status"], b["mean_power_kw"], b["exclusion_reasons"]) == ("excluded", None, ["slope_above_limit"])


def test_running_run_reports_progress(dashboard):
    run = dashboard.run("run-1")
    assert (run["status"], run["progress"], run["kpis"]) == ("running", 1.0, None)


def test_unknown_run(dashboard):
    for name in ("run", "daily", "monthly", "seasonal", "sites", "rankings"):
        with pytest.raises(NotFoundError):
            getattr(dashboard, name)("nope")
