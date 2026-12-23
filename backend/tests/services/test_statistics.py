# breaks and fit tests

import numpy as np
import pytest

from scpp.services.explore import pairs, power_class
from scpp.services.statistics import color_breaks, linear_fit


def test_known_regression():
    fit = linear_fit(np.array([1, 2, 3, 4, 5]), np.array([2, 4, 5, 4, 5]))
    assert fit == pytest.approx({"slope": 0.6, "intercept": 2.2, "r2": 0.6, "n": 5})


def test_no_line_through_one_place():
    assert linear_fit(np.array([]), np.array([])) is None
    assert linear_fit(np.array([3, 3]), np.array([1, 2])) is None


def test_large_sets_are_sampled_but_fitted_whole():
    x = np.arange(5_000.0)
    result = pairs([{"id": str(v), "x": v, "y": 2 * v + 1} for v in x])
    assert result["sampled"] and result["total"] == 5_000 and len(result["points"]) == 2_000
    assert result["fit"]["n"] == 5_000 and result["fit"]["slope"] == pytest.approx(2)


def test_breaks_are_equal_classes_and_ignore_gaps():
    edges = color_breaks(np.append(np.linspace(0, 100, 1001), np.nan), 1)
    assert edges == [14.0, 26.0, 38.0, 50.0, 62.0, 74.0, 86.0]
    assert color_breaks(np.array([4.0, 4.0, np.nan]), 1) == []
    assert color_breaks(np.array([]), 1) == []


def test_close_breaks_stay_different():
    assert len(set(color_breaks(np.linspace(12.0, 12.01, 50), 1))) == 7


@pytest.mark.parametrize(("value", "expected"), [(0, 1), (1, 2), (6.5, 7), (7, 7), (7.1, 8)])
def test_power_class_on_the_edges(value, expected):
    assert power_class(value, [1, 2, 3, 4, 5, 6, 7]) == expected
