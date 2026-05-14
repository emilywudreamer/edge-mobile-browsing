#!/usr/bin/env python3
"""
Unified Mobile Agent — LLM-Driven Playwright Automation
========================================================
Multi-step task orchestration with error recovery, screenshots, and logging.
Supports iPhone / Android / iPad device switching via Playwright emulation.

Usage:
  python mobile_agent.py --task task.json --output ./output
  python mobile_agent.py --test --output ./output --device iphone_15
  python mobile_agent.py --task task.json --max-steps 30 --model gpt-4o
"""

import argparse
import asyncio
import base64
import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from mobile_browser import MobileBrowser, DEVICES

# --- Configuration ---

LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:4141")
LLM_MODEL = os.environ.get("LLM_MODEL", "claude-opus-4.6-1m")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "copilot-proxy")

DEFAULT_MAX_STEPS = 20
STEP_DELAY = float(os.environ.get("STEP_DELAY", "1.0"))
MAX_RETRIES = 3

# --- Test Task ---

TEST_TASK = {
    "task_id": "MOBILE-TEST-001",
    "ground_truth": {
        "browsing_goal": "Quick test: search for weather in Seattle",
        "cognitive_stage": "quick_lookup",
    },
    "agent_task": (
        "PERSONA: A 28-year-old software engineer checking weather before a trip.\n\n"
        "GOAL: Open Google, search for 'Seattle weather this week', "
        "check the results, then look at one weather site for details.\n\n"
        "RULES:\n- Visit 2-3 pages max\n- Quick lookup, don't linger\n- Use the search bar"
    ),
    "max_steps": 8,
}

# --- System Prompt ---

SYSTEM_PROMPT = """You are controlling a mobile browser via Playwright. The browser emulates a real mobile device.
You are role-playing as a real person browsing the web — NOT an AI.

Available actions (respond with exactly ONE JSON object):

1. navigate(url) — Navigate to a URL
   {{"action": "navigate", "params": {{"url": "https://google.com"}}}}

2. click(selector) — Click an element by CSS selector
   {{"action": "click", "params": {{"selector": "#search-btn"}}}}

3. click_coords(x, y) — Click at viewport coordinates
   {{"action": "click_coords", "params": {{"x": 200, "y": 400}}}}

4. type_text(selector, text) — Type text into an input field
   {{"action": "type_text", "params": {{"selector": "input[name=q]", "text": "search query"}}}}

5. scroll_down() — Scroll page down
   {{"action": "scroll_down", "params": {{}}}}

6. scroll_up() — Scroll page up
   {{"action": "scroll_up", "params": {{}}}}

7. go_back() — Go back in history
   {{"action": "go_back", "params": {{}}}}

8. wait(seconds) — Wait/dwell on current page
   {{"action": "wait", "params": {{"seconds": 2}}}}

9. extract() — Extract page content (text, links, images)
   {{"action": "extract", "params": {{}}}}

10. done() — Task complete
    {{"action": "done", "params": {{"summary": "what I accomplished"}}}}

Device: {device_name} ({viewport_w}x{viewport_h})

IMPORTANT: Respond with ONLY a JSON object. Include a "thinking" field for your reasoning.
"""


# --- Data Classes ---

@dataclass
class PageVisit:
    url: str
    title: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    dwell_time_s: float = 0.0
    intent: str = "primary"
    content_snippet: str = ""
    screenshot_path: str = ""

    def to_dict(self):
        return {k: v for k, v in {
            "url": self.url, "title": self.title, "timestamp": self.timestamp,
            "dwell_time_s": self.dwell_time_s, "intent": self.intent,
            "content_snippet": self.content_snippet[:500], "screenshot_path": self.screenshot_path,
        }.items()}


@dataclass
class StepLog:
    step: int
    action: str
    params: dict
    thinking: str = ""
    intent: str = "unknown"
    expected_result: str = ""
    actual_result: str = ""
    screenshot_path: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_s: float = 0.0

    def to_dict(self):
        return {
            "step": self.step, "action": self.action, "params": self.params,
            "thinking": self.thinking, "intent": self.intent,
            "expected_result": self.expected_result, "actual_result": self.actual_result,
            "screenshot_path": self.screenshot_path, "timestamp": self.timestamp,
            "duration_s": self.duration_s,
        }


class MobileAgent:
    """LLM-driven mobile browsing agent using Playwright."""

    def __init__(self, device: str = "iphone_15", output_dir: str = "./output",
                 max_steps: int = DEFAULT_MAX_STEPS, headless: bool = True,
                 llm_base_url: str = LLM_BASE_URL, llm_model: str = LLM_MODEL,
                 llm_api_key: str = LLM_API_KEY, cookie_file: str | None = None):
        self.device = device
        self.output_dir = Path(output_dir)
        self.max_steps = max_steps
        self.headless = headless
        self.llm_base_url = llm_base_url.rstrip("/")
        self.llm_model = llm_model
        self.llm_api_key = llm_api_key
        self.cookie_file = cookie_file

        self.pages_collected: list[PageVisit] = []
        self.step_log: list[StepLog] = []
        self._screenshot_counter = 0

        self.screenshots_dir = self.output_dir / "screenshots"
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)

    def _capture_screenshot(self, browser: MobileBrowser, label: str) -> tuple[str, bytes]:
        self._screenshot_counter += 1
        filename = f"{self._screenshot_counter:03d}_{label}.png"
        filepath = self.screenshots_dir / filename
        try:
            browser.screenshot(str(filepath))
            return str(filepath), filepath.read_bytes()
        except Exception as e:
            print(f"  Warning: Screenshot failed: {e}")
            return "", b""

    async def _call_llm(self, messages: list[dict]) -> dict:
        import urllib.request
        url = f"{self.llm_base_url}/v1/chat/completions"
        payload = json.dumps({
            "model": self.llm_model, "messages": messages,
            "max_tokens": 1024, "temperature": 0.7,
        }).encode()
        req = urllib.request.Request(url, data=payload, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", f"Bearer {self.llm_api_key}")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
                return self._parse_llm_response(data["choices"][0]["message"]["content"])
        except Exception as e:
            print(f"  LLM call failed: {e}")
            return {"action": "done", "params": {"summary": f"LLM error: {e}"}, "thinking": str(e)}

    def _parse_llm_response(self, content: str) -> dict:
        content = content.strip()
        for attempt in [
            lambda: json.loads(content),
            lambda: json.loads(re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL).group(1)),
            lambda: json.loads(re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', content).group(0)),
        ]:
            try:
                return attempt()
            except (json.JSONDecodeError, AttributeError):
                continue
        return {"action": "done", "params": {"summary": "Could not parse LLM response"}, "thinking": content[:200]}

    def _execute_action(self, browser: MobileBrowser, action: str, params: dict) -> str:
        for attempt in range(MAX_RETRIES):
            try:
                return self._do_action(browser, action, params)
            except Exception as e:
                if attempt < MAX_RETRIES - 1:
                    print(f"  Retry {attempt + 1}/{MAX_RETRIES}: {e}")
                    time.sleep(1)
                else:
                    return f"Action failed after {MAX_RETRIES} retries: {e}"

    def _do_action(self, browser: MobileBrowser, action: str, params: dict) -> str:
        if action == "navigate":
            browser.navigate(params["url"], timeout=30000)
            return f"Navigated to {params['url']}"
        elif action == "click":
            browser.click(params["selector"])
            return f"Clicked {params['selector']}"
        elif action == "click_coords":
            browser.tap_coordinates(int(params["x"]), int(params["y"]))
            return f"Clicked ({params['x']}, {params['y']})"
        elif action == "type_text":
            browser.type_text(params.get("selector", "input"), params.get("text", ""))
            return f"Typed: {params.get('text', '')[:50]}"
        elif action == "scroll_down":
            browser.scroll("down", 500)
            return "Scrolled down"
        elif action == "scroll_up":
            browser.scroll("up", 500)
            return "Scrolled up"
        elif action == "go_back":
            browser.go_back()
            return "Went back"
        elif action == "wait":
            browser.wait_ms(int(float(params.get("seconds", 2)) * 1000))
            return f"Waited {params.get('seconds', 2)}s"
        elif action == "extract":
            data = browser.extract_all()
            return f"Extracted: {data.get('title', '')} ({len(data.get('text', ''))} chars)"
        elif action == "done":
            return f"Done: {params.get('summary', 'Task complete')}"
        else:
            return f"Unknown action: {action}"

    async def run_task(self, task: dict) -> dict:
        task_id = task.get("task_id", f"MOBILE-{uuid.uuid4().hex[:8]}")
        agent_task = task.get("agent_task", "")
        max_steps = task.get("max_steps", self.max_steps)
        ground_truth = task.get("ground_truth", {})

        print(f"\n{'=' * 60}")
        print(f"Starting task: {task_id} | Device: {self.device} | Max steps: {max_steps}")
        print(f"{'=' * 60}\n")

        start_time = time.time()
        self.pages_collected = []
        self.step_log = []
        self._screenshot_counter = 0

        device_cfg = DEVICES.get(self.device, DEVICES["iphone_15"])
        vw = device_cfg["viewport"]["width"]
        vh = device_cfg["viewport"]["height"]

        system_msg = SYSTEM_PROMPT.format(device_name=self.device, viewport_w=vw, viewport_h=vh)
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Your browsing task:\n\n{agent_task}\n\nBegin now."},
        ]

        with MobileBrowser(device=self.device, headless=self.headless, cookie_file=self.cookie_file) as browser:
            last_url = ""
            for step in range(1, max_steps + 1):
                step_start = time.time()
                print(f"\n-- Step {step}/{max_steps} --")

                ss_path, ss_bytes = self._capture_screenshot(browser, f"step_{step:03d}")
                current_url = browser.current_url()
                if current_url != last_url:
                    print(f"  URL: {current_url[:80]}")

                # Build context message
                user_parts = []
                if ss_bytes:
                    b64 = base64.b64encode(ss_bytes).decode()
                    user_parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
                user_parts.append({"type": "text", "text": (
                    f"Step {step}/{max_steps} | URL: {current_url or 'about:blank'} | "
                    f"Pages visited: {len(self.pages_collected)}\n"
                    "Analyze the screenshot and decide your next action."
                )})
                messages.append({"role": "user", "content": user_parts})

                print("  Thinking...")
                llm_response = await self._call_llm(messages)
                action = llm_response.get("action", "done")
                params = llm_response.get("params", {})
                thinking = llm_response.get("thinking", "")
                print(f"  {thinking[:100]}")
                print(f"  Action: {action} {json.dumps(params)}")

                messages.append({"role": "assistant", "content": json.dumps(llm_response)})
                if len(messages) > 22:
                    messages = messages[:1] + messages[-20:]

                result = self._execute_action(browser, action, params)
                print(f"  Result: {result}")
                time.sleep(STEP_DELAY)

                # Track page visits
                new_url = browser.current_url()
                if new_url and new_url != current_url and not new_url.startswith(("about:", "chrome:", "data:")):
                    try:
                        title = browser.title()
                    except Exception:
                        title = ""
                    self.pages_collected.append(PageVisit(
                        url=new_url, title=title,
                        intent=llm_response.get("intent", "primary"),
                        screenshot_path=ss_path,
                    ))
                last_url = new_url

                self.step_log.append(StepLog(
                    step=step, action=action, params=params, thinking=thinking,
                    intent=llm_response.get("intent", "unknown"),
                    expected_result=llm_response.get("expected_result", ""),
                    actual_result=result, screenshot_path=ss_path,
                    duration_s=round(time.time() - step_start, 2),
                ))

                if action == "done":
                    print(f"\nTask complete at step {step}: {params.get('summary', '')}")
                    break

        total_time = time.time() - start_time
        output = {
            "task_id": task_id,
            "ground_truth": ground_truth,
            "agent_task": agent_task,
            "metadata": {
                "task_id": task_id, "device": self.device,
                "total_steps": len(self.step_log),
                "total_time_s": round(total_time, 2),
                "pages_collected": len(self.pages_collected),
                "llm_model": self.llm_model,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            "pages_collected": [p.to_dict() for p in self.pages_collected],
            "step_log": [s.to_dict() for s in self.step_log],
        }
        self._save_outputs(task_id, output)
        return output

    def _save_outputs(self, task_id: str, output: dict):
        full_path = self.output_dir / f"{task_id}_full.json"
        full_path.write_text(json.dumps(output, indent=2, ensure_ascii=False))
        print(f"\nOutput: {full_path}")

        # Create GIF from screenshots
        screenshots = sorted(self.screenshots_dir.glob("*.png"))
        if len(screenshots) >= 2:
            try:
                from PIL import Image
                frames = []
                for ss in screenshots:
                    img = Image.open(ss)
                    img = img.resize((img.width // 2, img.height // 2), Image.LANCZOS)
                    frames.append(img)
                gif_path = self.output_dir / f"{task_id}_recording.gif"
                frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=1500, loop=0)
                print(f"GIF: {gif_path}")
            except ImportError:
                pass


async def async_main():
    parser = argparse.ArgumentParser(description="Mobile Agent — LLM-Driven Playwright Automation")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--task", type=str, help="Path to task JSON file")
    source.add_argument("--test", action="store_true", help="Run built-in test task")
    parser.add_argument("--output", type=str, default="./output")
    parser.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    parser.add_argument("--device", type=str, default="iphone_15", choices=list(DEVICES.keys()))
    parser.add_argument("--model", type=str, default=LLM_MODEL)
    parser.add_argument("--base-url", type=str, default=LLM_BASE_URL)
    parser.add_argument("--api-key", type=str, default=LLM_API_KEY)
    parser.add_argument("--cookies", type=str, default=None)
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()

    task = TEST_TASK.copy() if args.test else json.loads(Path(args.task).read_text())
    if args.max_steps:
        task["max_steps"] = args.max_steps

    agent = MobileAgent(
        device=args.device, output_dir=args.output, max_steps=task.get("max_steps", args.max_steps),
        headless=not args.headed, llm_base_url=args.base_url, llm_model=args.model,
        llm_api_key=args.api_key, cookie_file=args.cookies,
    )
    result = await agent.run_task(task)
    m = result["metadata"]
    print(f"\nSummary: {m['total_steps']} steps, {m['pages_collected']} pages, {m['total_time_s']}s")


def main():
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
