from __future__ import annotations

import asyncio
import html
import logging
import os
from contextvars import ContextVar
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import aiohttp
import wakeonlan
from samsungtvws.async_remote import SamsungTVWSAsyncRemote
from samsungtvws.exceptions import ConnectionFailure, UnauthorizedError
from samsungtvws.remote import ChannelEmitCommand, SendInputString, SendRemoteKey

logger = logging.getLogger("tv")

# Friendly app names mapped to Samsung Tizen app IDs. These IDs are common
# across regions but can vary by model/firmware; `tv_list_apps` reads the TV's
# real list and `tv_launch_app` falls back to it when a name isn't here.
APP_IDS: dict[str, str] = {
    "netflix": "3201907018807",
    "youtube": "111299001912",
    "prime video": "3201512006785",
    "prime": "3201512006785",
    "amazon prime": "3201512006785",
    "disney plus": "3202204027038",
    "disney+": "3202204027038",
    "disney": "3202204027038",
    "spotify": "3201606009684",
    "plex": "3201512006963",
    "browser": "org.tizen.browser",
    "internet": "org.tizen.browser",
}

APP_NAMES = {
    "3201907018807": "Netflix",
    "111299001912": "YouTube",
    "3201512006785": "Prime Video",
    "3202204027038": "Disney+",
    "3201606009684": "Spotify",
    "3201512006963": "Plex",
    "org.tizen.browser": "Internet",
}

# Samsung remote key codes the agent is allowed to send. Anything outside this
# set is rejected so a bad model output can't spray arbitrary commands.
ALLOWED_KEYS: set[str] = {
    # Power and volume
    "POWER",
    "VOLUP",
    "VOLDOWN",
    "MUTE",
    # Channels and inputs
    "CHUP",
    "CHDOWN",
    "CH_LIST",
    "SOURCE",
    "HDMI",
    "TV",
    "ANTENNA",
    "PRECH",
    "MTS",
    "CAPTION",
    "SUBTITLE",
    # Navigation
    "UP",
    "DOWN",
    "LEFT",
    "RIGHT",
    "ENTER",
    "RETURN",
    "HOME",
    "MENU",
    "EXIT",
    "INFO",
    "GUIDE",
    "TOOLS",
    # Playback
    "PLAY",
    "PAUSE",
    "PLAY_PAUSE",
    "STOP",
    "REWIND",
    "FF",
    "REC",
    # Digits
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "DASH",
    # Extra / convenience
    "RED",
    "GREEN",
    "YELLOW",
    "BLUE",
    "SLEEP",
    "PICTURE_MODE",
    "SOUND_MODE",
    "E_MANUAL",
    "AD",
    "LANGUAGE",
}

NAVIGATION_KEYS = {
    "up": "KEY_UP",
    "down": "KEY_DOWN",
    "left": "KEY_LEFT",
    "right": "KEY_RIGHT",
    "enter": "KEY_ENTER",
    "select": "KEY_ENTER",
    "back": "KEY_RETURN",
    "return": "KEY_RETURN",
    "home": "KEY_HOME",
    "menu": "KEY_MENU",
    "exit": "KEY_EXIT",
    "info": "KEY_INFO",
    "guide": "KEY_GUIDE",
    "tools": "KEY_TOOLS",
}

PLAYBACK_KEYS = {
    "play": "KEY_PLAY",
    "pause": "KEY_PAUSE",
    # Samsung's KEY_PLAY toggles play/pause on most models.
    "play_pause": "KEY_PLAY",
    "stop": "KEY_STOP",
    "rewind": "KEY_REWIND",
    "fast_forward": "KEY_FF",
    "ff": "KEY_FF",
    "record": "KEY_REC",
    "rec": "KEY_REC",
}

MAX_KEY_PRESSES = 20
MAX_HOLD_SECONDS = 10.0

# Per-job simulation override. A ContextVar (not os.environ) keeps a simulated
# job from leaking the flag into a later job in the same worker process.
_SIMULATE_OVERRIDE: ContextVar[bool | None] = ContextVar(
    "samsung_tv_simulate", default=None
)


def set_simulate_override(simulate: bool) -> None:
    """Force simulation for the current job context."""
    _SIMULATE_OVERRIDE.set(simulate)


def clear_simulate_override() -> None:
    """Drop the per-job override and fall back to SAMSUNG_TV_SIMULATE."""
    _SIMULATE_OVERRIDE.set(None)


class TVNotConfiguredError(RuntimeError):
    """Raised when no Samsung TV host is configured."""


def _truthy(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off", ""}


def _normalize_key(key: str) -> str:
    """Turn a friendly/raw key name into an allowlisted KEY_* code."""
    raw = str(key).strip().upper().replace(" ", "_")
    if raw.startswith("KEY_"):
        raw = raw[4:]
    if raw not in ALLOWED_KEYS:
        raise ValueError(f"Unsupported TV key '{key}'")
    return f"KEY_{raw}"


def _app_key(name: str) -> str:
    return " ".join(str(name).lower().replace("+", " plus ").split())


class SamsungTVManager:
    """A single shared connection to one Samsung TV on the local network."""

    def __init__(self) -> None:
        self.host = os.getenv("SAMSUNG_TV_HOST", "").strip()
        try:
            self.port = int(os.getenv("SAMSUNG_TV_PORT", "8002"))
        except ValueError:
            self.port = 8002
        self.mac = os.getenv("SAMSUNG_TV_MAC", "").strip()
        token_file = os.getenv(
            "SAMSUNG_TV_TOKEN_FILE", ".secrets/samsung-tv-token.txt"
        ).strip()
        self.token_file = str(Path(token_file).expanduser()) if token_file else None
        try:
            self.timeout = float(os.getenv("SAMSUNG_TV_TIMEOUT", "10"))
        except ValueError:
            self.timeout = 10.0
        self.name = os.getenv("SAMSUNG_TV_NAME", "Jarvis").strip() or "Jarvis"
        override = _SIMULATE_OVERRIDE.get()
        self.simulate = (
            override
            if override is not None
            else _truthy(os.getenv("SAMSUNG_TV_SIMULATE"), False)
        )
        self._remote: SamsungTVWSAsyncRemote | None = None
        self._lock = asyncio.Lock()
        self._first_text_sent = False
        self._http: aiohttp.ClientSession | None = None

    @property
    def configured(self) -> bool:
        return bool(self.host)

    def _rest_url(self, path: str = "") -> str:
        return f"http://{self.host}:8001/api/v2/{path.lstrip('/')}"

    def _token(self) -> str | None:
        if not self.token_file:
            return None
        try:
            return Path(self.token_file).read_text(encoding="utf-8").strip() or None
        except OSError:
            return None

    async def _remote_or_raise(self) -> SamsungTVWSAsyncRemote:
        if not self.configured:
            raise TVNotConfiguredError(
                "Samsung TV is not configured. Set SAMSUNG_TV_HOST in .env.local."
            )
        if self._remote is not None and self._remote.is_alive():
            return self._remote

        async with self._lock:
            if self._remote is not None and self._remote.is_alive():
                return self._remote
            if self._remote is not None:
                try:
                    await self._remote.close()
                except Exception:
                    logger.exception("Error closing stale Samsung TV connection")
                self._remote = None

            if self.token_file:
                Path(self.token_file).parent.mkdir(parents=True, exist_ok=True)

            remote = SamsungTVWSAsyncRemote(
                host=self.host,
                port=self.port,
                token_file=self.token_file,
                timeout=self.timeout,
                key_press_delay=0.15,
                name=self.name,
            )
            try:
                await asyncio.wait_for(
                    remote.start_listening(), timeout=self.timeout + 5
                )
            except Exception:
                try:
                    await remote.close()
                except Exception:
                    logger.exception("Error closing failed Samsung TV connection")
                raise
            self._remote = remote
            logger.info("Connected to Samsung TV at %s:%s", self.host, self.port)
            return remote

    async def connect(self) -> dict[str, Any]:
        """Open the TV connection. The first call triggers the TV's Allow prompt."""
        if self.simulate:
            return {"ok": True, "host": self.host, "simulated": True}
        remote = await self._remote_or_raise()
        return {
            "ok": True,
            "host": self.host,
            "port": self.port,
            "connected": remote.is_alive(),
        }

    async def _http_session(self) -> aiohttp.ClientSession:
        if self._http is None or self._http.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._http = aiohttp.ClientSession(timeout=timeout)
        return self._http

    async def status(self) -> dict[str, Any]:
        if self.simulate:
            return {
                "reachable": True,
                "power_state": "on",
                "model": "Simulated Samsung TV",
                "name": "Simulated TV",
                "simulated": True,
            }
        try:
            session = await self._http_session()
            async with session.get(self._rest_url()) as response:
                data = await response.json(content_type=None)
        except Exception as e:
            return {
                "reachable": False,
                "power_state": "off_or_unreachable",
                "error": str(e) or e.__class__.__name__,
            }
        device = data.get("device", {}) if isinstance(data, dict) else {}
        return {
            "reachable": True,
            "power_state": device.get("PowerState"),
            "model": device.get("modelName"),
            "name": html.unescape(device.get("name") or ""),
            "network_type": device.get("networkType"),
            "resolution": device.get("resolution"),
            "host": self.host,
        }

    async def send_key(
        self,
        key: str,
        times: int = 1,
        hold_seconds: float = 0.0,
    ) -> dict[str, Any]:
        code = _normalize_key(key)
        times = max(1, min(int(times), MAX_KEY_PRESSES))
        hold_seconds = max(0.0, min(float(hold_seconds or 0.0), MAX_HOLD_SECONDS))
        if self.simulate:
            return {
                "ok": True,
                "key": code,
                "times": times,
                "hold_seconds": hold_seconds,
                "simulated": True,
            }
        remote = await self._remote_or_raise()
        if hold_seconds > 0:
            await remote.send_commands(SendRemoteKey.hold(code, hold_seconds))
        else:
            await remote.send_commands(
                [SendRemoteKey.click(code) for _ in range(times)]
            )
        return {"ok": True, "key": code, "times": times, "hold_seconds": hold_seconds}

    async def power(self, action: str = "toggle") -> dict[str, Any]:
        action = str(action).strip().lower()
        if action in {"on", "wake"}:
            return await self.power_on()
        if action in {"off", "sleep"}:
            return await self.power_off()
        if action in {"toggle", "switch"}:
            current = await self.status()
            if (
                current.get("reachable")
                and str(current.get("power_state", "")).lower() == "on"
            ):
                return await self.power_off()
            return await self.power_on()
        raise ValueError("power action must be on, off, or toggle")

    async def power_on(self) -> dict[str, Any]:
        if self.simulate:
            return {
                "ok": True,
                "power": "on",
                "method": "wake-on-lan",
                "simulated": True,
            }
        if not self.mac:
            raise TVNotConfiguredError(
                "SAMSUNG_TV_MAC is not set, so the TV can't be woken from standby."
            )
        await asyncio.to_thread(wakeonlan.send_magic_packet, self.mac)
        logger.info("Sent Wake-on-LAN packet to %s", self.mac)
        return {
            "ok": True,
            "power": "on",
            "method": "wake-on-lan",
            "note": "The TV may take several seconds to wake.",
        }

    async def power_off(self) -> dict[str, Any]:
        result = await self.send_key("KEY_POWER")
        result["power"] = "off"
        return result

    async def volume(self, action: str, steps: int = 1) -> dict[str, Any]:
        action = str(action).strip().lower()
        steps = max(1, min(int(steps), MAX_KEY_PRESSES))
        if action in {"up", "raise", "louder"}:
            return await self.send_key("KEY_VOLUP", steps)
        if action in {"down", "lower", "quieter"}:
            return await self.send_key("KEY_VOLDOWN", steps)
        if action in {"mute", "unmute"}:
            # KEY_MUTE is a toggle. Volume up also unmutes on most Samsung TVs.
            key = "KEY_MUTE" if action == "mute" else "KEY_VOLUP"
            return await self.send_key(key)
        raise ValueError("volume action must be up, down, mute, or unmute")

    async def channel(self, action: str, number: int | None = None) -> dict[str, Any]:
        action = str(action).strip().lower()
        if action in {"up", "next"}:
            return await self.send_key("KEY_CHUP")
        if action in {"down", "previous", "prev"}:
            return await self.send_key("KEY_CHDOWN")
        if action in {"number", "tune", "set"}:
            if number is None:
                raise ValueError("channel number is required")
            digits = str(int(number))
            if not digits.isdigit() or len(digits) > 4:
                raise ValueError("channel number must be 1 to 4 digits")
            if self.simulate:
                return {
                    "ok": True,
                    "channel": digits,
                    "simulated": True,
                }
            remote = await self._remote_or_raise()
            commands = [SendRemoteKey.digit(int(d)) for d in digits]
            commands.append(SendRemoteKey.enter())
            await remote.send_commands(commands)
            return {"ok": True, "channel": digits}
        raise ValueError("channel action must be up, down, or number")

    async def navigate(self, direction: str) -> dict[str, Any]:
        direction = str(direction).strip().lower()
        key = NAVIGATION_KEYS.get(direction)
        if key is None:
            raise ValueError(f"Unsupported navigation direction '{direction}'")
        return await self.send_key(key)

    async def playback(self, action: str) -> dict[str, Any]:
        action = str(action).strip().lower().replace(" ", "_")
        key = PLAYBACK_KEYS.get(action)
        if key is None:
            raise ValueError(f"Unsupported playback action '{action}'")
        return await self.send_key(key)

    async def input_source(self, source: str) -> dict[str, Any]:
        source = str(source).strip().lower().replace(" ", "")
        if source in {"tv", "antenna", "live"}:
            return await self.send_key("KEY_TV")
        if source in {"hdmi", "list", "source", "sources", "input", "inputs"}:
            return await self.send_key("KEY_SOURCE")
        if source in {"hdmi1", "hdmi2", "hdmi3", "hdmi4"}:
            # Best effort: open the source list and move the cursor down. The
            # order of inputs differs per TV, so confirm the result if it matters.
            await self.send_key("KEY_SOURCE")
            await asyncio.sleep(0.6)
            for _ in range(max(0, int(source[-1]) - 1)):
                await self.send_key("KEY_DOWN")
            await self.send_key("KEY_ENTER")
            return {
                "ok": True,
                "source": source,
                "best_effort": True,
                "note": "Opened the source list and selected a position. "
                "The order of inputs can vary.",
            }
        raise ValueError("source must be tv, hdmi, list, or hdmi1 through hdmi4")

    async def _app_list_raw(self) -> list[dict[str, str]] | None:
        remote = await self._remote_or_raise()
        apps = await remote.app_list()
        if not apps:
            return None
        result: list[dict[str, str]] = []
        for app in apps:
            app_id = str(app.get("appId") or "")
            name = str(app.get("name") or "").strip()
            if app_id and name:
                result.append({"name": name, "app_id": app_id})
        return result or None

    async def list_apps(self) -> dict[str, Any]:
        if self.simulate:
            return {
                "apps": [
                    {"name": name, "app_id": app_id}
                    for app_id, name in APP_NAMES.items()
                ],
                "source": "simulated",
                "simulated": True,
            }
        try:
            apps = await self._app_list_raw()
        except Exception as e:
            logger.warning("Could not read TV app list: %s", e)
            apps = None
        if apps:
            apps = sorted(apps, key=lambda item: item["name"].lower())
            return {"apps": apps, "count": len(apps), "source": "tv"}
        builtin = [
            {"name": name, "app_id": app_id}
            for app_id, name in sorted(
                APP_NAMES.items(), key=lambda item: item[1].lower()
            )
        ]
        return {
            "apps": builtin,
            "count": len(builtin),
            "source": "builtin",
            "note": "The TV did not return its installed app list; using known IDs.",
        }

    async def _resolve_app(self, app: str) -> tuple[str, str]:
        key = _app_key(app)
        if key in APP_IDS:
            app_id = APP_IDS[key]
            return app_id, APP_NAMES.get(app_id, app)
        apps = await self._app_list_raw()
        if apps:
            for item in apps:
                if _app_key(item["name"]) == key:
                    return item["app_id"], item["name"]
            for item in apps:
                if key and key in _app_key(item["name"]):
                    return item["app_id"], item["name"]
        display_names = sorted(
            APP_NAMES.get(app_id, app_id) for app_id in APP_IDS.values()
        )
        raise ValueError(
            f"Unknown app '{app}'. Try one of: {', '.join(display_names)}. "
            "Use tv_list_apps to see what is installed."
        )

    async def launch_app(self, app: str) -> dict[str, Any]:
        app_id, display = await self._resolve_app(app)
        if self.simulate:
            return {"ok": True, "app": display, "app_id": app_id, "simulated": True}
        remote = await self._remote_or_raise()
        await remote.send_command(ChannelEmitCommand.launch_app(app_id))
        return {"ok": True, "app": display, "app_id": app_id}

    async def open_browser(self, url: str) -> dict[str, Any]:
        parsed = urlparse(url if "://" in url else f"https://{url}")
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("URL must start with http:// or https://")
        if self.simulate:
            return {"ok": True, "url": url, "simulated": True}
        remote = await self._remote_or_raise()
        await remote.send_command(
            ChannelEmitCommand.launch_app("org.tizen.browser", "NATIVE_LAUNCH", url)
        )
        return {"ok": True, "url": url}

    async def type_text(self, text: str) -> dict[str, Any]:
        if not text:
            raise ValueError("text is required")
        if self.simulate:
            return {"ok": True, "text": text, "simulated": True}
        remote = await self._remote_or_raise()
        if not self._first_text_sent:
            # Some Samsung TVs require this broadcast before accepting text.
            await remote.send_command(ChannelEmitCommand.text_received())
            self._first_text_sent = True
        await remote.send_command(SendInputString.send(text))
        return {"ok": True, "text": text, "chars": len(text)}

    async def close(self) -> None:
        remote = self._remote
        self._remote = None
        if remote is not None:
            try:
                await remote.close()
            except Exception:
                logger.exception("Error closing Samsung TV connection")
        if self._http is not None:
            try:
                await self._http.close()
            except Exception:
                logger.exception("Error closing Samsung TV HTTP session")
            self._http = None


_manager: SamsungTVManager | None = None
_manager_lock = asyncio.Lock()


async def get_tv_manager() -> SamsungTVManager:
    global _manager
    async with _manager_lock:
        if _manager is None:
            _manager = SamsungTVManager()
        return _manager


async def close_tv_manager() -> None:
    global _manager
    async with _manager_lock:
        manager = _manager
        _manager = None
    if manager is not None:
        await manager.close()


__all__ = [
    "ALLOWED_KEYS",
    "APP_IDS",
    "ConnectionFailure",
    "SamsungTVManager",
    "TVNotConfiguredError",
    "UnauthorizedError",
    "clear_simulate_override",
    "close_tv_manager",
    "get_tv_manager",
    "set_simulate_override",
]
