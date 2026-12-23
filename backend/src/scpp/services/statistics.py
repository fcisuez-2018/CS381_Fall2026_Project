# color breaks and line fit

from __future__ import annotations

from typing import Any

import numpy as np


# 7 edges for 8 colors, 2nd to 98th percentile
def color_breaks(values: np.ndarray, digits: int) -> list[float]:
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values) or values.min() == values.max():
        return []
    low, high = np.percentile(values, [2, 98])
    if low == high:
        low, high = values.min(), values.max()
    edges = np.linspace(low, high, 9)[1:-1]
    while digits < 12 and len(set(np.round(edges, digits))) < len(edges):
        digits += 1
    return [round(float(edge), digits) for edge in edges]


# least squares
def linear_fit(x: np.ndarray, y: np.ndarray) -> dict[str, Any] | None:
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if len(x) < 2 or x.min() == x.max():
        return None
    dx, dy = x - x.mean(), y - y.mean()
    slope = float(dx @ dy / (dx @ dx))
    total = float(dy @ dy)
    left = dy - slope * dx
    return {
        "slope": slope, "intercept": float(y.mean() - slope * x.mean()),
        "r2": 1 - float(left @ left) / total if total > 0 else 1.0, "n": len(x),
    }
