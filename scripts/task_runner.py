#!/usr/bin/env python3
"""Task runner: reads task JSON (compatible with original task_schema.json) and executes via Playwright."""

import argparse
import json
import sys
import time
from pathlib import Path
from mobile_browser import MobileBrowser, DEVICES


def run_step(browser: MobileBrowser, step: dict, output_dir: str, step_idx: int) -> dict:
    action = step["action"]
    result = {"step": step_idx, "action": action, "status": "ok"}

    try:
        if action == "navigate":
            url = step.get("value") or step.get("target", "")
            browser.navigate(url, timeout=step.get("wait_ms", 30000))
            result["url"] = browser.current_url()

        elif action == "screenshot":
            label = step.get("screenshot_label", f"step_{step_idx}")
            path = str(Path(output_dir) / f"{label}.png")
            browser.screenshot(path, full_page=step.get("full_page", False))
            result["path"] = path

        elif action in ("tap", "click"):
            target = step.get("target", "")
            if "," in target and all(p.strip().isdigit() for p in target.split(",")):
                x, y = [int(p.strip()) for p in target.split(",")]
                browser.tap_coordinates(x, y)
            else:
                browser.click(target)

        elif action == "scroll":
            direction = step.get("direction", "down")
            browser.scroll(direction, step.get("amount", 500))

        elif action in ("type", "input"):
            browser.type_text(step.get("target", "input"), step.get("value", ""))

        elif action == "extract":
            result["data"] = browser.extract_all()

        elif action == "wait":
            if step.get("target"):
                browser.wait_for(step["target"], timeout=step.get("wait_ms", 10000))
            else:
                browser.wait_ms(step.get("wait_ms", 1000))

        elif action == "back":
            browser.go_back()

        elif action == "assert_text":
            text = browser.extract_text()
            expected = step.get("value", "")
            if expected.lower() not in text.lower():
                result["status"] = "fail"
                result["error"] = f"Text '{expected}' not found on page"

        elif action == "assert_element":
            try:
                browser.wait_for(step.get("target", ""), timeout=step.get("wait_ms", 5000))
            except Exception:
                result["status"] = "fail"
                result["error"] = f"Element '{step.get('target')}' not found"

        else:
            result["status"] = "skip"
            result["error"] = f"Unknown action: {action}"

        # Post-step wait
        if step.get("wait_ms") and action not in ("wait",):
            browser.wait_ms(min(step["wait_ms"], 10000))

    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


def run_task(task: dict, device: str = "pixel_7", output_dir: str = "/tmp/edge-mobile-output",
             cookie_file: str | None = None, headless: bool = True) -> dict:
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    task_id = task.get("task_id", "UNKNOWN")
    results = {"task_id": task_id, "device": device, "steps": [], "status": "ok"}

    with MobileBrowser(device=device, headless=headless, cookie_file=cookie_file) as browser:
        # Navigate to starting URL if provided
        if task.get("url"):
            browser.navigate(task["url"])
            browser.wait_ms(1000)

        for i, step in enumerate(task.get("steps", [])):
            step_result = run_step(browser, step, output_dir, i)
            results["steps"].append(step_result)
            if step_result["status"] == "error":
                results["status"] = "error"
                results["error"] = f"Step {i} failed: {step_result.get('error')}"
                break

        # Final screenshot
        browser.screenshot(str(Path(output_dir) / "final.png"))

    return results


def main():
    parser = argparse.ArgumentParser(description="Task Runner for Edge Mobile Browsing")
    parser.add_argument("task_file", help="Path to task JSON file")
    parser.add_argument("--device", default="pixel_7", choices=list(DEVICES.keys()))
    parser.add_argument("--output", default="/tmp/edge-mobile-output", help="Output directory")
    parser.add_argument("--cookies", help="Cookie file path")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()

    with open(args.task_file) as f:
        data = json.load(f)

    # Support single task or array of tasks
    tasks = data if isinstance(data, list) else [data]
    all_results = []

    for task in tasks:
        tid = task.get("task_id", "UNKNOWN")
        out = str(Path(args.output) / tid)
        result = run_task(task, device=args.device, output_dir=out,
                          cookie_file=args.cookies, headless=not args.headed)
        all_results.append(result)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    # Write summary
    summary_path = str(Path(args.output) / "results.json")
    with open(summary_path, "w") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\nResults saved: {summary_path}")


if __name__ == "__main__":
    main()
