from __future__ import annotations

import os

import pytest
from livekit.agents import ToolError

import tv_tools
from tv_manager import (
    SamsungTVManager,
    _normalize_key,
    clear_simulate_override,
    set_simulate_override,
)


def _simulated_tv(monkeypatch: pytest.MonkeyPatch) -> SamsungTVManager:
    monkeypatch.setenv("SAMSUNG_TV_SIMULATE", "1")
    monkeypatch.setenv("SAMSUNG_TV_HOST", "192.0.2.10")
    monkeypatch.setenv("SAMSUNG_TV_MAC", "aa:bb:cc:dd:ee:ff")
    return SamsungTVManager()


def test_normalize_key_accepts_friendly_and_raw_names() -> None:
    assert _normalize_key("KEY_VOLUP") == "KEY_VOLUP"
    assert _normalize_key("home") == "KEY_HOME"
    assert _normalize_key("KEY_1") == "KEY_1"
    assert _normalize_key("key_enter") == "KEY_ENTER"


def test_normalize_key_rejects_unknown_keys() -> None:
    with pytest.raises(ValueError):
        _normalize_key("KEY_SELF_DESTRUCT")


def test_simulate_override_beats_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAMSUNG_TV_SIMULATE", "0")
    set_simulate_override(True)
    try:
        assert SamsungTVManager().simulate is True
    finally:
        clear_simulate_override()
    assert SamsungTVManager().simulate is False


def test_simulate_override_does_not_change_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SAMSUNG_TV_SIMULATE", "0")
    set_simulate_override(True)
    try:
        assert os.environ["SAMSUNG_TV_SIMULATE"] == "0"
    finally:
        clear_simulate_override()


async def test_volume_presses_requested_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tv = _simulated_tv(monkeypatch)
    result = await tv.volume("up", steps=4)
    assert result == {
        "ok": True,
        "key": "KEY_VOLUP",
        "times": 4,
        "hold_seconds": 0.0,
        "simulated": True,
    }


async def test_unmute_uses_volume_up(monkeypatch: pytest.MonkeyPatch) -> None:
    tv = _simulated_tv(monkeypatch)
    result = await tv.volume("unmute")
    assert result["key"] == "KEY_VOLUP"


async def test_power_toggle_turns_off_when_reachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tv = _simulated_tv(monkeypatch)
    result = await tv.power("toggle")
    assert result["power"] == "off"
    assert result["key"] == "KEY_POWER"


async def test_channel_number(monkeypatch: pytest.MonkeyPatch) -> None:
    tv = _simulated_tv(monkeypatch)
    result = await tv.channel("number", number=123)
    assert result["channel"] == "123"


async def test_list_apps_uses_simulated_apps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tv = _simulated_tv(monkeypatch)
    result = await tv.list_apps()
    assert result["source"] == "simulated"
    assert any(app["name"] == "Netflix" for app in result["apps"])


async def test_resolve_app_falls_back_to_tv_app_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tv = _simulated_tv(monkeypatch)

    async def fake_app_list() -> list[dict[str, str]]:
        return [{"name": "Jellyfin", "app_id": "12345"}]

    monkeypatch.setattr(tv, "_app_list_raw", fake_app_list)
    app_id, name = await tv._resolve_app("jellyfin")
    assert app_id == "12345"
    assert name == "Jellyfin"


async def test_resolve_app_rejects_unknown_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tv = _simulated_tv(monkeypatch)

    async def no_apps() -> None:
        return None

    monkeypatch.setattr(tv, "_app_list_raw", no_apps)
    with pytest.raises(ValueError):
        await tv._resolve_app("Definitely Not Installed")


class _FakeTV:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    async def volume(self, action: str, steps: int = 1) -> dict[str, object]:
        self.calls.append(("volume", (action, steps)))
        return {"ok": True, "key": "KEY_VOLUP"}


async def test_tool_calls_manager(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeTV()

    async def fake_manager() -> _FakeTV:
        return fake

    monkeypatch.setattr(tv_tools, "get_tv_manager", fake_manager)
    result = await tv_tools.tv_volume("up", steps=2)
    assert result["ok"] is True
    assert fake.calls == [("volume", ("up", 2))]


async def test_tool_wraps_value_errors_in_tool_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeTV()

    async def bad_volume(action: str, steps: int = 1) -> dict[str, object]:
        raise ValueError("volume action must be up, down, mute, or unmute")

    fake.volume = bad_volume  # type: ignore[method-assign]

    async def fake_manager() -> _FakeTV:
        return fake

    monkeypatch.setattr(tv_tools, "get_tv_manager", fake_manager)
    with pytest.raises(ToolError, match="volume action"):
        await tv_tools.tv_volume("sideways")
