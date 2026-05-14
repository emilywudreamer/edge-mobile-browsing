#!/usr/bin/env python3
"""
Page Extractor — Playwright-based structured page content extraction.

Extracts text, links, images, forms from mobile pages.
Supports dynamic AJAX-loaded content via wait strategies.

Usage:
  python page_extractor.py --url https://m.baidu.com --device iphone_15
  python page_extractor.py --url https://example.com --wait-for ".content" --output page.json
"""

import argparse
import json
import sys
from pathlib import Path
from mobile_browser import MobileBrowser, DEVICES


class PageExtractor:
    """Structured page content extraction via Playwright."""

    def __init__(self, device: str = "iphone_15", headless: bool = True,
                 cookie_file: str | None = None):
        self.device = device
        self.headless = headless
        self.cookie_file = cookie_file

    def extract(self, url: str, wait_for: str | None = None,
                wait_ms: int = 3000) -> dict:
        """Extract structured content from a URL."""
        with MobileBrowser(device=self.device, headless=self.headless,
                           cookie_file=self.cookie_file) as browser:
            browser.navigate(url, timeout=30000)

            if wait_for:
                try:
                    browser.wait_for(wait_for, timeout=wait_ms)
                except Exception:
                    pass  # Continue with whatever loaded
            else:
                browser.wait_ms(wait_ms)

            return self._extract_from_page(browser)

    def extract_from_browser(self, browser: MobileBrowser) -> dict:
        """Extract from an already-open browser session."""
        return self._extract_from_page(browser)

    def _extract_from_page(self, browser: MobileBrowser) -> dict:
        """Core extraction logic."""
        page = browser.page

        # Basic info
        result = {
            "url": page.url,
            "title": page.title(),
            "meta": self._extract_meta(page),
            "text": self._extract_text(page),
            "links": self._extract_links(page),
            "images": self._extract_images(page),
            "forms": self._extract_forms(page),
            "headings": self._extract_headings(page),
        }

        # Content stats
        result["stats"] = {
            "text_length": len(result["text"]),
            "link_count": len(result["links"]),
            "image_count": len(result["images"]),
            "form_count": len(result["forms"]),
            "heading_count": len(result["headings"]),
        }

        return result

    def _extract_meta(self, page) -> dict:
        return page.evaluate("""() => {
            const meta = {};
            document.querySelectorAll('meta').forEach(m => {
                const name = m.getAttribute('name') || m.getAttribute('property') || '';
                const content = m.getAttribute('content') || '';
                if (name && content) meta[name] = content;
            });
            meta['charset'] = document.characterSet || '';
            meta['lang'] = document.documentElement.lang || '';
            return meta;
        }""")

    def _extract_text(self, page) -> str:
        return page.evaluate("""() => {
            const el = document.querySelector('article') || document.querySelector('main')
                || document.querySelector('[role="main"]') || document.body;
            if (!el) return '';
            const clone = el.cloneNode(true);
            clone.querySelectorAll('script,style,nav,footer,header,aside,iframe,noscript,svg').forEach(e => e.remove());
            return (clone.innerText || clone.textContent || '').replace(/\\s+/g, ' ').trim().substring(0, 10000);
        }""")

    def _extract_links(self, page) -> list[dict]:
        return page.evaluate("""() => {
            return Array.from(document.querySelectorAll('a[href]')).slice(0, 200).map(a => ({
                text: (a.innerText || '').trim().substring(0, 200),
                href: a.href,
                rel: a.getAttribute('rel') || '',
                target: a.getAttribute('target') || '',
            })).filter(l => l.href && !l.href.startsWith('javascript:'));
        }""")

    def _extract_images(self, page) -> list[dict]:
        return page.evaluate("""() => {
            return Array.from(document.querySelectorAll('img[src]')).slice(0, 100).map(img => ({
                src: img.src,
                alt: img.alt || '',
                width: img.naturalWidth || img.width || 0,
                height: img.naturalHeight || img.height || 0,
            }));
        }""")

    def _extract_forms(self, page) -> list[dict]:
        return page.evaluate("""() => {
            return Array.from(document.querySelectorAll('form')).slice(0, 20).map(form => ({
                action: form.action || '',
                method: (form.method || 'GET').toUpperCase(),
                fields: Array.from(form.querySelectorAll('input,select,textarea')).slice(0, 50).map(f => ({
                    tag: f.tagName.toLowerCase(),
                    type: f.type || '',
                    name: f.name || '',
                    id: f.id || '',
                    placeholder: f.placeholder || '',
                    required: f.required || false,
                })),
            }));
        }""")

    def _extract_headings(self, page) -> list[dict]:
        return page.evaluate("""() => {
            return Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).slice(0, 50).map(h => ({
                level: parseInt(h.tagName[1]),
                text: (h.innerText || '').trim().substring(0, 200),
            }));
        }""")


def main():
    parser = argparse.ArgumentParser(description="Page Extractor — Playwright-based content extraction")
    parser.add_argument("--url", required=True, help="URL to extract from")
    parser.add_argument("--device", default="iphone_15", choices=list(DEVICES.keys()))
    parser.add_argument("--wait-for", default=None, help="CSS selector to wait for before extraction")
    parser.add_argument("--wait-ms", type=int, default=3000, help="Wait time in ms")
    parser.add_argument("--cookies", default=None, help="Cookie file path")
    parser.add_argument("--output", "-o", default=None, help="Output JSON file")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()

    extractor = PageExtractor(device=args.device, headless=not args.headed, cookie_file=args.cookies)
    result = extractor.extract(args.url, wait_for=args.wait_for, wait_ms=args.wait_ms)

    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(output)
        print(f"Saved: {args.output}")
    else:
        print(output)

    s = result["stats"]
    print(f"\nStats: {s['text_length']} chars, {s['link_count']} links, "
          f"{s['image_count']} images, {s['form_count']} forms", file=sys.stderr)


if __name__ == "__main__":
    main()
