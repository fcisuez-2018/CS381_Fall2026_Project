# sensor server tests

import dataclasses
import socket
import struct
import threading
import time

import pytest

from scpp.domain.models import UnauthorizedError, UnavailableError
from scpp.services.telemetry import ReadingBroker, TelemetryService
from scpp.telemetry import SimulatedSensor, TelemetryServer
from scpp.telemetry.protocol import MAX_MESSAGE_BYTES, decode_message, encode_message


def wait_until(condition, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def service(settings, database):
    telemetry = TelemetryService(settings, database, ack_timeout=0.5)
    telemetry.server.start()
    yield telemetry
    telemetry.server.stop()


# plain socket
class RawSensor:

    def __init__(self, service, sensor_id="raw", station="turbine_hub"):
        self.base = {"type": "telemetry", "sensor_id": sensor_id, "site_id": "site-a", "station": station,
                     "timestamp": "2026-12-09T10:00:00Z"}
        self.socket = socket.create_connection((service.server.host, service.server.port), timeout=3)
        self.stream = self.socket.makefile("rb")

    def send(self, sequence, **fields):
        self.socket.sendall(encode_message({**self.base, "sequence": sequence, **fields}))
        return self.receive()

    def receive(self):
        line = self.stream.readline()
        return decode_message(line) if line else None

    def close(self):
        self.stream.close()
        self.socket.close()


def test_one_connection_carries_many_readings(service):
    sensor = RawSensor(service, station="chimney_base")
    assert [sensor.send(n, temperature_c=30.0 + n)["status"] for n in range(1, 4)] == ["stored"] * 3
    stored = service.readings.recent(10)
    assert [row["temperature_c"] for row in stored] == [33.0, 32.0, 31.0]
    sensor.close()


def test_duplicates_are_dropped_and_late_readings_are_flagged(service):
    sensor = RawSensor(service)
    statuses = [sensor.send(n)["status"] for n in (1, 5, 5, 3, 3, 6)]
    assert statuses == ["stored", "stored", "duplicate", "stored_out_of_order", "duplicate", "stored"]
    assert [(r["sequence"], r["out_of_order"]) for r in reversed(service.readings.recent())] == [
        (1, False), (5, False), (3, True), (6, False)]
    sensor.close()


def test_bad_messages_get_an_error_and_the_connection_survives(service):
    sensor = RawSensor(service)
    sensor.socket.sendall(b"not json\n")
    assert sensor.receive()["code"] == "invalid_message"
    assert sensor.send(1, turbine_rpm=-5)["type"] == "error"
    sensor.socket.sendall(encode_message({"type": "command", "command": "brake"}))
    assert sensor.receive()["type"] == "error"  # sensors cannot issue commands
    assert sensor.send(1)["status"] == "stored"
    assert sensor.send(2, sensor_id="someone-else")["type"] == "error"
    sensor.close()


def test_oversized_message_closes_the_connection(service):
    sensor = RawSensor(service)
    sensor.socket.sendall(b"x" * (MAX_MESSAGE_BYTES + 1))
    assert sensor.receive()["code"] == "message_too_large"
    assert sensor.receive() is None
    sensor.close()


def test_brake_reaches_the_sensor_and_changes_its_rpm(service):
    sensor = SimulatedSensor("turbine_hub", host=service.server.host, port=service.server.port, interval=0.02)
    sensor.start()
    assert wait_until(lambda: len(service.readings.recent()) > 5)
    before = service.readings.recent(1)[0]["turbine_rpm"]
    result = service.send_command("brake", reason="sandstorm")
    assert (result["status"], result["delivered_to"], result["acknowledged_by"]) == (
        "acknowledged", [sensor.sensor_id], [sensor.sensor_id])
    assert wait_until(lambda: service.readings.recent(1)[0]["turbine_rpm"] < 0.1 * before)
    assert service.readings.recent(1)[0]["brake_engaged"] is True
    assert service.send_command("release_brake")["status"] == "acknowledged"
    assert wait_until(lambda: service.readings.recent(1)[0]["turbine_rpm"] > 0.9 * before)
    sensor.stop()
    sensor.join(3)
    assert not sensor.is_alive()


def test_command_without_an_answer_is_delivered_not_acknowledged(service):
    sensor = RawSensor(service)
    sensor.send(1)
    result = service.send_command("brake")
    assert (result["status"], result["acknowledged_at"]) == ("delivered", None)
    # late acks still count
    command = sensor.receive()
    sensor.socket.sendall(encode_message({"type": "command_ack", "command_id": command["command_id"]}))
    assert wait_until(lambda: service.commands.get(command["command_id"])["status"] == "acknowledged")
    sensor.close()


def test_command_with_no_sensor_fails_and_is_recorded(service):
    with pytest.raises(UnavailableError, match="No connected turbine_hub"):
        service.send_command("brake")
    stored = service.commands.recent(1)[0]
    assert (stored["status"], stored["delivered_to"]) == ("failed", [])


def test_commands_go_only_to_the_matching_turbine_sensor(service):
    collector, turbine = RawSensor(service, "c", "collector_perimeter"), RawSensor(service, "t")
    collector.send(1)
    with pytest.raises(UnavailableError):  # a collector sensor has no brake
        service.send_command("brake")
    turbine.send(1)
    assert service.send_command("brake", target="site-a")["delivered_to"] == ["t"]
    with pytest.raises(UnavailableError):
        service.send_command("brake", target="another-site")
    collector.close()
    turbine.close()


def test_sensor_cannot_acknowledge_a_command_it_never_received(service):
    turbine, other = RawSensor(service, "t"), RawSensor(service, "o", "chimney_base")
    turbine.send(1)
    other.send(1)
    command_id = service.send_command("brake")["command_id"]
    other.socket.sendall(encode_message({"type": "command_ack", "command_id": command_id}))
    assert other.receive()["type"] == "error"
    assert service.commands.get(command_id)["status"] == "delivered"
    turbine.close()
    other.close()


def test_command_requires_the_token_when_configured(settings, database):
    telemetry = TelemetryService(dataclasses.replace(settings, command_token="s3cret"), database)
    telemetry.server.start()
    sensor = SimulatedSensor("turbine_hub", host=telemetry.server.host, port=telemetry.server.port, interval=0.02)
    sensor.start()
    try:
        assert wait_until(telemetry.server.sensors)
        for token in (None, "wrong", "é"):
            with pytest.raises(UnauthorizedError):
                telemetry.send_command("brake", token=token)
        assert sensor.brake_engaged is False
        assert telemetry.send_command("brake", token="s3cret")["status"] == "acknowledged"
        assert sensor.brake_engaged is True
        assert "s3cret" not in str(telemetry.commands.recent()) + str(telemetry.audit.list_events())
    finally:
        sensor.stop()
        telemetry.server.stop()


def test_abrupt_disconnects_do_not_affect_other_sensors(service):
    steady = RawSensor(service, "steady")
    steady.send(1)

    def abrupt(index):
        sensor = RawSensor(service, f"abrupt-{index}")
        sensor.socket.sendall(encode_message({**sensor.base, "sequence": 1})[:30])
        sensor.socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # RST, not FIN
        sensor.close()

    threads = [threading.Thread(target=abrupt, args=(i,)) for i in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert steady.send(2)["status"] == "stored"
    assert wait_until(lambda: len(service.server._connections) == 1)
    assert [s["sensor_id"] for s in service.server.sensors()] == ["steady"]
    steady.close()


# every line must still parse
def test_acks_and_commands_never_interleave(service):
    sensor = RawSensor(service)
    sensor.send(1)
    service.ack_timeout = 0.0
    kinds = []

    def read():
        while len(kinds) < 300:
            kinds.append(sensor.receive()["type"])

    reader = threading.Thread(target=read)
    reader.start()

    def command():
        for _ in range(25):
            service.send_command("brake", reason="r" * 400)

    senders = [threading.Thread(target=command) for _ in range(4)]
    for sender in senders:
        sender.start()
    for sequence in range(2, 202):
        sensor.socket.sendall(encode_message({**sensor.base, "sequence": sequence}))
    for sender in senders:
        sender.join()
    reader.join(10)
    assert (kinds.count("command"), kinds.count("telemetry_ack")) == (100, 200)
    sensor.close()


def test_connection_limit_refuses_extra_sensors_and_frees_slots(settings, database):
    telemetry = TelemetryService(dataclasses.replace(settings, max_sensors=1), database)
    telemetry.server.start()
    try:
        first = RawSensor(telemetry, "first")
        first.send(1)
        second = RawSensor(telemetry, "second")
        assert second.receive()["code"] == "server_full"
        second.close()
        first.close()
        assert wait_until(lambda: not telemetry.server._connections)
        time.sleep(0.05)
        third = RawSensor(telemetry, "third")
        assert third.send(1)["status"] == "stored"
        third.close()
    finally:
        telemetry.server.stop()


def test_server_rejects_non_positive_client_limit():
    with pytest.raises(ValueError, match="max_sensors"):
        TelemetryServer(max_sensors=0)


def test_sensor_reconnects_after_a_server_restart(service, settings, database):
    port = service.server.port
    sensor = SimulatedSensor("chimney_base", port=port, interval=0.02, reconnect_delay=0.05)
    sensor.start()
    assert wait_until(service.server.sensors)
    service.server.stop()
    restarted = TelemetryService(dataclasses.replace(settings, telemetry_port=port), database)
    restarted.server.start()
    try:
        assert wait_until(restarted.server.sensors)
    finally:
        sensor.stop()
        restarted.server.stop()


def test_slow_subscriber_loses_old_readings_but_never_blocks():
    broker = ReadingBroker(queue_size=3, max_subscribers=1)
    with broker.subscription() as slow:
        for n in range(100):
            broker.publish({"n": n})
        assert [slow.get_nowait()["n"] for _ in range(3)] == [97, 98, 99]
        with pytest.raises(UnavailableError):
            broker.subscribe()
    assert broker.subscribe() is not None
