# manzanares model tests

import math
import unittest

from scpp.simulation import SWEEP_PARAMETERS, run_sweep
from scpp.simulation.manzanares import (
    BASELINE_PARAMETERS,
    MANZANARES_VALIDATION_PARAMETERS,
    ManzanaresBasedAnalyticalModel,
    ManzanaresInputs,
    calculate_chimney_area,
    calculate_collector_area,
    calculate_collector_efficiency,
    calculate_diagnostic_velocity_eq8,
    calculate_heat_gain,
)


class TestManzanaresAnalyticalModel(unittest.TestCase):

    def test_geometry_areas(self):
        self.assertAlmostEqual(calculate_collector_area(244.0), math.pi * (244.0 ** 2) / 4.0, places=4)
        self.assertAlmostEqual(calculate_chimney_area(10.16), math.pi * (10.16 ** 2) / 4.0, places=4)

    def test_verified_equations_3_6_8(self):
        a_coll = calculate_collector_area(244.0)
        a_ch = calculate_chimney_area(10.16)
        q_dot = calculate_heat_gain(m_dot_kg_s=500.0, cp_j_kgk=1005.0, delta_t_k=15.0)
        self.assertAlmostEqual(q_dot, 500.0 * 1005.0 * 15.0, places=2)

        eta = calculate_collector_efficiency(q_dot, a_coll, 800.0)
        self.assertGreater(eta, 0.0)

        v_ch_diag = calculate_diagnostic_velocity_eq8(
            a_coll_m2=a_coll,
            gsr_w_m2=800.0,
            tau_alpha=0.78,
            beta_w_m2k=5.5,
            t_pm_k=320.0,
            t_a_k=300.0,
            rho_air_kg_m3=1.177,
            a_ch_m2=a_ch,
            cp_j_kgk=1005.0,
            delta_t_k=15.0,
        )
        self.assertGreater(v_ch_diag, 0.0)

    def test_si_unit_validation_rejects_celsius_and_negative_gsr(self):
        with self.assertRaises(ValueError):
            ManzanaresInputs(gsr_w_m2=800.0, t_ambient_k=30.0).validate()
        with self.assertRaises(ValueError):
            ManzanaresInputs(gsr_w_m2=-10.0, t_ambient_k=300.0).validate()

    def test_zero_irradiance_night_state(self):
        model = ManzanaresBasedAnalyticalModel()
        out = model.solve(ManzanaresInputs.from_parameter_set(BASELINE_PARAMETERS, gsr_w_m2=0.0))
        self.assertEqual(out.convergence_status, "ZERO_IRRADIANCE_NIGHT")
        self.assertEqual(out.electrical_power_w, 0.0)
        self.assertEqual(out.useful_heat_gain_w, 0.0)

    def test_negative_heat_gain_not_clamped_and_non_convergence(self):
        model = ManzanaresBasedAnalyticalModel()
        # inlet too hot, so heat gain is negative
        inp = ManzanaresInputs.from_parameter_set(BASELINE_PARAMETERS, gsr_w_m2=50.0, t_ambient_k=300.0)
        inp.t_inlet_k = 320.0
        out_neg = model.solve(inp)
        self.assertEqual(out_neg.convergence_status, "INVALID_NEGATIVE_HEAT_GAIN")
        self.assertEqual(out_neg.electrical_power_w, 0.0)

        # not enough iterations
        inp_nc = ManzanaresInputs.from_parameter_set(BASELINE_PARAMETERS, gsr_w_m2=800.0)
        inp_nc.max_iterations = 1
        inp_nc.convergence_tolerance = 1e-12
        out_nc = model.solve(inp_nc)
        self.assertEqual(out_nc.convergence_status, "NON_CONVERGED")

    # numbers from the matlab reference
    def test_manzanares_matlab_reference_reproduction(self):
        expected_kw = {
            200: 10.83,
            400: 21.66,
            600: 32.50,
            800: 43.33,
            850: 46.04,
            1000: 54.16,
        }
        model = ManzanaresBasedAnalyticalModel()
        for gsr, exp_kw in expected_kw.items():
            inp = ManzanaresInputs.from_parameter_set(MANZANARES_VALIDATION_PARAMETERS, gsr_w_m2=float(gsr))
            out = model.solve(inp)
            self.assertEqual(out.convergence_status, "CONVERGED")
            actual_kw = out.electrical_power_w / 1000.0
            self.assertAlmostEqual(actual_kw, exp_kw, delta=0.02, msg=f"Mismatch at GSR={gsr} W/m^2")

    def test_parametric_analysis_all_five_parameters(self):
        for param in ("gsr_w_m2", "collector_diameter_m", "chimney_height_m", "chimney_diameter_m", "t_ambient_k"):
            res = run_sweep(param, values=SWEEP_PARAMETERS[param]["values"][:4], parameter_set="baseline")
            self.assertEqual(res["varied_parameter"], param)
            self.assertEqual(len(res["points"]), 4)
            self.assertTrue(all(p["status"] == "CONVERGED" for p in res["points"]))
