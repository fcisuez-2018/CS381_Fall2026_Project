# helpers to read and check request input

from __future__ import annotations

import math
from typing import Any

from flask import request
from werkzeug.exceptions import BadRequest

MAX_LIMIT = 1_000


# needs a json content type, so other sites cant post here with a form
def json_body() -> dict[str, Any]:
    try:
        body = request.get_json()
    except BadRequest:
        raise ValueError("The request body is not valid JSON") from None
    if not isinstance(body, dict):
        raise ValueError("The request body must be a JSON object")
    return body


def number_arg(name: str) -> float | None:
    raw = request.args.get(name)
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f"{name} must be a number")
    return value


def int_arg(name: str, default: int, *, low: int = 1, high: int = MAX_LIMIT) -> int:
    raw = request.args.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = low - 1
    if not low <= value <= high:
        raise ValueError(f"{name} must be a whole number between {low} and {high}")
    return value
