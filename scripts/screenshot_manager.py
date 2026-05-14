#!/usr/bin/env python3
"""
Screenshot Manager — Playwright-based screenshot capture, comparison, and management.

Features:
  - Full page + viewport screenshots
  - Before/after comparison (pixel diff)
  - Watermark with timestamp
  - Batch screenshot management
  - GIF/MP4 compilation

Usage:
  python screenshot_manager.py capture --url https://m.baidu.com --device iphone_15 --output ./shots
  python screenshot_manager.py compare --before before.png --after after.png --output diff.png
  python screenshot_manager.py gif --dir ./shots --output recording.gif
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from mobile_browser import MobileBrowser, DEVICES

try:
    from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageFilter
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


class ScreenshotManager:
    """Playwright-based screenshot manager with comparison and annotation."""

    def __init__(self, output_dir: str = "./screenshots", device: str = "iphone_15"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.device = device
        self.screenshots: list[Path] = []
        self._counter = 0

    def capture(self, browser: MobileBrowser, label: str = "screenshot",
                full_page: bool = False) -> Path:
        """Capture a screenshot from an active browser session."""
        self._counter += 1
        filename = f"{self._counter:03d}_{self._safe(label)}.png"
        filepath = self.output_dir / filename
        browser.screenshot(str(filepath), full_page=full_page)
        self.screenshots.append(filepath)
        return filepath

    def capture_url(self, url: str, label: str = "page", full_page: bool = False,
                    headless: bool = True) -> Path:
        """Open a URL and capture screenshot (standalone)."""
        self._counter += 1
        filename = f"{self._counter:03d}_{self._safe(label)}.png"
        filepath = self.output_dir / filename
        with MobileBrowser(device=self.device, headless=headless) as browser:
            browser.navigate(url)
            browser.wait_ms(2000)
            browser.screenshot(str(filepath), full_page=full_page)
        self.screenshots.append(filepath)
        return filepath

    def compare(self, before_path: str, after_path: str, output_path: str | None = None,
                threshold: int = 30) -> dict:
        """Compare two screenshots and generate a diff image."""
        if not HAS_PIL:
            return {"error": "Pillow required: pip install Pillow"}

        img_a = Image.open(before_path).convert("RGB")
        img_b = Image.open(after_path).convert("RGB")

        # Resize to same dimensions
        if img_a.size != img_b.size:
            img_b = img_b.resize(img_a.size, Image.LANCZOS)

        diff = ImageChops.difference(img_a, img_b)
        # Calculate change metrics
        pixels = list(diff.getdata())
        total = len(pixels)
        changed = sum(1 for r, g, b in pixels if max(r, g, b) > threshold)
        change_pct = round(changed / total * 100, 2)

        # Create visual diff
        diff_enhanced = diff.point(lambda x: min(x * 3, 255))
        out_path = output_path or str(self.output_dir / "diff.png")

        # Side-by-side comparison
        w, h = img_a.size
        composite = Image.new("RGB", (w * 3, h))
        composite.paste(img_a, (0, 0))
        composite.paste(img_b, (w, 0))
        composite.paste(diff_enhanced, (w * 2, 0))

        if HAS_PIL:
            draw = ImageDraw.Draw(composite)
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
            except OSError:
                font = ImageFont.load_default()
            for i, text in enumerate(["Before", "After", f"Diff ({change_pct}%)"]):
                draw.text((w * i + 10, 10), text, fill=(255, 255, 0), font=font)

        composite.save(out_path)
        return {"change_percent": change_pct, "changed_pixels": changed,
                "total_pixels": total, "diff_image": out_path}

    def add_watermark(self, image_path: str, text: str | None = None,
                      output_path: str | None = None) -> str:
        """Add timestamp watermark to a screenshot."""
        if not HAS_PIL:
            return image_path

        img = Image.open(image_path).convert("RGBA")
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)
        except OSError:
            font = ImageFont.load_default()

        stamp = text or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        bbox = draw.textbbox((0, 0), stamp, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = img.width - tw - 12
        y = img.height - th - 12
        draw.rectangle([x - 4, y - 4, x + tw + 4, y + th + 4], fill=(0, 0, 0, 160))
        draw.text((x, y), stamp, fill=(255, 255, 255, 230), font=font)

        result = Image.alpha_composite(img, overlay).convert("RGB")
        out = output_path or image_path
        result.save(out)
        return out

    def blur_region(self, image_path: str, bbox: tuple, output_path: str | None = None) -> str:
        """Blur a rectangular region (for sensitive data)."""
        if not HAS_PIL:
            return image_path
        img = Image.open(image_path)
        region = img.crop(bbox)
        blurred = region.filter(ImageFilter.GaussianBlur(radius=20))
        img.paste(blurred, bbox[:2])
        out = output_path or image_path
        img.save(out)
        return out

    def create_gif(self, output_path: str | None = None, duration: int = 800) -> str:
        """Create animated GIF from captured screenshots."""
        if not HAS_PIL:
            raise RuntimeError("Pillow required")
        if not self.screenshots:
            raise ValueError("No screenshots to compile")

        frames = []
        for p in self.screenshots:
            if p.exists():
                img = Image.open(p).convert("RGBA")
                if img.width > 540:
                    ratio = 540 / img.width
                    img = img.resize((540, int(img.height * ratio)), Image.LANCZOS)
                frames.append(img.convert("P", palette=Image.ADAPTIVE, colors=128))

        if len(frames) < 2:
            raise ValueError("Need at least 2 valid screenshots")

        out = output_path or str(self.output_dir / "recording.gif")
        frames[0].save(out, save_all=True, append_images=frames[1:], duration=duration, loop=0, optimize=True)
        return out

    def batch_capture(self, urls: list[str], headless: bool = True) -> list[dict]:
        """Capture screenshots for multiple URLs."""
        results = []
        with MobileBrowser(device=self.device, headless=headless) as browser:
            for url in urls:
                self._counter += 1
                label = url.split("//")[-1].split("/")[0].replace(".", "_")[:30]
                filename = f"{self._counter:03d}_{label}.png"
                filepath = self.output_dir / filename
                try:
                    browser.navigate(url, timeout=15000)
                    browser.wait_ms(2000)
                    browser.screenshot(str(filepath))
                    self.screenshots.append(filepath)
                    results.append({"url": url, "path": str(filepath), "status": "ok"})
                except Exception as e:
                    results.append({"url": url, "status": "error", "error": str(e)})
        return results

    @staticmethod
    def _safe(name: str) -> str:
        import re
        return re.sub(r"[^a-zA-Z0-9_-]", "_", name.lower().strip())[:40]


def main():
    parser = argparse.ArgumentParser(description="Screenshot Manager")
    sub = parser.add_subparsers(dest="command", required=True)

    cap = sub.add_parser("capture", help="Capture screenshot of a URL")
    cap.add_argument("--url", required=True)
    cap.add_argument("--device", default="iphone_15", choices=list(DEVICES.keys()))
    cap.add_argument("--output", default="./screenshots")
    cap.add_argument("--full-page", action="store_true")
    cap.add_argument("--watermark", action="store_true")

    cmp = sub.add_parser("compare", help="Compare two screenshots")
    cmp.add_argument("--before", required=True)
    cmp.add_argument("--after", required=True)
    cmp.add_argument("--output", default=None)

    gif = sub.add_parser("gif", help="Create GIF from screenshots directory")
    gif.add_argument("--dir", required=True)
    gif.add_argument("--output", default=None)
    gif.add_argument("--duration", type=int, default=800)

    batch = sub.add_parser("batch", help="Capture multiple URLs")
    batch.add_argument("--urls", nargs="+", required=True)
    batch.add_argument("--device", default="iphone_15", choices=list(DEVICES.keys()))
    batch.add_argument("--output", default="./screenshots")

    args = parser.parse_args()

    if args.command == "capture":
        mgr = ScreenshotManager(output_dir=args.output, device=args.device)
        path = mgr.capture_url(args.url, full_page=args.full_page)
        if args.watermark:
            mgr.add_watermark(str(path))
        print(f"Saved: {path}")

    elif args.command == "compare":
        mgr = ScreenshotManager()
        result = mgr.compare(args.before, args.after, args.output)
        print(json.dumps(result, indent=2))

    elif args.command == "gif":
        mgr = ScreenshotManager(output_dir=args.dir)
        mgr.screenshots = sorted(Path(args.dir).glob("*.png"))
        out = mgr.create_gif(args.output, args.duration)
        print(f"GIF saved: {out}")

    elif args.command == "batch":
        mgr = ScreenshotManager(output_dir=args.output, device=args.device)
        results = mgr.batch_capture(args.urls)
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
