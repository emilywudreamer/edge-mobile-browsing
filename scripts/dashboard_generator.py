#!/usr/bin/env python3
"""
Dashboard Generator — HTML test report with screenshot gallery.

Generates a single-page HTML dashboard from task execution results:
  - Task summary with pass/fail rates
  - Screenshot gallery
  - Timing statistics
  - Step-by-step log

Usage:
  python dashboard_generator.py --input results.json --output report.html
  python dashboard_generator.py --batch ./results/ --output report.html
"""

import argparse
import base64
import glob
import html
import json
import os
import sys
from datetime import datetime
from pathlib import Path


def _esc(s):
    return html.escape(str(s)) if s else ""


def _duration_fmt(seconds):
    s = int(seconds)
    if s < 60:
        return f"{s}s"
    return f"{s // 60}m {s % 60}s"


def _status_badge(status):
    colors = {
        "ok": ("#2cb67d", "#e8f8f0"),
        "pass": ("#2cb67d", "#e8f8f0"),
        "fail": ("#d94444", "#fce8e8"),
        "error": ("#d94444", "#fce8e8"),
        "skip": ("#9b90a8", "#f3f0f7"),
    }
    fg, bg = colors.get(status, ("#9b90a8", "#f3f0f7"))
    return f'<span style="background:{bg};color:{fg};padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600">{_esc(status)}</span>'


def _embed_image(path):
    """Embed image as base64 data URI if file exists."""
    try:
        p = Path(path)
        if p.exists() and p.stat().st_size < 5_000_000:
            b64 = base64.b64encode(p.read_bytes()).decode()
            return f"data:image/png;base64,{b64}"
    except Exception:
        pass
    return ""


CSS = """
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Inter',-apple-system,sans-serif;background:#faf9fb;color:#1a1225;padding:32px;max-width:1100px;margin:auto}
.header{margin-bottom:28px}
.header h1{font-size:24px;font-weight:700;color:#4a2d8a}
.header p{font-size:13px;color:#9b90a8;margin-top:4px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:24px}
.card{background:#fff;border:1px solid #eee8f3;border-radius:16px;padding:20px;box-shadow:0 1px 3px rgba(26,18,37,0.04)}
.stat-num{font-size:32px;font-weight:800;line-height:1.1;margin:4px 0}
.stat-label{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.8px;color:#9b90a8}
.task-card{margin-bottom:16px}
.task-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
.task-title{font-size:16px;font-weight:700}
.task-desc{font-size:13px;color:#6a5f7a;margin-bottom:12px}
.steps-table{width:100%;border-collapse:collapse;font-size:13px}
.steps-table th{text-align:left;padding:8px;border-bottom:2px solid #eee8f3;font-weight:600;color:#9b90a8;font-size:11px;text-transform:uppercase}
.steps-table td{padding:8px;border-bottom:1px solid #eee8f3}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px;margin-top:16px}
.gallery img{width:100%;border-radius:8px;border:1px solid #eee8f3;cursor:pointer}
.gallery img:hover{box-shadow:0 4px 12px rgba(0,0,0,0.1)}
.toggle-btn{font-size:13px;font-weight:600;color:#6c3fc5;background:none;border:none;cursor:pointer;padding:4px 0}
.hidden{display:none}
@media(max-width:720px){.stats{grid-template-columns:repeat(2,1fr)}}
"""


def render_report(tasks: list[dict]) -> str:
    """Generate HTML report from task results."""
    total = len(tasks)
    passed = sum(1 for t in tasks if t.get("status") == "ok")
    failed = total - passed
    total_steps = sum(len(t.get("steps", [])) for t in tasks)
    total_time = sum(
        sum(s.get("duration_s", 0) for s in t.get("steps", []))
        for t in tasks
    )

    pass_rate = round(passed / total * 100) if total else 0
    rate_color = "#2cb67d" if pass_rate >= 80 else ("#e8850c" if pass_rate >= 50 else "#d94444")

    stats_html = f"""
    <div class="stats">
      <div class="card"><div class="stat-label">Total Tasks</div><div class="stat-num">{total}</div></div>
      <div class="card"><div class="stat-label">Pass Rate</div><div class="stat-num" style="color:{rate_color}">{pass_rate}%</div></div>
      <div class="card"><div class="stat-label">Total Steps</div><div class="stat-num">{total_steps}</div></div>
      <div class="card"><div class="stat-label">Total Time</div><div class="stat-num">{_duration_fmt(total_time)}</div></div>
    </div>"""

    tasks_html = ""
    for i, task in enumerate(tasks):
        tid = _esc(task.get("task_id", f"Task-{i}"))
        desc = _esc(task.get("description", task.get("agent_task", "")[:100]))
        status = task.get("status", "ok")
        device = _esc(task.get("device", ""))
        steps = task.get("steps", [])

        # Steps table
        step_rows = ""
        for s in steps:
            step_rows += f"""<tr>
              <td>{s.get('step', s.get('action', ''))}</td>
              <td><code>{_esc(s.get('action', ''))}</code></td>
              <td>{_esc(str(s.get('params', s.get('target', '')))[:60])}</td>
              <td>{_status_badge(s.get('status', 'ok'))}</td>
              <td>{s.get('duration_s', 0):.1f}s</td>
            </tr>"""

        # Screenshot gallery
        gallery = ""
        screenshot_paths = [s.get("screenshot_path", s.get("path", "")) for s in steps if s.get("screenshot_path") or s.get("path")]
        if screenshot_paths:
            imgs = ""
            for sp in screenshot_paths:
                data_uri = _embed_image(sp)
                if data_uri:
                    imgs += f'<img src="{data_uri}" title="{_esc(Path(sp).name)}" loading="lazy">'
            if imgs:
                gallery = f'<div class="gallery">{imgs}</div>'

        tasks_html += f"""
        <div class="card task-card">
          <div class="task-header">
            <div>
              <span class="task-title">{tid}</span>
              {f'<span style="margin-left:8px;font-size:12px;color:#9b90a8">{device}</span>' if device else ''}
            </div>
            {_status_badge(status)}
          </div>
          <div class="task-desc">{desc}</div>
          <button class="toggle-btn" onclick="var t=this.nextElementSibling;t.classList.toggle('hidden')">
            {len(steps)} steps — click to expand
          </button>
          <div class="hidden">
            <table class="steps-table">
              <tr><th>#</th><th>Action</th><th>Details</th><th>Status</th><th>Time</th></tr>
              {step_rows}
            </table>
            {gallery}
          </div>
        </div>"""

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mobile Browsing Test Report</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body>
<div class="header">
  <h1>Mobile Browsing Test Report</h1>
  <p>Generated {now} | {total} tasks | {passed} passed, {failed} failed</p>
</div>
{stats_html}
{tasks_html}
</body></html>"""


def main():
    parser = argparse.ArgumentParser(description="Dashboard Generator — HTML test report")
    parser.add_argument("--input", help="Single results JSON file")
    parser.add_argument("--batch", help="Directory of result JSON files")
    parser.add_argument("--output", required=True, help="Output HTML path")
    args = parser.parse_args()

    tasks = []
    if args.batch:
        for f in sorted(glob.glob(os.path.join(args.batch, "**/*.json"), recursive=True)):
            try:
                with open(f) as fh:
                    data = json.load(fh)
                if isinstance(data, list):
                    tasks.extend(data)
                else:
                    tasks.append(data)
            except Exception:
                pass
    elif args.input:
        with open(args.input) as f:
            data = json.load(f)
        tasks = data if isinstance(data, list) else [data]
    else:
        parser.error("Provide --input or --batch")

    html_out = render_report(tasks)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(html_out)
    print(f"Report: {args.output} ({len(tasks)} tasks)")


if __name__ == "__main__":
    main()
