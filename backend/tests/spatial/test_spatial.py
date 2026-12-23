# distance, screening and score tests

import pandas as pd
import pytest

from scpp.domain.geography import GRID_LINES, PROTECTED_RESERVES, STUDY_REGIONS
from scpp.domain.models import GridDistanceSource
from scpp.spatial import ScreeningConfig, ScreeningEngine, distance_to_grid_km, haversine_km, score_sites

# near suez, no reserve, about 1 km from a power line
SUEZ = {"latitude": 29.97, "longitude": 32.55}


def frame(*rows):
    base = {**SUEZ, "slope_deg": 2.0, "is_protected": False, "land_cover_class": 60, "distance_to_hv_line_km": 5.0}
    return pd.DataFrame([{"site_id": f"s{i}", **base, **row} for i, row in enumerate(rows)])


def screen(*rows, **config):
    return ScreeningEngine(ScreeningConfig(**config)).evaluate(frame(*rows))


def test_all_four_rules_and_their_boundaries():
    result = screen(
        {"slope_deg": 8, "distance_to_hv_line_km": 15}, {"slope_deg": 8.1}, {"is_protected": True},
        {"distance_to_hv_line_km": 15.1}, {"land_cover_class": 50}, {"land_cover_class": 80},
        {"land_cover_class": 90}, {"distance_to_hv_line_km": 0},
    )
    assert result["eligibility_status"].tolist() == ["eligible"] + ["excluded"] * 6 + ["eligible"]
    assert result["exclusion_reasons"].tolist() == [
        (), ("slope_above_limit",), ("protected_reserve",), ("grid_distance_above_limit",),
        ("excluded_land_cover",), ("excluded_land_cover",), ("excluded_land_cover",), (),
    ]


def test_every_failed_rule_is_recorded():
    result = screen({"slope_deg": 20, "is_protected": True, "land_cover_class": 80, "distance_to_hv_line_km": 99})
    assert len(result["exclusion_reasons"].iloc[0]) == 4


def test_location_inside_a_reserve_circle_is_excluded_without_a_flag():
    ras_mohammed = PROTECTED_RESERVES[0]
    result = screen({"latitude": ras_mohammed["lat"], "longitude": ras_mohammed["lon"], "is_protected": None})
    assert result["exclusion_reasons"].iloc[0] == ("protected_reserve",)


@pytest.mark.parametrize("column", ["slope_deg", "is_protected", "land_cover_class", "distance_to_hv_line_km"])
def test_missing_input_gives_unknown_not_eligible(column):
    result = screen({column: None})
    assert result["eligibility_status"].iloc[0] == "unknown"
    assert result["missing_inputs"].iloc[0] == (column,)
    absent = ScreeningEngine().evaluate(frame({}).drop(columns=column))
    assert absent["missing_inputs"].iloc[0] == (column,)


def test_a_failed_rule_outranks_a_missing_input():
    result = screen({"slope_deg": 20, "is_protected": None})
    assert result["eligibility_status"].iloc[0] == "excluded"
    assert result["missing_inputs"].iloc[0] == ("is_protected",)


def test_unrecognised_land_cover_code_is_unknown():
    assert screen({"land_cover_class": 13})["eligibility_status"].iloc[0] == "unknown"


def test_invalid_boolean_fails():
    with pytest.raises(ValueError, match="invalid boolean"):
        screen({"is_protected": "maybe"})


def test_custom_thresholds():
    result = screen({"slope_deg": 6}, {"distance_to_hv_line_km": 12}, {}, max_slope_deg=5, max_grid_distance_km=10)
    assert result["eligibility_status"].tolist() == ["excluded", "excluded", "eligible"]


def test_both_grid_distances_and_the_conflict_flag_are_returned():
    row = {"distance_to_hv_line_km": 20.0}
    from_dataset = screen(row).iloc[0]
    computed = screen(row, grid_distance_source=GridDistanceSource.COMPUTED).iloc[0]
    for result in (from_dataset, computed):
        assert result["grid_distance_dataset_km"] == 20.0
        assert result["grid_distance_computed_km"] < 2
        assert bool(result["grid_rule_conflict"]) is True
    assert from_dataset["eligibility_status"] == "excluded"
    assert computed["eligibility_status"] == "eligible"
    assert pd.isna(screen({"distance_to_hv_line_km": None})["grid_rule_conflict"].iloc[0])


@pytest.mark.parametrize("lat,lon,expected", [
    (29.97, 32.55, 1), (30.75, 32.25, 3), (29.60, 32.35, 8), (29.90, 33.75, 21),
    (29.60, 32.70, 25), (29.05, 33.10, 44), (28.56, 33.95, 83), (28.24, 33.62, 131),
])
def test_grid_distances_of_the_eight_sites(lat, lon, expected):
    assert distance_to_grid_km(lat, lon)[0] == pytest.approx(expected, abs=1.0)


def test_distance_is_measured_to_the_line_not_its_end_points():
    middle = (30.28, 32.415)  # halfway between Suez and Ismailia
    nearest_point = min(haversine_km(*middle, *point) for line in GRID_LINES for point in line["points"])
    assert nearest_point > 30
    assert distance_to_grid_km(*middle)[0] < 0.5


def test_lines_are_not_joined_to_each_other():
    ends = [(line["points"][0], line["points"][-1]) for line in GRID_LINES]
    assert len(ends) == 4
    # no line between el arish and nuweiba
    assert distance_to_grid_km(30.4, 34.2)[0] > 60


def test_haversine_known_distance():
    assert haversine_km(0, 0, 0, 1) == pytest.approx(111.195, abs=0.01)


def test_empty_frame():
    assert len(ScreeningEngine().evaluate(frame({}).iloc[:0])) == 0


def test_study_regions():
    assert len(STUDY_REGIONS) == 25  # 24 areas and the full sector
    assert all(r["min_lat"] < r["max_lat"] and r["min_lon"] < r["max_lon"] for r in STUDY_REGIONS)


def test_suitability_score_lists_missing_layers():
    sites = [
        {"site_id": "good", "mean_power_kw": 100.0, "slope_deg": 0.0, "grid_distance_km": 0.0},
        {"site_id": "weaker", "mean_power_kw": 50.0, "slope_deg": 4.0, "grid_distance_km": None},
    ]
    good, weaker = score_sites(sites, ScreeningConfig())
    assert good["suitability_score"] == 1.0
    assert good["missing_criteria"] == ["road_accessibility"]
    assert weaker["missing_criteria"] == ["grid_proximity", "road_accessibility"]
    assert weaker["suitability_score"] == pytest.approx((0.45 * 0.5 + 0.25 * 0.5) / 0.70, abs=1e-4)
    assert score_sites([], ScreeningConfig()) == []
