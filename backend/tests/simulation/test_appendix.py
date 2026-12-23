# appendix model tests

from __future__ import annotations

import math

import pandas as pd
import pytest

from scpp.simulation.appendix import SCPPPhysicsConfig, SCPPThermodynamicsEngine


@pytest.fixture
def engine() -> SCPPThermodynamicsEngine:
    return SCPPThermodynamicsEngine()


@pytest.fixture
def sample_row() -> dict[str, float]:
    return {
        "G_irrad": 620.0,
        "T_air_c": 21.4,
        "AOD": 0.18,
        "u10": 3.2,
        "v10": 1.1,
        "z0": 0.12,
        "theta_deg": 15.0,
        "RH": 38.0,
    }


def test_specification_defaults(engine: SCPPThermodynamicsEngine) -> None:
    assert engine.H_ch == 200.0
    assert engine.A_ch == 78.5
    assert engine.eta_coll == 0.55
    assert engine.eta_turb_gen == 0.72
    assert engine.u_loss == 5.5
    assert engine.c_air_flow == 12.0
    assert engine.k_throttle == 0.012
    assert engine.rho_air == 1.18


def test_collector_delta_t_matches_appendix_equation(engine, sample_row) -> None:
    expected = (0.55 * 620.0 * math.exp(-0.18 * 0.18)) / 17.5
    assert engine.calculate_collector_delta_t(620, 21.4, 0.18) == pytest.approx(expected)


def test_wind_profile_matches_appendix_equation(engine, sample_row) -> None:
    speed_10m = math.sqrt(3.2**2 + 1.1**2)
    expected = speed_10m * (math.log(200 / 0.12) / math.log(10 / 0.12))
    assert engine.extrapolate_wind_speed(3.2, 1.1, 0.12) == pytest.approx(expected)


def test_wind_factor_has_specification_floor(engine) -> None:
    assert engine.calculate_chimney_wind_factor(100, 100, 0.12, 0) == 0.45


def test_single_site_returns_specification_keys_and_rounded_values(engine, sample_row) -> None:
    result = engine.evaluate_single_site(sample_row)
    assert set(result) == {"collector_dt_k", "outlet_wind_eff", "net_scpp_output_kw"}
    assert all(round(value, 3) == value for value in result.values())
    assert result["collector_dt_k"] > 0
    assert result["net_scpp_output_kw"] > 0


def test_vectorized_matches_single_site(engine, sample_row) -> None:
    frame = pd.DataFrame([sample_row, {**sample_row, "G_irrad": 810, "RH": 31}])
    result = engine.evaluate_chunk_vectorized(frame)
    assert len(result) == 2
    for index, row in frame.iterrows():
        scalar = engine.evaluate_single_site(row.to_dict())
        for column, scalar_key in [
            ("collector_dt_k", "collector_dt_k"),
            ("outlet_wind_eff", "outlet_wind_eff"),
            ("net_scpp_output_kw", "net_scpp_output_kw"),
        ]:
            assert result.loc[index, column] == pytest.approx(scalar[scalar_key], abs=0.00051)


def test_vectorized_preserves_original_columns(engine, sample_row) -> None:
    frame = pd.DataFrame([sample_row])
    result = engine.evaluate_chunk_vectorized(frame)
    assert set(frame.columns).issubset(result.columns)


@pytest.mark.parametrize(
    "args",
    [
        (100, 20, -0.1),
        (-1, 20, 0.1),
        (100, -273.15, 0.1),
    ],
)
def test_collector_rejects_invalid_physical_inputs(engine, args) -> None:
    with pytest.raises(ValueError):
        engine.calculate_collector_delta_t(*args)


def test_wind_profile_rejects_invalid_roughness(engine) -> None:
    with pytest.raises(ValueError, match="z0"):
        engine.extrapolate_wind_speed(2, 1, 10)


def test_power_rejects_invalid_humidity(engine) -> None:
    with pytest.raises(ValueError, match="RH"):
        engine.calculate_net_power_kw(5, 25, 101, 0.9)


def test_single_site_rejects_missing_inputs(engine) -> None:
    with pytest.raises(ValueError, match="Missing physics inputs"):
        engine.evaluate_single_site({"G_irrad": 500})


def test_vectorized_rejects_missing_columns(engine) -> None:
    with pytest.raises(ValueError, match="Missing physics columns"):
        engine.evaluate_chunk_vectorized(pd.DataFrame({"G_irrad": [500]}))


def test_vectorized_rejects_invalid_numeric_values(engine, sample_row) -> None:
    sample_row["AOD"] = float("nan")
    with pytest.raises(ValueError, match="AOD"):
        engine.evaluate_chunk_vectorized(pd.DataFrame([sample_row]))


def test_config_validation() -> None:
    with pytest.raises(ValueError, match="chimney_height_m"):
        SCPPThermodynamicsEngine(SCPPPhysicsConfig(chimney_height_m=0))
