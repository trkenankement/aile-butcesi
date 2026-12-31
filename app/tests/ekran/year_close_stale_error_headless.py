"""Real Chromium regression for stale year-close HTTP responses.

Run: python -B app/tests/ekran/year_close_stale_error_headless.py
Temporary local fixture; no real data or network provider access.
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
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen(
            [sys.executable, "-B", str(Path(__file__).with_name("sunucu.py")), "ornek"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True,
        )
        try:
            ready = json.loads(server.stdout.readline())
            threading.Thread(target=lambda: server.stdout.read(), daemon=True).start()
            origin = f"http://127.0.0.1:{ready['port']}"
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(locale="tr-TR", service_workers="block")
                context.route("**/*", lambda route: route.continue_()
                              if route.request.url.startswith(origin + "/") else route.abort())
                page = context.new_page()
                page.goto(origin)
                page.locator("#login-members button").filter(has_text=ready["members"][0]).click()
                page.locator("#login-pin").fill("123456")
                page.locator("#login-form button[type=submit]").click()
                expect(page.locator("#profile-name")).to_have_text(ready["members"][0], timeout=30000)
                for year in (2024, 2025, 2026):
                    result = context.request.post(origin + "/api/years", data={"year": year})
                    assert result.status in (200, 201, 409), (year, result.status)
                page.reload()
                page.wait_for_load_state("networkidle")
                expect(page.locator('[data-page="plan"]')).to_be_visible(timeout=30000)
                page.locator('[data-page="plan"]').click()
                if not page.locator("#page-plan").is_visible():
                    page.wait_for_timeout(300)
                    page.locator('[data-page="plan"]').click()
                expect(page.locator("#page-plan")).to_be_visible(timeout=15000)
                panel = page.locator("#year-close-panel")
                title = page.locator("#year-close-title")
                select = page.locator("#plan-year")
                select.select_option("2026")
                expect(title).to_contain_text("2026")
                expect(panel).to_be_visible()
                held = []
                def hold(route):
                    held.append(route)
                def wait_held():
                    for _ in range(100):
                        if held:
                            return
                        page.wait_for_timeout(100)
                    raise AssertionError("old HTTP request not intercepted")
                old_url = "**/api/years/2024/close"
                page.route(old_url, hold)
                select.select_option("2024")
                wait_held()
                select.select_option("2025")
                expect(title).to_contain_text("2025")
                expect(panel).to_be_visible()
                held.pop(0).fulfill(status=503, content_type="application/json", body="{}")
                page.wait_for_timeout(300)
                assert select.input_value() == "2025"
                expect(title).to_contain_text("2025")
                expect(panel).to_be_visible()
                print("PASS obsolete HTTP503 ignored; 2025 panel remains visible")
                # Successful obsolete responses must remain ignored too.
                select.select_option("2024")
                wait_held()
                select.select_option("2025")
                expect(title).to_contain_text("2025")
                body = context.request.get(origin + "/api/years/2024/close").json()
                held.pop(0).fulfill(status=200, content_type="application/json", body=json.dumps(body))
                page.wait_for_timeout(300)
                expect(title).to_contain_text("2025")
                expect(panel).to_be_visible()
                page.unroute(old_url, hold)
                print("PASS obsolete HTTP200 ignored")
                # Current error must still hide the panel.
                page.route(old_url, lambda route: route.fulfill(status=503, content_type="application/json", body="{}"))
                select.select_option("2024")
                expect(panel).not_to_be_visible()
                page.unroute(old_url)
                select.select_option("2025")
                expect(title).to_contain_text("2025")
                expect(panel).to_be_visible()
                print("PASS current HTTP503 hidden; subsequent current year recovery visible")
                context.close()
                browser.close()
        finally:
            server.stdin.close()
            server.wait(timeout=15)


if __name__ == "__main__":
    run()
