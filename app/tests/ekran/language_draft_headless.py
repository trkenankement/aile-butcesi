"""Regression for language changes with unsaved setup/family values.
Run with the existing Playwright Chromium: python -B app/tests/ekran/language_draft_headless.py
"""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

with tempfile.TemporaryFile() as log:
    service = subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('sunucu.py')),'ornek'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True)
    try:
        ready=json.loads(service.stdout.readline())
        threading.Thread(target=lambda:service.stdout.read(),daemon=True).start()
        origin=f"http://127.0.0.1:{ready['port']}"
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            context=browser.new_context(locale='tr-TR',viewport={'width':1280,'height':900},service_workers='block')
            context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
            page=context.new_page();page.goto(origin)
            page.locator('#login-members button').filter(has_text=ready['members'][0]).click()
            page.locator('#login-pin').fill('123456');page.locator('#login-form button[type=submit]').click()
            expect(page.locator('#page-title')).to_have_text('Genel Bakış');page.wait_for_load_state('networkidle')
            page.locator('[data-page=members]').click();expect(page.locator('#page-title')).to_have_text('Aile ve Hesaplar')
            page.locator('#family-settings').click();expect(page.locator('#setup-dialog')).to_be_visible()
            family=page.locator('#setup-family');language=page.locator('#setup-dialog .lang-select');original=family.input_value()
            family.fill('QA unsaved language draft')
            language.select_option('en')
            expect(language).to_have_value('tr');expect(family).to_have_value('QA unsaved language draft')
            expect(page.locator('#setup-dialog')).to_be_visible();expect(page.locator('html')).to_have_attribute('lang','tr')
            expect(page.locator('#toast')).to_contain_text('Kaydedilmemiş değişiklikler var')
            print('Dirty family form: language stays TR, exact draft and dialog kept, warning visible.')
            # Discard only the synthetic draft, using the old native prompt if this independent branch still has it.
            page.on('dialog',lambda d:d.accept());page.locator('#setup-close').click()
            if page.locator('#confirm-dialog').count():
                expect(page.locator('#confirm-dialog')).to_be_visible();page.locator('#confirm-accept').click()
            expect(page.locator('#setup-dialog')).not_to_be_visible()
            page.locator('#family-settings').click();expect(page.locator('#setup-dialog')).to_be_visible();expect(family).to_have_value(original)
            # Selecting language itself is not a dirty data edit. A clean form can switch.
            language.select_option('en');expect(page.locator('html')).to_have_attribute('lang','en',timeout=30000)
            expect(page.locator('#settings-language')).to_have_value('en',timeout=30000)
            print('Clean family form: EN reload works without spurious dirty flag; saved name unchanged.')
            context.close();browser.close()
    finally:
        service.stdin.close();service.wait(timeout=15)
