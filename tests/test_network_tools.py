from unittest.mock import patch

import pytest
from livekit.agents import ToolError

import network_tools

NETSTAT_OUTPUT = """\
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    127.0.0.1:5000         127.0.0.1:6000         ESTABLISHED     123
  TCP    127.0.0.1:5001         127.0.0.1:6001         LISTENING       456
  UDP    127.0.0.1:5353         *:*                                789
"""


async def test_network_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(network_tools, "_run_netstat", lambda: NETSTAT_OUTPUT)

    result = await network_tools.network_connections("summary")

    assert result["ok"] is True
    assert result["summary"] == {
        "tcp": 2,
        "udp": 1,
        "established": 1,
        "listening": 1,
    }


async def test_network_established_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(network_tools, "_run_netstat", lambda: NETSTAT_OUTPUT)

    result = await network_tools.network_connections("established")

    assert "ESTABLISHED" in result["output"]
    assert "LISTENING" not in result["output"]


async def test_network_resource_monitor_launches_resmon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with patch.object(network_tools.subprocess, "Popen") as popen:
        result = await network_tools.network_connections("resource_monitor")

    popen.assert_called_once_with(["resmon.exe"])
    assert result == {"ok": True, "launched": "resource_monitor"}


async def test_network_rejects_unknown_action() -> None:
    with pytest.raises(ToolError, match="Action must be"):
        await network_tools.network_connections("delete_everything")
