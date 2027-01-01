"""Headless regression: blank installation currency choice, then immutable monetary units."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

with tempfile.TemporaryFile() as log:
    service = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("sunucu.py")), "bos"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True)
    try:
        ready = json.loads(service.stdout.readline())
        threading.Thread(target=lambda: service.stdout.read(), daemon=True).start()
        origin = f"http://127.0.0.1:{ready['port']}"
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(locale="tr-TR", viewport={"width":1280, "height":900},service_workers="block")
            context.route("**/*", lambda r:r.continue_() if r.request.url.startswith(origin+"/") else r.abort())
            def api(method, path, data=None, expected=200):
                result=context.request.fetch(origin+path,method=method,data=data)
                assert result.status==expected,(method,path,result.status)
                return result.json()

            api("POST","/api/admin",{"name":"Synthetic QA","password":"fixture-only-currency-guard-123"},201)
            page=context.new_page()
            page.goto(origin)
            expect(page.locator("#setup-dialog")).to_be_visible()
            select=page.locator("#setup-currency")
            expect(select).to_be_enabled()
            select.select_option("EUR")
            page.locator("#setup-next").click()
            expect(page.locator("#setup-step-label")).to_have_text("2 / 4")
            assert api("GET","/api/settings")["household"]["currency"]=="EUR"
            api("PUT","/api/household",{"setup_completed":True})
            page.reload()
            expect(page.locator("#page-overview")).to_be_visible()
            page.locator("#main-nav [data-page=settings]").click()
            expect(page.locator("#page-settings")).to_be_visible()
            choice=page.locator("#settings-currency")
            expect(choice).to_be_enabled()
            choice.select_option("GBP")
            expect(page.locator("#confirm-dialog")).to_be_visible()
            with page.expect_response(lambda r: r.url.endswith("/api/household") and r.request.method == "PUT") as saved:
                page.locator("#confirm-accept").click()
            assert saved.value.status == 200
            expect(choice).to_have_value("GBP")
            assert api("GET","/api/settings")["household"]["currency"]=="GBP"
            member=api("GET","/api/settings")["members"][0]["id"]
            account=api("POST","/api/accounts",{"name":"QA balance","kind":"banka","owner_member_id":member,
                        "track_balance":True,"opening_balance_minor":125000,"opening_date":"2026-01-01"},201)["id"]
            settings=api("GET","/api/settings")
            category=next(row["id"] for row in settings["categories"] if row["behavior"]=="expense")
            api("POST","/api/transactions",{"title":"QA expense","transaction_type":"expense","amount_minor":1000,
                      "transaction_date":"2026-01-01","member_id":member,"account_id":account,"category_id":category},201)
            api("POST","/api/fx",{"currency":"EUR","rate_date":"2026-01-01","rate_micro":800000})
            original=api("GET","/api/settings")
            transactions=api("GET","/api/transactions")
            page.reload(wait_until="networkidle")
            page.locator("#main-nav [data-page=settings]").click()
            expect(page.locator("#page-settings")).to_be_visible()
            expect(choice).to_be_disabled()
            expect(page.locator("#settings-currency-note")).to_contain_text("kilitli")
            page.locator("[data-page=members]").click()
            page.locator("#family-settings").click()
            expect(select).to_be_disabled()
            expect(select).to_have_value("GBP")
            expect(page.locator("#setup-currency-note")).to_contain_text("kilitli")
            api("PUT","/api/household",{"currency":"USD"},409)
            after=api("GET","/api/settings")
            assert after["household"]["currency"]=="GBP"
            assert after["accounts"]==original["accounts"]
            assert api("GET","/api/transactions")==transactions
            print("PASS: empty setup/settings currency selection, both populated UI controls disabled, direct API 409, records and balances preserved")
            context.close()
            browser.close()
    finally:
        service.stdin.close()
        service.wait(timeout=15)
