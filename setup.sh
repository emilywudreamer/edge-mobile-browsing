#!/bin/bash
set -e
echo "=== Edge Mobile Browsing v3 Setup ==="
echo "Installing Python dependencies..."
pip install playwright Pillow
echo "Installing Chromium for Playwright..."
playwright install chromium --with-deps
echo "=== Setup complete ==="
echo "Test with: python scripts/mobile_browser.py --url 'https://m.baidu.com' --device iphone_15 --screenshot /tmp/test.png"
