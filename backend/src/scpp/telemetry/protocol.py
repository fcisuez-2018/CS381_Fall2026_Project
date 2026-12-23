# message format, one json object per line

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any

from scpp.domain.models import Command, SensorStation

MAX_MESSAGE_BYTES = 64 * 1024
MAX_ID_LENGTH = 100
MAX_SEQUENCE = 2**53
MEASUREMENTS = (
    "temperature_c", "pressure_drop_pa", "turbine_rpm", "wind_speed_ms", "relative_humidity_pct",
    "irradiance_w_m2", "air_speed_ms", "power_kw",
)
_NON_NEGATIVE = set(MEASUREMENTS) - {"temperature_c"}
_REQUIRED = ("sensor_id", "site_id", "station", "sequence", "timestamp")
_ALLOWED = {"type", *_REQUIRED, *MEASUREMENTS, "brake_engaged", "simulated"}


def encode_message(message: dict[str, Any]) -> bytes:
    return (json.dumps(message, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def decode_message(line: bytes) -> dict[str, Any]:
    if len(line) > MAX_MESSAGE_BYTES:
        raise ValueError("Message exceeds maximum size")
    try:
        value = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Message must be valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("Message must be a JSON object")
    return value


# raises ValueError with the reason
def validate_reading(message: dict[str, Any]) -> dict[str, Any]:
    missing = [name for name in _REQUIRED if name not in message]
    if missing:
        raise ValueError(f"Missing telemetry fields: {', '.join(missing)}")
    unknown = sorted(set(message) - _ALLOWED)
    if unknown:
        raise ValueError(f"Unknown telemetry fields: {', '.join(unknown)[:200]}")
    for name in ("sensor_id", "site_id"):
        value = message[name]
        if not isinstance(value, str) or not value.strip() or len(value) > MAX_ID_LENGTH:
            raise ValueError(f"{name} must be text of 1 to {MAX_ID_LENGTH} characters")
    if message["station"] not in list(SensorStation):
        raise ValueError(f"station must be one of: {', '.join(SensorStation)}")
    sequence = message["sequence"]
    if isinstance(sequence, bool) or not isinstance(sequence, int) or not 0 <= sequence <= MAX_SEQUENCE:
        raise ValueError("sequence must be a non-negative whole number")
    try:
        observed = datetime.fromisoformat(message["timestamp"])
    except (TypeError, ValueError):
        raise ValueError("timestamp must be ISO-8601 text") from None
    if observed.tzinfo is None:
        raise ValueError("timestamp must include a time zone")
    for name in MEASUREMENTS:
        value = message.get(name)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number or null")
        if name in _NON_NEGATIVE and value < 0:
            raise ValueError(f"{name} cannot be negative")
    if (message.get("relative_humidity_pct") or 0) > 100:
        raise ValueError("relative_humidity_pct must be between 0 and 100")
    for name in ("brake_engaged", "simulated"):
        if message.get(name) is not None and not isinstance(message[name], bool):
            raise ValueError(f"{name} must be true, false or null")
    return message


def parse_command(value: Any) -> Command:
    try:
        return Command(value)
    except ValueError:
        raise ValueError(f"command must be one of: {', '.join(Command)}") from None
