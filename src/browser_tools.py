from __future__ import annotations

import json
import logging
from typing import Any

from livekit.agents import RunContext, ToolError, function_tool

from browser_manager import close_manager, get_manager

logger = logging.getLogger("browser-tools")


async def _manager(context: RunContext):
    return await get_manager(context.session)


def _err(e: Exception, action: str) -> ToolError:
    logger.exception("Browser tool error during %s", action)
    msg = str(e).strip() or e.__class__.__name__
    return ToolError(f"Browser action failed while trying to {action}: {msg}")


@function_tool()
async def browser_open(
    context: RunContext,
    url: str = "",
    headless: bool = True,
    browser_type: str = "chromium",
) -> dict[str, Any]:
    """Open the browser session. Optionally navigate to a URL.

    Args:
        url: Optional URL to open after the browser starts.
        headless: Whether to run the browser without a visible window.
        browser_type: Browser engine to use: chromium, firefox, or webkit.
    """
    try:
        manager = await _manager(context)
        await manager.ensure_started(headless=headless, browser_type=browser_type)
        if url:
            result = await manager.goto(url)
            return {"ok": True, "message": "Browser opened and navigated.", **result}
        return {"ok": True, "message": "Browser opened.", **(await manager.status())}
    except Exception as e:
        raise _err(e, "open the browser") from e


@function_tool()
async def browser_close(context: RunContext) -> dict[str, Any]:
    """Close the browser session and release all resources."""
    try:
        await close_manager(context.session)
        return {"ok": True, "message": "Browser closed."}
    except Exception as e:
        raise _err(e, "close the browser") from e


@function_tool()
async def browser_status(context: RunContext) -> dict[str, Any]:
    """Get the current browser status, including active page URL and tab count."""
    try:
        manager = await _manager(context)
        return await manager.status()
    except Exception as e:
        raise _err(e, "get browser status") from e


@function_tool()
async def browser_new_tab(context: RunContext, url: str = "") -> dict[str, Any]:
    """Open a new browser tab. Optionally navigate to a URL.

    Args:
        url: Optional URL to open in the new tab.
    """
    try:
        manager = await _manager(context)
        return await manager.new_tab(url or None)
    except Exception as e:
        raise _err(e, "open a new tab") from e


@function_tool()
async def browser_list_tabs(context: RunContext) -> dict[str, Any]:
    """List open browser tabs with index, title, URL, and active flag."""
    try:
        manager = await _manager(context)
        tabs = await manager.list_tabs()
        return {"tabs": tabs, "count": len(tabs)}
    except Exception as e:
        raise _err(e, "list tabs") from e


@function_tool()
async def browser_switch_tab(context: RunContext, tab_index: int) -> dict[str, Any]:
    """Switch to a browser tab by index.

    Args:
        tab_index: Zero-based tab index from browser_list_tabs.
    """
    try:
        manager = await _manager(context)
        return await manager.switch_tab(tab_index)
    except Exception as e:
        raise _err(e, "switch tabs") from e


@function_tool()
async def browser_close_tab(context: RunContext, tab_index: int = -1) -> dict[str, Any]:
    """Close a browser tab. Defaults to the active tab.

    Args:
        tab_index: Zero-based tab index to close. Use -1 for the active tab.
    """
    try:
        manager = await _manager(context)
        return await manager.close_tab(None if tab_index < 0 else tab_index)
    except Exception as e:
        raise _err(e, "close the tab") from e


@function_tool()
async def browser_goto(
    context: RunContext, url: str, wait_until: str = "domcontentloaded"
) -> dict[str, Any]:
    """Navigate the active tab to a URL.

    Args:
        url: The URL to navigate to.
        wait_until: When to consider navigation done: load, domcontentloaded, networkidle, or commit.
    """
    try:
        manager = await _manager(context)
        return await manager.goto(url, wait_until=wait_until)
    except Exception as e:
        raise _err(e, f"navigate to {url}") from e


@function_tool()
async def browser_go_back(context: RunContext) -> dict[str, Any]:
    """Go back to the previous page in the active tab."""
    try:
        manager = await _manager(context)
        page = await manager.page()
        async with manager.lock:
            await page.go_back()
            return {"ok": True, "url": page.url, "title": await page.title()}
    except Exception as e:
        raise _err(e, "go back") from e


@function_tool()
async def browser_go_forward(context: RunContext) -> dict[str, Any]:
    """Go forward in the active tab history."""
    try:
        manager = await _manager(context)
        page = await manager.page()
        async with manager.lock:
            await page.go_forward()
            return {"ok": True, "url": page.url, "title": await page.title()}
    except Exception as e:
        raise _err(e, "go forward") from e


@function_tool()
async def browser_reload(context: RunContext) -> dict[str, Any]:
    """Reload the active tab."""
    try:
        manager = await _manager(context)
        page = await manager.page()
        async with manager.lock:
            await page.reload()
            return {"ok": True, "url": page.url, "title": await page.title()}
    except Exception as e:
        raise _err(e, "reload the page") from e


@function_tool()
async def browser_wait_for(
    context: RunContext,
    selector: str = "",
    text: str = "",
    load_state: str = "",
    timeout_ms: int = 15000,
) -> dict[str, Any]:
    """Wait for a selector, text, or load state.

    Args:
        selector: Optional CSS/XPath selector to wait for.
        text: Optional visible text to wait for.
        load_state: Optional load state: load, domcontentloaded, or networkidle.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        manager = await _manager(context)
        return await manager.wait_for(
            selector=selector or None,
            text=text or None,
            load_state=load_state or None,
            timeout_ms=timeout_ms,
        )
    except Exception as e:
        raise _err(e, "wait for the page condition") from e


@function_tool()
async def browser_click(
    context: RunContext,
    target: str,
    button: str = "left",
    click_count: int = 1,
    timeout_ms: int = 15000,
) -> dict[str, Any]:
    """Click an element on the page.

    Args:
        target: Element target. Prefer role=button:Name, label=..., text=..., css=..., or a CSS selector.
        button: Mouse button: left, right, or middle.
        click_count: Number of clicks.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.locator_action(
            target,
            "click",
            timeout_ms=timeout_ms,
            button=button,
            click_count=click_count,
        )
    except Exception as e:
        raise _err(e, f"click {target}") from e


@function_tool()
async def browser_dblclick(
    context: RunContext, target: str, timeout_ms: int = 15000
) -> dict[str, Any]:
    """Double-click an element.

    Args:
        target: Element target selector or locator string.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.locator_action(target, "dblclick", timeout_ms=timeout_ms)
    except Exception as e:
        raise _err(e, f"double click {target}") from e


@function_tool()
async def browser_hover(
    context: RunContext, target: str, timeout_ms: int = 15000
) -> dict[str, Any]:
    """Hover over an element.

    Args:
        target: Element target selector or locator string.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        manager = await _manager(context)
        return await manager.locator_action(target, "hover", timeout_ms=timeout_ms)
    except Exception as e:
        raise _err(e, f"hover over {target}") from e


@function_tool()
async def browser_fill(
    context: RunContext, target: str, value: str, timeout_ms: int = 15000
) -> dict[str, Any]:
    """Fill an input field with text, replacing any existing value.

    Args:
        target: Input target selector or locator string.
        value: Text value to fill.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.locator_action(
            target, "fill", timeout_ms=timeout_ms, value=value
        )
    except Exception as e:
        raise _err(e, f"fill {target}") from e


@function_tool()
async def browser_type(
    context: RunContext,
    target: str,
    text: str,
    delay_ms: int = 0,
    timeout_ms: int = 15000,
) -> dict[str, Any]:
    """Type text into an element key by key.

    Args:
        target: Element target selector or locator string.
        text: Text to type.
        delay_ms: Delay between keystrokes in milliseconds.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.locator_action(
            target, "type", timeout_ms=timeout_ms, text=text, delay_ms=delay_ms or None
        )
    except Exception as e:
        raise _err(e, f"type into {target}") from e


@function_tool()
async def browser_press_key(
    context: RunContext, key: str, target: str = "", timeout_ms: int = 15000
) -> dict[str, Any]:
    """Press a keyboard key. Optionally focus a target first.

    Args:
        key: Key to press, for example Enter, Tab, Control+A, or ArrowDown.
        target: Optional element target to focus before pressing the key.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        if target:
            return await manager.locator_action(
                target, "press", timeout_ms=timeout_ms, key=key
            )
        page = await manager.page()
        async with manager.lock:
            await page.keyboard.press(key)
            return {"ok": True, "action": "press", "key": key, "url": page.url}
    except Exception as e:
        raise _err(e, f"press key {key}") from e


@function_tool()
async def browser_select_option(
    context: RunContext, target: str, values: list[str], timeout_ms: int = 15000
) -> dict[str, Any]:
    """Select option(s) in a dropdown.

    Args:
        target: Select element target selector or locator string.
        values: Values or labels to select.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.locator_action(
            target, "select", timeout_ms=timeout_ms, values=values
        )
    except Exception as e:
        raise _err(e, f"select option in {target}") from e


@function_tool()
async def browser_check(
    context: RunContext, target: str, checked: bool = True, timeout_ms: int = 15000
) -> dict[str, Any]:
    """Check or uncheck a checkbox or radio button.

    Args:
        target: Element target selector or locator string.
        checked: True to check, False to uncheck.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        action = "check" if checked else "uncheck"
        return await manager.locator_action(target, action, timeout_ms=timeout_ms)
    except Exception as e:
        raise _err(e, f"set checkbox {target}") from e


@function_tool()
async def browser_drag_and_drop(
    context: RunContext, source: str, target: str
) -> dict[str, Any]:
    """Drag one element onto another.

    Args:
        source: Source element selector.
        target: Target element selector.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.drag_and_drop(source, target)
    except Exception as e:
        raise _err(e, "drag and drop") from e


@function_tool()
async def browser_scroll(
    context: RunContext, direction: str = "down", amount: int = 800
) -> dict[str, Any]:
    """Scroll the page.

    Args:
        direction: Scroll direction: up, down, left, or right.
        amount: Scroll amount in pixels.
    """
    try:
        manager = await _manager(context)
        return await manager.scroll(direction=direction, amount=amount)
    except Exception as e:
        raise _err(e, "scroll the page") from e


@function_tool()
async def browser_get_text(
    context: RunContext, target: str = "", max_chars: int = 4000
) -> dict[str, Any]:
    """Get visible text from the page or a specific element.

    Args:
        target: Optional element target. If empty, returns page body text.
        max_chars: Maximum characters to return.
    """
    try:
        manager = await _manager(context)
        return await manager.get_text(target=target or None, max_chars=max_chars)
    except Exception as e:
        raise _err(e, "get text") from e


@function_tool()
async def browser_get_attribute(
    context: RunContext, target: str, attribute: str
) -> dict[str, Any]:
    """Get an attribute value from an element.

    Args:
        target: Element target selector or locator string.
        attribute: Attribute name to read.
    """
    try:
        manager = await _manager(context)
        return await manager.get_attribute(target, attribute)
    except Exception as e:
        raise _err(e, f"get attribute {attribute}") from e


@function_tool()
async def browser_query_elements(
    context: RunContext, target: str, max_items: int = 20
) -> dict[str, Any]:
    """List elements matching a target selector with brief text and attributes.

    Args:
        target: Selector or locator string to match.
        max_items: Maximum number of elements to return.
    """
    try:
        manager = await _manager(context)
        return await manager.query_elements(target, max_items=max_items)
    except Exception as e:
        raise _err(e, "query elements") from e


@function_tool()
async def browser_snapshot(
    context: RunContext, max_chars: int = 4000
) -> dict[str, Any]:
    """Get a compact accessibility snapshot of the current page for grounding actions.

    Args:
        max_chars: Maximum characters to return.
    """
    try:
        manager = await _manager(context)
        return await manager.snapshot(max_chars=max_chars)
    except Exception as e:
        raise _err(e, "take a page snapshot") from e


@function_tool()
async def browser_screenshot(
    context: RunContext, full_page: bool = False, path: str = ""
) -> dict[str, Any]:
    """Take a screenshot of the current page and save it to a file.

    Args:
        full_page: Whether to capture the full scrollable page.
        path: Optional file name or path. Relative names are saved in the browser artifacts folder.
    """
    try:
        manager = await _manager(context)
        return await manager.screenshot(full_page=full_page, path=path or None)
    except Exception as e:
        raise _err(e, "take a screenshot") from e


@function_tool()
async def browser_pdf(context: RunContext, path: str = "") -> dict[str, Any]:
    """Save the current page as a PDF file (Chromium only).

    Args:
        path: Optional file name or path. Relative names are saved in the browser artifacts folder.
    """
    try:
        manager = await _manager(context)
        return await manager.pdf(path=path or None)
    except Exception as e:
        raise _err(e, "save a PDF") from e


@function_tool()
async def browser_run_js(context: RunContext, expression: str) -> dict[str, Any]:
    """Run JavaScript in the page and return the result. Use carefully.

    Args:
        expression: JavaScript expression or function body to evaluate in the page.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.run_js(expression)
    except Exception as e:
        raise _err(e, "run JavaScript") from e


@function_tool()
async def browser_set_viewport(
    context: RunContext, width: int, height: int
) -> dict[str, Any]:
    """Set the browser viewport size.

    Args:
        width: Viewport width in pixels.
        height: Viewport height in pixels.
    """
    try:
        manager = await _manager(context)
        return await manager.set_viewport(width, height)
    except Exception as e:
        raise _err(e, "set viewport size") from e


@function_tool()
async def browser_cookies(
    context: RunContext,
    action: str = "get",
    cookies_json: str = "",
    urls: list[str] | None = None,
) -> dict[str, Any]:
    """Get, set, or clear browser cookies.

    Args:
        action: One of get, set, or clear.
        cookies_json: JSON array of cookie objects when action is set.
        urls: Optional URLs to filter cookies when action is get.
    """
    try:
        manager = await _manager(context)
        cookies = json.loads(cookies_json) if cookies_json else None
        return await manager.cookies(action=action, cookies=cookies, urls=urls)
    except Exception as e:
        raise _err(e, "manage cookies") from e


@function_tool()
async def browser_storage(
    context: RunContext,
    kind: str = "local",
    action: str = "get",
    key: str = "",
    value: str = "",
) -> dict[str, Any]:
    """Read or modify localStorage or sessionStorage.

    Args:
        kind: Storage kind: local or session.
        action: One of get, set, remove, or clear.
        key: Storage key for get/set/remove.
        value: Value for set.
    """
    try:
        manager = await _manager(context)
        return await manager.storage(
            kind=kind, action=action, key=key or None, value=value
        )
    except Exception as e:
        raise _err(e, "manage browser storage") from e


@function_tool()
async def browser_set_extra_headers(
    context: RunContext, headers_json: str
) -> dict[str, Any]:
    """Set extra HTTP headers for browser requests.

    Args:
        headers_json: JSON object of header names to values.
    """
    try:
        manager = await _manager(context)
        headers = json.loads(headers_json)
        if not isinstance(headers, dict):
            raise ValueError("headers_json must be a JSON object")
        return await manager.set_extra_headers(
            {str(k): str(v) for k, v in headers.items()}
        )
    except Exception as e:
        raise _err(e, "set HTTP headers") from e


@function_tool()
async def browser_set_geolocation(
    context: RunContext, latitude: float, longitude: float, accuracy: float = 10.0
) -> dict[str, Any]:
    """Set browser geolocation.

    Args:
        latitude: Latitude.
        longitude: Longitude.
        accuracy: Accuracy in meters.
    """
    try:
        manager = await _manager(context)
        return await manager.set_geolocation(latitude, longitude, accuracy)
    except Exception as e:
        raise _err(e, "set geolocation") from e


@function_tool()
async def browser_network_log(
    context: RunContext, action: str = "get", clear: bool = False
) -> dict[str, Any]:
    """Control or read browser network request logging.

    Args:
        action: One of start, stop, get, or clear.
        clear: When action is start or clear, clear existing entries.
    """
    try:
        manager = await _manager(context)
        return await manager.network(action=action, clear=clear)
    except Exception as e:
        raise _err(e, "manage network logging") from e


@function_tool()
async def browser_route(
    context: RunContext,
    url_pattern: str,
    action: str = "block",
    body: str = "",
    status: int = 200,
    content_type: str = "text/plain",
) -> dict[str, Any]:
    """Intercept matching network requests to block, mock, or continue them.

    Args:
        url_pattern: URL pattern to match, for example **/api/*.
        action: One of block, mock, or continue.
        body: Response body when action is mock.
        status: HTTP status when action is mock.
        content_type: Content type when action is mock.
    """
    try:
        manager = await _manager(context)
        return await manager.route(
            url_pattern=url_pattern,
            action=action,
            body=body,
            status=status,
            content_type=content_type,
        )
    except Exception as e:
        raise _err(e, "set a network route") from e


@function_tool()
async def browser_unroute(context: RunContext, url_pattern: str = "") -> dict[str, Any]:
    """Remove a network route or all routes.

    Args:
        url_pattern: URL pattern to remove. Leave empty to remove all routes.
    """
    try:
        manager = await _manager(context)
        return await manager.unroute(url_pattern=url_pattern or None)
    except Exception as e:
        raise _err(e, "remove a network route") from e


@function_tool()
async def browser_wait_for_response(
    context: RunContext, url_or_pattern: str, timeout_ms: int = 15000
) -> dict[str, Any]:
    """Wait for a network response matching a URL or pattern.

    Args:
        url_or_pattern: URL substring or regex pattern to match.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        manager = await _manager(context)
        return await manager.wait_for_response(url_or_pattern, timeout_ms=timeout_ms)
    except Exception as e:
        raise _err(e, "wait for a network response") from e


@function_tool()
async def browser_wait_for_request(
    context: RunContext, url_or_pattern: str, timeout_ms: int = 15000
) -> dict[str, Any]:
    """Wait for a network request matching a URL or pattern.

    Args:
        url_or_pattern: URL substring or regex pattern to match.
        timeout_ms: Timeout in milliseconds.
    """
    try:
        manager = await _manager(context)
        return await manager.wait_for_request(url_or_pattern, timeout_ms=timeout_ms)
    except Exception as e:
        raise _err(e, "wait for a network request") from e


@function_tool()
async def browser_handle_dialog(
    context: RunContext, action: str = "dismiss", prompt_text: str = ""
) -> dict[str, Any]:
    """Set how the next browser dialog should be handled.

    Args:
        action: One of accept or dismiss.
        prompt_text: Text to enter for prompt dialogs when accepting.
    """
    try:
        manager = await _manager(context)
        return await manager.handle_dialog(action=action, prompt_text=prompt_text)
    except Exception as e:
        raise _err(e, "configure dialog handling") from e


@function_tool()
async def browser_wait_for_download(
    context: RunContext, timeout_ms: int = 30000
) -> dict[str, Any]:
    """Wait for a file download and save it to the artifacts folder.

    Args:
        timeout_ms: Timeout in milliseconds.
    """
    try:
        manager = await _manager(context)
        return await manager.wait_for_download(timeout_ms=timeout_ms)
    except Exception as e:
        raise _err(e, "wait for a download") from e


@function_tool()
async def browser_list_downloads(context: RunContext) -> dict[str, Any]:
    """List recent downloaded files."""
    try:
        manager = await _manager(context)
        return await manager.list_downloads()
    except Exception as e:
        raise _err(e, "list downloads") from e


@function_tool()
async def browser_upload_file(
    context: RunContext, target: str, file_path: str
) -> dict[str, Any]:
    """Upload a local file to a file input element.

    Args:
        target: File input selector or locator string.
        file_path: Path to the local file to upload.
    """
    try:
        context.disallow_interruptions()
        manager = await _manager(context)
        return await manager.upload_file(target, file_path)
    except Exception as e:
        raise _err(e, "upload a file") from e


BROWSER_TOOLS = [
    browser_open,
    browser_close,
    browser_status,
    browser_new_tab,
    browser_list_tabs,
    browser_switch_tab,
    browser_close_tab,
    browser_goto,
    browser_go_back,
    browser_go_forward,
    browser_reload,
    browser_wait_for,
    browser_click,
    browser_dblclick,
    browser_hover,
    browser_fill,
    browser_type,
    browser_press_key,
    browser_select_option,
    browser_check,
    browser_drag_and_drop,
    browser_scroll,
    browser_get_text,
    browser_get_attribute,
    browser_query_elements,
    browser_snapshot,
    browser_screenshot,
    browser_pdf,
    browser_run_js,
    browser_set_viewport,
    browser_cookies,
    browser_storage,
    browser_set_extra_headers,
    browser_set_geolocation,
    browser_network_log,
    browser_route,
    browser_unroute,
    browser_wait_for_response,
    browser_wait_for_request,
    browser_handle_dialog,
    browser_wait_for_download,
    browser_list_downloads,
    browser_upload_file,
]
