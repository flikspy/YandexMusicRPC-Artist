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
    monkeypatch.setattr(module, "language_config", module.LanguageConfig.RUSSIAN)
    monkeypatch.setattr(module.Presence, "_declined_names", set())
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
    assert core.Presence._declined_names == {core.Presence._listening_name}


@pytest.mark.parametrize("paused", [True, False])
@pytest.mark.parametrize(("platform", "title", "expected"), [
    ("IOS", "Personal iPhone 17", "на iPhone"),
    ("IOS", "Личный телефон", "на iPhone"),
    ("IOS", "", "на iPhone"),
    ("IOS", "iPad mini", "на iPad"),
    ("ANDROID", "iPhone lookalike", "\u2800\u2800"),
])
def test_phone_snapshot_to_discord(core, monkeypatch, platform, title, expected, paused):
    snap = {
        "device_type": platform, "device_title": title, "device_offline": False,
        "track_id": "42", "paused": paused, "progress_ms": 5000, "duration_ms": 165000,
        "arrival": core.time.monotonic(), "repeat_one": False,
    }
    monkeypatch.setattr(core.PhoneWatcher, "state", snap)
    metadata = {"artist": "2hollis", "title": "test song", "og-image": "cover"}
    monkeypatch.setattr(core.Presence, "_resolve_phone_track", lambda _: metadata)
    track = core.Presence.getPhoneTrack()
    build = core.Presence._card_presence if paused else core.Presence._playing_presence
    activity = importlib.import_module("pypresence.payloads").Payload.set_activity(**build(track)).data["args"]["activity"]
    assert activity["name"] == expected
    assert activity["status_display_type"] == 1 and activity["state"] == "2hollis"
    assert activity["assets"] == {"large_image": "cover"}


def test_rejected_pc_name_does_not_disable_phone_header(core):
    core.Presence._declined_names.add(core.Presence._listening_name)
    track = {"title": "Test", "artist": "2hollis", "device_type": "IOS"}
    assert "name" not in core.Presence._card_presence(track)
    track["source"] = "phone"
    assert core.Presence._card_presence(track)["name"] == "на iPhone"


def test_device_handoff_republishes_same_song(core, monkeypatch):
    presence = core.Presence
    song = {"success": True, "label": "2hollis - test song", "title": "test song",
            "artist": "2hollis", "playback": "Playing", "durationSec": 165,
            "start-time": timedelta(seconds=5)}
    phone = {**song, "source": "phone", "device_type": "IOS"}
    ipad = {**phone, "device": "iPad mini"}
    sources = iter([None, phone, ipad, None])
    rpc = Mock()
    monkeypatch.setattr(presence, "client", Mock())
    monkeypatch.setattr(presence, "rpc", rpc)
    monkeypatch.setattr(presence, "running", True)
    monkeypatch.setattr(presence, "discord_available", lambda: True)
    monkeypatch.setattr(presence, "is_discord_running", lambda: True)
    monkeypatch.setattr(core.PhoneWatcher, "maintain", lambda: True)
    monkeypatch.setattr(presence, "getPhoneTrack", lambda: next(sources))
    monkeypatch.setattr(presence, "getTrack", lambda: dict(song))
    monkeypatch.setattr(presence, "_pc_playing", lambda: False)
    monkeypatch.setattr(core, "log", Mock())
    ticks = iter([True, True, True, False])
    monkeypatch.setattr(core.time, "sleep", lambda _: setattr(presence, "running", next(ticks)))
    presence._run()
    assert [call.kwargs["name"] for call in rpc.update.call_args_list] == [
        presence._listening_name, "на iPhone", "на iPad", presence._listening_name,
    ]
