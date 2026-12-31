"""Open the actual downloaded workbook from a real headless synthetic app.
Run: python -B app/tests/ekran/xlsx_export_headless.py
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from playwright.sync_api import sync_playwright, expect

NS = {"s":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

with tempfile.TemporaryFile() as log:
    service=subprocess.Popen([sys.executable,"-B",str(Path(__file__).with_name("sunucu.py")),"ornek"],
                             stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True)
    try:
        ready=json.loads(service.stdout.readline())
        server_lines=[]
        drain=threading.Thread(target=lambda:server_lines.extend(service.stdout.readlines()),daemon=True);drain.start()
        origin=f"http://127.0.0.1:{ready['port']}"
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            context=browser.new_context(locale="tr-TR",viewport={"width":1280,"height":900},service_workers="block",accept_downloads=True)
            context.route("**/*",lambda r:r.continue_() if r.request.url.startswith(origin+"/") else r.abort())
            page=context.new_page()
            page.goto(origin);page.locator("#login-members button").filter(has_text=ready["members"][0]).click()
            page.locator("#login-pin").fill("123456");page.locator("#login-form button[type=submit]").click()
            expect(page.locator("#page-overview")).to_be_visible();page.wait_for_load_state("networkidle")
            page.locator("[data-page=settings]").click();expect(page.locator("#export-xlsx")).to_be_visible()
            requests=[]
            page.on("request",lambda r:requests.append(r.url) if r.url.endswith("/api/export.xlsx") else None)
            xlsx=page.locator("#export-xlsx")
            # The base branch uses a native app warning; after merging the accessible
            # confirmation PR, exercise the application modal instead. Never suppress it.
            modal=page.locator("#confirm-dialog")
            def choose(accept):
                if modal.count():
                    xlsx.click();expect(modal).to_be_visible();expect(page.locator("#confirm-question")).to_contain_text("şifresiz")
                    page.locator("#confirm-accept" if accept else "#confirm-cancel").click()
                else:
                    def decide(dialog):
                        assert "şifresiz" in dialog.message
                        dialog.accept() if accept else dialog.dismiss()
                    page.once("dialog",decide);xlsx.click()
            choose(False)
            assert requests==[]
            with page.expect_download(timeout=30000) as downloaded:choose(True)
            dl=downloaded.value
            assert dl.suggested_filename.endswith(".xlsx"), dl.suggested_filename
            # Chromium may omit a page request event for a download navigation; verify actual server log below.
            print(f"Browser download filename: {dl.suggested_filename}; observed page events: {len(requests)}")
            source=context.request.get(origin+"/api/export").json()["tables"]
            expected=len(source["transactions"])
            table_names={"household":"Aile","roles":"Rol Adları","members":"Üyeler","member_incomes":"Üye Gelirleri",
                "kasa_expectations":"Kasa Katkı Planı","accounts":"Hesaplar ve Kartlar","categories":"Kategoriler",
                "member_limits":"Üye Limitleri","plan_years":"Plan Yılları","year_rates":"Yıllık Oranlar",
                "recurring":"Tekrarlayan İşlemler","transactions":"İşlemler","year_closings":"Yıl Kapanışları",
                "plan_rates":"Plan Oranları","plan_limits":"Plan Limitleri","inflation_rates":"Enflasyon","assets":"Yatırım Varlıkları",
                "investment_trades":"Yatırım İşlemleri","asset_prices":"Varlık Fiyatları","fx_rates":"Döviz Kurları",
                "scenarios":"Senaryolar","scenario_rules":"Senaryo Kuralları","goals":"Hedefler","goal_entries":"Hedef Hareketleri"}
            with ZipFile(dl.path()) as archive:
                assert archive.testzip() is None
                wb=ET.fromstring(archive.read("xl/workbook.xml"))
                names={s.attrib["name"]:s.attrib["sheetId"] for s in wb.findall("s:sheets/s:sheet",NS)}
                assert {"İşlemler","Hesaplar ve Kartlar","Hesap Bakiyeleri","Kart Durumları","Kart Dönemleri","Yatırım İşlemleri","Hedefler","Döviz Kurları"}.issubset(names)
                tx=ET.fromstring(archive.read(f"xl/worksheets/sheet{names['İşlemler']}.xml"))
                assert len(tx.findall("s:sheetData/s:row",NS))==expected+1
                assert all(".xml" in part for part in archive.namelist() if part.startswith("xl/"))
                table_names.update({key:title for key,title in {"account_activity":"Hesap Hareket Geçmişi","interest_postings":"Faiz Tahakkukları"}.items() if key in source})
                for table,name in table_names.items():
                    sheet=ET.fromstring(archive.read(f"xl/worksheets/sheet{names[name]}.xml"))
                    assert len(sheet.findall("s:sheetData/s:row",NS))==len(source[table])+1,table
                assert "admin_account" not in names
                for idx in names.values():
                    sheet=ET.fromstring(archive.read(f"xl/worksheets/sheet{idx}.xml"))
                    assert not sheet.findall(".//s:f",NS)
            dl.delete()
            print(f"XLSX warning canceled, approved exactly one workbook download; {len(names)} sheets, {expected} transaction rows and no formulas: PASS")
            context.close();browser.close()
    finally:
        service.stdin.close();service.wait(timeout=15)
        drain.join(timeout=10)
        successful=[line for line in server_lines if "GET /api/export.xlsx HTTP/" in line and " 200 " in line]
        assert len(successful)==1, f"Expected one successful server download, got {len(successful)}"
        print("Server observed exactly one successful XLSX request: PASS")
