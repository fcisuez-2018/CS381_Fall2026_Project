# simulated sensor, sends readings and obeys the brake

from __future__ import annotations

import logging
import random
import socket
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from scpp.domain.models import Command, SensorStation
from scpp.telemetry.protocol import MAX_MESSAGE_BYTES, decode_message, encode_message

_LOG = logging.getLogger(__name__)
DEFAULT_SITE = "site-suez-001"
Conditions = Callable[[float], dict[str, float]]


# a clear calm day
def steady_conditions(_: float) -> dict[str, float]:
    return {
        "air_c": 34.0, "wind_ms": 5.2, "humidity_pct": 32.0, "irradiance": 900.0, "rise_k": 18.0,
        "pressure_pa": 120.0, "speed_ms": 7.9, "power_kw": 46.0, "rpm": 205.0,
    }


# reconnects if the server goes away
class SimulatedSensor(threading.Thread):

    def __init__(
        self, station: SensorStation | str, *, host: str = "127.0.0.1", port: int = 8765,
        site_id: str = DEFAULT_SITE, sensor_id: str | None = None, interval: float = 1.0,
        max_readings: int | None = None, reconnect_delay: float = 1.0, seed: int | None = None,
        conditions: Conditions = steady_conditions,
    ) -> None:
        self.station = SensorStation(station)
        self.sensor_id = sensor_id or f"sim-{site_id}-{self.station.value}"
        super().__init__(name=f"scpp-sensor-{self.sensor_id}", daemon=True)
        self.host, self.port, self.site_id = host, port, site_id
        self.interval, self.max_readings, self.reconnect_delay = interval, max_readings, reconnect_delay
        self.conditions = conditions
        self.brake_engaged = False
        self.turbine_rpm = conditions(time.time())["rpm"]
        self.sent = 0
        self._sequence = 0
        self._random = random.Random(seed)
        self._stop_event = threading.Event()
        self._socket: socket.socket | None = None
        self._send_lock = threading.Lock()

    def reading(self) -> dict[str, Any]:
        jitter = self._random.uniform
        now = self.conditions(time.time())
        self._sequence += 1
        message: dict[str, Any] = {
            "type": "telemetry", "sensor_id": self.sensor_id, "site_id": self.site_id,
            "station": self.station.value, "sequence": self._sequence,
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"), "simulated": True,
        }
        if self.station is SensorStation.COLLECTOR_PERIMETER:
            message |= {
                "temperature_c": round(now["air_c"] + jitter(-0.2, 0.2), 1),
                "wind_speed_ms": round(max(0.0, now["wind_ms"] + jitter(-0.8, 0.8)), 2),
                "relative_humidity_pct": round(now["humidity_pct"] + jitter(-2, 2), 1),
                "irradiance_w_m2": round(max(0.0, now["irradiance"] + jitter(-8, 8)), 1),
            }
        elif self.station is SensorStation.CHIMNEY_BASE:
            message |= {
                "temperature_c": round(now["air_c"] + now["rise_k"] + jitter(-0.3, 0.3), 1),
                "pressure_drop_pa": round(max(0.0, now["pressure_pa"] + jitter(-3, 3)), 1),
                "air_speed_ms": round(max(0.0, now["speed_ms"] + jitter(-0.08, 0.08)), 2),
            }
        else:
            if self.brake_engaged:
                self.turbine_rpm *= 0.4
                if self.turbine_rpm < 0.5:
                    self.turbine_rpm = 0.0
            else:
                self.turbine_rpm += 0.3 * (now["rpm"] + jitter(-2, 2) - self.turbine_rpm)
            share = min(1.0, self.turbine_rpm / now["rpm"]) if now["rpm"] > 0 else 0.0
            message |= {
                "turbine_rpm": round(max(0.0, self.turbine_rpm), 1), "brake_engaged": self.brake_engaged,
                "power_kw": round(now["power_kw"] * share, 2),
            }
        return message

    def run(self) -> None:
        while not self._stop_event.is_set() and not self._finished():
            try:
                with socket.create_connection((self.host, self.port), timeout=5.0) as connection:
                    # no timeout, replies can be rare
                    connection.settimeout(None)
                    self._socket = connection
                    listener = threading.Thread(target=self._listen, args=(connection,), daemon=True)
                    listener.start()
                    try:
                        self._stream(connection)
                    finally:
                        _close(connection)
                        listener.join(timeout=2)
            except OSError:
                _LOG.info("Sensor %s could not reach the server; retrying", self.sensor_id)
            self._socket = None
            if not self._finished():
                self._stop_event.wait(self.reconnect_delay)

    def stop(self) -> None:
        self._stop_event.set()
        if self._socket is not None:
            _close(self._socket)

    def _finished(self) -> bool:
        return self.max_readings is not None and self.sent >= self.max_readings

    def _send(self, connection: socket.socket, message: dict[str, Any]) -> None:
        with self._send_lock:
            connection.sendall(encode_message(message))

    def _stream(self, connection: socket.socket) -> None:
        while not self._stop_event.is_set() and not self._finished():
            self._send(connection, self.reading())
            self.sent += 1
            self._stop_event.wait(self.interval)

    def _listen(self, connection: socket.socket) -> None:
        try:
            with connection.makefile("rb") as stream:
                while line := stream.readline(MAX_MESSAGE_BYTES + 1):
                    message = decode_message(line)
                    if message.get("type") == "command":
                        self._obey(connection, message)
                    elif message.get("type") == "error":
                        _LOG.warning("Server refused a message: %s", message.get("message"))
        except (OSError, ValueError):
            pass
        finally:
            _close(connection)  # makes the sending side notice, so it reconnects

    def _obey(self, connection: socket.socket, message: dict[str, Any]) -> None:
        if self.station is not SensorStation.TURBINE_HUB:
            return
        try:
            self.brake_engaged = Command(message.get("command")) is Command.BRAKE
        except ValueError:
            return
        self._send(connection, {"type": "command_ack", "command_id": message["command_id"]})


def _close(connection: socket.socket) -> None:
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


# one sensor per station
def demo_sensors(
    host: str, port: int, *, interval: float = 1.0, site_id: str = DEFAULT_SITE,
    conditions: Conditions = steady_conditions,
) -> list[SimulatedSensor]:
    return [
        SimulatedSensor(station, host=host, port=port, site_id=site_id, interval=interval, conditions=conditions)
        for station in SensorStation
    ]
