# starts the api, sensor server and database together

from __future__ import annotations

import logging
import threading

from werkzeug.serving import BaseWSGIServer, WSGIRequestHandler, make_server

from scpp.api.app import create_app
from scpp.config import Settings
from scpp.services.container import Services
from scpp.services.demo_plant import demo_conditions
from scpp.telemetry import SimulatedSensor, demo_sensors

_LOG = logging.getLogger(__name__)


class _QuietHandler(WSGIRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_request(self, code="-", size="-") -> None:
        pass


# everything that scpp serve starts
class Application:

    def __init__(self, settings: Settings, *, demo: bool = False, sensor_interval: float = 1.0) -> None:
        self.services = Services.build(settings)
        self.settings = settings
        self._demo, self._interval = demo, sensor_interval
        self._http: BaseWSGIServer | None = None
        self.sensors: list[SimulatedSensor] = []

    def start(self) -> str:
        interrupted = self.services.runs.runs.fail_interrupted_runs()
        if interrupted:
            _LOG.warning("Marked %d interrupted run(s) as failed", len(interrupted))
        host, port = self.services.telemetry.server.start()
        try:
            self._http = make_server(
                self.settings.api_host, self.settings.api_port, create_app(self.services), threaded=True,
                request_handler=_QuietHandler,
            )
        except BaseException:
            self.services.telemetry.server.stop()
            raise
        self._http.daemon_threads = True  # open event streams must not hold up shutdown
        threading.Thread(target=self._http.serve_forever, name="scpp-http", daemon=True).start()
        if self._demo:
            self.sensors = demo_sensors(host, port, interval=self._interval, conditions=demo_conditions)
            for sensor in self.sensors:
                sensor.start()
        return f"http://{self._http.host}:{self._http.port}"

    def stop(self) -> None:
        for sensor in self.sensors:
            sensor.stop()
        if self._http is not None:
            self._http.shutdown()
            self._http.server_close()
        self.services.telemetry.server.stop()
