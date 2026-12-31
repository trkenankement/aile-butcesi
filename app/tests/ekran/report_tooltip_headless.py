"""Responsive report tooltip regression; requires existing Playwright Chromium.

Run: python -B app/tests/ekran/report_tooltip_headless.py
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect


def run() -> None:
    # The repository's screen-test server creates and cleans a separate temporary DB.
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("sunucu.py")), "ornek"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True)
        try:
            ready = json.loads(server.stdout.readline())
            threading.Thread(target=lambda: server.stdout.read(), daemon=True).start()
            origin = f"http://127.0.0.1:{ready['port']}"
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(locale="tr-TR", viewport={"width": 1280, "height": 745}, service_workers="block")
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
                page = context.new_page()
                page.goto(origin)
                page.locator("#login-members button").filter(has_text=ready["members"][0]).click()
                page.locator("#login-pin").fill("123456")
                page.locator("#login-form button[type=submit]").click()
                # Wait for initial render to complete before opening a new page.
                expect(page.locator("#page-title")).to_have_text("Genel Bakış")
                expect(page.locator("#page-overview")).to_be_visible()
                page.wait_for_load_state("networkidle")
                expect(page.locator('[data-page="reports"]')).to_be_visible(timeout=30000)
                page.locator('[data-page="reports"]').click()
                expect(page.locator('#page-title')).to_have_text('Raporlar')
                for size in (375, 320, 390, 768, 1280):
                    page.set_viewport_size({"width":size,"height":745})
                    hit = page.locator('#report-chart svg .bar-hit').last
                    expect(hit).to_be_visible(timeout=15000)
                    # Playwright re-resolves the hit target if ResizeObserver redraws it.
                    hit.hover(timeout=15000)
                    tip=page.locator('#report-tooltip')
                    expect(tip).to_be_visible()
                    rect=tip.bounding_box(); assert rect is not None
                    assert rect['x'] >= -1 and rect['x']+rect['width'] <= size+1, (size,rect)
                    assert page.locator('html').evaluate('(e) => e.scrollWidth <= e.clientWidth + 1'), size
                    # Clicking away should dismiss a tooltip even on sticky touch hover.
                    page.locator('#page-title').click(); expect(tip).not_to_be_visible()
                    print(f'{size}px: tooltip within viewport; no horizontal scroll; dismiss OK')
                context.close(); browser.close()
        finally:
            server.stdin.close()
            server.wait(timeout=15)


if __name__ == '__main__':
    run()
