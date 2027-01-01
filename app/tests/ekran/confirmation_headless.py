"""App-confirmation keyboard, focus, cancel/accept, records, and download regression.
Run: python -B app/tests/ekran/confirmation_headless.py
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

with tempfile.TemporaryFile() as log:
    service=subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('sunucu.py')),'ornek'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True)
    try:
        ready=json.loads(service.stdout.readline());threading.Thread(target=lambda:service.stdout.read(),daemon=True).start()
        origin=f"http://127.0.0.1:{ready['port']}"
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            context=browser.new_context(locale='tr-TR',viewport={'width':1280,'height':900},service_workers='block',accept_downloads=True)
            context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
            page=context.new_page();native=[]
            def native_dialog(dialog):
                native.append(dialog.type);dialog.dismiss()
            page.on('dialog',native_dialog)
            page.goto(origin);page.locator('#login-members button').filter(has_text=ready['members'][0]).click();page.locator('#login-pin').fill('123456');page.locator('#login-form button[type=submit]').click()
            expect(page.locator('#page-title')).to_have_text('Genel Bakış');page.wait_for_load_state('networkidle')
            modal=page.get_by_role('alertdialog');cancel=page.locator('#confirm-cancel');accept=page.locator('#confirm-accept');question=page.locator('#confirm-question');tx=page.locator('#transaction-dialog');count=lambda:len(context.request.get(origin+'/api/transactions').json())
            # The demo closes earlier years. Delete a dedicated entry in the open year.
            data = context.request.get(origin + "/api/settings").json()
            title = "QA onay işlemi"
            member = data["viewer_id"]
            account = next(a for a in data["accounts"] if a["owner_member_id"] == member and a["active"] and a["kind"] == "banka")
            category = next(c for c in data["categories"] if c["behavior"] == "expense" and c["active"])
            created = context.request.post(origin + "/api/transactions", data={
                "title": title, "transaction_type": "expense", "amount_minor": 1234, "transaction_date": data["today"],
                "account_id": account["id"], "member_id": member, "category_id": category["id"],
            })
            assert created.status == 201, created.text()
            page.reload(wait_until="networkidle")
            before=count();page.locator('#open-transaction').click();expect(tx).to_be_visible();page.locator('#transaction-amount').fill('44,44');page.locator('#cancel-dialog').click()
            expect(modal).to_be_visible();expect(question).to_contain_text('kaydedilmedi');expect(cancel).to_be_focused();page.keyboard.press('Shift+Tab');expect(accept).to_be_focused();assert page.locator('html').evaluate('()=>document.hasFocus()');page.keyboard.press('Tab');expect(cancel).to_be_focused();page.keyboard.press('Tab');expect(accept).to_be_focused();page.keyboard.press('Shift+Tab');expect(cancel).to_be_focused();page.keyboard.press('Escape');expect(modal).not_to_be_visible();expect(tx).to_be_visible();expect(page.locator('#transaction-amount')).to_have_value('44,44');expect(page.locator('#cancel-dialog')).to_be_focused();assert count()==before
            page.locator('#cancel-dialog').click();expect(modal).to_be_visible();accept.click();expect(modal).not_to_be_visible();expect(tx).not_to_be_visible();assert count()==before
            print('Dirty dialog: bidirectional Tab focus cycle, Escape, exact draft preservation, confirm discard, no writes PASS')
            page.locator('[data-page=transactions]').click();expect(page.locator('#page-title')).to_have_text('İşlemler');page.locator("#month-select").fill(data["today"][:7])
            page.locator("#month-select").dispatch_event("change")
            delete=page.get_by_role('button', name=f"{title} işlemini sil");expect(delete).to_be_visible();delete.click();expect(modal).to_be_visible();expect(question).to_contain_text('silinsin mi');cancel.click();expect(modal).not_to_be_visible();assert count()==before
            delete.click();accept.click();expect(modal).not_to_be_visible();expect(page.locator('#toast')).to_contain_text('silindi',timeout=15000);assert count()<before
            print('Transaction delete: cancel preserves records, approve deletes fixture record PASS')
            page.locator('[data-page=settings]').click();expect(page.locator('#page-title')).to_have_text('Ayarlar');export=page.locator('#export-json');export.click();expect(modal).to_be_visible();expect(question).to_contain_text('şifresiz');cancel.click();expect(modal).not_to_be_visible();export.click();expect(modal).to_be_visible()
            with page.expect_download(timeout=15000) as downloaded: accept.click()
            download=downloaded.value;assert download.suggested_filename.endswith('.json');download.delete();assert not native
            print('Plain JSON export: warning cancel and approve-download, native confirms absent PASS')
            context.close();browser.close()
    finally:
        service.stdin.close();service.wait(timeout=15)
