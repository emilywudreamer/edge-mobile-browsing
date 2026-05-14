#!/usr/bin/env python3
"""
Auth Manager — Playwright-based authentication for mobile browsing.
Supports Microsoft, Google, GitHub OAuth. Cookie persistence for session reuse.

Usage:
  python auth_manager.py --manual --provider microsoft --cookies ./cookies.json
  python auth_manager.py --manual --provider google --device iphone_15
  python auth_manager.py --check --cookies ./cookies.json
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional
from mobile_browser import MobileBrowser, DEVICES

PROVIDERS = {
    "microsoft": {
        "login_url": "https://login.microsoftonline.com",
        "check_url": "https://account.microsoft.com",
        "signed_in_indicator": "account.microsoft.com",
    },
    "google": {
        "login_url": "https://accounts.google.com/signin",
        "check_url": "https://myaccount.google.com",
        "signed_in_indicator": "myaccount.google.com",
    },
    "github": {
        "login_url": "https://github.com/login",
        "check_url": "https://github.com/settings/profile",
        "signed_in_indicator": "github.com/settings",
    },
}


class AuthManager:
    """Playwright-based auth manager with cookie persistence."""

    def __init__(self, device: str = "iphone_15", cookie_file: str = "./cookies.json",
                 output_dir: str = "./auth_output"):
        self.device = device
        self.cookie_file = cookie_file
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def manual_login(self, provider: str = "microsoft", timeout: int = 120) -> dict:
        """Open browser for manual login, then save cookies."""
        cfg = PROVIDERS.get(provider, PROVIDERS["microsoft"])
        print(f"\nManual login: {provider}")
        print(f"Opening {cfg['login_url']} in headed browser...")
        print(f"Please complete login within {timeout}s. Cookies will be saved automatically.\n")

        with MobileBrowser(device=self.device, headless=False, cookie_file=None) as browser:
            browser.navigate(cfg["login_url"])

            # Wait for user to complete login
            start = time.time()
            logged_in = False
            while time.time() - start < timeout:
                try:
                    url = browser.current_url()
                    if cfg["signed_in_indicator"] in url:
                        logged_in = True
                        break
                except Exception:
                    pass
                browser.wait_ms(2000)

            # Save cookies regardless
            browser.save_cookies(self.cookie_file)
            ss_path = str(self.output_dir / "login_final.png")
            browser.screenshot(ss_path)

            result = {
                "success": logged_in,
                "provider": provider,
                "cookie_file": self.cookie_file,
                "screenshot": ss_path,
                "final_url": browser.current_url(),
            }
            print(f"{'Logged in' if logged_in else 'Timeout — cookies saved anyway'}")
            print(f"Cookies: {self.cookie_file}")
            return result

    def auto_login(self, provider: str = "microsoft", email: str = "", password: str = "") -> dict:
        """Automated login via Playwright (best-effort, may need 2FA manually)."""
        cfg = PROVIDERS.get(provider, PROVIDERS["microsoft"])
        if not email or not password:
            email = os.environ.get(f"{provider.upper()}_EMAIL", "")
            password = os.environ.get(f"{provider.upper()}_PASSWORD", "")
        if not email or not password:
            return {"success": False, "error": f"Set {provider.upper()}_EMAIL and {provider.upper()}_PASSWORD"}

        print(f"\nAuto login: {provider} ({email[:3]}***)")

        with MobileBrowser(device=self.device, headless=False) as browser:
            browser.navigate(cfg["login_url"])
            browser.wait_ms(2000)

            try:
                if provider == "microsoft":
                    browser.type_text("input[type='email']", email)
                    browser.click("input[type='submit']")
                    browser.wait_ms(3000)
                    browser.type_text("input[type='password']", password)
                    browser.click("input[type='submit']")
                elif provider == "google":
                    browser.type_text("input[type='email']", email)
                    browser.click("#identifierNext")
                    browser.wait_ms(3000)
                    browser.type_text("input[type='password']", password)
                    browser.click("#passwordNext")
                elif provider == "github":
                    browser.type_text("#login_field", email)
                    browser.type_text("#password", password)
                    browser.click("input[type='submit']")

                # Wait for redirect
                browser.wait_ms(5000)
                ss_path = str(self.output_dir / "auto_login.png")
                browser.screenshot(ss_path)

                url = browser.current_url()
                logged_in = cfg["signed_in_indicator"] in url

                if not logged_in:
                    print("2FA or additional step needed. Waiting 60s for manual completion...")
                    browser.wait_ms(60000)
                    url = browser.current_url()
                    logged_in = cfg["signed_in_indicator"] in url

                browser.save_cookies(self.cookie_file)
                return {"success": logged_in, "provider": provider, "cookie_file": self.cookie_file,
                        "screenshot": ss_path, "final_url": url}

            except Exception as e:
                return {"success": False, "error": str(e), "provider": provider}

    def check_status(self, provider: str = "microsoft") -> dict:
        """Check if cookies are still valid."""
        cfg = PROVIDERS.get(provider, PROVIDERS["microsoft"])
        if not Path(self.cookie_file).exists():
            return {"logged_in": False, "reason": "No cookie file"}

        with MobileBrowser(device=self.device, headless=True, cookie_file=self.cookie_file) as browser:
            browser.navigate(cfg["check_url"])
            browser.wait_ms(3000)
            url = browser.current_url()
            logged_in = cfg["signed_in_indicator"] in url
            return {"logged_in": logged_in, "provider": provider, "url": url}

    def logout(self, provider: str = "microsoft") -> dict:
        """Clear cookies and optionally visit logout URL."""
        if Path(self.cookie_file).exists():
            Path(self.cookie_file).unlink()
        return {"success": True, "message": f"Cookies cleared for {provider}"}


def main():
    parser = argparse.ArgumentParser(description="Auth Manager — Playwright-based login")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--manual", action="store_true", help="Manual login (headed browser)")
    actions.add_argument("--auto", action="store_true", help="Automated login")
    actions.add_argument("--check", action="store_true", help="Check login status")
    actions.add_argument("--logout", action="store_true", help="Clear cookies")

    parser.add_argument("--provider", default="microsoft", choices=list(PROVIDERS.keys()))
    parser.add_argument("--device", default="iphone_15", choices=list(DEVICES.keys()))
    parser.add_argument("--cookies", default="./cookies.json")
    parser.add_argument("--output", default="./auth_output")
    parser.add_argument("--email", default="")
    parser.add_argument("--password", default="")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    mgr = AuthManager(device=args.device, cookie_file=args.cookies, output_dir=args.output)

    if args.manual:
        result = mgr.manual_login(provider=args.provider, timeout=args.timeout)
    elif args.auto:
        result = mgr.auto_login(provider=args.provider, email=args.email, password=args.password)
    elif args.check:
        result = mgr.check_status(provider=args.provider)
    elif args.logout:
        result = mgr.logout(provider=args.provider)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for k, v in result.items():
            print(f"  {k}: {v}")

    sys.exit(0 if result.get("success", result.get("logged_in", False)) else 1)


if __name__ == "__main__":
    main()
