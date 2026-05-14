# Edge Mobile Browsing v3 Setup (Windows)
# Run: powershell -ExecutionPolicy Bypass -File setup.ps1

Write-Host "=== Edge Mobile Browsing v3 Setup ===" -ForegroundColor Cyan

Write-Host "Installing Python dependencies..."
pip install playwright Pillow

Write-Host "Installing Chromium for Playwright..."
playwright install chromium --with-deps

Write-Host ""
Write-Host "=== Setup complete ===" -ForegroundColor Green
Write-Host "Test with:"
Write-Host "  python scripts/mobile_browser.py --url 'https://m.baidu.com' --device iphone_15 --screenshot test.png"
