# row validation tests

import pandas as pd
import pytest

from scpp.domain.datasets import DATASETS
from scpp.domain.validation import missing_bands, validate_environmental_frame


def test_sample_csv_matches_canonical_contract(sample_csv) -> None:
    assert validate_environmental_frame(pd.read_csv(sample_csv)) == []


def test_environmental_validation_reports_invalid_ranges(sample_csv) -> None:
    frame = pd.read_csv(sample_csv)
    frame.loc[0, "RH"] = 120
    frame.loc[1, "latitude"] = 95
    errors = validate_environmental_frame(frame)
    assert any("RH" in error for error in errors)
    assert any("latitude" in error for error in errors)


def test_masks_can_be_required_for_eligibility(sample_csv) -> None:
    frame = pd.read_csv(sample_csv).drop(columns=["is_protected", "distance_to_hv_line_km"])
    errors = validate_environmental_frame(frame, require_eligibility_masks=True)
    assert any("Missing eligibility fields" in error for error in errors)


def test_empty_screening_values_are_allowed_but_text_is_not(sample_csv) -> None:
    frame = pd.read_csv(sample_csv)
    frame["slope_deg"] = None
    assert validate_environmental_frame(frame) == []
    frame["slope_deg"] = "steep"
    assert any("slope_deg" in error for error in validate_environmental_frame(frame))


def test_missing_bands_catches_absent_and_empty_columns() -> None:
    frame = pd.DataFrame({"timestamp": ["2026-06-01"], "Optical_Depth_055": [None], "Column_WV": [1.2]})
    assert missing_bands(frame, ["Optical_Depth_047", "Optical_Depth_055", "Column_WV"]) == [
        "Optical_Depth_047", "Optical_Depth_055",
    ]


@pytest.mark.parametrize("dataset", DATASETS, ids=lambda d: d.dataset_id)
def test_registered_datasets_exist_with_the_stated_rows(dataset, data_dir) -> None:
    frame = pd.read_csv(data_dir / dataset.relative_path)
    assert len(frame) == dataset.rows
    assert dataset.limitations
    if dataset.runnable:
        assert not set(dataset.absent_columns) & set(frame.columns)
        assert validate_environmental_frame(frame, absent=dataset.absent_columns) == []
