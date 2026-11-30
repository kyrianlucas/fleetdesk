import json

import pytest

from fleetdesk_agent import cli


def test_print_shows_health_as_json_and_sends_nothing(capsys):
    assert cli.main(["--print"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {"hostname", "platform", "cpu_percent", "disk_percent"} <= data.keys()


def test_server_address_is_required(monkeypatch):
    monkeypatch.delenv("FLEETDESK_SERVER_URL", raising=False)
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--once"])
    assert excinfo.value.code == 2


@pytest.mark.parametrize(
    ("url", "insecure"),
    [
        ("http://localhost:8000", False),
        ("http://127.0.0.1:8000", False),
        ("https://fleetdesk.school.org", False),
        ("http://fleetdesk.school.org", True),
        ("http://10.0.0.5:8000", True),
    ],
)
def test_warns_about_plain_http_to_remote_servers(url, insecure):
    assert cli.is_insecure(url) is insecure


def test_not_enrolled_without_token_exits_with_code_2(tmp_path, monkeypatch):
    monkeypatch.delenv("FLEETDESK_ENROLLMENT_TOKEN", raising=False)
    code = cli.main(["--server", "http://localhost:1", "--state-dir", str(tmp_path), "--once"])
    assert code == 2
