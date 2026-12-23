# routes for sensor readings, live stream and brake commands

from __future__ import annotations

import json
import queue
from collections.abc import Iterator

from flask import Blueprint, Response, jsonify, request

from scpp.api.parsing import int_arg, json_body
from scpp.domain.models import CommandStatus, SensorStation
from scpp.services.container import Services

KEEP_ALIVE_SECONDS = 10.0


def telemetry_blueprint(services: Services) -> Blueprint:
    api = Blueprint("telemetry", __name__)
    telemetry = services.telemetry

    @api.get("/telemetry/latest")
    def latest():
        station = request.args.get("station")
        if station is not None and station not in list(SensorStation):
            raise ValueError(f"station must be one of: {', '.join(SensorStation)}")
        return jsonify({"readings": telemetry.readings.recent(int_arg("limit", 100), station=station)})

    @api.get("/telemetry/stream")
    def stream():
        # subscribe here so a full server can still return 503
        subscriber = telemetry.broker.subscribe()

        def events() -> Iterator[str]:
            yield "retry: 2000\n\n"
            while True:
                try:
                    reading = subscriber.get(timeout=KEEP_ALIVE_SECONDS)
                except queue.Empty:
                    yield ": keep-alive\n\n"  # also reveals clients that have gone away
                    continue
                yield f"event: reading\nid: {reading['telemetry_id']}\ndata: {json.dumps(reading)}\n\n"

        response = Response(events(), mimetype="text/event-stream", headers={
            "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
        })
        # also runs if the client leaves early
        response.call_on_close(lambda: telemetry.broker.unsubscribe(subscriber))
        return response

    @api.post("/commands")
    def send_command():
        body = json_body()
        unknown = sorted(set(body) - {"command", "target", "reason"})
        if unknown:
            raise ValueError(f"Unknown fields: {', '.join(unknown)}")
        result = telemetry.send_command(
            body.get("command"), target=body.get("target", "ALL"), reason=body.get("reason"),
            token=request.headers.get("X-Command-Token"),
        )
        return jsonify(result), 200 if result["status"] == CommandStatus.ACKNOWLEDGED else 202

    @api.get("/commands")
    def list_commands():
        return jsonify({"commands": telemetry.commands.recent(int_arg("limit", 100))})

    return api
