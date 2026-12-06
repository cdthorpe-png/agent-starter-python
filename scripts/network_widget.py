"""Desktop widget for Jarvis network connection monitoring."""

from __future__ import annotations

import importlib.util
import subprocess
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from typing import Any


def _load_network_tools() -> Any:
    src_dir = Path(__file__).resolve().parents[1] / "src"
    spec = importlib.util.spec_from_file_location(
        "network_tools_widget", src_dir / "network_tools.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load network tools")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


network_tools = _load_network_tools()


class NetworkWidget:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self._refresh_job: str | None = None
        self.root.title("Jarvis Network")
        self.root.geometry("430x520")
        self.root.minsize(390, 480)
        self.root.configure(bg="#10131a")

        header = tk.Frame(root, bg="#10131a")
        header.pack(fill="x", padx=16, pady=(16, 10))

        tk.Label(
            header,
            text="NETWORK",
            fg="#8ea2ff",
            bg="#10131a",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        self.status_label = tk.Label(
            header,
            text="Connecting...",
            fg="#f4f6ff",
            bg="#10131a",
            font=("Segoe UI", 18, "bold"),
        )
        self.status_label.pack(anchor="w")
        self.updated_label = tk.Label(
            header,
            text="",
            fg="#8b95a7",
            bg="#10131a",
            font=("Segoe UI", 9),
        )
        self.updated_label.pack(anchor="w")

        cards = tk.Frame(root, bg="#10131a")
        cards.pack(fill="x", padx=16)
        self.cards: dict[str, tk.Label] = {}
        for label, key in (
            ("TCP", "tcp"),
            ("UDP", "udp"),
            ("ESTABLISHED", "established"),
            ("LISTENING", "listening"),
        ):
            card = tk.Frame(cards, bg="#191f2b")
            card.pack(side="left", expand=True, fill="both", padx=(0, 8))
            value = tk.Label(
                card,
                text="--",
                fg="#f4f6ff",
                bg="#191f2b",
                font=("Segoe UI", 20, "bold"),
            )
            value.pack(pady=(12, 0))
            tk.Label(
                card,
                text=label,
                fg="#8b95a7",
                bg="#191f2b",
                font=("Segoe UI", 8, "bold"),
            ).pack(pady=(0, 10))
            self.cards[key] = value

        detail = tk.Frame(root, bg="#10131a")
        detail.pack(fill="both", expand=True, padx=16, pady=12)
        tk.Label(
            detail,
            text="ESTABLISHED CONNECTIONS",
            fg="#8b95a7",
            bg="#10131a",
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")
        self.connections = tk.Text(
            detail,
            height=12,
            bg="#191f2b",
            fg="#dce3f5",
            insertbackground="#dce3f5",
            relief="flat",
            padx=10,
            pady=10,
            font=("Consolas", 9),
        )
        self.connections.pack(fill="both", expand=True, pady=(6, 10))

        actions = tk.Frame(root, bg="#10131a")
        actions.pack(fill="x", padx=16, pady=(0, 16))
        tk.Button(
            actions,
            text="Refresh",
            command=self.refresh,
            bg="#2f5bea",
            fg="white",
            activebackground="#4671ed",
            relief="flat",
            padx=12,
            pady=8,
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        tk.Button(
            actions,
            text="Report",
            command=self.generate_report,
            bg="#262d3a",
            fg="#dce3f5",
            activebackground="#343d4d",
            relief="flat",
            padx=12,
            pady=8,
        ).pack(side="left", fill="x", expand=True, padx=6)
        tk.Button(
            actions,
            text="Resource Monitor",
            command=self.open_resource_monitor,
            bg="#262d3a",
            fg="#dce3f5",
            activebackground="#343d4d",
            relief="flat",
            padx=12,
            pady=8,
        ).pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.refresh()
        self.schedule_refresh()

    def schedule_refresh(self) -> None:
        if self._refresh_job is not None:
            self.root.after_cancel(self._refresh_job)
        self._refresh_job = self.root.after(5000, self.refresh_then_schedule)

    def refresh_then_schedule(self) -> None:
        self.refresh()
        self.schedule_refresh()

    def refresh(self) -> None:
        try:
            output = network_tools._run_netstat()
            summary = network_tools._summary(output)
            established = network_tools._filter_established(output)
            for key, value in summary.items():
                self.cards[key].configure(text=str(value))
            self.status_label.configure(text="Connected")
            self.updated_label.configure(text=f"Updated {datetime.now():%I:%M:%S %p}")
            self.connections.delete("1.0", "end")
            self.connections.insert(
                "1.0",
                established if established else "No established connections.",
            )
        except Exception as error:
            self.status_label.configure(text="Unavailable")
            self.updated_label.configure(text=str(error))

    def generate_report(self) -> None:
        try:
            report_dir = Path.cwd() / "network_reports"
            report_dir.mkdir(parents=True, exist_ok=True)
            output = network_tools._run_netstat()
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            report_path = report_dir / f"network_connections_report-{timestamp}.txt"
            report_path.write_text(output, encoding="utf-8")
            messagebox.showinfo(
                "Jarvis Network",
                f"Report saved:\n{report_path.resolve()}",
                parent=self.root,
            )
        except Exception as error:
            messagebox.showerror(
                "Jarvis Network",
                f"Could not generate report:\n{error}",
                parent=self.root,
            )

    def open_resource_monitor(self) -> None:
        try:
            subprocess.Popen(["resmon.exe"])
        except OSError as error:
            messagebox.showerror(
                "Jarvis Network",
                f"Could not open Resource Monitor:\n{error}",
                parent=self.root,
            )


def main() -> int:
    root = tk.Tk()
    NetworkWidget(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
