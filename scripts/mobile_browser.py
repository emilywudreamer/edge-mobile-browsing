#!/usr/bin/env python3
"""Playwright-based mobile browser emulation. Replaces Android emulator approach."""

import argparse
import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page

DEVICES = {
    "iphone_15": {
        "viewport": {"width": 393, "height": 852},
        "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
        "device_scale_factor": 3,
        "is_mobile": True,
        "has_touch": True,
    },
    "iphone_14": {
        "viewport": {"width": 390, "height": 844},
        "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
        "device_scale_factor": 3,
        "is_mobile": True,
        "has_touch": True,
    },
    "pixel_7": {
        "viewport": {"width": 412, "height": 915},
        "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36 EdgA/120.0.0.0",
        "device_scale_factor": 2.625,
        "is_mobile": True,
        "has_touch": True,
    },
    "pixel_8": {
        "viewport": {"width": 412, "height": 932},
        "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Mobile Safari/537.36 EdgA/121.0.0.0",
        "device_scale_factor": 2.625,
        "is_mobile": True,
        "has_touch": True,
    },
    "samsung_s24": {
        "viewport": {"width": 360, "height": 780},
        "user_agent": "Mozilla/5.0 (Linux; Android 14; SM-S921B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Mobile Safari/537.36 EdgA/121.0.0.0",
        "device_scale_factor": 3,
        "is_mobile": True,
        "has_touch": True,
    },
    "ipad_pro": {
        "viewport": {"width": 1024, "height": 1366},
        "user_agent": "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
        "device_scale_factor": 2,
        "is_mobile": True,
        "has_touch": True,
    },
}


class MobileBrowser:
    """Playwright-powered mobile browser with device emulation."""

    def __init__(self, device: str = "iphone_15", headless: bool = True, cookie_file: str | None = None):
        self.device_name = device
        self.device_cfg = DEVICES.get(device, DEVICES["iphone_15"])
        self.headless = headless
        self.cookie_file = cookie_file
        self._pw = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._tabs: list[Page] = []

    # --- lifecycle ---
    def start(self):
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self._context = self._browser.new_context(
            viewport=self.device_cfg["viewport"],
            user_agent=self.device_cfg["user_agent"],
            device_scale_factor=self.device_cfg.get("device_scale_factor", 2),
            is_mobile=self.device_cfg.get("is_mobile", True),
            has_touch=self.device_cfg.get("has_touch", True),
        )
        if self.cookie_file and os.path.exists(self.cookie_file):
            self.load_cookies(self.cookie_file)
        self._page = self._context.new_page()
        self._tabs.append(self._page)
        return self

    def stop(self):
        if self.cookie_file:
            self.save_cookies(self.cookie_file)
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.stop()

    @property
    def page(self) -> Page:
        assert self._page, "Browser not started"
        return self._page

    # --- navigation ---
    def navigate(self, url: str, wait_until: str = "domcontentloaded", timeout: int = 30000):
        self.page.goto(url, wait_until=wait_until, timeout=timeout)

    def go_back(self):
        self.page.go_back()

    def reload(self):
        self.page.reload()

    # --- screenshot ---
    def screenshot(self, path: str, full_page: bool = False):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=path, full_page=full_page)
        return path

    # --- interaction ---
    def click(self, selector: str, timeout: int = 10000):
        self.page.click(selector, timeout=timeout)

    def tap_coordinates(self, x: int, y: int):
        self.page.tap_point(x, y) if hasattr(self.page, 'tap_point') else self.page.mouse.click(x, y)

    def type_text(self, selector: str, text: str, delay: int = 50):
        self.page.fill(selector, text)

    def scroll(self, direction: str = "down", amount: int = 500):
        dx, dy = 0, 0
        if direction == "down":
            dy = amount
        elif direction == "up":
            dy = -amount
        elif direction == "right":
            dx = amount
        elif direction == "left":
            dx = -amount
        self.page.mouse.wheel(dx, dy)

    def swipe(self, start_x: int, start_y: int, end_x: int, end_y: int, steps: int = 10):
        self.page.mouse.move(start_x, start_y)
        self.page.mouse.down()
        for i in range(1, steps + 1):
            cx = start_x + (end_x - start_x) * i // steps
            cy = start_y + (end_y - start_y) * i // steps
            self.page.mouse.move(cx, cy)
        self.page.mouse.up()

    # --- wait ---
    def wait_for(self, selector: str, state: str = "visible", timeout: int = 10000):
        self.page.wait_for_selector(selector, state=state, timeout=timeout)

    def wait_ms(self, ms: int):
        self.page.wait_for_timeout(ms)

    # --- extract ---
    def extract_text(self) -> str:
        return self.page.inner_text("body")

    def extract_links(self) -> list[dict]:
        return self.page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => ({text: e.innerText.trim(), href: e.href})).filter(e => e.href)"
        )

    def extract_images(self) -> list[dict]:
        return self.page.eval_on_selector_all(
            "img[src]",
            "els => els.map(e => ({alt: e.alt || '', src: e.src}))"
        )

    def extract_all(self) -> dict:
        return {
            "url": self.page.url,
            "title": self.page.title(),
            "text": self.extract_text()[:5000],
            "links": self.extract_links()[:100],
            "images": self.extract_images()[:50],
        }

    # --- cookies ---
    def save_cookies(self, path: str):
        cookies = self._context.cookies()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(cookies, f, indent=2)

    def load_cookies(self, path: str):
        with open(path) as f:
            cookies = json.load(f)
        self._context.add_cookies(cookies)

    # --- tabs ---
    def new_tab(self, url: str | None = None) -> Page:
        page = self._context.new_page()
        self._tabs.append(page)
        self._page = page
        if url:
            page.goto(url)
        return page

    def switch_tab(self, index: int):
        if 0 <= index < len(self._tabs):
            self._page = self._tabs[index]

    def close_tab(self, index: int | None = None):
        idx = index if index is not None else len(self._tabs) - 1
        if 0 <= idx < len(self._tabs):
            self._tabs[idx].close()
            self._tabs.pop(idx)
            if self._tabs:
                self._page = self._tabs[min(idx, len(self._tabs) - 1)]

    def tab_count(self) -> int:
        return len(self._tabs)

    # --- utility ---
    def current_url(self) -> str:
        return self.page.url

    def title(self) -> str:
        return self.page.title()

    def evaluate(self, js: str):
        return self.page.evaluate(js)


def main():
    parser = argparse.ArgumentParser(description="Playwright Mobile Browser")
    parser.add_argument("--url", required=True, help="URL to open")
    parser.add_argument("--device", default="iphone_15", choices=list(DEVICES.keys()))
    parser.add_argument("--screenshot", help="Screenshot output path")
    parser.add_argument("--full-page", action="store_true", help="Full page screenshot")
    parser.add_argument("--extract", action="store_true", help="Extract page content as JSON")
    parser.add_argument("--cookies", help="Cookie file path for save/load")
    parser.add_argument("--headed", action="store_true", help="Show browser window")
    args = parser.parse_args()

    with MobileBrowser(device=args.device, headless=not args.headed, cookie_file=args.cookies) as browser:
        browser.navigate(args.url)
        browser.wait_ms(2000)

        if args.screenshot:
            path = browser.screenshot(args.screenshot, full_page=args.full_page)
            print(f"Screenshot saved: {path}")

        if args.extract:
            data = browser.extract_all()
            print(json.dumps(data, ensure_ascii=False, indent=2))

        if not args.screenshot and not args.extract:
            print(f"Page loaded: {browser.title()} ({browser.current_url()})")


if __name__ == "__main__":
    main()
