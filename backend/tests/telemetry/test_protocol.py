# message format tests

import pytest

from scpp.telemetry.protocol import MAX_MESSAGE_BYTES, decode_message, encode_message, parse_command, validate_reading


def valid(**changes):
    return {"type": "telemetry", "sensor_id": "s1", "site_id": "site-a", "station": "collector_perimeter",
            "sequence": 1, "timestamp": "2026-12-09T10:00:00Z", "temperature_c": 32.5,
            "relative_humidity_pct": 45, **changes}


def test_json_lines_round_trip():
    assert decode_message(encode_message(valid())) == valid()
    assert encode_message(valid()).count(b"\n") == 1


def test_only_identity_sequence_and_time_are_required():
    minimal = {k: valid()[k] for k in ("sensor_id", "site_id", "station", "sequence", "timestamp")}
    assert validate_reading(minimal) == minimal
    for name in minimal:
        with pytest.raises(ValueError, match=name):
            validate_reading({k: v for k, v in minimal.items() if k != name})


@pytest.mark.parametrize("changes,match", [
    ({"station": "unknown"}, "station"), ({"station": ["x"]}, "station"),
    ({"relative_humidity_pct": 101}, "between 0 and 100"), ({"wind_speed_ms": -0.1}, "wind_speed_ms"),
    ({"turbine_rpm": True}, "turbine_rpm"), ({"temperature_c": float("nan")}, "temperature_c"),
    ({"sequence": -1}, "sequence"), ({"sequence": 1.5}, "sequence"), ({"sequence": 10**30}, "sequence"),
    ({"timestamp": "yesterday"}, "timestamp"), ({"timestamp": "2026-12-09T10:00:00"}, "time zone"),
    ({"sensor_id": " "}, "sensor_id"), ({"site_id": "x" * 101}, "site_id"), ({"extra": 1}, "Unknown"),
    ({"brake_engaged": 1}, "brake_engaged"),
])
def test_invalid_readings_are_rejected(changes, match):
    with pytest.raises(ValueError, match=match):
        validate_reading(valid(**changes))


@pytest.mark.parametrize("raw", [b"[]", b"{", b"\xff", b"[" * 100_00])
def test_bad_json_is_rejected(raw):
    with pytest.raises(ValueError):
        decode_message(raw)


def test_oversized_message_is_rejected():
    with pytest.raises(ValueError, match="maximum size"):
        decode_message(b" " * (MAX_MESSAGE_BYTES + 1))


@pytest.mark.parametrize("value", ["NONSENSE", None, "", 3, ["brake"]])
def test_only_two_commands_exist(value):
    assert parse_command("brake") == "brake"
    assert parse_command("release_brake") == "release_brake"
    with pytest.raises(ValueError, match="command must be"):
        parse_command(value)
