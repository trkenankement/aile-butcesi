"""Real Chromium regression for failed report year selection and CSV coherence.

Run: python -B app/tests/ekran/report_year_failure_headless.py
Uses only the repository temporary local server fixture and synthetic records.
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
                ctx = browser.new_context(locale="tr-TR", service_workers="block", accept_downloads=True)
                ctx.route("**/*", lambda route: route.continue_()
                          if route.request.url.startswith(origin + "/") else route.abort())
                page = ctx.new_page()
                page.goto(origin)
                page.locator("#login-members button").filter(has_text=ready["members"][0]).click()
                page.locator("#login-pin").fill("123456")
                page.locator("#login-form button[type=submit]").click()
                expect(page.locator("#profile-name")).to_have_text(ready["members"][0], timeout=30000)
                settings = ctx.request.get(origin + "/api/settings").json()
                member = next(m for m in settings["members"] if m["name"] == ready["members"][0])
                category = next(c for c in settings["categories"] if c["behavior"] == "expense")
                response = ctx.request.post(origin + "/api/accounts",
                                            data={"name": "QA report account", "kind": "banka"})
                assert response.status == 201, response.status
                account = response.json()["id"]
                existing_years = ctx.request.get(origin + "/api/reports/2026").json()["years"]
                for year in (2024, 2025, 2026):
                    if year in existing_years:
                        continue
                    close = ctx.request.get(origin + f"/api/years/{year}/close").json()
                    if close.get("closed"):
                        reopened = ctx.request.delete(origin + f"/api/years/{year}/close")
                        assert reopened.ok, reopened.status
                    result = ctx.request.post(origin + "/api/transactions", data={
                        "title": f"QA {year}", "transaction_type": "expense",
                        "transaction_date": f"{year}-01-15", "amount_minor": year,
                        "account_id": account, "member_id": member["id"], "category_id": category["id"],
                    })
                    assert result.status == 201, (year, result.status, result.text())
                page.reload()
                page.wait_for_load_state("networkidle")
                expect(page.locator('[data-page="reports"]')).to_be_visible(timeout=30000)
                page.locator('[data-page="reports"]').click()
                if not page.locator("#page-reports").is_visible():
                    page.wait_for_timeout(300)
                    page.locator('[data-page="reports"]').click()
                expect(page.locator("#page-reports")).to_be_visible()
                title, select, csv = (page.locator(x) for x in ("#report-title", "#report-year", "#report-csv"))
                select.select_option("2025")
                expect(title).to_contain_text("2025")
                expect(csv).to_have_attribute("href", "api/reports/2025.csv")
                held = []
                writes = []
                fetches = []
                page.on("request", lambda req: fetches.append(req.post_data_json)
                        if req.method == "POST" and req.url.endswith("/api/inflation/fetch") else None)
                page.on("request", lambda req: writes.append(req.post_data_json)
                        if req.method == "PUT" and req.url.endswith("/api/inflation") else None)
                initial_2025 = ctx.request.get(origin + "/api/reports/2025").json()["inflation_bp"]
                def hold(route):
                    held.append(route)
                def wait_held():
                    for _ in range(100):
                        if held:
                            return
                        page.wait_for_timeout(100)
                    raise AssertionError("old HTTP request not intercepted")
                url = "**/api/reports/2024"
                page.route(url, hold)
                page.locator("#report-inflation").fill("12,34")
                select.select_option("2024")
                wait_held()
                # Pending selection must not permit an old-year write.
                expect(page.locator("#report-inflation")).to_be_disabled()
                expect(page.locator("#report-inflation-save")).to_be_disabled()
                expect(page.locator("#report-inflation-fetch")).to_be_disabled()
                page.locator("#report-inflation-form").evaluate("f=>f.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))")
                page.locator("#report-inflation-fetch").evaluate("b=>b.dispatchEvent(new Event('click',{bubbles:true,cancelable:true}))")
                page.wait_for_timeout(250)
                assert writes == [] and fetches == [], (writes, fetches)
                assert ctx.request.get(origin + "/api/reports/2025").json()["inflation_bp"] == initial_2025
                print("PASS pending year rejects stale inflation write")
                # No previous year's download may be offered for a pending newer selection.
                expect(csv).not_to_be_visible()
                held.pop(0).fulfill(status=503, content_type="application/json", body="{}")
                expect(select).to_have_value("2025")
                expect(title).to_contain_text("2025")
                expect(csv).to_have_attribute("href", "api/reports/2025.csv")
                expect(csv).to_be_visible()
                expect(page.locator("#report-inflation-save")).to_be_enabled()
                csv.click()
                expect(page.locator("#confirm-dialog")).to_be_visible()
                with page.expect_download(timeout=15000) as download:
                    page.locator("#confirm-accept").click()
                assert download.value.suggested_filename == "aile-butcesi-rapor-2025.csv"
                download.value.delete()
                page.unroute(url, hold)
                print("PASS current HTTP503 restores previous year and correct CSV")
                # Retrying the same failed selection is possible without navigation.
                select.select_option("2024")
                expect(title).to_contain_text("2024")
                expect(csv).to_have_attribute("href", "api/reports/2024.csv")
                expect(csv).to_be_visible()
                expect(page.locator("#report-inflation")).to_be_enabled()
                expect(page.locator("#report-inflation-save")).to_be_enabled()
                page.locator("#report-inflation").fill("12,34")
                with page.expect_response(lambda response: response.url.endswith("/api/inflation") and response.request.method == "PUT") as result:
                    page.locator("#report-inflation-save").click()
                assert result.value.status == 200
                assert writes == [{"year": 2024, "rate_bp": 1234}], writes
                assert ctx.request.get(origin + "/api/reports/2024").json()["inflation_bp"] == 1234
                assert ctx.request.get(origin + "/api/reports/2025").json()["inflation_bp"] == initial_2025
                expect(page.locator("#report-inflation-save")).to_be_enabled()
                print("PASS retry failed year loads correct report and CSV; real inflation write only 2024")
                select.select_option("2025")
                expect(title).to_contain_text("2025")
                page.route(url, hold)
                select.select_option("2024")
                wait_held()
                select.select_option("2026")
                expect(title).to_contain_text("2026")
                held.pop(0).fulfill(status=503, content_type="application/json", body="{}")
                page.wait_for_timeout(300)
                expect(select).to_have_value("2026")
                expect(csv).to_have_attribute("href", "api/reports/2026.csv")
                expect(csv).to_be_visible()
                print("PASS obsolete HTTP503 does not roll back newer report")
                select.select_option("2024")
                wait_held()
                select.select_option("2025")
                expect(title).to_contain_text("2025")
                old = ctx.request.get(origin + "/api/reports/2024").json()
                held.pop(0).fulfill(status=200, content_type="application/json", body=json.dumps(old))
                page.wait_for_timeout(300)
                expect(select).to_have_value("2025")
                expect(csv).to_have_attribute("href", "api/reports/2025.csv")
                expect(csv).to_be_visible()
                print("PASS obsolete HTTP200 does not overwrite newest report")
                # A stale event after leaving the reports page cannot write an inflation value.
                page.locator('[data-page="plan"]').click()
                expect(page.locator("#page-plan")).to_be_visible()
                page.locator("#report-inflation-form").evaluate("f=>f.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))")
                page.wait_for_timeout(250)
                assert len(writes) == 1 and not fetches, (writes, fetches)
                page.locator('[data-page="reports"]').click()
                expect(page.locator("#page-reports")).to_be_visible()
                expect(page.locator("#report-inflation-save")).to_be_enabled()
                print("PASS hidden report-page stale event ignored; returning re-enables valid controls")
                ctx.close()
                browser.close()
        finally:
            server.stdin.close()
            server.wait(timeout=15)


if __name__ == "__main__":
    run()
