"""Running as a background service: config file, log file, and calm exits."""
import json
import logging

import pytest
import responses

from fleetdesk_agent import cli
from fleetdesk_agent.config import ConfigError, forget_enrollment_token, load_config

SERVER = "https://fleetdesk.test"


@pytest.fixture(autouse=True)
def _no_slow_security_checks(monkeypatch):
    monkeypatch.setattr(cli, "CachedSecurity", lambda: (lambda: {}))


@pytest.fixture(autouse=True)
def _reset_logging():
    yield
    for handler in logging.getLogger().handlers[:]:
        handler.close()
        logging.getLogger().removeHandler(handler)


def write_config(tmp_path, **settings):
    path = tmp_path / "agent.json"
    path.write_text(json.dumps(settings), encoding="utf-8")
    return path


# --- The config file -------------------------------------------------------------

def test_load_config(tmp_path):
    path = write_config(tmp_path, server_url=SERVER, enrollment_token="fde_x")
    assert load_config(path) == {"server_url": SERVER, "enrollment_token": "fde_x"}


def test_config_written_by_windows_powershell_with_a_bom_is_fine(tmp_path):
    path = tmp_path / "agent.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"server_url": SERVER}).encode())
    assert load_config(path) == {"server_url": SERVER}


@pytest.mark.parametrize("content,match", [
    ("{not json", "not valid JSON"),
    ('["a list"]', "JSON object"),
    ('{"server": "typo"}', "Unknown setting"),
])
def test_bad_config_gives_a_clear_error(tmp_path, content, match):
    path = tmp_path / "agent.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match=match):
        load_config(path)


def test_forget_enrollment_token_keeps_the_rest(tmp_path):
    path = write_config(tmp_path, server_url=SERVER, enrollment_token="fde_secret")
    forget_enrollment_token(path)
    assert load_config(path) == {"server_url": SERVER}
    assert "fde_secret" not in path.read_text(encoding="utf-8")


# --- The agent, started the way the installers start it ----------------------------

@responses.activate
def test_service_enrolls_from_config_then_deletes_the_token(tmp_path):
    responses.post(f"{SERVER}/api/agent/enroll/", status=201,
                   json={"device_id": "d1", "device_key": "fdd_key"})
    responses.post(f"{SERVER}/api/agent/checkin/", status=201, json={"status": "ok"})
    config = write_config(tmp_path, server_url=SERVER, enrollment_token="fde_secret")
    log_file = tmp_path / "logs" / "agent.log"

    code = cli.main(["--service", "--once", "--config", str(config),
                     "--state-dir", str(tmp_path / "state"), "--log-file", str(log_file)])

    assert code == 0
    assert load_config(config) == {"server_url": SERVER}  # token gone after use
    assert (tmp_path / "state" / "agent-state.json").exists()
    text = log_file.read_text(encoding="utf-8")
    assert "Removed the used enrollment token" in text
    assert "Check-in OK" in text


@responses.activate
def test_revoked_device_in_service_mode_exits_calmly(tmp_path):
    """Exit code 0, so the service manager doesn't restart it every minute."""
    responses.post(f"{SERVER}/api/agent/enroll/", status=201,
                   json={"device_id": "d1", "device_key": "fdd_key"})
    responses.post(f"{SERVER}/api/agent/checkin/", status=401,
                   json={"detail": "Invalid or revoked device key."})
    config = write_config(tmp_path, server_url=SERVER, enrollment_token="fde_secret")
    log_file = tmp_path / "agent.log"
    args = ["--config", str(config), "--state-dir", str(tmp_path), "--log-file", str(log_file)]

    assert cli.main(["--service", *args]) == 0
    assert "technician needs to fix this" in log_file.read_text(encoding="utf-8")


@responses.activate
def test_without_service_mode_a_revoked_device_still_exits_with_2(tmp_path):
    responses.post(f"{SERVER}/api/agent/checkin/", status=401, json={"detail": "revoked"})
    (tmp_path / "agent-state.json").write_text(
        json.dumps({"device_id": "d", "device_key": "k"}), encoding="utf-8")
    assert cli.main(["--server", SERVER, "--state-dir", str(tmp_path)]) == 2


def test_command_line_wins_over_the_config_file(tmp_path, monkeypatch):
    config = write_config(tmp_path, server_url="https://from-config.test")
    seen = {}

    class FakeClient:
        def __init__(self, server_url):
            seen["server"] = server_url

    monkeypatch.setattr(cli, "ApiClient", FakeClient)
    monkeypatch.setattr(cli.Agent, "run", lambda self, max_cycles=None: True)

    cli.main(["--config", str(config), "--server", "https://from-cli.test",
              "--state-dir", str(tmp_path)])

    assert seen["server"] == "https://from-cli.test"


def test_broken_config_in_service_mode_exits_calmly(tmp_path):
    path = tmp_path / "agent.json"
    path.write_text("{broken", encoding="utf-8")
    assert cli.main(["--service", "--config", str(path), "--state-dir", str(tmp_path)]) == 0
    assert cli.main(["--config", str(path), "--state-dir", str(tmp_path)]) == 2
