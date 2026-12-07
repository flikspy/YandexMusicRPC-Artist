import importlib
import sys
from datetime import timedelta
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop client")


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    module = importlib.import_module("main")
    monkeypatch.setattr(module, "activityType_config", module.ActivityTypeConfig.LISTENING)
    monkeypatch.setattr(module, "button_config", module.ButtonConfig.NEITHER)
    monkeypatch.setattr(module.Presence, "_custom_name_supported", True)
    return module


@pytest.mark.parametrize("paused", [True, False])
@pytest.mark.parametrize("source", ["phone", "pc"])
@pytest.mark.parametrize("known_artist", [True, False])
def test_listening_card(core, paused, source, known_artist):
    payload = importlib.import_module("pypresence.payloads").Payload
    track = {
        "artist": "2hollis" if known_artist else "Локальный файл",
        "title": "test song",
        "has_artist": known_artist,
        "album": "test album",
        "og-image": "https://example.org/cover.jpg",
        "source": source,
        "durationSec": 165,
        "start-time": timedelta(seconds=5),
    }
    build = core.Presence._card_presence if paused else core.Presence._playing_presence
    activity = payload.set_activity(**build(track)).data["args"]["activity"]
    assert activity["assets"] == {"large_image": track["og-image"]}
    assert activity["name"] == "\u2800\u2800"
    assert activity["status_display_type"] == (1 if known_artist else 2)
    assert activity["details"] == track["title"] and activity["state"] == track["artist"]
    assert bool(activity.get("timestamps")) == (not paused)


def test_declined_header_keeps_card(core, monkeypatch):
    rpc = Mock()
    rpc.update.side_effect = [core.pypresence.exceptions.ServerError("Invalid name"), {}]
    monkeypatch.setattr(core.Presence, "rpc", rpc)
    monkeypatch.setattr(core, "log", Mock())
    core.Presence._update(name=core.Presence._listening_name, state="2hollis")
    assert rpc.update.call_args_list[1].kwargs == {"state": "2hollis"}
    assert core.Presence._custom_name_supported is False
