"""Financial XLSX tests. Open exported package and reconcile each sheet to fixture rows."""
from io import BytesIO
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import test_server as fixture
from test_server import seed_fixture, db
from xlsx_export import NS, TABLES, MIME, header, financial_workbook

N = {"s": NS}

def sheets(body):
    with ZipFile(BytesIO(body)) as archive:
        assert archive.testzip() is None
        manifest = ET.fromstring(archive.read("xl/workbook.xml"))
        result = {}
        for sheet in manifest.findall("s:sheets/s:sheet", N):
            name = sheet.attrib["name"]
            xml = ET.fromstring(archive.read(f"xl/worksheets/sheet{sheet.attrib['sheetId']}.xml"))
            assert xml.find("s:sheetViews/s:sheetView/s:pane",N).attrib["state"] == "frozen"
            assert not xml.findall(".//s:f", N), "export must never contain formulas"
            result[name] = xml
        for item in archive.namelist():
            if item.endswith((".xml",".rels")):
                ET.fromstring(archive.read(item))
        return result

def rows(sheet):
    return sheet.findall("s:sheetData/s:row", N)

def value(cell):
    return cell.findtext("s:is/s:t", default="", namespaces=N) if cell.attrib.get("t")=="inlineStr" else cell.findtext("s:v", namespaces=N)

class XlsxTests(unittest.TestCase):
    setUp = fixture.TransactionApiTests.setUp
    tearDown = fixture.TransactionApiTests.tearDown
    raw = fixture.TransactionApiTests.raw
    request = fixture.TransactionApiTests.request
    json_request = fixture.TransactionApiTests.json_request

    def test_all_sheets_match_sql_rows_and_money_is_numeric(self):
        seed_fixture()
        status,_,_= self.raw("GET","/api/export")
        self.assertEqual(status,200)
        title = '=1+1 Güvenli & <metin>'
        titles = [title, "+SUM(A1:A2)", "-1+1", "@A1", "   =1+1"]
        for text in titles:
            payload = fixture.TransactionApiTests.valid_transaction(title=text, amount_minor=100001)
            self.assertEqual(self.json_request("POST","/api/transactions",payload)[0],201)
        status, body, headers = self.raw("GET","/api/export.xlsx")
        self.assertEqual(status,200)
        self.assertEqual(headers["Content-Type"],MIME)
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertIn('.xlsx"',headers["Content-Disposition"])
        book = sheets(body)
        self.assertEqual(set(book), {"Bilgi","Hesap Bakiyeleri","Kart Durumları","Kart Dönemleri","Portföy Özeti"} | {name for _,name,_ in TABLES})
        with db.database() as connection:
            for table,name,fields in TABLES:
                tally=connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                self.assertEqual(len(rows(book[name])),tally+1,name)
                self.assertEqual([value(c) for c in rows(book[name])[0]], [header(k) for k in fields.split()])
            self.assertEqual(len(rows(book["Hesap Bakiyeleri"])),connection.execute("select count(*) from accounts").fetchone()[0]+1)
        tx = book["İşlemler"]
        found = next(r for r in rows(tx)[1:] if any(value(c)==title for c in r))
        by_ref = {c.attrib["r"].rstrip("0123456789"):c for c in found}
        for text in titles:
            self.assertTrue(any(c.attrib.get("t")=="inlineStr" and value(c)==text.strip() for row in rows(tx)[1:] for c in row),text)
        self.assertEqual(by_ref["B"].attrib["t"],"inlineStr")
        self.assertEqual(value(by_ref["G"]), "1000.01")
        self.assertEqual(by_ref["G"].attrib.get("s"), "2")
        self.assertEqual(by_ref["F"].attrib.get("s"), "6")
        self.assertNotIn("t",by_ref["G"].attrib)
        for row in rows(book["Üyeler"]):
            self.assertFalse(any(any(term in (value(c) or "").lower() for term in ("pin_hash","password_hash","login_code","pbkdf2")) for c in row))

    def test_empty_workbook_contains_headers(self):
        status, body, _ = self.raw("GET","/api/export.xlsx")
        self.assertEqual(status,200)
        book=sheets(body)
        self.assertEqual(len(rows(book["İşlemler"])),1)
        self.assertGreater(len(list(rows(book["İşlemler"])[0])),10)

    def test_xlsx_rejects_restore(self):
        status,body,_=self.raw("GET","/api/export.xlsx")
        self.assertEqual(status,200)
        self.assertEqual(self.raw("POST","/api/restore",body,MIME)[0],415)

class XlsxAuthorizationTests(unittest.TestCase):
    setUp = fixture.SettingsAndDemoTests.setUp
    tearDown = fixture.SettingsAndDemoTests.tearDown
    call = fixture.SettingsAndDemoTests.call
    first_admin = fixture.SettingsAndDemoTests.first_admin
    login = fixture.SettingsAndDemoTests.login
    settings = fixture.SettingsAndDemoTests.settings

    def test_worksheet_export_is_admin_only_and_blocked_in_demo(self):
        admin=self.first_admin()
        member=self.login(2,new_pin="2222")[2]
        self.assertEqual(self.call("GET","/api/export.xlsx")[0],401)
        self.assertEqual(self.call("GET","/api/export.xlsx",cookie=member)[0],403)
        status, body,_=self.call("GET","/api/export.xlsx",cookie=admin)
        self.assertEqual(status,200)
        book=sheets(body)
        self.assertIn("Üyeler",book)
        for row in rows(book["Üyeler"]):
            self.assertFalse(any(any(secret in (value(c) or "") for secret in ("gizli123","2222","pbkdf2")) for c in row))
        status,_,demo=self.call("POST","/api/demo",cookie=admin)
        self.assertEqual(status,201)
        self.assertEqual(self.call("GET","/api/export.xlsx",cookie=demo)[0],409)

@unittest.skipIf(fixture.vault.sqlcipher is None, "SQLCipher unavailable")
class XlsxEncryptionTests(unittest.TestCase):
    setUp = fixture.EncryptionTests.setUp
    tearDown = fixture.EncryptionTests.tearDown
    call = fixture.EncryptionTests.call
    first_admin = fixture.EncryptionTests.first_admin
    settings = fixture.EncryptionTests.settings
    login = fixture.EncryptionTests.login
    turn_on = fixture.EncryptionTests.turn_on
    restart = fixture.EncryptionTests.restart
    titles = fixture.EncryptionTests.titles

    def test_encrypted_database_requires_unlock_and_exports_without_changing_it(self):
        admin, _ = self.turn_on()
        original = fixture.config.DATABASE_PATH.read_bytes()
        status, body, _ = self.call("GET", "/api/export.xlsx", cookie=admin)
        self.assertEqual(status, 200)
        self.assertEqual(len(rows(sheets(body)["İşlemler"])), 2)
        self.assertEqual(fixture.config.DATABASE_PATH.read_bytes(), original)
        self.restart()
        self.assertIn(self.call("GET", "/api/export.xlsx")[0], (401, 423))
        status, _, reopened = self.call("POST", "/api/unlock", {"secret":"gizli123"})
        self.assertEqual(status, 200)
        status, body, _ = self.call("GET", "/api/export.xlsx", cookie=reopened)
        self.assertEqual(status, 200)
        self.assertEqual(len(rows(sheets(body)["İşlemler"])), 2)
        self.assertFalse(fixture.vault.is_plain(fixture.config.DATABASE_PATH))

if __name__ == "__main__":
    unittest.main()
