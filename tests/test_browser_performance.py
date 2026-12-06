from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from playwright.async_api import async_playwright

from browser_manager import BrowserManager, _clamp_text


async def _old_query(page, selector, max_items):
    locator = page.locator(selector)
    count = await locator.count()
    items = []
    for i in range(min(count, max_items)):
        item = locator.nth(i)
        try:
            items.append(
                {
                    "index": i,
                    "text": _clamp_text(await item.inner_text(), 200),
                    "tag": await item.evaluate("el => el.tagName.toLowerCase()"),
                    "href": await item.get_attribute("href"),
                }
            )
        except Exception:
            items.append({"index": i})
    return count, items


async def test_query_elements_matches_original_browser_behavior():
    async with async_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")

    manager = BrowserManager(headless=True, browser_type="chromium", user_data_dir="")
    try:
        page = await manager.ensure_started()
        await page.set_content(
            """
            <a href="/a"> Hello   <b>world</b> </a>
            <a>Second&nbsp;link</a><div hidden>Hidden text</div>
            <svg><circle></circle></svg><p>"""
            + "long " * 100
            + """</p>
        """
        )
        for selector, limit in [
            ("a", 30),
            ("*", 30),
            ("p", 1),
            ("a", 1),
            ("a", 0),
            ("a", -1),
            (".missing", 30),
        ]:
            count, expected = await _old_query(page, selector, limit)
            result = await manager.query_elements(f"css={selector}", limit)
            assert result == {
                "target": f"css={selector}",
                "count": count,
                "items": expected,
                "url": page.url,
            }
    finally:
        await manager.close()


async def test_query_elements_falls_back_when_batch_fails():
    manager = BrowserManager()
    page = MagicMock()
    page.url = "https://example.test/"
    locator = MagicMock()
    locator.count = AsyncMock(return_value=2)
    locator.evaluate_all = AsyncMock(side_effect=RuntimeError("batch failed"))
    first = MagicMock()
    first.inner_text = AsyncMock(return_value=" hello   world ")
    first.evaluate = AsyncMock(return_value="a")
    first.get_attribute = AsyncMock(return_value="/path")
    second = MagicMock()
    second.inner_text = AsyncMock(side_effect=RuntimeError("element disappeared"))
    locator.nth.side_effect = [first, second]
    manager.page = AsyncMock(return_value=page)
    manager._ensure_page_locked = AsyncMock(return_value=page)
    manager._target_locator = MagicMock(return_value=locator)
    result = await manager.query_elements("css=a")
    assert result["items"] == [
        {"index": 0, "text": "hello world", "tag": "a", "href": "/path"},
        {"index": 1},
    ]
    assert result["count"] == 2
