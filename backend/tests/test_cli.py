# command line tests

import os
import signal
import subprocess
import sys
import time

import pytest

from scpp.cli import main
from scpp.persistence import SimulationRepository, SQLiteDatabase


@pytest.fixture(autouse=True)
def environment(monkeypatch, tmp_path, data_dir):
    for name, value in {
        "SCPP_DATA_DIR": str(data_dir), "SCPP_DATABASE_PATH": str(tmp_path / "cli.sqlite3"),
        "SCPP_WORKER_PROCESSES": "2", "SCPP_API_PORT": "0", "SCPP_TELEMETRY_PORT": "0",
    }.items():
        monkeypatch.setenv(name, value)


def test_simulate_prints_the_ranking(capsys):
    assert main(["simulate", "--processes", "1"]) == 0
    out = capsys.readouterr().out
    assert "6 of 8 sites eligible" in out and "site-el-tor" in out and "REAL_WITH_ASSUMPTIONS" in out


def test_simulate_own_file(capsys, sample_csv):
    assert main(["simulate", "--csv", str(sample_csv), "--processes", "1"]) == 1
    assert "--data-origin" in capsys.readouterr().err
    assert main(["simulate", "--csv", str(sample_csv), "--data-origin", "SYNTHETIC", "--processes", "1"]) == 0


def test_mistakes_give_a_message_not_a_traceback(capsys):
    assert main(["simulate", "--chimney-height", "9999"]) == 1
    assert main(["sensor", "--port", "1", "--count", "0"]) == 1
    assert main(["benchmark", "--appendix-rows", "0"]) == 1
    assert "Traceback" not in capsys.readouterr().err


def test_benchmark_reports_both_models(capsys):
    assert main(["benchmark", "--appendix-rows", "200", "--manzanares-rows", "200", "--workers", "1",
                 "--chunk-size", "100"]) == 0
    out = capsys.readouterr().out
    assert "appendix" in out and "manzanares" in out


@pytest.mark.skipif(sys.platform == "win32", reason="process groups and SIGINT work differently on Windows")
def test_ctrl_c_during_a_run_stops_cleanly_and_is_recorded(tmp_path):
    code = "from scpp.cli import main; raise SystemExit(main(['simulate', '--chunk-size', '20']))"
    process = subprocess.Popen([sys.executable, "-c", code], env=os.environ, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    database = SQLiteDatabase(tmp_path / "cli.sqlite3")
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            runs = SimulationRepository(database).list_runs(1)
        except Exception:
            runs = []
        if runs and runs[0]["rows_processed"]:
            break
        time.sleep(0.05)
    os.killpg(process.pid, signal.SIGINT)  # what a terminal does: the workers get it too
    try:
        process.communicate(timeout=20)
    finally:  # never leave it behind if it hangs
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
    assert process.returncode == 130
    assert SimulationRepository(database).list_runs(1)[0]["status"] == "failed"
