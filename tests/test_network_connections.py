import importlib.util
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "network_connections.py"
SPEC = importlib.util.spec_from_file_location("network_connections", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
network_connections = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(network_connections)

filter_established = network_connections.filter_established
filter_listening = network_connections.filter_listening
filter_udp = network_connections.filter_udp
get_connection_summary = network_connections.get_connection_summary
get_netstat_output = network_connections.get_netstat_output
identify_applications_by_pid = network_connections.identify_applications_by_pid
generate_report = network_connections.generate_report
open_resource_monitor = network_connections.open_resource_monitor


NETSTAT_OUTPUT = """\
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    127.0.0.1:5000         127.0.0.1:6000         ESTABLISHED     123
  TCP    127.0.0.1:5001         127.0.0.1:6001         LISTENING       456
  UDP    127.0.0.1:5353         *:*                                789
"""


def test_filter_established_returns_only_established_lines() -> None:
    assert filter_established(NETSTAT_OUTPUT) == (
        "  TCP    127.0.0.1:5000         127.0.0.1:6000         ESTABLISHED     123"
    )


def test_filter_listening_returns_only_listening_lines() -> None:
    assert filter_listening(NETSTAT_OUTPUT).endswith("LISTENING       456")


def test_filter_udp_returns_only_udp_lines() -> None:
    assert filter_udp(NETSTAT_OUTPUT).startswith("  UDP")
    assert "TCP" not in filter_udp(NETSTAT_OUTPUT)


def test_get_connection_summary_counts_connection_states() -> None:
    assert get_connection_summary(NETSTAT_OUTPUT) == (
        "TCP connections: 2\n"
        "UDP connections: 1\n"
        "Established TCP connections: 1\n"
        "Listening TCP ports: 1"
    )


def test_identify_applications_by_pid_queries_unique_pids() -> None:
    result = subprocess.CompletedProcess(
        args=["tasklist"],
        returncode=0,
        stdout='"test.exe","123","Console","1","1 MB"',
        stderr="",
    )
    with patch.object(
        network_connections.subprocess, "run", return_value=result
    ) as run:
        output = identify_applications_by_pid(NETSTAT_OUTPUT)

    assert "test.exe" in output
    assert run.call_count == 3


def test_get_netstat_output_runs_netstat() -> None:
    result = subprocess.CompletedProcess(
        args=["netstat", "-ano"],
        returncode=0,
        stdout=NETSTAT_OUTPUT,
        stderr="",
    )
    with patch.object(
        network_connections.subprocess, "run", return_value=result
    ) as run:
        assert get_netstat_output() == NETSTAT_OUTPUT

    run.assert_called_once_with(
        ["netstat", "-ano"],
        capture_output=True,
        text=True,
        check=False,
    )


def test_get_netstat_output_reports_command_failure() -> None:
    result = subprocess.CompletedProcess(
        args=["netstat", "-ano"],
        returncode=1,
        stdout="",
        stderr="access denied",
    )
    with (
        patch.object(network_connections.subprocess, "run", return_value=result),
        pytest.raises(RuntimeError, match="Unable to retrieve network connections"),
    ):
        get_netstat_output()


def test_generate_report_writes_report_file() -> None:
    with (
        tempfile.TemporaryDirectory() as temp_dir,
        patch.object(
            network_connections,
            "get_netstat_output",
            return_value=NETSTAT_OUTPUT,
        ),
    ):
        report_path = generate_report(Path(temp_dir))
        report = report_path.read_text(encoding="utf-8")
        assert report_path.exists()
        assert "Network Connections Report" in report
        assert "Established Connections" in report
        assert "ESTABLISHED     123" in report


def test_open_resource_monitor_launches_resmon() -> None:
    with patch.object(network_connections.subprocess, "Popen") as popen:
        open_resource_monitor()

    popen.assert_called_once_with(["resmon.exe"])
