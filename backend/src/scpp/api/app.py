# builds the flask app, error replies and cors

from __future__ import annotations

import logging

from flask import Flask, Response, jsonify, request
from werkzeug.exceptions import HTTPException

from scpp.api.explore import explore_blueprint
from scpp.api.reference import reference_blueprint
from scpp.api.runs import runs_blueprint
from scpp.api.telemetry import telemetry_blueprint
from scpp.domain.models import ConflictError, NotFoundError, UnauthorizedError, UnavailableError
from scpp.services.container import Services

_LOG = logging.getLogger(__name__)
_ERRORS: tuple[tuple[type[Exception], int, str], ...] = (
    (NotFoundError, 404, "not_found"),
    (ConflictError, 409, "conflict"),
    (UnauthorizedError, 401, "unauthorized"),
    (UnavailableError, 503, "unavailable"),
    (ValueError, 400, "invalid_request"),
)


def error_response(status: int, code: str, message: str, details: object = None) -> tuple[Response, int]:
    return jsonify({"error": {"code": code, "message": message, "details": details}}), status


def create_app(services: Services) -> Flask:
    app = Flask("scpp.api", static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
    app.json.sort_keys = False
    app.register_blueprint(reference_blueprint(services), url_prefix="/api")
    app.register_blueprint(explore_blueprint(services), url_prefix="/api")
    app.register_blueprint(runs_blueprint(services), url_prefix="/api")
    app.register_blueprint(telemetry_blueprint(services), url_prefix="/api")

    for error, status, code in _ERRORS:
        app.register_error_handler(
            error, lambda exc, status=status, code=code: error_response(status, code, str(exc))
        )

    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        code = (exc.name or "error").lower().replace(" ", "_")
        response, status = error_response(exc.code or 500, code, exc.description or "")
        if exc.code == 405 and getattr(exc, "valid_methods", None):
            response.headers["Allow"] = ", ".join(exc.valid_methods)
        return response, status

    @app.errorhandler(Exception)
    def unexpected_error(exc: Exception):
        _LOG.exception("Unhandled API error", extra={"event": "api_error"})
        return error_response(500, "internal_error", "Unexpected server error")

    allowed = set(services.settings.cors_origins)

    @app.after_request
    def add_cors(response: Response) -> Response:
        response.headers.add("Vary", "Origin")
        origin = request.headers.get("Origin")
        if origin in allowed:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Command-Token"
            response.headers["Access-Control-Max-Age"] = "600"
        return response

    return app
