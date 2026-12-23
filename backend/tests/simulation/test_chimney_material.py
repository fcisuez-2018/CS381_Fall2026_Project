# wall and roof material tests

import numpy as np
import pandas as pd
import pytest

from scpp.simulation import Geometry, get_model
from scpp.simulation.chimney_material import ChimneyConfig, solve

MODEL = get_model("manzanares_chimney_v1")
CASES = [
    ("concrete", "glass", {}, 53.50, 20.68, 8.24),
    ("steel", "glass", {}, 52.95, 20.34, 8.38),
    ("fabric", "glass", {}, 53.01, 20.23, 8.43),
    ("steel_insulated", "glass", {}, 54.02, 20.20, 8.43),
    ("concrete", "glass", {"chimney_height_m": 100.0}, 27.62, 24.76, 6.88),
    ("concrete", "glass", {"chimney_height_m": 300.0}, 82.09, 18.66, 9.13),
    ("concrete", "glass", {"chimney_diameter_m": 6.0}, 53.34, 43.94, 11.12),
    ("concrete", "glass", {"chimney_diameter_m": 16.0}, 53.61, 10.95, 6.28),
    ("concrete", "glass", {"collector_diameter_m": 150.0}, 20.12, 10.83, 5.95),
    ("concrete", "glass", {"collector_diameter_m": 350.0}, 110.37, 33.43, 10.49),
    ("concrete", "etfe", {}, 55.29, 21.14, 8.33),
    ("concrete", "polycarbonate", {}, 49.32, 19.60, 8.02),
]


def evaluate(irradiance, celsius=20.0, geometry=None, **choices):
    config = MODEL.make_config("manzanares_validation", Geometry(**(geometry or {})), **choices)
    return MODEL.evaluate(pd.DataFrame({"G_irrad": [irradiance], "T_air_c": [celsius]}), config).iloc[0]


@pytest.mark.parametrize(("material", "cover", "geometry", "power", "rise", "speed"), CASES)
def test_documented_cases(material, cover, geometry, power, rise, speed):
    row = evaluate(1000.0, geometry=geometry, chimney_material=material, roof_cover=cover)
    assert row["model_status"] == "CONVERGED"
    assert row["net_scpp_output_kw"] == pytest.approx(power, rel=0.005)
    assert row["collector_dt_k"] == pytest.approx(rise, rel=0.005)
    assert row["air_velocity_m_s"] == pytest.approx(speed, rel=0.005)


@pytest.mark.parametrize("irradiance", [120.0, 650.0, 1000.0])
@pytest.mark.parametrize("celsius", [2.0, 41.0])
def test_without_loss_and_friction_it_equals_the_original_model(irradiance, celsius):
    ideal = ChimneyConfig(244.0, 194.6, 10.16, wall_loss_w_m2k=0.0, friction_factor=0.0, transmittance_absorptance=0.65)
    out = solve(ideal, np.array([irradiance]), np.array([celsius + 273.15]))
    original = get_model("manzanares")
    frame = pd.DataFrame({"G_irrad": [irradiance], "T_air_c": [celsius]})
    row = original.evaluate(frame, original.make_config("manzanares_validation", Geometry())).iloc[0]
    for name in ("net_scpp_output_kw", "collector_dt_k", "air_velocity_m_s", "buoyancy_pressure_pa"):
        assert out[name][0] == pytest.approx(row[name], rel=1e-6)


def test_night_gives_zeros():
    row = evaluate(0.0)
    assert row["model_status"] == "ZERO_IRRADIANCE_NIGHT"
    assert row["net_scpp_output_kw"] == row["air_velocity_m_s"] == row["collector_dt_k"] == 0


@pytest.mark.parametrize("choice", [{"chimney_material": "gold"}, {"roof_cover": "none"}, {"roof_cover": ["glass"]}])
def test_unknown_choices_are_rejected(choice):
    with pytest.raises(ValueError, match="must be one of"):
        evaluate(1000.0, **choice)
