from __future__ import annotations

import asyncio
import logging
from typing import Any

from livekit.agents import ToolError, function_tool
from samsungtvws.exceptions import ConnectionFailure, UnauthorizedError

from tv_manager import TVNotConfiguredError, get_tv_manager

logger = logging.getLogger("tv-tools")


def _err(e: Exception, action: str) -> ToolError:
    if isinstance(e, UnauthorizedError):
        msg = (
            "The TV rejected the connection. Press Allow on the TV when the "
            "permission prompt appears, then try again."
        )
    elif isinstance(e, TVNotConfiguredError):
        msg = str(e)
    elif isinstance(e, (ConnectionFailure, OSError, asyncio.TimeoutError)):
        msg = (
            "Could not reach the Samsung TV. Make sure it is on and connected "
            "to the same network as this computer."
        )
    elif isinstance(e, ValueError):
        msg = str(e)
    else:
        logger.exception("TV tool error during %s", action)
        msg = str(e).strip() or e.__class__.__name__
    return ToolError(f"TV action failed while trying to {action}: {msg}")


@function_tool()
async def tv_status() -> dict[str, Any]:
    """Check whether the Samsung TV is on and reachable.

    Returns the power state, model, and name when the TV responds. If the TV is
    off or unreachable, returns reachable false instead.
    """
    try:
        manager = await get_tv_manager()
        return await manager.status()
    except Exception as e:
        raise _err(e, "check the TV status") from e


@function_tool()
async def tv_power(action: str = "toggle") -> dict[str, Any]:
    """Turn the Samsung TV on or off.

    Args:
        action: One of on, off, or toggle. Turning on uses Wake-on-LAN and may
            take several seconds before the screen lights up.
    """
    try:
        manager = await get_tv_manager()
        return await manager.power(action)
    except Exception as e:
        raise _err(e, f"turn the TV {action}") from e


@function_tool()
async def tv_volume(action: str, steps: int = 1) -> dict[str, Any]:
    """Change the TV volume.

    Args:
        action: One of up, down, mute, or unmute.
        steps: Number of volume steps to change for up or down. Defaults to 1.
    """
    try:
        manager = await get_tv_manager()
        return await manager.volume(action, steps=steps)
    except Exception as e:
        raise _err(e, f"change the volume {action}") from e


@function_tool()
async def tv_channel(action: str, number: int = 0) -> dict[str, Any]:
    """Change the TV channel.

    Args:
        action: One of up, down, or number.
        number: The channel number to tune when action is number.
    """
    try:
        manager = await get_tv_manager()
        return await manager.channel(action, number=number or None)
    except Exception as e:
        raise _err(e, f"change the channel {action}") from e


@function_tool()
async def tv_navigate(direction: str) -> dict[str, Any]:
    """Move around the TV menus and on-screen interface.

    Args:
        direction: One of up, down, left, right, enter, back, home, menu, exit,
            info, guide, or tools.
    """
    try:
        manager = await get_tv_manager()
        return await manager.navigate(direction)
    except Exception as e:
        raise _err(e, f"navigate {direction} on the TV") from e


@function_tool()
async def tv_playback(action: str) -> dict[str, Any]:
    """Control video playback on the TV.

    Args:
        action: One of play, pause, play_pause, stop, rewind, fast_forward, or
            record.
    """
    try:
        manager = await get_tv_manager()
        return await manager.playback(action)
    except Exception as e:
        raise _err(e, f"control TV playback ({action})") from e


@function_tool()
async def tv_launch_app(app: str) -> dict[str, Any]:
    """Open an app on the TV, such as Netflix, YouTube, Prime Video, Disney+,
    Spotify, Plex, or the Internet browser.

    Args:
        app: The app name to launch.
    """
    try:
        manager = await get_tv_manager()
        return await manager.launch_app(app)
    except Exception as e:
        raise _err(e, f"open {app} on the TV") from e


@function_tool()
async def tv_list_apps() -> dict[str, Any]:
    """List the apps installed on the TV and their app IDs."""
    try:
        manager = await get_tv_manager()
        return await manager.list_apps()
    except Exception as e:
        raise _err(e, "list the TV apps") from e


@function_tool()
async def tv_type_text(text: str) -> dict[str, Any]:
    """Type text into the on-screen field that is currently focused on the TV.

    Navigate to a search box first, then use this to enter the search text.

    Args:
        text: The text to type on the TV.
    """
    try:
        manager = await get_tv_manager()
        return await manager.type_text(text)
    except Exception as e:
        raise _err(e, "type text on the TV") from e


@function_tool()
async def tv_input(source: str) -> dict[str, Any]:
    """Switch the TV input or open the source list.

    Args:
        source: One of tv, hdmi, list, or hdmi1 through hdmi4. Prefer list when
            the user has a specific device, then use tv_navigate to choose it.
    """
    try:
        manager = await get_tv_manager()
        return await manager.input_source(source)
    except Exception as e:
        raise _err(e, f"switch the TV input to {source}") from e


@function_tool()
async def tv_key(key: str, times: int = 1, hold_seconds: float = 0.0) -> dict[str, Any]:
    """Send a specific remote key to the TV for anything the other tools don't cover.

    Args:
        key: A remote key such as KEY_POWER, KEY_VOLUP, KEY_CHUP, KEY_ENTER,
            KEY_RETURN, KEY_HOME, KEY_PLAY, KEY_FF, KEY_INFO, KEY_GUIDE,
            KEY_RED, KEY_GREEN, KEY_YELLOW, or KEY_BLUE.
        times: Number of times to press the key. Defaults to 1.
        hold_seconds: Hold the key for this many seconds instead of tapping it.
    """
    try:
        manager = await get_tv_manager()
        return await manager.send_key(key, times=times, hold_seconds=hold_seconds)
    except Exception as e:
        raise _err(e, f"send the {key} key to the TV") from e


@function_tool()
async def tv_open_browser(url: str) -> dict[str, Any]:
    """Open a specific web page in the TV's built-in browser.

    A full URL is required. To just open the browser with no page, use
    tv_launch_app with "Internet".

    Args:
        url: The web address to open, starting with http:// or https://.
    """
    try:
        manager = await get_tv_manager()
        return await manager.open_browser(url)
    except Exception as e:
        raise _err(e, f"open {url} in the TV browser") from e


TV_TOOLS = [
    tv_status,
    tv_power,
    tv_volume,
    tv_channel,
    tv_navigate,
    tv_playback,
    tv_launch_app,
    tv_list_apps,
    tv_type_text,
    tv_input,
    tv_key,
    tv_open_browser,
]
