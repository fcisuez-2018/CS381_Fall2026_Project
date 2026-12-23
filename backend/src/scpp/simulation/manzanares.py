# manzanares model, 15 equations solved by iteration
# eq 8 uses tau*alpha so it matches eq 3 and 6

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ManzanaresParameterSet:
    config_name: str
    source: str
    collector_diameter_m: float
    chimney_height_m: float
    chimney_diameter_m: float
    ambient_temperature_k: float
    temperature_inlet_k: float
    gravitational_acceleration_m_s2: float
    specific_heat_capacity_air_j_kgk: float
    air_density_kg_m3: float
    transmittance_absorptance_product: float
    absorptance_coefficient: float
    overall_heat_loss_coefficient_w_m2k: float
    collector_heat_removal_factor: float
    turbine_generator_efficiency: float


BASELINE_PARAMETERS = ManzanaresParameterSet(
    config_name="baseline",
    source="SCPP_Complete_Model_MATLAB_and_Validation-v4.docx Section 4 (Parametric Baseline)",
    collector_diameter_m=244.0,
    chimney_height_m=194.6,
    chimney_diameter_m=10.16,
    ambient_temperature_k=300.0,
    temperature_inlet_k=300.0,
    gravitational_acceleration_m_s2=9.81,
    specific_heat_capacity_air_j_kgk=1005.0,
    air_density_kg_m3=1.177,
    transmittance_absorptance_product=0.78,
    absorptance_coefficient=0.85,
    overall_heat_loss_coefficient_w_m2k=5.5,
    collector_heat_removal_factor=0.85,
    turbine_generator_efficiency=0.80,
)

MANZANARES_VALIDATION_PARAMETERS = ManzanaresParameterSet(
    config_name="manzanares_validation",
    source="SCPP_Complete_Model_MATLAB_and_Validation-v4.docx Section 4.7 (Haaf 1984; Schlaich et al. 2005)",
    collector_diameter_m=244.0,
    chimney_height_m=194.6,
    chimney_diameter_m=10.16,
    ambient_temperature_k=293.15,
    temperature_inlet_k=293.15,
    gravitational_acceleration_m_s2=9.81,
    specific_heat_capacity_air_j_kgk=1005.0,
    air_density_kg_m3=1.204,
    transmittance_absorptance_product=0.65,
    absorptance_coefficient=0.80,
    overall_heat_loss_coefficient_w_m2k=6.0,
    collector_heat_removal_factor=0.55,
    turbine_generator_efficiency=0.75,
)


# inputs in SI units
@dataclass
class ManzanaresInputs:
    gsr_w_m2: float
    t_ambient_k: float
    collector_diameter_m: float = 244.0
    chimney_height_m: float = 194.6
    chimney_diameter_m: float = 10.16
    t_inlet_k: float | None = None
    gravitational_acceleration_m_s2: float = 9.81
    specific_heat_capacity_air_j_kgk: float = 1005.0
    air_density_kg_m3: float = 1.177
    transmittance_absorptance_product: float = 0.78
    absorptance_coefficient: float = 0.85
    overall_heat_loss_coefficient_w_m2k: float = 5.5
    collector_heat_removal_factor: float = 0.85
    turbine_generator_efficiency: float = 0.80
    initial_delta_t_k: float = 15.0  # first guess for the solver
    convergence_tolerance: float = 1e-8
    max_iterations: int = 1000

    @classmethod
    def from_parameter_set(
        cls,
        params: ManzanaresParameterSet,
        gsr_w_m2: float,
        t_ambient_k: float | None = None,
    ) -> ManzanaresInputs:
        t_amb = params.ambient_temperature_k if t_ambient_k is None else t_ambient_k
        return cls(
            gsr_w_m2=gsr_w_m2,
            t_ambient_k=t_amb,
            collector_diameter_m=params.collector_diameter_m,
            chimney_height_m=params.chimney_height_m,
            chimney_diameter_m=params.chimney_diameter_m,
            t_inlet_k=t_amb,
            gravitational_acceleration_m_s2=params.gravitational_acceleration_m_s2,
            specific_heat_capacity_air_j_kgk=params.specific_heat_capacity_air_j_kgk,
            air_density_kg_m3=params.air_density_kg_m3,
            transmittance_absorptance_product=params.transmittance_absorptance_product,
            absorptance_coefficient=params.absorptance_coefficient,
            overall_heat_loss_coefficient_w_m2k=params.overall_heat_loss_coefficient_w_m2k,
            collector_heat_removal_factor=params.collector_heat_removal_factor,
            turbine_generator_efficiency=params.turbine_generator_efficiency,
        )

    def validate(self) -> None:
        t_in = self.t_ambient_k if self.t_inlet_k is None else self.t_inlet_k
        checks = (
            ("gsr_w_m2", self.gsr_w_m2),
            ("t_ambient_k", self.t_ambient_k),
            ("t_inlet_k", t_in),
            ("collector_diameter_m", self.collector_diameter_m),
            ("chimney_height_m", self.chimney_height_m),
            ("chimney_diameter_m", self.chimney_diameter_m),
            ("air_density_kg_m3", self.air_density_kg_m3),
            ("specific_heat_capacity_air_j_kgk", self.specific_heat_capacity_air_j_kgk),
            ("initial_delta_t_k", self.initial_delta_t_k),
        )
        for name, val in checks:
            if not math.isfinite(val):
                raise ValueError(f"Non-finite input '{name}': {val}")

        if self.gsr_w_m2 < 0.0:
            raise ValueError(f"gsr_w_m2 must be >= 0 W/m^2, got {self.gsr_w_m2}")
        if self.t_ambient_k <= 150.0 or t_in <= 150.0:
            raise ValueError(
                f"Temperatures must be in Kelvin (> 150 K), got T_a={self.t_ambient_k}, T_in={t_in}. "
                "Do not pass Celsius where Kelvin is required."
            )
        if self.collector_diameter_m <= 0.0 or self.chimney_height_m <= 0.0 or self.chimney_diameter_m <= 0.0:
            raise ValueError("Geometry dimensions must be > 0 m.")
        if self.chimney_diameter_m >= self.collector_diameter_m:
            raise ValueError("chimney_diameter_m must be smaller than collector_diameter_m.")
        if self.air_density_kg_m3 <= 0.0 or self.specific_heat_capacity_air_j_kgk <= 0.0:
            raise ValueError("air_density_kg_m3 and specific_heat_capacity_air_j_kgk must be > 0.")
        if not (0.0 < self.collector_heat_removal_factor <= 1.0):
            raise ValueError("collector_heat_removal_factor must be in (0, 1].")
        if not (0.0 <= self.transmittance_absorptance_product <= 1.0):
            raise ValueError("transmittance_absorptance_product must be in [0, 1].")
        if not (0.0 <= self.turbine_generator_efficiency <= 1.0):
            raise ValueError("turbine_generator_efficiency must be in [0, 1].")
        if self.overall_heat_loss_coefficient_w_m2k <= 0.0:
            raise ValueError("overall_heat_loss_coefficient_w_m2k must be > 0.")


@dataclass
class ManzanaresOutputs:
    model_id: str
    model_version: str
    collector_area_m2: float
    chimney_area_m2: float
    collector_efficiency: float | None
    chimney_efficiency: float | None
    overall_efficiency: float | None
    useful_heat_gain_w: float
    plate_temperature_k: float | None
    temperature_rise_k: float
    air_density_kg_m3: float | None
    air_velocity_m_s: float
    diagnostic_velocity_eq8_m_s: float | None
    mass_flow_rate_kg_s: float
    buoyancy_pressure_pa: float
    mechanical_power_w: float
    electrical_power_w: float
    convergence_status: str
    iteration_count: int
    final_residual: float
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# eq 14a
def calculate_collector_area(collector_diameter_m: float) -> float:
    if collector_diameter_m <= 0.0:
        raise ValueError("collector_diameter_m must be > 0")
    return (math.pi / 4.0) * (collector_diameter_m ** 2)


# eq 14b
def calculate_chimney_area(chimney_diameter_m: float) -> float:
    if chimney_diameter_m <= 0.0:
        raise ValueError("chimney_diameter_m must be > 0")
    return (math.pi / 4.0) * (chimney_diameter_m ** 2)


# eq 10
def calculate_chimney_efficiency(g_m_s2: float, h_ch_m: float, cp_j_kgk: float, t_ambient_k: float) -> float:
    return (g_m_s2 * h_ch_m) / (cp_j_kgk * t_ambient_k)


# eq 15
def calculate_chimney_velocity_eq15(g_m_s2: float, h_ch_m: float, delta_t_k: float, t_ambient_k: float) -> float:
    ratio = delta_t_k / t_ambient_k
    if ratio < 0.0:
        raise ValueError(f"Negative buoyancy ratio (delta_T={delta_t_k} K) cannot produce real sqrt.")
    return math.sqrt((2.0 / 3.0) * g_m_s2 * h_ch_m * ratio)


# eq 4
def calculate_mass_flow_rate(rho_air_kg_m3: float, v_ch_m_s: float, a_ch_m2: float) -> float:
    return rho_air_kg_m3 * v_ch_m_s * a_ch_m2


# eq 3
def calculate_heat_gain(m_dot_kg_s: float, cp_j_kgk: float, delta_t_k: float) -> float:
    return m_dot_kg_s * cp_j_kgk * delta_t_k


# eq 9
def calculate_mean_plate_temperature(
    t_inlet_k: float,
    q_dot_w: float,
    f_r: float,
    a_coll_m2: float,
    beta_w_m2k: float,
) -> float:
    return t_inlet_k + (q_dot_w / (f_r * a_coll_m2 * beta_w_m2k)) * (1.0 - f_r)


# eq 6
def calculate_hwb_heat_gain_eq6(
    a_coll_m2: float,
    gsr_w_m2: float,
    tau_alpha: float,
    beta_w_m2k: float,
    t_pm_k: float,
    t_ambient_k: float,
) -> float:
    return a_coll_m2 * (gsr_w_m2 * tau_alpha - beta_w_m2k * (t_pm_k - t_ambient_k))


# eq 2
def calculate_collector_efficiency(q_dot_w: float, a_coll_m2: float, gsr_w_m2: float) -> float:
    if gsr_w_m2 <= 0.0:
        raise ValueError("Cannot compute collector efficiency when GSR <= 0.")
    return q_dot_w / (a_coll_m2 * gsr_w_m2)


# eq 8, only for checking
def calculate_diagnostic_velocity_eq8(
    a_coll_m2: float,
    gsr_w_m2: float,
    tau_alpha: float,
    beta_w_m2k: float,
    t_pm_k: float,
    t_a_k: float,
    rho_air_kg_m3: float,
    a_ch_m2: float,
    cp_j_kgk: float,
    delta_t_k: float,
) -> float:
    denom = rho_air_kg_m3 * a_ch_m2 * cp_j_kgk * delta_t_k
    if denom <= 0.0:
        raise ValueError("Denominator in Eq. 8 (rho_air * A_ch * C_p * delta_T) must be > 0.")
    return (a_coll_m2 * (gsr_w_m2 * tau_alpha - beta_w_m2k * (t_pm_k - t_a_k))) / denom


# eq 11
def calculate_buoyancy_pressure(
    rho_air_kg_m3: float, g_m_s2: float, h_ch_m: float, delta_t_k: float, t_ambient_k: float
) -> float:
    return rho_air_kg_m3 * g_m_s2 * h_ch_m * (delta_t_k / t_ambient_k)


# eq 12
def calculate_mechanical_power(
    eta_coll: float, g_m_s2: float, cp_j_kgk: float, t_ambient_k: float, h_ch_m: float, a_coll_m2: float, gsr_w_m2: float
) -> float:
    return (2.0 / 3.0) * eta_coll * (g_m_s2 / (cp_j_kgk * t_ambient_k)) * h_ch_m * a_coll_m2 * gsr_w_m2


# eq 13
def calculate_electrical_power(eta_t: float, p_mech_w: float) -> float:
    return eta_t * p_mech_w


# solves the 15 equations until the temperature rise settles
class ManzanaresBasedAnalyticalModel:

    MODEL_ID = "manzanares_analytical_v1"
    MODEL_VERSION = "1.0.0"

    def solve(self, inputs: ManzanaresInputs) -> ManzanaresOutputs:
        inputs.validate()
        t_in = inputs.t_ambient_k if inputs.t_inlet_k is None else inputs.t_inlet_k
        a_coll = calculate_collector_area(inputs.collector_diameter_m)
        a_ch = calculate_chimney_area(inputs.chimney_diameter_m)
        eta_ch = calculate_chimney_efficiency(
            inputs.gravitational_acceleration_m_s2,
            inputs.chimney_height_m,
            inputs.specific_heat_capacity_air_j_kgk,
            inputs.t_ambient_k,
        )

        # no sun, no power
        if inputs.gsr_w_m2 == 0.0:
            return ManzanaresOutputs(
                model_id=self.MODEL_ID,
                model_version=self.MODEL_VERSION,
                collector_area_m2=a_coll,
                chimney_area_m2=a_ch,
                collector_efficiency=0.0,
                chimney_efficiency=eta_ch,
                overall_efficiency=0.0,
                useful_heat_gain_w=0.0,
                plate_temperature_k=t_in,
                temperature_rise_k=0.0,
                air_density_kg_m3=inputs.air_density_kg_m3,
                air_velocity_m_s=0.0,
                diagnostic_velocity_eq8_m_s=0.0,
                mass_flow_rate_kg_s=0.0,
                buoyancy_pressure_pa=0.0,
                mechanical_power_w=0.0,
                electrical_power_w=0.0,
                convergence_status="ZERO_IRRADIANCE_NIGHT",
                iteration_count=0,
                final_residual=0.0,
                warnings=["Zero solar radiation (GSR = 0 W/m^2); nighttime idle state."],
            )

        delta_t = inputs.initial_delta_t_k
        converged = False
        residual = float("inf")
        it = 0

        for it in range(1, inputs.max_iterations + 1):
            if delta_t <= 0.0:
                return ManzanaresOutputs(
                    model_id=self.MODEL_ID,
                    model_version=self.MODEL_VERSION,
                    collector_area_m2=a_coll,
                    chimney_area_m2=a_ch,
                    collector_efficiency=None,
                    chimney_efficiency=eta_ch,
                    overall_efficiency=None,
                    useful_heat_gain_w=0.0,
                    plate_temperature_k=None,
                    temperature_rise_k=delta_t,
                    air_density_kg_m3=inputs.air_density_kg_m3,
                    air_velocity_m_s=0.0,
                    diagnostic_velocity_eq8_m_s=None,
                    mass_flow_rate_kg_s=0.0,
                    buoyancy_pressure_pa=0.0,
                    mechanical_power_w=0.0,
                    electrical_power_w=0.0,
                    convergence_status="INVALID_NEGATIVE_HEAT_GAIN",
                    iteration_count=it,
                    final_residual=residual,
                    warnings=[f"Non-positive temperature rise ({delta_t:.4f} K) at iteration {it}."],
                )

            v_ch = calculate_chimney_velocity_eq15(
                inputs.gravitational_acceleration_m_s2, inputs.chimney_height_m, delta_t, inputs.t_ambient_k
            )
            m_dot = calculate_mass_flow_rate(inputs.air_density_kg_m3, v_ch, a_ch)
            q_dot = calculate_heat_gain(m_dot, inputs.specific_heat_capacity_air_j_kgk, delta_t)
            t_pm = calculate_mean_plate_temperature(
                t_in,
                q_dot,
                inputs.collector_heat_removal_factor,
                a_coll,
                inputs.overall_heat_loss_coefficient_w_m2k,
            )
            eb_q_dot = calculate_hwb_heat_gain_eq6(
                a_coll,
                inputs.gsr_w_m2,
                inputs.transmittance_absorptance_product,
                inputs.overall_heat_loss_coefficient_w_m2k,
                t_pm,
                inputs.t_ambient_k,
            )

            # dont clamp negative heat gain
            # if the first guess is too high, halve it once
            if eb_q_dot <= 0.0:
                if it <= 5 and delta_t > 0.5 and (inputs.gsr_w_m2 * inputs.transmittance_absorptance_product) > 0.0:
                    delta_t = 0.25 * delta_t
                    continue
                return ManzanaresOutputs(
                    model_id=self.MODEL_ID,
                    model_version=self.MODEL_VERSION,
                    collector_area_m2=a_coll,
                    chimney_area_m2=a_ch,
                    collector_efficiency=None,
                    chimney_efficiency=eta_ch,
                    overall_efficiency=None,
                    useful_heat_gain_w=eb_q_dot,
                    plate_temperature_k=t_pm,
                    temperature_rise_k=delta_t,
                    air_density_kg_m3=inputs.air_density_kg_m3,
                    air_velocity_m_s=0.0,
                    diagnostic_velocity_eq8_m_s=None,
                    mass_flow_rate_kg_s=0.0,
                    buoyancy_pressure_pa=0.0,
                    mechanical_power_w=0.0,
                    electrical_power_w=0.0,
                    convergence_status="INVALID_NEGATIVE_HEAT_GAIN",
                    iteration_count=it,
                    final_residual=abs(eb_q_dot),
                    warnings=[f"Negative or zero collector heat gain ({eb_q_dot:.2f} W) at GSR={inputs.gsr_w_m2} W/m^2."],
                )

            updated_delta_t = eb_q_dot / (m_dot * inputs.specific_heat_capacity_air_j_kgk)
            residual = abs(updated_delta_t - delta_t)
            if residual < inputs.convergence_tolerance:
                delta_t = updated_delta_t
                converged = True
                break
            delta_t = 0.5 * delta_t + 0.5 * updated_delta_t

        if not converged:
            return ManzanaresOutputs(
                model_id=self.MODEL_ID,
                model_version=self.MODEL_VERSION,
                collector_area_m2=a_coll,
                chimney_area_m2=a_ch,
                collector_efficiency=None,
                chimney_efficiency=eta_ch,
                overall_efficiency=None,
                useful_heat_gain_w=0.0,
                plate_temperature_k=None,
                temperature_rise_k=delta_t,
                air_density_kg_m3=inputs.air_density_kg_m3,
                air_velocity_m_s=0.0,
                diagnostic_velocity_eq8_m_s=None,
                mass_flow_rate_kg_s=0.0,
                buoyancy_pressure_pa=0.0,
                mechanical_power_w=0.0,
                electrical_power_w=0.0,
                convergence_status="NON_CONVERGED",
                iteration_count=it,
                final_residual=residual,
                warnings=[f"Solver did not converge within {inputs.max_iterations} iterations (residual={residual:.3e})."],
            )

        # final values
        v_ch = calculate_chimney_velocity_eq15(
            inputs.gravitational_acceleration_m_s2, inputs.chimney_height_m, delta_t, inputs.t_ambient_k
        )
        m_dot = calculate_mass_flow_rate(inputs.air_density_kg_m3, v_ch, a_ch)
        q_dot = calculate_heat_gain(m_dot, inputs.specific_heat_capacity_air_j_kgk, delta_t)
        t_pm = calculate_mean_plate_temperature(
            t_in, q_dot, inputs.collector_heat_removal_factor, a_coll, inputs.overall_heat_loss_coefficient_w_m2k
        )
        eta_coll = calculate_collector_efficiency(q_dot, a_coll, inputs.gsr_w_m2)
        v_ch_diag = calculate_diagnostic_velocity_eq8(
            a_coll,
            inputs.gsr_w_m2,
            inputs.transmittance_absorptance_product,
            inputs.overall_heat_loss_coefficient_w_m2k,
            t_pm,
            inputs.t_ambient_k,
            inputs.air_density_kg_m3,
            a_ch,
            inputs.specific_heat_capacity_air_j_kgk,
            delta_t,
        )
        eta_tot = eta_coll * eta_ch * inputs.turbine_generator_efficiency
        dp_buoy = calculate_buoyancy_pressure(
            inputs.air_density_kg_m3, inputs.gravitational_acceleration_m_s2, inputs.chimney_height_m, delta_t, inputs.t_ambient_k
        )
        p_mech = calculate_mechanical_power(
            eta_coll,
            inputs.gravitational_acceleration_m_s2,
            inputs.specific_heat_capacity_air_j_kgk,
            inputs.t_ambient_k,
            inputs.chimney_height_m,
            a_coll,
            inputs.gsr_w_m2,
        )
        p_elec = calculate_electrical_power(inputs.turbine_generator_efficiency, p_mech)

        return ManzanaresOutputs(
            model_id=self.MODEL_ID,
            model_version=self.MODEL_VERSION,
            collector_area_m2=a_coll,
            chimney_area_m2=a_ch,
            collector_efficiency=eta_coll,
            chimney_efficiency=eta_ch,
            overall_efficiency=eta_tot,
            useful_heat_gain_w=q_dot,
            plate_temperature_k=t_pm,
            temperature_rise_k=delta_t,
            air_density_kg_m3=inputs.air_density_kg_m3,
            air_velocity_m_s=v_ch,
            diagnostic_velocity_eq8_m_s=v_ch_diag,
            mass_flow_rate_kg_s=m_dot,
            buoyancy_pressure_pa=dp_buoy,
            mechanical_power_w=p_mech,
            electrical_power_w=p_elec,
            convergence_status="CONVERGED",
            iteration_count=it,
            final_residual=residual,
            warnings=[],
        )
