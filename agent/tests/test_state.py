import os
import stat

import pytest

from fleetdesk_agent.state import AgentState, StateError, StateStore


def test_nothing_saved_yet_returns_none(tmp_path):
    assert StateStore(tmp_path).load() is None


def test_save_then_load_round_trip(tmp_path):
    store = StateStore(tmp_path / "new-folder")  # folder is created automatically
    store.save(AgentState(device_id="abc", device_key="fdd_secret"))

    assert store.load() == AgentState(device_id="abc", device_key="fdd_secret")
    assert not store.path.with_suffix(".tmp").exists()  # temp file was swapped in


@pytest.mark.skipif(os.name != "posix", reason="Unix file permissions")
def test_state_file_is_only_readable_by_owner(tmp_path):
    store = StateStore(tmp_path)
    store.save(AgentState(device_id="abc", device_key="fdd_secret"))

    mode = stat.S_IMODE(store.path.stat().st_mode)
    assert mode == 0o600


def test_damaged_state_file_gives_clear_error(tmp_path):
    store = StateStore(tmp_path)
    store.path.write_text("{ not json", encoding="utf-8")

    with pytest.raises(StateError, match="damaged"):
        store.load()


def test_clear_removes_state(tmp_path):
    store = StateStore(tmp_path)
    store.save(AgentState(device_id="abc", device_key="fdd_secret"))
    store.clear()
    store.clear()  # clearing twice is fine

    assert store.load() is None
