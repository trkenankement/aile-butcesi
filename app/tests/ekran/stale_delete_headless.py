"""Two-tab transaction delete regression; run with existing Playwright Chromium."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect

with tempfile.TemporaryFile() as log:
    service = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("sunucu.py")), "ornek"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True)
    try:
        ready = json.loads(service.stdout.readline())
        threading.Thread(target=lambda: service.stdout.read(), daemon=True).start()
        assert ready["port"] not in (18767, 18769)
        origin = f"http://127.0.0.1:{ready['port']}"
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(locale="tr-TR", viewport={"width": 1600, "height": 1000}, service_workers="block")
            ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
            a = ctx.new_page()
            a.goto(origin)
            a.locator("#login-members button").filter(has_text=ready["members"][0]).click()
            a.locator("#login-pin").fill("123456")
            a.locator("#login-form button[type=submit]").click()
            expect(a.locator("#page-overview")).to_be_visible()
            a.wait_for_load_state("networkidle")
            settings = ctx.request.get(origin + "/api/settings").json()
            mid = settings["viewer_id"]
            account = next(x for x in settings["accounts"] if x["owner_member_id"] == mid and x["kind"] == "banka" and x["active"])
            category = next(x for x in settings["categories"] if x["behavior"] == "expense" and x["active"])
            title = "QA two-tab stale delete"
            day = settings["today"]
            payload = dict(title=title, transaction_type="expense", amount_minor=1000, transaction_date=day,
                           member_id=mid, account_id=account["id"], category_id=category["id"])
            response = ctx.request.post(origin + "/api/transactions", data=payload, headers={"Origin": origin})
            assert response.status == 201, response.text()
            rid = response.json()["id"]
            path = f"/api/transactions/{rid}"
            def row():
                return next((t for t in ctx.request.get(origin + "/api/transactions").json() if t["id"] == rid), None)
            def balance():
                return next(x["balance_minor"] for x in ctx.request.get(origin + "/api/settings").json()["accounts"] if x["id"] == account["id"])
            def list_page(page):
                page.locator("[data-page=transactions]").click()
                page.locator("#month-select").fill(day[:7])
                page.locator("#month-select").dispatch_event("change")
                expect(page.get_by_role("button", name=f"{title} işlemini sil")).to_be_visible()
            a.reload(wait_until="networkidle")
            b = ctx.new_page()
            b.goto(origin, wait_until="networkidle")
            for page in (a,b):
                page.set_default_timeout(15000)
                list_page(page)
            old = row()
            assert old["amount_minor"] == 1000
            a.get_by_role("button", name=f"{title} işlemini düzenle").click()
            expect(a.locator("#transaction-dialog")).to_be_visible()
            a.locator("#transaction-amount").fill("15,00")
            with a.expect_response(lambda r: r.url.endswith(path) and r.request.method == "PUT") as saved:
                a.locator("#transaction-form button[type=submit]").click()
            assert saved.value.status == 200
            expect(a.locator("#transaction-dialog")).not_to_be_visible()
            current = row()
            before_balance = balance()
            assert current["amount_minor"] == 1500 and current["version"] > old["version"]
            delete = b.get_by_role("button", name=f"{title} işlemini sil")
            delete.click()
            expect(b.get_by_role("alertdialog")).to_be_visible()
            with b.expect_response(lambda r: r.url.endswith(path) and r.request.method == "DELETE") as stale:
                b.locator("#confirm-accept").click()
            # Red test reports actual HTTP and persisted state before asserting green.
            result = stale.value
            print(json.dumps(dict(stale_http=result.status, sent=result.request.post_data, before=current,
                                  after=row(), balance_before=before_balance, balance_after=balance()), ensure_ascii=False), flush=True)
            assert result.status == 409 and result.request.post_data_json == {"version": old["version"]}
            expect(b.locator("#toast")).to_contain_text("değiştirilmiş")
            assert row() == current and balance() == before_balance
            b.reload(wait_until="networkidle")
            list_page(b)
            delete = b.get_by_role("button", name=f"{title} işlemini sil")
            delete.click()
            expect(b.get_by_role("alertdialog")).to_be_visible()
            b.locator("#confirm-cancel").click()
            assert row() == current and balance() == before_balance
            delete.click()
            with b.expect_response(lambda r: r.url.endswith(path) and r.request.method == "DELETE") as deleted:
                b.locator("#confirm-accept").click()
            assert deleted.value.status == 200 and deleted.value.request.post_data_json == {"version": current["version"]}
            assert row() is None
            expect(b.locator("#toast .toast-action")).to_be_visible()
            with b.expect_response(lambda r: r.url.endswith("/api/transactions/undo") and r.request.method == "POST") as undone:
                b.locator("#toast .toast-action").click()
            assert undone.value.status == 200
            restored = row()
            assert restored["amount_minor"] == 1500 and restored["title"] == current["title"] and balance() == before_balance
            print(json.dumps(dict(status="PASS", fresh_http=deleted.value.status, undo_http=undone.value.status,
                                  updated_amount_minor=restored["amount_minor"], balance_restored=True)), flush=True)
            ctx.close()
            browser.close()
    finally:
        service.stdin.close()
        service.wait(timeout=15)
