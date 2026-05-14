---
name: edge-mobile-browsing
description: "Playwright-based mobile browser emulation. Use when the user wants to: (1) simulate mobile browsing on any device, (2) run automated mobile browsing tasks, (3) capture mobile screenshots, (4) extract mobile page content, (5) run LLM-driven mobile agent, (6) generate test reports. Trigger phrases: 'mobile browsing', '手机浏览', 'mobile screenshot', '移动端截图', 'mobile page', 'run mobile task', '跑手机浏览任务', '移动端浏览', 'mobile emulation'."
---

# Edge Mobile Browsing (v3 — Playwright)

Uses **Playwright** with mobile device emulation. No Android emulator, no iOS simulator — just Chromium with the right viewport, UA, and touch settings. Zero crashes, works everywhere.

## Supported Devices

| Device | Viewport | Platform |
|--------|----------|----------|
| `iphone_15` | 393×852 | iOS 17 Safari |
| `iphone_14` | 390×844 | iOS 16 Safari |
| `pixel_7` | 412×915 | Android 14 Edge |
| `pixel_8` | 412×932 | Android 14 Edge |
| `samsung_s24` | 360×780 | Android 14 Edge |
| `ipad_pro` | 1024×1366 | iPadOS 17 Safari |

## Setup

```bash
# Linux/Mac
cd {SKILL_DIR} && bash setup.sh

# Windows
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1

# Manual
pip install playwright Pillow
playwright install chromium --with-deps
```

## Modules

### 1. mobile_browser.py — Core Browser
Playwright wrapper with device emulation, cookie persistence, multi-tab support.

```bash
# Screenshot
python scripts/mobile_browser.py --url "https://m.baidu.com" --device iphone_15 --screenshot /tmp/mobile.png

# Extract content
python scripts/mobile_browser.py --url "https://example.com" --device pixel_7 --extract

# With cookies
python scripts/mobile_browser.py --url "https://example.com" --cookies /tmp/cookies.json --screenshot /tmp/shot.png
```

Python API:
```python
from mobile_browser import MobileBrowser
with MobileBrowser(device="iphone_15", cookie_file="/tmp/cookies.json") as browser:
    browser.navigate("https://m.baidu.com")
    browser.screenshot("/tmp/shot.png", full_page=True)
    data = browser.extract_all()  # {url, title, text, links, images}
    browser.new_tab("https://page2.com")
    browser.switch_tab(0)
```

### 2. task_runner.py — Task Executor
Runs task JSON files (structured step-by-step automation).

```bash
python scripts/task_runner.py references/example_tasks.json --device iphone_15 --output /tmp/results/
```

### 3. mobile_agent.py — LLM-Driven Agent
Autonomous browsing agent that uses screenshots + LLM to navigate like a human.

```bash
# Built-in test
python scripts/mobile_agent.py --test --output /tmp/agent-output --device pixel_7

# Custom task
python scripts/mobile_agent.py --task task.json --output ./output --max-steps 20 --model gpt-4o

# With cookies and headed mode
python scripts/mobile_agent.py --task task.json --cookies ./cookies.json --headed
```

Environment variables: `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`

### 4. auth_manager.py — Authentication
Cookie-based auth with manual and automated login support.

```bash
# Manual login (opens headed browser, you complete login, cookies saved)
python scripts/auth_manager.py --manual --provider microsoft --cookies ./cookies.json

# Auto login (needs env vars: MICROSOFT_EMAIL, MICROSOFT_PASSWORD)
python scripts/auth_manager.py --auto --provider github --cookies ./cookies.json

# Check if cookies are still valid
python scripts/auth_manager.py --check --provider microsoft --cookies ./cookies.json

# Supported providers: microsoft, google, github
```

### 5. screenshot_manager.py — Screenshot Management
Capture, compare, watermark, and compile screenshots.

```bash
# Capture with watermark
python scripts/screenshot_manager.py capture --url https://m.baidu.com --device iphone_15 --watermark --output ./shots

# Compare before/after
python scripts/screenshot_manager.py compare --before before.png --after after.png --output diff.png

# Create GIF from screenshots
python scripts/screenshot_manager.py gif --dir ./shots --output recording.gif

# Batch capture multiple URLs
python scripts/screenshot_manager.py batch --urls https://m.baidu.com https://google.com --output ./shots
```

### 6. page_extractor.py — Page Content Extraction
Structured extraction: text, links, images, forms, headings, meta tags.

```bash
# Basic extraction
python scripts/page_extractor.py --url https://example.com --device pixel_7

# Wait for dynamic content
python scripts/page_extractor.py --url https://spa-app.com --wait-for ".content" --wait-ms 5000

# Save to file
python scripts/page_extractor.py --url https://example.com --output page.json
```

### 7. dashboard_generator.py — Test Reports
HTML dashboard with pass/fail rates, screenshot gallery, timing stats.

```bash
# Single result file
python scripts/dashboard_generator.py --input results.json --output report.html

# Batch from directory
python scripts/dashboard_generator.py --batch ./results/ --output report.html
```

## Task Schema

See `references/task_schema.json`. Example:
```json
{
  "task_id": "EM-001",
  "description": "Search on Bing",
  "url": "https://www.bing.com",
  "steps": [
    {"action": "navigate", "value": "https://www.bing.com"},
    {"action": "screenshot", "screenshot_label": "homepage"},
    {"action": "tap", "target": "#sb_form_q"},
    {"action": "type", "target": "#sb_form_q", "value": "Edge mobile"},
    {"action": "tap", "target": "#sb_form_go"},
    {"action": "wait", "wait_ms": 3000},
    {"action": "screenshot", "screenshot_label": "results"},
    {"action": "assert_text", "value": "Edge"}
  ],
  "tags": ["positive", "search"]
}
```

### Supported Actions
| Action | Parameters | Description |
|--------|-----------|-------------|
| `navigate` | `value`: URL | Open URL |
| `screenshot` | `screenshot_label`, `full_page` | Capture screenshot |
| `click`/`tap` | `target`: CSS or `x,y` | Click element/coords |
| `type`/`input` | `target`, `value` | Type into field |
| `scroll` | `direction`, `amount` | Scroll page |
| `wait` | `target` (selector) or `wait_ms` | Wait for element/time |
| `back` | — | Go back |
| `extract` | — | Get page content |
| `assert_text` | `value` | Verify text on page |
| `assert_element` | `target` | Verify element exists |

## File Structure

```
SKILL.md
setup.sh
requirements.txt
scripts/
  mobile_browser.py       — Core Playwright browser wrapper
  task_runner.py           — Task JSON executor
  mobile_agent.py          — LLM-driven autonomous agent
  auth_manager.py          — Cookie-based authentication
  screenshot_manager.py    — Screenshot capture & comparison
  page_extractor.py        — Structured page extraction
  dashboard_generator.py   — HTML test report generator
  setup.sh                 — Linux/Mac setup
  setup.ps1                — Windows setup
references/
  task_schema.json         — Task format schema
  example_tasks.json       — Example tasks
```

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `playwright._impl._errors.Error: Executable doesn't exist` | Run `playwright install chromium --with-deps` |
| `ModuleNotFoundError: No module named 'playwright'` | Run `pip install playwright` |
| Screenshots are blank | Increase `wait_ms` — page may not be loaded yet |
| Auth cookies expired | Re-run `auth_manager.py --manual` to re-login |
| LLM agent loops | Increase `--max-steps` or use a smarter model |
| Pillow not found (GIF/watermark) | Run `pip install Pillow` |
| Compare shows 100% diff | Images may be different sizes — they'll be auto-resized |
