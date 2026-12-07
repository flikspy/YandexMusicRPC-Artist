from pathlib import Path

import pytest

from config_manager import ConfigManager


def test_config_manager_defaults_and_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    cfg = ConfigManager()

    assert cfg.get_selected_session() == "Automatic"

    cfg.set_selected_session("ru.yandex.desktop.music")

    reloaded = ConfigManager()
    assert reloaded.get_selected_session() == "ru.yandex.desktop.music"
