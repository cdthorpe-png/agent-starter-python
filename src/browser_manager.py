from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.async_api import (
    Browser,
    BrowserContext,
    Download,
    Page,
    Playwright,
    async_playwright,
)

logger = logging.getLogger("browser")

_DEFAULT_TIMEOUT_MS = int(os.getenv("BROWSER_TIMEOUT_MS", "15000"))
_ALLOWED_SCHEMES = {
    s.strip().lower()
    for s in os.getenv("BROWSER_ALLOWED_URL_SCHEMES", "http,https").split(",")
    if s.strip()
}
_ARTIFACTS_DIR = Path(os.getenv("BROWSER_ARTIFACTS_DIR", "browser_artifacts"))
_MAX_TEXT = 4000
_MAX_ELEMENTS = 30
_MAX_NETWORK = 200


def _truthy(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off"}


def _clamp_text(text: str, limit: int = _MAX_TEXT) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _safe_name(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._") or "artifact"
    return name[:120]


def _ensure_artifacts_dir() -> Path:
    _ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    return _ARTIFACTS_DIR


@dataclass
class NetworkEntry:
    timestamp: float
    method: str
    url: str
    resource_type: str
    status: int | None = None
    ok: bool | None = None
    failure: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "url": self.url,
            "resource_type": self.resource_type,
            "status": self.status,
            "ok": self.ok,
            "failure": self.failure,
        }


@dataclass
class BrowserManager:
    playwright: Playwright | None = None
    browser: Browser | None = None
    context: BrowserContext | None = None
    pages: list[Page] = field(default_factory=list)
    active_page_index: int = -1
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    headless: bool = field(
        default_factory=lambda: _truthy(os.getenv("BROWSER_HEADLESS"), True)
    )
    browser_type: str = field(
        default_factory=lambda: os.getenv("BROWSER_TYPE", "chromium").lower()
    )
    slow_mo_ms: int = field(
        default_factory=lambda: int(os.getenv("BROWSER_SLOW_MO_MS", "0"))
    )
    timeout_ms: int = field(default_factory=lambda: _DEFAULT_TIMEOUT_MS)
    user_data_dir: str = field(
        default_factory=lambda: os.getenv("BROWSER_USER_DATA_DIR", "")
    )
    last_dialog: dict[str, Any] | None = None
    last_dialog_action: str = "dismiss"
    last_prompt_text: str = ""
    downloads: list[dict[str, Any]] = field(default_factory=list)
    network_log: list[NetworkEntry] = field(default_factory=list)
    network_logging_enabled: bool = False
    _route_handlers: dict[str, Any] = field(default_factory=dict)
    _background_tasks: set[asyncio.Task[Any]] = field(default_factory=set)

    @property
    def is_open(self) -> bool:
        return self.context is not None and self.playwright is not None

    async def ensure_started(
        self, headless: bool | None = None, browser_type: str | None = None
    ) -> Page:
        async with self.lock:
            if self.is_open:
                return await self._ensure_page_locked()
            self.headless = self.headless if headless is None else headless
            self.browser_type = (browser_type or self.browser_type).lower()
            self.playwright = await async_playwright().start()
            launcher = getattr(self.playwright, self.browser_type, None)
            if launcher is None:
                raise ValueError(f"Unsupported browser type: {self.browser_type}")
            launch_args: dict[str, Any] = {
                "headless": self.headless,
                "slow_mo": self.slow_mo_ms,
            }
            if self.user_data_dir:
                data_dir = Path(self.user_data_dir).expanduser().resolve()
                data_dir.mkdir(parents=True, exist_ok=True)
                self.context = await launcher.launch_persistent_context(
                    str(data_dir), **launch_args
                )
                self.browser = None
                self.pages = list(self.context.pages)
            else:
                self.browser = await launcher.launch(**launch_args)
                self.context = await self.browser.new_context(accept_downloads=True)
                self.pages = []
            assert self.context is not None
            self.context.set_default_timeout(self.timeout_ms)
            self.context.set_default_navigation_timeout(self.timeout_ms)
            self.context.on("page", self._on_page)
            self.context.on("download", self._on_download)
            for page in list(self.context.pages):
                self._attach_page(page)
            if not self.pages:
                page = await self.context.new_page()
                self._attach_page(page)
            self.active_page_index = len(self.pages) - 1
            return self.pages[self.active_page_index]

    def _attach_page(self, page: Page) -> None:
        if page not in self.pages:
            self.pages.append(page)
        page.on("dialog", self._on_dialog)
        page.on("request", self._on_request)
        page.on("response", self._on_response)
        page.on("requestfailed", self._on_request_failed)
        page.on("close", lambda: self._on_page_close(page))

    def _on_page(self, page: Page) -> None:
        self._attach_page(page)
        self.active_page_index = self.pages.index(page)

    def _on_page_close(self, page: Page) -> None:
        if page in self.pages:
            idx = self.pages.index(page)
            self.pages.remove(page)
            if not self.pages:
                self.active_page_index = -1
            elif self.active_page_index >= len(self.pages):
                self.active_page_index = len(self.pages) - 1
            elif idx < self.active_page_index:
                self.active_page_index -= 1

    def _on_download(self, download: Download) -> None:
        entry = {
            "suggested_filename": download.suggested_filename,
            "url": download.url,
            "path": None,
            "status": "started",
        }
        self.downloads.append(entry)
        if len(self.downloads) > 50:
            self.downloads = self.downloads[-50:]

        async def _save() -> None:
            try:
                target = (
                    _ensure_artifacts_dir()
                    / f"{int(time.time())}_{_safe_name(download.suggested_filename)}"
                )
                await download.save_as(str(target))
                entry["path"] = str(target)
                entry["status"] = "saved"
            except Exception as e:
                entry["status"] = f"error: {e}"

        task = asyncio.create_task(_save())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    def _on_dialog(self, dialog: Any) -> None:
        self.last_dialog = {
            "type": dialog.type,
            "message": dialog.message,
            "default_value": dialog.default_value,
        }
        task = asyncio.create_task(self._handle_dialog(dialog))
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def _handle_dialog(self, dialog: Any) -> None:
        try:
            if self.last_dialog_action == "accept":
                await dialog.accept(self.last_prompt_text or None)
            else:
                await dialog.dismiss()
        except Exception:
            logger.exception("Failed handling dialog")

    def _on_request(self, request: Any) -> None:
        if not self.network_logging_enabled:
            return
        self.network_log.append(
            NetworkEntry(
                time.time(), request.method, request.url, request.resource_type
            )
        )
        if len(self.network_log) > _MAX_NETWORK:
            self.network_log = self.network_log[-_MAX_NETWORK:]

    def _match_network_entry(self, request: Any) -> NetworkEntry | None:
        for entry in reversed(self.network_log):
            if (
                entry.url == request.url
                and entry.method == request.method
                and entry.status is None
            ):
                return entry
        return None

    def _on_response(self, response: Any) -> None:
        if not self.network_logging_enabled:
            return
        entry = self._match_network_entry(response.request)
        if entry:
            entry.status = response.status
            entry.ok = response.ok

    def _on_request_failed(self, request: Any) -> None:
        if not self.network_logging_enabled:
            return
        entry = self._match_network_entry(request)
        if entry:
            entry.failure = request.failure

    async def _ensure_page_locked(self) -> Page:
        if not self.is_open or self.context is None:
            raise RuntimeError("Browser is not open")
        self.pages = [p for p in self.pages if not p.is_closed()]
        if not self.pages:
            page = await self.context.new_page()
            self._attach_page(page)
            self.active_page_index = 0
        if self.active_page_index < 0 or self.active_page_index >= len(self.pages):
            self.active_page_index = len(self.pages) - 1
        return self.pages[self.active_page_index]

    async def page(self) -> Page:
        if not self.is_open:
            return await self.ensure_started()
        async with self.lock:
            return await self._ensure_page_locked()

    def _validate_url(self, url: str) -> str:
        url = url.strip()
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            url = "https://" + url
        scheme = url.split(":", 1)[0].lower()
        if scheme not in _ALLOWED_SCHEMES:
            raise ValueError(f"URL scheme '{scheme}' is not allowed")
        return url

    async def close(self) -> None:
        async with self.lock:
            ctx = self.context
            browser = self.browser
            pw = self.playwright
            self.context = None
            self.browser = None
            self.playwright = None
            self.pages = []
            self.active_page_index = -1
            self.network_log.clear()
            self._route_handlers.clear()
            for c, name in ((ctx, "context"), (browser, "browser")):
                if c is not None:
                    try:
                        await c.close()
                    except Exception:
                        logger.exception("Error closing %s", name)
            if pw is not None:
                try:
                    await pw.stop()
                except Exception:
                    logger.exception("Error stopping Playwright")

    async def status(self) -> dict[str, Any]:
        if not self.is_open:
            return {
                "open": False,
                "browser_type": self.browser_type,
                "headless": self.headless,
            }
        async with self.lock:
            page = await self._ensure_page_locked()
            return {
                "open": True,
                "browser_type": self.browser_type,
                "headless": self.headless,
                "tabs": len(self.pages),
                "active_tab_index": self.active_page_index,
                "url": page.url,
                "title": await page.title(),
            }

    async def new_tab(self, url: str | None = None) -> dict[str, Any]:
        await self.ensure_started()
        async with self.lock:
            assert self.context is not None
            page = await self.context.new_page()
            self._attach_page(page)
            self.active_page_index = self.pages.index(page)
        if url:
            await self.goto(url)
        return await self.page_info()

    async def list_tabs(self) -> list[dict[str, Any]]:
        if not self.is_open:
            return []
        async with self.lock:
            self.pages = [p for p in self.pages if not p.is_closed()]
            result = []
            for i, p in enumerate(self.pages):
                try:
                    title = await p.title()
                except Exception:
                    title = ""
                result.append(
                    {
                        "index": i,
                        "active": i == self.active_page_index,
                        "url": p.url,
                        "title": title,
                    }
                )
            return result

    async def switch_tab(self, index: int) -> dict[str, Any]:
        await self.ensure_started()
        async with self.lock:
            if index < 0 or index >= len(self.pages):
                raise ValueError(f"Tab index {index} is out of range")
            self.active_page_index = index
            page = self.pages[index]
            await page.bring_to_front()
        return await self.page_info()

    async def close_tab(self, index: int | None = None) -> dict[str, Any]:
        await self.ensure_started()
        async with self.lock:
            if index is None:
                index = self.active_page_index
            if index < 0 or index >= len(self.pages):
                raise ValueError(f"Tab index {index} is out of range")
            page = self.pages[index]
            await page.close()
            self.pages = [p for p in self.pages if not p.is_closed()]
            if not self.pages:
                assert self.context is not None
                page = await self.context.new_page()
                self._attach_page(page)
            self.active_page_index = min(max(0, index), len(self.pages) - 1)
        return await self.status()

    async def goto(
        self, url: str, wait_until: str = "domcontentloaded"
    ) -> dict[str, Any]:
        await self.ensure_started()
        safe_url = self._validate_url(url)
        async with self.lock:
            page = await self._ensure_page_locked()
            response = await page.goto(safe_url, wait_until=wait_until)
            return {
                "url": page.url,
                "title": await page.title(),
                "status": response.status if response else None,
            }

    async def page_info(self) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            return {"url": page.url, "title": await page.title()}

    def _locator_from_scope(self, scope: Any, target: str):
        t = target.strip()
        m = re.match(
            r"^(role|text|label|placeholder|alt|title|testid|css|xpath)=(.*)$", t, re.I
        )
        if m:
            kind, value = m.group(1).lower(), m.group(2).strip()
            if kind == "role":
                if ":" in value:
                    role, name = value.split(":", 1)
                    return scope.get_by_role(role.strip(), name=name.strip())
                return scope.get_by_role(value)
            if kind == "text":
                return scope.get_by_text(value)
            if kind == "label":
                return scope.get_by_label(value)
            if kind == "placeholder":
                return scope.get_by_placeholder(value)
            if kind == "alt":
                return scope.get_by_alt_text(value)
            if kind == "title":
                return scope.get_by_title(value)
            if kind == "testid":
                return scope.get_by_test_id(value)
            if kind == "css":
                return scope.locator(value)
            if kind == "xpath":
                return scope.locator(f"xpath={value}")
        if t.startswith("//") or t.startswith("(//"):
            return scope.locator(f"xpath={t}")
        return scope.locator(t)

    def _target_locator(
        self, page: Page, target: str, frame_selector: str | None = None
    ):
        scope: Any = page.frame_locator(frame_selector) if frame_selector else page
        return self._locator_from_scope(scope, target)

    async def locator_action(
        self,
        target: str,
        action: str,
        frame_selector: str | None = None,
        timeout_ms: int | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            locator = self._target_locator(page, target, frame_selector).first
            if action == "click":
                await locator.click(
                    timeout=timeout_ms,
                    button=kwargs.get("button", "left"),
                    click_count=kwargs.get("click_count", 1),
                )
            elif action == "dblclick":
                await locator.dblclick(timeout=timeout_ms)
            elif action == "hover":
                await locator.hover(timeout=timeout_ms)
            elif action == "fill":
                await locator.fill(str(kwargs.get("value", "")), timeout=timeout_ms)
            elif action == "type":
                await locator.type(
                    str(kwargs.get("text", "")),
                    delay=kwargs.get("delay_ms"),
                    timeout=timeout_ms,
                )
            elif action == "press":
                await locator.press(str(kwargs.get("key", "Enter")), timeout=timeout_ms)
            elif action == "check":
                await locator.check(timeout=timeout_ms)
            elif action == "uncheck":
                await locator.uncheck(timeout=timeout_ms)
            elif action == "select":
                result = await locator.select_option(
                    kwargs.get("values") or [], timeout=timeout_ms
                )
                return {
                    "ok": True,
                    "action": action,
                    "target": target,
                    "selected": result,
                    "url": page.url,
                }
            elif action == "scroll_into_view":
                await locator.scroll_into_view_if_needed(timeout=timeout_ms)
            else:
                raise ValueError(f"Unsupported action: {action}")
            return {
                "ok": True,
                "action": action,
                "target": target,
                "url": page.url,
                "title": await page.title(),
            }

    async def drag_and_drop(self, source: str, target: str) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            await page.locator(source).first.drag_to(page.locator(target).first)
            return {"ok": True, "source": source, "target": target, "url": page.url}

    async def scroll(
        self, direction: str = "down", amount: int = 800
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            direction = direction.lower()
            dx, dy = 0, 0
            if direction == "down":
                dy = amount
            elif direction == "up":
                dy = -amount
            elif direction == "right":
                dx = amount
            elif direction == "left":
                dx = -amount
            else:
                raise ValueError("direction must be up, down, left, or right")
            await page.mouse.wheel(dx, dy)
            return {
                "ok": True,
                "direction": direction,
                "amount": amount,
                "url": page.url,
            }

    async def wait_for(
        self,
        selector: str | None = None,
        text: str | None = None,
        load_state: str | None = None,
        timeout_ms: int | None = None,
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            if load_state:
                await page.wait_for_load_state(load_state, timeout=timeout_ms)
            if selector:
                await page.locator(selector).first.wait_for(timeout=timeout_ms)
            if text:
                await page.get_by_text(text).first.wait_for(timeout=timeout_ms)
            return {"ok": True, "url": page.url, "title": await page.title()}

    async def get_text(
        self, target: str | None = None, max_chars: int = _MAX_TEXT
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            text = await (
                self._target_locator(page, target).first.inner_text()
                if target
                else page.inner_text("body")
            )
            return {
                "url": page.url,
                "title": await page.title(),
                "text": _clamp_text(text, max_chars),
            }

    async def get_attribute(self, target: str, attribute: str) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            value = await self._target_locator(page, target).first.get_attribute(
                attribute
            )
            return {
                "target": target,
                "attribute": attribute,
                "value": value,
                "url": page.url,
            }

    async def query_elements(
        self, target: str, max_items: int = _MAX_ELEMENTS
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            locator = self._target_locator(page, target)
            count = await locator.count()
            limit = max(0, min(count, max_items))
            items = []
            if limit:
                try:
                    # One browser round trip instead of three per element. Keep
                    # text normalization in Python to preserve its Unicode rules.
                    items = await locator.evaluate_all(
                        """(elements, limit) => elements.slice(0, limit).map((el, index) => {
                            try {
                                // Playwright inner_text requires an HTML element.
                                if (!(el instanceof HTMLElement)) return {index};
                                return {index, text: el.innerText,
                                        tag: el.tagName.toLowerCase(),
                                        href: el.getAttribute('href')};
                            } catch (_) {
                                return {index};
                            }
                        })""",
                        limit,
                    )
                    for item in items:
                        if "text" in item:
                            item["text"] = _clamp_text(item["text"], 200)
                    # The DOM may have shrunk after count() was read.
                    items.extend({"index": i} for i in range(len(items), limit))
                except Exception:
                    # Preserve the old per-element behavior if a batch fails,
                    # for example because the page navigated during the query.
                    items = []
                    for i in range(limit):
                        item = locator.nth(i)
                        try:
                            items.append(
                                {
                                    "index": i,
                                    "text": _clamp_text(await item.inner_text(), 200),
                                    "tag": await item.evaluate(
                                        "el => el.tagName.toLowerCase()"
                                    ),
                                    "href": await item.get_attribute("href"),
                                }
                            )
                        except Exception:
                            items.append({"index": i})
            return {"target": target, "count": count, "items": items, "url": page.url}

    async def snapshot(self, max_chars: int = _MAX_TEXT) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            try:
                snap = await page.locator("body").aria_snapshot()
            except Exception:
                try:
                    snap = await page.inner_text("body")
                except Exception as e:
                    snap = f"snapshot unavailable: {e}"
            return {
                "url": page.url,
                "title": await page.title(),
                "snapshot": _clamp_text(str(snap), max_chars),
            }

    async def screenshot(
        self, full_page: bool = False, path: str | None = None
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            target = (
                Path(path)
                if path
                else _ensure_artifacts_dir() / f"screenshot_{int(time.time())}.png"
            )
            if not target.is_absolute():
                target = _ensure_artifacts_dir() / _safe_name(target.name)
            target.parent.mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=str(target), full_page=full_page)
            return {
                "ok": True,
                "path": str(target),
                "url": page.url,
                "title": await page.title(),
            }

    async def pdf(self, path: str | None = None) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            target = (
                Path(path)
                if path
                else _ensure_artifacts_dir() / f"page_{int(time.time())}.pdf"
            )
            if not target.is_absolute():
                target = _ensure_artifacts_dir() / _safe_name(target.name)
            target.parent.mkdir(parents=True, exist_ok=True)
            await page.pdf(path=str(target))
            return {"ok": True, "path": str(target), "url": page.url}

    async def run_js(self, expression: str, arg: Any = None) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            result = await page.evaluate(expression, arg)
            try:
                rendered = json.dumps(result, default=str)
            except Exception:
                rendered = str(result)
            return {
                "ok": True,
                "result": _clamp_text(rendered, _MAX_TEXT),
                "url": page.url,
            }

    async def set_viewport(self, width: int, height: int) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            await page.set_viewport_size({"width": width, "height": height})
            return {"ok": True, "width": width, "height": height}

    async def cookies(
        self,
        action: str,
        cookies: list[dict[str, Any]] | None = None,
        urls: list[str] | None = None,
    ) -> dict[str, Any]:
        await self.ensure_started()
        async with self.lock:
            assert self.context is not None
            if action == "get":
                data = await self.context.cookies(urls or [])
                return {"cookies": data[:100], "count": len(data)}
            if action == "set":
                await self.context.add_cookies(cookies or [])
                return {"ok": True, "count": len(cookies or [])}
            if action == "clear":
                await self.context.clear_cookies()
                return {"ok": True}
            raise ValueError("Unknown cookie action")

    async def storage(
        self, kind: str, action: str, key: str | None = None, value: str | None = None
    ) -> dict[str, Any]:
        page = await self.page()
        obj = "localStorage" if kind == "local" else "sessionStorage"
        async with self.lock:
            page = await self._ensure_page_locked()
            if action == "get":
                if key is None:
                    data = await page.evaluate(
                        f"() => Object.fromEntries(Object.entries({obj}))"
                    )
                    return {"kind": kind, "data": data}
                data = await page.evaluate(
                    "(a) => window[a.obj].getItem(a.key)", {"obj": obj, "key": key}
                )
                return {"kind": kind, "key": key, "value": data}
            if action == "set":
                if key is None:
                    raise ValueError("key is required")
                await page.evaluate(
                    "(a) => window[a.obj].setItem(a.key, a.value)",
                    {"obj": obj, "key": key, "value": value or ""},
                )
                return {"ok": True, "kind": kind, "key": key}
            if action == "clear":
                await page.evaluate(f"() => {obj}.clear()")
                return {"ok": True, "kind": kind}
            if action == "remove":
                if key is None:
                    raise ValueError("key is required")
                await page.evaluate(
                    "(a) => window[a.obj].removeItem(a.key)", {"obj": obj, "key": key}
                )
                return {"ok": True, "kind": kind, "key": key}
            raise ValueError("Unknown storage action")

    async def set_extra_headers(self, headers: dict[str, str]) -> dict[str, Any]:
        await self.ensure_started()
        async with self.lock:
            assert self.context is not None
            await self.context.set_extra_http_headers(headers)
            return {"ok": True, "count": len(headers)}

    async def set_geolocation(
        self, latitude: float, longitude: float, accuracy: float = 10.0
    ) -> dict[str, Any]:
        await self.ensure_started()
        async with self.lock:
            assert self.context is not None
            await self.context.grant_permissions(["geolocation"])
            await self.context.set_geolocation(
                {"latitude": latitude, "longitude": longitude, "accuracy": accuracy}
            )
            return {"ok": True, "latitude": latitude, "longitude": longitude}

    async def handle_dialog(self, action: str, prompt_text: str = "") -> dict[str, Any]:
        self.last_dialog_action = action
        self.last_prompt_text = prompt_text
        return {
            "ok": True,
            "next_dialog_action": action,
            "last_dialog": self.last_dialog,
        }

    async def network(self, action: str, clear: bool = False) -> dict[str, Any]:
        if action == "start":
            self.network_logging_enabled = True
            if clear:
                self.network_log.clear()
            return {"ok": True, "network_logging": True}
        if action == "stop":
            self.network_logging_enabled = False
            return {"ok": True, "network_logging": False}
        if action == "clear":
            self.network_log.clear()
            return {"ok": True}
        if action == "get":
            return {
                "network_logging": self.network_logging_enabled,
                "count": len(self.network_log),
                "entries": [e.to_dict() for e in self.network_log[-50:]],
            }
        raise ValueError("Unknown network action")

    async def route(
        self,
        url_pattern: str,
        action: str,
        body: str | None = None,
        status: int = 200,
        content_type: str = "text/plain",
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()

            async def handler(route: Any) -> None:
                if action == "block":
                    await route.abort()
                elif action == "mock":
                    await route.fulfill(
                        status=status, content_type=content_type, body=body or ""
                    )
                else:
                    await route.continue_()

            old = self._route_handlers.get(url_pattern)
            if old is not None:
                with contextlib.suppress(Exception):
                    await page.unroute(url_pattern, old)
            self._route_handlers[url_pattern] = handler
            await page.route(url_pattern, handler)
            return {"ok": True, "pattern": url_pattern, "action": action}

    async def unroute(self, url_pattern: str | None = None) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            if url_pattern:
                handler = self._route_handlers.pop(url_pattern, None)
                if handler:
                    await page.unroute(url_pattern, handler)
                else:
                    await page.unroute(url_pattern)
                return {"ok": True, "pattern": url_pattern}
            for pattern, handler in list(self._route_handlers.items()):
                with contextlib.suppress(Exception):
                    await page.unroute(pattern, handler)
            self._route_handlers.clear()
            return {"ok": True}

    async def wait_for_response(
        self, url_or_pattern: str, timeout_ms: int | None = None
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            resp = await page.wait_for_event(
                "response",
                lambda r: (
                    url_or_pattern in r.url
                    or re.search(url_or_pattern, r.url) is not None
                ),
                timeout=timeout_ms,
            )
            return {"url": resp.url, "status": resp.status, "ok": resp.ok}

    async def wait_for_request(
        self, url_or_pattern: str, timeout_ms: int | None = None
    ) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            req = await page.wait_for_event(
                "request",
                lambda r: (
                    url_or_pattern in r.url
                    or re.search(url_or_pattern, r.url) is not None
                ),
                timeout=timeout_ms,
            )
            return {
                "url": req.url,
                "method": req.method,
                "resource_type": req.resource_type,
            }

    async def wait_for_download(self, timeout_ms: int | None = None) -> dict[str, Any]:
        page = await self.page()
        async with self.lock:
            page = await self._ensure_page_locked()
            download = await page.wait_for_event("download", timeout=timeout_ms)
            target = (
                _ensure_artifacts_dir()
                / f"{int(time.time())}_{_safe_name(download.suggested_filename)}"
            )
            await download.save_as(str(target))
            entry = {
                "suggested_filename": download.suggested_filename,
                "url": download.url,
                "path": str(target),
                "status": "saved",
            }
            self.downloads.append(entry)
            return entry

    async def list_downloads(self) -> dict[str, Any]:
        return {"downloads": self.downloads[-20:], "count": len(self.downloads)}

    async def upload_file(self, target: str, file_path: str) -> dict[str, Any]:
        page = await self.page()
        p = Path(file_path)
        if not p.exists():
            p2 = _ensure_artifacts_dir() / file_path
            if p2.exists():
                p = p2
            else:
                raise ValueError(f"File not found: {file_path}")
        async with self.lock:
            page = await self._ensure_page_locked()
            await self._target_locator(page, target).first.set_input_files(str(p))
            return {"ok": True, "target": target, "file": str(p)}


_managers: dict[int, BrowserManager] = {}
_managers_lock = asyncio.Lock()


async def get_manager(session: Any) -> BrowserManager:
    key = id(session)
    async with _managers_lock:
        manager = _managers.get(key)
        if manager is None:
            manager = BrowserManager()
            _managers[key] = manager
        return manager


async def close_manager(session: Any) -> None:
    key = id(session)
    async with _managers_lock:
        manager = _managers.pop(key, None)
    if manager is not None:
        await manager.close()


async def close_all_managers() -> None:
    async with _managers_lock:
        managers = list(_managers.values())
        _managers.clear()
    for manager in managers:
        try:
            await manager.close()
        except Exception:
            logger.exception("Error closing browser manager")
