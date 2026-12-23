# tcp server for the sensors, one thread for each

from __future__ import annotations

import logging
import os
import socketserver
import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from scpp.domain.models import Command, SensorStation
from scpp.telemetry.protocol import MAX_MESSAGE_BYTES, decode_message, encode_message, validate_reading

_LOG = logging.getLogger(__name__)
_REMEMBERED_SEQUENCES = 1_000
_REMEMBERED_COMMANDS = 256

ReadingHandler = Callable[[dict[str, Any], bool], None]  # (reading, out_of_order)
AckHandler = Callable[[str, str], None]  # (command_id, sensor_id)
EventHandler = Callable[..., None]  # (event_type, actor=, severity=, details=)


# who got the command and who confirmed
class _PendingCommand:

    def __init__(self) -> None:
        self.delivered: set[str] = set()
        self.acknowledged: set[str] = set()
        self.condition = threading.Condition()


# one sensor, one thread
class SensorConnection(socketserver.StreamRequestHandler):

    server: _TCPServer

    def setup(self) -> None:
        self.timeout = self.server.owner.idle_timeout
        super().setup()
        # acks and commands come from different threads, the lock keeps them apart
        self._send_lock = threading.Lock()
        self._seen: OrderedDict[tuple[str, int], None] = OrderedDict()
        self._highest: dict[str, int] = {}
        self.sensor_id: str | None = None
        self.site_id: str | None = None
        self.station: str | None = None

    def send(self, message: dict[str, Any]) -> bool:
        try:
            with self._send_lock:
                self.connection.sendall(encode_message(message))
            return True
        except OSError:
            return False

    def handle(self) -> None:
        owner = self.server.owner
        owner.register(self)
        try:
            while line := self.rfile.readline(MAX_MESSAGE_BYTES + 1):
                if not line.endswith(b"\n"):
                    if len(line) > MAX_MESSAGE_BYTES:
                        self._reject("message_too_large", "Message exceeds maximum size")
                    return  # oversized, or cut off by a disconnect
                try:
                    self._handle_message(decode_message(line))
                except ValueError as exc:
                    self._reject("invalid_message", str(exc))
        except OSError:
            pass  # timeout or abrupt disconnect; unregistering below is all that is needed
        except Exception:
            _LOG.exception("Sensor connection failed", extra={"event": "sensor_connection_failed"})
        finally:
            owner.unregister(self)

    def _reject(self, code: str, message: str) -> None:
        self.server.owner.on_event(
            "telemetry.rejected", actor=self.sensor_id or "unknown sensor", severity="WARNING",
            details={"code": code, "message": message},
        )
        self.send({"type": "error", "code": code, "message": message})

    def _handle_message(self, message: dict[str, Any]) -> None:
        kind = message.get("type")
        if kind == "telemetry":
            self._handle_reading(validate_reading(message))
        elif kind == "command_ack":
            command_id = message.get("command_id")
            if self.sensor_id is None or not isinstance(command_id, str):
                raise ValueError("command_ack needs a command_id and a previous reading")
            self.server.owner.acknowledge(command_id, self.sensor_id)
        else:
            raise ValueError("type must be 'telemetry' or 'command_ack'")

    def _handle_reading(self, reading: dict[str, Any]) -> None:
        sensor_id, sequence = reading["sensor_id"], reading["sequence"]
        if self.sensor_id is None:
            self.sensor_id, self.site_id, self.station = sensor_id, reading["site_id"], reading["station"]
            self.server.owner.on_event(
                "sensor.connected", actor=sensor_id, details={"site_id": self.site_id, "station": self.station}
            )
        elif (sensor_id, reading["site_id"], reading["station"]) != (self.sensor_id, self.site_id, self.station):
            raise ValueError("A connection must keep the same sensor_id, site_id and station")

        key = (sensor_id, sequence)
        if key in self._seen:
            self.send({"type": "telemetry_ack", "sequence": sequence, "status": "duplicate"})
            return
        self._seen[key] = None
        if len(self._seen) > _REMEMBERED_SEQUENCES:
            self._seen.popitem(last=False)
        out_of_order = sequence < self._highest.get(sensor_id, -1)
        self._highest[sensor_id] = max(sequence, self._highest.get(sensor_id, -1))
        self.server.owner.on_reading(reading, out_of_order)
        self.send({
            "type": "telemetry_ack", "sequence": sequence,
            "status": "stored_out_of_order" if out_of_order else "stored",
        })


class _TCPServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    request_queue_size = 32
    # on windows this would let another program take the port
    allow_reuse_address = os.name != "nt"

    def __init__(self, address: tuple[str, int], owner: TelemetryServer) -> None:
        self.owner = owner
        self._slots = threading.Semaphore(owner.max_sensors)
        super().__init__(address, SensorConnection)

    def process_request(self, request, client_address) -> None:
        # refuse, dont wait, or the server cant shut down
        if not self._slots.acquire(blocking=False):
            self.owner.on_event(
                "sensor.refused", severity="WARNING", details={"reason": "too many connected sensors"}
            )
            try:
                request.settimeout(1.0)
                request.sendall(encode_message(
                    {"type": "error", "code": "server_full", "message": "Too many connected sensors"}
                ))
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address) -> None:
        _LOG.debug("Sensor connection ended with an error", exc_info=True)


class TelemetryServer:
    def __init__(
        self, host: str = "127.0.0.1", port: int = 8765, *, max_sensors: int = 32, idle_timeout: float = 30.0,
        on_reading: ReadingHandler = lambda reading, out_of_order: None,
        on_ack: AckHandler = lambda command_id, sensor_id: None,
        on_event: EventHandler = lambda event_type, **details: None,
    ) -> None:
        if max_sensors < 1:
            raise ValueError("max_sensors must be positive")
        self.host, self.port = host, port
        self.max_sensors, self.idle_timeout = max_sensors, idle_timeout
        self.on_reading, self.on_ack, self.on_event = on_reading, on_ack, on_event
        self._lock = threading.Lock()
        self._connections: set[SensorConnection] = set()
        self._commands: OrderedDict[str, _PendingCommand] = OrderedDict()
        self._server: _TCPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    def start(self) -> tuple[str, int]:
        self._server = _TCPServer((self.host, self.port), self)
        self.host, self.port = self._server.server_address[:2]
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.1}, name="scpp-telemetry", daemon=True
        )
        self._thread.start()
        return self.host, self.port

    def stop(self) -> None:
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        with self._lock:
            connections = list(self._connections)
        for connection in connections:
            self._server.shutdown_request(connection.request)
        self._thread.join(timeout=2)
        self._server = self._thread = None

    def register(self, connection: SensorConnection) -> None:
        with self._lock:
            self._connections.add(connection)

    def unregister(self, connection: SensorConnection) -> None:
        with self._lock:
            self._connections.discard(connection)
        if connection.sensor_id is not None:
            self.on_event("sensor.disconnected", actor=connection.sensor_id)

    def sensors(self) -> list[dict[str, str]]:
        with self._lock:
            known = [c for c in self._connections if c.sensor_id is not None]
        return sorted(
            ({"sensor_id": c.sensor_id, "site_id": c.site_id, "station": c.station} for c in known),
            key=lambda item: item["sensor_id"],
        )

    # only turbine sensors have a brake
    def deliver(self, command_id: str, command: Command, target: str = "ALL", reason: str | None = None) -> list[str]:
        with self._lock:
            matches = [
                c for c in self._connections
                if c.station == SensorStation.TURBINE_HUB and target in ("ALL", c.site_id, c.sensor_id)
            ]
            pending = self._commands[command_id] = _PendingCommand()
            while len(self._commands) > _REMEMBERED_COMMANDS:
                self._commands.popitem(last=False)
        message = {"type": "command", "command_id": command_id, "command": command.value, "reason": reason}
        for connection in matches:
            # add first, the reply can be faster than send()
            with pending.condition:
                pending.delivered.add(connection.sensor_id)
            if not connection.send(message):
                with pending.condition:
                    pending.delivered.discard(connection.sensor_id)
        with pending.condition:
            return sorted(pending.delivered)

    def acknowledge(self, command_id: str, sensor_id: str) -> None:
        with self._lock:
            pending = self._commands.get(command_id)
        if pending is None:
            raise ValueError("command_ack refers to an unknown command")
        with pending.condition:
            if sensor_id not in pending.delivered:
                raise ValueError("command_ack from a sensor that did not receive the command")
        # save before waking the waiter
        self.on_ack(command_id, sensor_id)
        with pending.condition:
            pending.acknowledged.add(sensor_id)
            pending.condition.notify_all()

    # waits until all confirm or time runs out
    def wait_for_acks(self, command_id: str, timeout: float) -> list[str]:
        with self._lock:
            pending = self._commands[command_id]
        with pending.condition:
            pending.condition.wait_for(lambda: pending.acknowledged >= pending.delivered, timeout)
            return sorted(pending.acknowledged)
