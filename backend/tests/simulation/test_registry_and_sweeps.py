# model list and sweep tests

import pickle

import pandas as pd
import pytest

from scpp.simulation import MODELS, Geometry, evaluate_chunk, get_model, run_sweep

WEATHER = {"G_irrad": 1000.0, "T_air_c": 20.0, "AOD": 0.2, "u10": 3.0, "v10": 1.0, "z0": 0.03,
           "theta_deg": 10.0, "RH": 40.0}


def solve(model_id, parameter_set, geometry=None, **weather):
    config = get_model(model_id).make_config(parameter_set, Geometry.from_dict(geometry))
    return evaluate_chunk(pd.DataFrame([{**WEATHER, **weather}]), model_id, config).iloc[0]


def test_reference_powers():
    assert solve("manzanares", "manzanares_validation")["net_scpp_output_kw"] == pytest.approx(54.16, abs=0.005)
    assert solve("manzanares", "baseline", T_air_c=26.85)["net_scpp_output_kw"] == pytest.approx(104.69, abs=0.01)


def test_collector_diameter_only_affects_manzanares():
    big, small = {"collector_diameter_m": 300}, {"collector_diameter_m": 150}
    assert solve("manzanares", "baseline", big)["net_scpp_output_kw"] > (
        2 * solve("manzanares", "baseline", small)["net_scpp_output_kw"]
    )
    assert solve("appendix", "brief", big)["net_scpp_output_kw"] == (
        solve("appendix", "brief", small)["net_scpp_output_kw"]
    )


# change each input a bit and see if the result moves
@pytest.mark.parametrize("model_id", list(MODELS))
def test_metadata_lists_exactly_the_inputs_that_matter(model_id):
    model = MODELS[model_id]
    meta, first = model.metadata(), model.parameter_sets[0]
    reference = solve(model_id, first, AOD=0.3)["net_scpp_output_kw"]
    affected = {
        name for name, value in WEATHER.items()
        if solve(model_id, first, **{"AOD": 0.3, name: value * 1.1 + 0.01})["net_scpp_output_kw"]
        != pytest.approx(reference, rel=1e-9)
    }
    for name, value in {"collector_diameter_m": 200, "chimney_height_m": 150, "chimney_diameter_m": 8}.items():
        if solve(model_id, first, {name: value}, AOD=0.3)["net_scpp_output_kw"] != pytest.approx(reference, rel=1e-9):
            affected.add(name)
    listed = set(meta["inputs"]["weather"]) | set(meta["inputs"]["geometry"])
    # a wider chimney changes the airflow but not the power in this model
    if model_id == "manzanares":
        listed.remove("chimney_diameter_m")
        assert solve(model_id, first, {"chimney_diameter_m": 8})["air_velocity_m_s"] != pytest.approx(
            solve(model_id, first)["air_velocity_m_s"]
        )
    assert affected == listed
    assert not set(meta["inputs"]["ignored"]) & affected


def test_configs_are_frozen_and_picklable():
    for model in MODELS.values():
        config = model.make_config(model.parameter_sets[0], Geometry())
        assert pickle.loads(pickle.dumps(config)) == config
        with pytest.raises(AttributeError):
            config.chimney_height_m = 1


@pytest.mark.parametrize("geometry", [
    {"chimney_height_m": 1000}, {"chimney_height_m": "tall"}, {"chimney_height_m": True}, {"roof": 3},
    {"collector_diameter_m": float("nan")},
])
def test_bad_geometry_is_rejected(geometry):
    with pytest.raises(ValueError):
        Geometry.from_dict(geometry)


def test_unknown_parameter_set_is_rejected():
    with pytest.raises(ValueError, match="parameter set"):
        get_model("appendix").make_config("baseline", Geometry())


def test_night_is_valid_zero_but_failed_solve_has_no_power(monkeypatch):
    night = solve("manzanares", "baseline", G_irrad=0.0)
    assert (night["net_scpp_output_kw"], night["model_status"]) == (0.0, "ZERO_IRRADIANCE_NIGHT")

    from scpp.simulation.manzanares import ManzanaresInputs
    original = ManzanaresInputs.from_parameter_set.__func__

    def one_iteration(cls, *args, **kwargs):
        inputs = original(cls, *args, **kwargs)
        inputs.max_iterations = 1
        return inputs

    monkeypatch.setattr(ManzanaresInputs, "from_parameter_set", classmethod(one_iteration))
    failed = solve("manzanares", "baseline")
    assert failed["model_status"] == "NON_CONVERGED"
    assert pd.isna(failed["net_scpp_output_kw"])


def test_sweep_honours_geometry_and_reports_fixed_values():
    result = run_sweep("gsr_w_m2", [500, 1000], geometry=Geometry(chimney_height_m=300))
    assert result["fixed_parameters"]["chimney_height_m"] == 300
    assert "gsr_w_m2" not in result["fixed_parameters"]
    low, high = (point["electrical_power_kw"] for point in result["points"])
    assert high > low


@pytest.mark.parametrize("kwargs", [
    {"varied_parameter": "colour"}, {"varied_parameter": "gsr_w_m2", "values": []},
    {"varied_parameter": "gsr_w_m2", "values": ["x"]}, {"varied_parameter": "gsr_w_m2", "values": [-5]},
    {"varied_parameter": "gsr_w_m2", "parameter_set": "nope"},
])
def test_bad_sweeps_are_rejected(kwargs):
    with pytest.raises(ValueError):
        run_sweep(**kwargs)
