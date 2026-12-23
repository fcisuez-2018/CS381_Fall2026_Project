# settings tests

from pathlib import Path

import pytest

from scpp.config import Settings


def test_settings_load_environment_overrides() -> None:
    settings = Settings.from_env({"SCPP_API_PORT": "5050", "SCPP_DATABASE_PATH": "tmp/db.sqlite"})
    assert settings.api_port == 5050
    assert settings.database_path == Path("tmp/db.sqlite")
    assert settings.queue_maxsize == 20


@pytest.mark.parametrize(
    "key,value",
    [("SCPP_QUEUE_MAXSIZE", "0"), ("SCPP_WORKER_PROCESSES", "-1"), ("SCPP_TELEMETRY_PORT", "70000")],
)
def test_invalid_settings_are_rejected(key: str, value: str) -> None:
    with pytest.raises(ValueError):
        Settings.from_env({key: value})


def test_servers_listen_on_localhost_by_default() -> None:
    settings = Settings.from_env({})
    assert settings.api_host == settings.telemetry_host == "127.0.0.1"


def test_command_token_is_never_printed() -> None:
    settings = Settings.from_env({"SCPP_COMMAND_TOKEN": "s3cret"})
    assert "s3cret" not in str(settings.public_dict())
