from __future__ import annotations

import asyncio
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from livekit.agents import ToolError, function_tool


def _run_netstat() -> str:
    result = subprocess.run(
        ["netstat", "-ano"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        error = result.stderr.strip() or "Unknown netstat error"
        raise RuntimeError(f"Unable to retrieve network connections: {error}")
    return result.stdout


def _filter_established(output: str) -> str:
    return "\n".join(
        line for line in output.splitlines() if "ESTABLISHED" in line.upper().split()
    )


def _filter_listening(output: str) -> str:
    return "\n".join(
        line for line in output.splitlines() if "LISTENING" in line.upper().split()
    )


def _filter_udp(output: str) -> str:
    return "\n".join(
        line for line in output.splitlines() if line.strip().upper().startswith("UDP")
    )


def _summary(output: str) -> dict[str, int]:
    summary = {"tcp": 0, "udp": 0, "established": 0, "listening": 0}
    for line in output.splitlines():
        words = line.strip().upper().split()
        if not words:
            continue
        if words[0] == "TCP":
            summary["tcp"] += 1
        elif words[0] == "UDP":
            summary["udp"] += 1
        if "ESTABLISHED" in words:
            summary["established"] += 1
        if "LISTENING" in words:
            summary["listening"] += 1
    return summary


def _identify_pids(output: str) -> str:
    pids = set()
    for line in output.splitlines():
        words = line.strip().split()
        if words and words[0].upper() in {"TCP", "UDP"}:
            try:
                pids.add(int(words[-1]))
            except ValueError:
                continue

    if not pids:
        return "No process IDs found."

    rows = []
    for pid in sorted(pids):
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            task = result.stdout.strip()
            rows.append(task if task else f'PID {pid}: "No application found"')
        else:
            rows.append(f"PID {pid}: Unable to query process")
    return "\n".join(rows)


@function_tool()
async def network_connections(action: str = "summary") -> dict[str, Any]:
    """View and manage this computer's network connections.

    Args:
        action: One of all, established, listening, udp, pid, summary, monitor,
            report, or resource_monitor.
    """
    try:
        if action not in {
            "all",
            "established",
            "listening",
            "udp",
            "pid",
            "summary",
            "monitor",
            "report",
            "resource_monitor",
        }:
            raise ValueError(
                "Action must be all, established, listening, udp, pid, summary, "
                "monitor, report, or resource_monitor."
            )

        if action == "resource_monitor":
            await asyncio.to_thread(subprocess.Popen, ["resmon.exe"])
            return {"ok": True, "launched": "resource_monitor"}

        output = await asyncio.to_thread(_run_netstat)

        if action == "all":
            return {"ok": True, "action": action, "output": output}
        if action == "established":
            filtered = _filter_established(output)
            return {"ok": True, "action": action, "output": filtered or "None"}
        if action == "listening":
            filtered = _filter_listening(output)
            return {"ok": True, "action": action, "output": filtered or "None"}
        if action == "udp":
            filtered = _filter_udp(output)
            return {"ok": True, "action": action, "output": filtered or "None"}
        if action == "pid":
            return {
                "ok": True,
                "action": action,
                "output": await asyncio.to_thread(_identify_pids, output),
            }
        if action == "monitor":
            return {
                "ok": True,
                "action": action,
                "timestamp": datetime.now().isoformat(),
                "summary": _summary(output),
                "output": _filter_established(output) or "None",
            }
        if action == "summary":
            return {"ok": True, "action": action, "summary": _summary(output)}

        report_dir = Path("network_reports")
        await asyncio.to_thread(report_dir.mkdir, parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        report_path = report_dir / f"network_connections_report-{timestamp}.txt"
        report = "\n".join(
            [
                f"Network Connections Report - {datetime.now():%Y-%m-%d %H:%M:%S}",
                "",
                "Summary",
                "\n".join(f"{key}: {value}" for key, value in _summary(output).items()),
                "",
                "Established Connections",
                _filter_established(output) or "No established connections found.",
                "",
                "Listening Ports",
                _filter_listening(output) or "No listening ports found.",
                "",
                "UDP Connections",
                _filter_udp(output) or "No UDP connections found.",
                "",
                "All Active Connections",
                output,
            ]
        )
        await asyncio.to_thread(report_path.write_text, report, encoding="utf-8")
        return {
            "ok": True,
            "action": action,
            "report_path": str(report_path.resolve()),
        }
    except (OSError, RuntimeError, ValueError) as error:
        raise ToolError(f"Network action failed: {error}") from error


NETWORK_TOOLS = [network_connections]
