# solar chimney equations from the project brief

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

PHYSICS_REQUIRED = {"G_irrad", "T_air_c", "AOD", "u10", "v10", "z0", "theta_deg", "RH"}


# constants from the appendix
@dataclass(frozen=True, slots=True)
class SCPPPhysicsConfig:

    chimney_height_m: float = 200.0
    chimney_area_m2: float = 78.5
    eta_collector: float = 0.55
    eta_turbine_gen: float = 0.72
    u_loss: float = 5.5
    c_air_flow: float = 12.0
    k_throttle: float = 0.012
    air_density: float = 1.18

    def validate(self) -> None:
        positive = {
            "chimney_height_m": self.chimney_height_m,
            "chimney_area_m2": self.chimney_area_m2,
            "u_loss": self.u_loss,
            "c_air_flow": self.c_air_flow,
            "air_density": self.air_density,
        }
        for name, value in positive.items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a finite positive number")
        for name, value in {
            "eta_collector": self.eta_collector,
            "eta_turbine_gen": self.eta_turbine_gen,
        }.items():
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if not math.isfinite(self.k_throttle) or self.k_throttle < 0:
            raise ValueError("k_throttle must be finite and non-negative")


class SCPPThermodynamicsEngine:

    GRAVITY = 9.81

    def __init__(self, config: SCPPPhysicsConfig | None = None, **overrides: float) -> None:
        if config is not None and overrides:
            raise ValueError("Pass either config or keyword overrides, not both")
        self.config = config or SCPPPhysicsConfig(**overrides)
        self.config.validate()
        self.H_ch = self.config.chimney_height_m
        self.A_ch = self.config.chimney_area_m2
        self.eta_coll = self.config.eta_collector
        self.eta_turb_gen = self.config.eta_turbine_gen
        self.u_loss = self.config.u_loss
        self.c_air_flow = self.config.c_air_flow
        self.k_throttle = self.config.k_throttle
        self.rho_air = self.config.air_density

    @staticmethod
    def _finite(name: str, value: float) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be numeric") from exc
        if not math.isfinite(number):
            raise ValueError(f"{name} must be finite")
        return number

    @classmethod
    def _validate_wind_profile(cls, z0: float, height: float) -> tuple[float, float]:
        z0 = cls._finite("z0", z0)
        height = cls._finite("target_height", height)
        if z0 <= 0:
            raise ValueError("z0 must be greater than zero")
        if z0 >= 10.0:
            raise ValueError("z0 must be less than the 10 m reference height")
        if height <= z0:
            raise ValueError("target_height must be greater than z0")
        return z0, height

    # wind at 10 m to wind at chimney top
    def extrapolate_wind_speed(
        self, u10: float, v10: float, z0: float, target_height: float | None = None
    ) -> float:
        height = self.H_ch if target_height is None else target_height
        z0, height = self._validate_wind_profile(z0, height)
        u10 = self._finite("u10", u10)
        v10 = self._finite("v10", v10)
        wind_10m = math.sqrt(u10**2 + v10**2)
        return wind_10m * (math.log(height / z0) / math.log(10.0 / z0))

    # temperature rise under the roof (K)
    def calculate_collector_delta_t(self, G_irrad: float, T_air_c: float, aod: float) -> float:
        irradiance = self._finite("G_irrad", G_irrad)
        air_temp = self._finite("T_air_c", T_air_c)
        aerosol = self._finite("AOD", aod)
        if irradiance < 0 or aerosol < 0:
            raise ValueError("G_irrad and AOD must be non-negative")
        if air_temp <= -273.15:
            raise ValueError("T_air_c must be above absolute zero")
        effective_solar = self.eta_coll * irradiance * math.exp(-0.18 * aerosol)
        thermal_resistance = self.u_loss + self.c_air_flow * (
            1.0 + 0.002 * max(0.0, air_temp - 25.0)
        )
        return effective_solar / thermal_resistance

    # loss from crosswind
    def calculate_chimney_wind_factor(
        self, u10: float, v10: float, z0: float, theta_deg: float
    ) -> float:
        theta = self._finite("theta_deg", theta_deg)
        wind_top = self.extrapolate_wind_speed(u10, v10, z0, self.H_ch)
        throttling = self.k_throttle * wind_top * (1.0 - 0.015 * theta)
        return max(0.45, 1.0 - throttling)

    # net power (kW)
    def calculate_net_power_kw(
        self, delta_T: float, T_air_c: float, RH: float, wind_factor: float
    ) -> float:
        delta_t = self._finite("delta_T", delta_T)
        air_temp = self._finite("T_air_c", T_air_c)
        humidity = self._finite("RH", RH)
        factor = self._finite("wind_factor", wind_factor)
        if delta_t < 0:
            raise ValueError("delta_T must be non-negative")
        if air_temp <= -273.15:
            raise ValueError("T_air_c must be above absolute zero")
        if not 0 <= humidity <= 100:
            raise ValueError("RH must be between 0 and 100 percent")
        if factor < 0:
            raise ValueError("wind_factor must be non-negative")
        t_kelvin = air_temp + 273.15
        buoyancy_ratio = max(0.0, delta_t / t_kelvin)
        updraft = math.sqrt(2.0 * self.GRAVITY * self.H_ch * buoyancy_ratio)
        delta_p = self.rho_air * self.GRAVITY * self.H_ch * buoyancy_ratio
        humidity_factor = 1.0 - 0.0015 * humidity
        power_watts = (
            self.eta_turb_gen
            * self.A_ch
            * delta_p
            * updraft
            * factor
            * humidity_factor
        )
        return power_watts / 1000.0

    # one row
    def evaluate_single_site(self, telemetry: dict[str, Any]) -> dict[str, float]:
        missing = sorted(PHYSICS_REQUIRED - telemetry.keys())
        if missing:
            raise ValueError(f"Missing physics inputs: {', '.join(missing)}")
        delta_t = self.calculate_collector_delta_t(
            telemetry["G_irrad"], telemetry["T_air_c"], telemetry["AOD"]
        )
        wind_factor = self.calculate_chimney_wind_factor(
            telemetry["u10"], telemetry["v10"], telemetry["z0"], telemetry["theta_deg"]
        )
        net_kw = self.calculate_net_power_kw(
            delta_t, telemetry["T_air_c"], telemetry["RH"], wind_factor
        )
        return {
            "collector_dt_k": round(delta_t, 3),
            "outlet_wind_eff": round(wind_factor, 3),
            "net_scpp_output_kw": round(net_kw, 3),
        }

    # same equations for a whole chunk
    def evaluate_chunk_vectorized(self, df: pd.DataFrame) -> pd.DataFrame:
        missing = sorted(PHYSICS_REQUIRED - set(df.columns))
        if missing:
            raise ValueError(f"Missing physics columns: {', '.join(missing)}")
        result = df.copy()
        numeric = {}
        for column in PHYSICS_REQUIRED:
            values = pd.to_numeric(result[column], errors="coerce")
            if values.isna().any() or not np.isfinite(values.to_numpy(dtype=float)).all():
                raise ValueError(f"{column} must contain only finite numeric values")
            numeric[column] = values.astype(float)
        for column in ("G_irrad", "AOD"):
            if (numeric[column] < 0).any():
                raise ValueError(f"{column} must be non-negative")
        if (numeric["T_air_c"] <= -273.15).any():
            raise ValueError("T_air_c must be above absolute zero")
        if ((numeric["RH"] < 0) | (numeric["RH"] > 100)).any():
            raise ValueError("RH must be between 0 and 100 percent")
        z0 = numeric["z0"]
        if (z0 <= 0).any() or (z0 >= 10).any() or (z0 >= self.H_ch).any():
            raise ValueError("z0 must be greater than zero and below both 10 m and chimney height")

        # temperature rise
        effective_solar = self.eta_coll * numeric["G_irrad"] * np.exp(-0.18 * numeric["AOD"])
        thermal_resistance = self.u_loss + self.c_air_flow * (
            1.0 + 0.002 * np.maximum(0.0, numeric["T_air_c"] - 25.0)
        )
        result["collector_dt_k"] = effective_solar / thermal_resistance

        # wind factor
        wind_10m = np.sqrt(numeric["u10"] ** 2 + numeric["v10"] ** 2)
        wind_top = wind_10m * (np.log(self.H_ch / z0) / np.log(10.0 / z0))
        throttling = self.k_throttle * wind_top * (1.0 - 0.015 * numeric["theta_deg"])
        result["outlet_wind_eff"] = np.maximum(0.45, 1.0 - throttling)

        # power
        t_kelvin = numeric["T_air_c"] + 273.15
        buoyancy = np.maximum(0.0, result["collector_dt_k"] / t_kelvin)
        updraft = np.sqrt(2.0 * self.GRAVITY * self.H_ch * buoyancy)
        delta_p = self.rho_air * self.GRAVITY * self.H_ch * buoyancy
        humidity_factor = 1.0 - 0.0015 * numeric["RH"]
        result["net_scpp_output_kw"] = (
            self.eta_turb_gen
            * self.A_ch
            * delta_p
            * updraft
            * result["outlet_wind_eff"]
            * humidity_factor
        ) / 1000.0
        return result
