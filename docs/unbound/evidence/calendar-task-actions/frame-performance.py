"""Measure actual month grid frame intervals in Chromium against a built app."""

import json
import math
import os
from pathlib import Path
from statistics import median

from playwright.sync_api import expect, sync_playwright

ORIGIN = os.environ.get("UNBOUND_WEB", "http://127.0.0.1:3010")
OUTPUT = Path(os.environ.get("UNBOUND_EVIDENCE", "/tmp/unbound-calendar-task-actions"))
OUTPUT.mkdir(parents=True, exist_ok=True)
WIDTHS = [1920, 1440, 1280, 1024, 768, 390, 360]


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(f"{ORIGIN}/guest/tasks?schedule=2028-02-29&period=month")
    expect(page.get_by_role("heading", name="月排期")).to_be_visible()
    page.evaluate("""() => {
      window.calendarBench = { runs: [], longTasks: [] };
      const observer = new PerformanceObserver(entries => {
        calendarBench.longTasks.push(...entries.getEntries().map(entry => entry.duration));
      });
      observer.observe({ type: 'longtask' });
      document.addEventListener('animationstart', event => {
        if (!event.animationName.startsWith('calendar-arrival')) return;
        const grid = event.target;
        const times = [];
        const transforms = new Set();
        const frame = now => {
          if (!grid.isConnected) return;
          times.push(now);
          transforms.add(getComputedStyle(grid).transform);
          if (grid.getAnimations().length) requestAnimationFrame(frame);
          else calendarBench.runs.push({
            intervals: times.slice(1).map((value, index) => value - times[index]),
            distinctTransforms: transforms.size
          });
        };
        requestAnimationFrame(frame);
      });
    }""")
    results = []
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth") == width
        page.evaluate("calendarBench.runs = []; calendarBench.longTasks = []")
        for index, name in enumerate(("下月", "上月", "下月", "上月"), start=1):
            page.get_by_role("button", name=name).click()
            page.wait_for_function("count => calendarBench.runs.length >= count", arg=index)
        measurement = page.evaluate("calendarBench")
        samples = sorted(interval for run in measurement["runs"] for interval in run["intervals"])
        assert len(samples) > 20
        results.append({
            "width": width, "frameIntervals": len(samples), "medianMs": round(median(samples), 2),
            "p95Ms": round(samples[math.ceil(len(samples) * 0.95) - 1], 2),
            "maxMs": round(max(samples), 2), "framesOver25Ms": sum(value > 25 for value in samples),
            "minimumDistinctTransforms": min(run["distinctTransforms"] for run in measurement["runs"]),
            "longTasksMs": measurement["longTasks"],
        })
    report = {"browser": browser.version, "appSurface": "production build, guest month calendar",
              "transitionsPerViewport": 4, "viewportMeasurements": results}
    (OUTPUT / "frame-performance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    browser.close()
