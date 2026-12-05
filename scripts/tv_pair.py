"""Pair with a Samsung TV and save the access token.

Run this once from the project root:

    uv run python scripts/tv_pair.py

The TV shows a permission prompt. Use its remote to choose Allow. The token is
saved to SAMSUNG_TV_TOKEN_FILE and reused by the agent.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

from tv_manager import SamsungTVManager  # noqa: E402


async def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env.local")
    tv = SamsungTVManager()
    if not tv.configured:
        print("SAMSUNG_TV_HOST is not set in .env.local.")
        return 1

    print(f"Connecting to Samsung TV at {tv.host}:{tv.port} ...")
    print("If the TV shows a permission prompt, choose Allow with its remote.")
    try:
        await tv.connect()
    except Exception as e:
        print(f"Connection failed: {e}")
        return 1

    print(f"Paired. Token saved to {tv.token_file}")
    status = await tv.status()
    print(f"Status: {status}")

    try:
        apps = await tv.list_apps()
        names = ", ".join(app["name"] for app in apps.get("apps", []))
        print(f"Apps ({apps.get('count', 0)}, source={apps.get('source')}): {names}")
    except Exception as e:
        print(f"Could not read the app list: {e}")

    await tv.close()
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
