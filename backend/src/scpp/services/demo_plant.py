# fake plant that the demo sensors read from

from __future__ import annotations

import functools
import math

import numpy as np

from scpp.simulation import Geometry, get_model
from scpp.simulation.chimney_material import solve

TIP_SPEED_RATIO = 6.0


@functools.lru_cache(maxsize=1)
def _config():
    model = get_model("manzanares_chimney_v1")
    return model.make_config(model.parameter_sets[0], Geometry())


# clouds pass every few minutes
def demo_conditions(moment: float) -> dict[str, float]:
    cloud = max(0.0, math.sin(moment / 47) + 0.6 * math.sin(moment / 19 + 1) - 0.7)
    irradiance = 820 + 110 * math.sin(moment / 210) - 330 * cloud
    air = 31 + 2.2 * math.sin(moment / 260 + 0.6)
    config = _config()
    out = solve(config, np.array([irradiance]), np.array([air + 273.15]))
    speed = float(out["air_velocity_m_s"][0])
    return {
        "air_c": air, "wind_ms": 4.6 + 1.6 * math.sin(moment / 61), "humidity_pct": 34 - 4 * math.sin(moment / 260),
        "irradiance": irradiance, "rise_k": float(out["collector_dt_k"][0]),
        "pressure_pa": float(out["buoyancy_pressure_pa"][0]), "speed_ms": speed,
        "power_kw": float(out["net_scpp_output_kw"][0]),
        "rpm": 60 * TIP_SPEED_RATIO * speed / (math.pi * 0.95 * config.chimney_diameter_m),
    }
