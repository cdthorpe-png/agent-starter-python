"""Display active or established network connections on Windows."""

from __future__ import annotations

import os
import subprocess
import time
from datetime import datetime
from pathlib import Path


def get_netstat_output() -> str:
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


def filter_established(output: str) -> str:
    lines = output.splitlines()
    established = [
        line
        for line in lines
        if line.strip().split()[:1] and "ESTABLISHED" in line.upper().split()
    ]
    return "\n".join(established)


def show_connections(show_established_only: bool = False) -> str:
    output = get_netstat_output()
    if show_established_only:
        return filter_established(output)
    return output


def filter_listening(output: str) -> str:
    return "\n".join(
        line
        for line in output.splitlines()
        if line.strip().upper().split()[:1] and "LISTENING" in line.upper().split()
    )


def filter_udp(output: str) -> str:
    return "\n".join(
        line for line in output.splitlines() if line.strip().upper().startswith("UDP")
    )


def get_connection_summary(output: str) -> str:
    counts = {"TCP": 0, "UDP": 0, "ESTABLISHED": 0, "LISTENING": 0}
    for line in output.splitlines():
        words = line.strip().upper().split()
        if not words:
            continue
        if words[0] == "TCP":
            counts["TCP"] += 1
        elif words[0] == "UDP":
            counts["UDP"] += 1
        if "ESTABLISHED" in words:
            counts["ESTABLISHED"] += 1
        if "LISTENING" in words:
            counts["LISTENING"] += 1

    return (
        f"TCP connections: {counts['TCP']}\n"
        f"UDP connections: {counts['UDP']}\n"
        f"Established TCP connections: {counts['ESTABLISHED']}\n"
        f"Listening TCP ports: {counts['LISTENING']}"
    )


def identify_applications_by_pid(output: str) -> str:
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


def monitor_connections(refresh_seconds: float = 5.0) -> None:
    print("Monitoring connections. Press Ctrl+C to stop.")
    try:
        while True:
            os.system("cls")
            print(f"Live Network Connections - {datetime.now():%Y-%m-%d %H:%M:%S}")
            print(show_connections())
            time.sleep(refresh_seconds)
    except KeyboardInterrupt:
        print("\nStopped live connection monitoring.")


def generate_report(output_dir: Path | None = None) -> Path:
    output = get_netstat_output()
    report_dir = output_dir or Path.cwd()
    report_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report_path = report_dir / f"network_connections_report-{timestamp}.txt"
    report_path.write_text(
        "\n".join(
            [
                f"Network Connections Report - {datetime.now():%Y-%m-%d %H:%M:%S}",
                "",
                "Summary",
                get_connection_summary(output),
                "",
                "Established Connections",
                filter_established(output) or "No established connections found.",
                "",
                "Listening Ports",
                filter_listening(output) or "No listening ports found.",
                "",
                "UDP Connections",
                filter_udp(output) or "No UDP connections found.",
                "",
                "All Active Connections",
                output,
            ]
        ),
        encoding="utf-8",
    )
    return report_path


def open_resource_monitor() -> None:
    subprocess.Popen(["resmon.exe"])


def print_menu() -> None:
    print("\nNetwork Connections")
    print("1 - View All Active Network Connections")
    print("2 - View Established Connections")
    print("3 - View Listening Ports")
    print("4 - View UDP Connections")
    print("5 - Identify Applications by PID")
    print("6 - View Network Connection Summary")
    print("7 - Monitor Connections Live")
    print("8 - Generate Network Connections Report")
    print("9 - Open Windows Resource Monitor")
    print("10 - Exit")


def main() -> int:
    while True:
        print_menu()
        choice = input("Select an option: ").strip()

        if choice == "1":
            try:
                print("\nActive Network Connections:")
                print(show_connections())
            except RuntimeError as error:
                print(error)
        elif choice == "2":
            try:
                output = show_connections(show_established_only=True)
                print("\nEstablished Connections:")
                if output:
                    print(output)
                else:
                    print("No established connections found.")
            except RuntimeError as error:
                print(error)
        elif choice == "3":
            try:
                output = filter_listening(get_netstat_output())
                print("\nListening Ports:")
                print(output if output else "No listening ports found.")
            except RuntimeError as error:
                print(error)
        elif choice == "4":
            try:
                output = filter_udp(get_netstat_output())
                print("\nUDP Connections:")
                print(output if output else "No UDP connections found.")
            except RuntimeError as error:
                print(error)
        elif choice == "5":
            try:
                output = identify_applications_by_pid(get_netstat_output())
                print("\nApplications by PID:")
                print(output)
            except RuntimeError as error:
                print(error)
        elif choice == "6":
            try:
                print("\nNetwork Connection Summary:")
                print(get_connection_summary(get_netstat_output()))
            except RuntimeError as error:
                print(error)
        elif choice == "7":
            monitor_connections()
        elif choice == "8":
            try:
                report_path = generate_report()
                print(f"\nReport generated: {report_path}")
            except (OSError, RuntimeError) as error:
                print(f"Unable to generate report: {error}")
        elif choice == "9":
            try:
                open_resource_monitor()
                print("\nWindows Resource Monitor launched.")
            except OSError as error:
                print(f"Unable to open Resource Monitor: {error}")
        elif choice == "10":
            return 0
        else:
            print("Invalid selection. Enter 1 through 10.")


if __name__ == "__main__":
    raise SystemExit(main())
