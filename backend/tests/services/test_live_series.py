# live chart tests

from datetime import UTC, datetime, timedelta

import pytest

from scpp.persistence import TelemetryRepository
from scpp.services.live_series import LiveSeriesService

START = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


def save(database, second, station, site="a", simulated=True, **values):
    TelemetryRepository(database).save_reading({
        "sensor_id": f"{site}-{station}", "site_id": site, "station": station, "sequence": second,
        "timestamp": (START + timedelta(seconds=second)).isoformat(timespec="milliseconds"), "simulated": simulated,
        **values,
    })


def series(database, kind, variables, minutes=5):
    return LiveSeriesService(database).series(
        kind=kind, variables=variables, minutes=minutes, now=START + timedelta(seconds=60))


def fill(database, seconds):
    for second in seconds:
        save(database, second, "collector_perimeter", temperature_c=30.0, irradiance_w_m2=800.0 + second)
        save(database, second, "chimney_base", temperature_c=48.0)
        save(database, second, "turbine_hub", turbine_rpm=98.0, power_kw=40.0 + second / 10)


def test_stations_are_joined_and_the_rise_is_calculated(database):
    fill(database, range(10))
    result = series(database, "time", ["delta_t_k", "power_kw"])
    assert len(result["points"]) == 10
    assert result["points"][3]["delta_t_k"] == 18.0 and result["points"][3]["power_kw"] == 40.3
    assert result["simulated"] is True and result["data_origin"] == "SYNTHETIC"


def test_silence_breaks_the_line(database):
    fill(database, [0, 1, 2, 40, 41])
    powers = [point["power_kw"] for point in series(database, "time", ["power_kw"])["points"]]
    assert powers == [40.0, 40.1, 40.2, None, 44.0, 44.1]


def test_pairs_and_values(database):
    fill(database, range(20))
    fit = series(database, "pairs", ["irradiance", "power_kw"])["fit"]
    assert fit["slope"] == pytest.approx(0.1) and fit["n"] == 20
    assert len(series(database, "values", ["power_kw"])["values"]) == 20


def test_only_the_newest_plant_is_used(database):
    save(database, 1, "turbine_hub", site="old", power_kw=1.0)
    save(database, 2, "turbine_hub", site="new", power_kw=2.0, simulated=False)
    result = series(database, "values", ["power_kw"])
    assert result["values"] == [2.0] and result["site_id"] == "new" and result["data_origin"] == "REAL"


def test_no_sensor_gives_an_empty_answer(database):
    result = series(database, "time", ["power_kw"])
    assert result["points"] == [] and result["simulated"] is None


@pytest.mark.parametrize(("kind", "variables"), [
    ("groups", ["power_kw"]), ("time", []), ("pairs", ["power_kw"]), ("time", ["slope_deg"]),
])
def test_impossible_requests_are_rejected(database, kind, variables):
    with pytest.raises(ValueError):
        series(database, kind, variables)
