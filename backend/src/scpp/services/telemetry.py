# links the sensor server with the database and the live stream

from __future__ import annotations

import hmac
import queue
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from scpp.config import Settings
from scpp.domain.models import CommandStatus, UnauthorizedError, UnavailableError
from scpp.persistence import AuditRepository, CommandRepository, SQLiteDatabase, TelemetryRepository
from scpp.telemetry import TelemetryServer
from scpp.telemetry.protocol import MAX_ID_LENGTH, parse_command

MAX_REASON_LENGTH = 500


# sends readings to live viewers. a slow one loses old readings, never blocks
class ReadingBroker:

    def __init__(self, *, queue_size: int = 100, max_subscribers: int = 32) -> None:
        self.queue_size, self.max_subscribers = queue_size, max_subscribers
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()

    def publish(self, reading: dict[str, Any]) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            while True:
                try:
                    subscriber.put_nowait(reading)
                    break
                except queue.Full:
                    try:
                        subscriber.get_nowait()
                    except queue.Empty:
                        pass

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        with self._lock:
            if len(self._subscribers) >= self.max_subscribers:
                raise UnavailableError("Too many open telemetry streams")
            subscriber: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=self.queue_size)
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    @contextmanager
    def subscription(self) -> Iterator[queue.Queue[dict[str, Any]]]:
        subscriber = self.subscribe()
        try:
            yield subscriber
        finally:
            self.unsubscribe(subscriber)


class TelemetryService:
    def __init__(self, settings: Settings, database: SQLiteDatabase, *, ack_timeout: float = 3.0) -> None:
        self.readings = TelemetryRepository(database)
        self.commands = CommandRepository(database)
        self.audit = AuditRepository(database)
        self.broker = ReadingBroker()
        self.ack_timeout = ack_timeout
        self._token = settings.command_token
        self.server = TelemetryServer(
            settings.telemetry_host, settings.telemetry_port, max_sensors=settings.max_sensors,
            on_reading=self._store, on_ack=self._acknowledged, on_event=self._event,
        )

    def _store(self, reading: dict[str, Any], out_of_order: bool) -> None:
        self.broker.publish(self.readings.save_reading(reading, out_of_order=out_of_order))

    def _event(self, event_type: str, *, actor: str = "telemetry server", severity: str = "INFO",
               details: dict[str, Any] | None = None) -> None:
        self.audit.record(event_type, actor=actor, entity_type="sensor", severity=severity, details=details)

    def _acknowledged(self, command_id: str, sensor_id: str) -> None:
        self.commands.acknowledge(command_id, sensor_id)
        self.audit.record("control_command.acknowledged", actor=sensor_id, entity_type="control_command",
                          entity_id=command_id)

    # sends the brake and reports what realy happened
    def send_command(self, command: Any, *, target: Any = "ALL", reason: Any = None,
                     token: str | None = None) -> dict[str, Any]:
        if self._token is not None and not hmac.compare_digest((token or "").encode(), self._token.encode()):
            self.audit.record("control_command.rejected", actor="operator", severity="WARNING",
                              details={"reason": "missing or wrong token"})
            raise UnauthorizedError("A valid command token is required")
        try:
            parsed = parse_command(command)
            if not isinstance(target, str) or not target.strip() or len(target) > MAX_ID_LENGTH:
                raise ValueError("target must be 'ALL', a site ID or a sensor ID")
            if reason is not None and (not isinstance(reason, str) or len(reason) > MAX_REASON_LENGTH):
                raise ValueError(f"reason must be text of at most {MAX_REASON_LENGTH} characters")
        except ValueError as exc:
            self.audit.record("control_command.rejected", actor="operator", severity="WARNING",
                              details={"reason": str(exc)})
            raise

        command_id = str(uuid.uuid4())
        # save before sending, the ack can come very fast
        self.commands.record(command_id, command=parsed.value, target=target, reason=reason,
                             status=CommandStatus.FAILED.value, delivered_to=[], error="Not delivered")
        delivered = self.server.deliver(command_id, parsed, target, reason) if self.server.running else []
        if not delivered:
            error = f"No connected turbine_hub sensor matches target '{target}'"
            self.commands.set_delivery(command_id, delivered_to=[], error=error)
            self.audit.record("control_command.failed", actor="operator", entity_type="control_command",
                              entity_id=command_id, severity="WARNING", details={"error": error})
            raise UnavailableError(error)
        self.commands.set_delivery(command_id, delivered_to=delivered, error=None)
        self.audit.record("control_command.delivered", actor="operator", entity_type="control_command",
                          entity_id=command_id, details={"command": parsed.value, "delivered_to": delivered})
        self.server.wait_for_acks(command_id, self.ack_timeout)
        stored = self.commands.get(command_id)
        assert stored is not None
        return stored
