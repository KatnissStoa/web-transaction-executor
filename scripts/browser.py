from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .common import FlowError, skill_root


@dataclass
class BrowserBundle:
    playwright: object
    browser: object
    context: object
    page: object


def connect_browser(ws_endpoint: str) -> BrowserBundle:
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except Exception as e:  # pragma: no cover
        raise FlowError("playwright is required (pip install playwright; playwright install chromium)") from e

    pw = sync_playwright().start()
    browser = pw.chromium.connect_over_cdp(ws_endpoint)
    contexts = getattr(browser, "contexts", [])
    context = contexts[0] if contexts else browser.new_context()
    page = context.new_page()
    return BrowserBundle(playwright=pw, browser=browser, context=context, page=page)


def close_browser(bundle: BrowserBundle) -> None:
    # Best-effort cleanup.
    try:
        bundle.browser.close()
    except Exception:
        pass
    try:
        bundle.playwright.stop()
    except Exception:
        pass


def capture(page, path: Path, *, full_page: bool = True) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path), full_page=full_page)
    try:
        return str(path.resolve().relative_to(skill_root()))
    except Exception:
        return str(path)


def safe_click(page, selector: str, *, timeout_ms: int = 15000) -> None:
    page.locator(selector).first.click(timeout=timeout_ms)


def safe_fill(page, selector: str, value: str, *, timeout_ms: int = 15000) -> None:
    loc = page.locator(selector).first
    loc.click(timeout=timeout_ms)
    loc.fill(value, timeout=timeout_ms)


def detect_login_checkpoint(page) -> bool:
    url = (page.url or "").lower()
    if any(x in url for x in ("login", "signin", "sign-in", "oauth", "passport")):
        return True
    # Common login form heuristics
    if page.locator("input[type='password']").count() > 0:
        return True
    if page.locator("text=\u767b\u5f55").count() > 0:
        return True
    if page.locator("text=Sign in").count() > 0 or page.locator("text=Log in").count() > 0:
        return True
    return False


def detect_otp_checkpoint(page) -> Optional[str]:
    # Returns channel_hint if it looks like OTP is needed.
    otp_inputs = [
        "input[name*='otp' i]",
        "input[name*='code' i]",
        "input[autocomplete='one-time-code']",
        "input[placeholder*='\u9a8c\u8bc1\u7801']",
        "input[placeholder*='\u9a8c\u8bc1']",
    ]
    for sel in otp_inputs:
        try:
            if page.locator(sel).count() > 0:
                break
        except Exception:
            continue
    else:
        return None

    # Very light heuristic for channel hint.
    if page.locator("text=\u77ed\u4fe1").count() > 0 or page.locator("text=SMS").count() > 0:
        return "sms"
    if page.locator("text=\u90ae\u7bb1").count() > 0 or page.locator("text=email").count() > 0:
        return "email"
    return "unknown"
