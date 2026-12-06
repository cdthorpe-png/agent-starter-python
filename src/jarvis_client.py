"""Synchronous HTTP client for a compatible external Jarvis command service.

The LiveKit agent in this repository does not itself expose these HTTP routes.
"""

from typing import Any

import requests


class JarvisClient:
    """Call a service exposing POST /command and GET /status."""

    def __init__(self, base_url: str, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def send_command(self, command: str) -> Any:
        """Send a command and return the decoded JSON response."""
        response = requests.post(
            f"{self.base_url}/command",
            json={"command": command},
            headers=self.headers,
            timeout=30,
        )
        response.raise_for_status()
        return response.json()

    def get_status(self) -> Any:
        """Return the decoded JSON status response."""
        response = requests.get(
            f"{self.base_url}/status", headers=self.headers, timeout=10
        )
        response.raise_for_status()
        return response.json()
