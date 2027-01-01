"""Financial XLSX tests. Open exported package and reconcile each sheet to fixture rows."""
from io import BytesIO
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import test_server as fixture
from test_server import seed_fixture, db
from xlsx_export import NS, TABLES, OPTIONAL_TABLES, MIME, header, financial_workbook, financial_tables
from xlsx_export import HEADER_NAMES, BALANCE_FIELDS, CARD_FIELDS, CARD_PERIOD_FIELDS, PORTFOLIO_FIELDS
from xlsx_labels import CODES, FLAGS, HEADERS_EN, SHEETS_EN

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
        with db.database() as connection:
            from backup import export_data
            data = export_data(connection)["tables"]
            specs = financial_tables(connection,data)
            expected_sheets={"Bilgi","Hesap Bakiyeleri","Kart Durumları","Kart Dönemleri","Portföy Özeti"} | {name for _,name,_ in specs}
            if "interest_rule" in next(fields for table,_,fields in specs if table=="accounts"): expected_sheets.add("Faiz Kuralları")
            self.assertEqual(set(book), expected_sheets)
            for table,name,fields in specs:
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

    def test_every_column_has_a_turkish_header(self):
        raw=sorted({key for _,_,fields in (*TABLES,*OPTIONAL_TABLES) for key in fields.split() if "_" in header(key)})
        self.assertEqual(raw,[])

    def test_codes_and_flags_are_readable_in_both_languages(self):
        seed_fixture()
        payload=fixture.TransactionApiTests.valid_transaction(title="Okunur kod", amount_minor=12345)
        self.assertEqual(self.json_request("POST","/api/transactions",payload)[0],201)
        for query,sheet,title,expense,kinds in (("","İşlemler","İşlem türü","Gider","Hesaplar ve Kartlar"),
                                                ("?lang=en","Transactions","Transaction type","Expense","Accounts and Cards"),
                                                ("?lang=xx","İşlemler","İşlem türü","Gider","Hesaplar ve Kartlar")):
            status,body,_=self.raw("GET","/api/export.xlsx"+query)
            self.assertEqual(status,200)
            book=sheets(body)
            head,*records=rows(book[sheet])
            titles=[value(c) for c in head]
            self.assertIn("Amount" if sheet=="Transactions" else "Tutar",titles)
            row=next({titles[ord(c.attrib["r"][0])-65]:c for c in r if len(c.attrib["r"].rstrip("0123456789"))==1}
                     for r in records if any(value(c)=="Okunur kod" for c in r))
            self.assertEqual(value(row[title]),expense)
            self.assertEqual(value(row[titles[titles.index(title)-1]]),"123.45")
            account=rows(book[kinds])[1]
            flags=[c for c in account if c.attrib.get("t")=="b"]
            self.assertGreaterEqual(len(flags),3)
            english=query=="?lang=en"
            labels={pair[english] for pair in CODES["kind"].values()}
            self.assertTrue(labels & {value(c) for c in account})

    def test_english_labels_cover_every_sheet_header_and_stored_code(self):
        self.assertEqual(set(HEADERS_EN),set(HEADER_NAMES))
        fields=[key for _,_,names in (*TABLES,*OPTIONAL_TABLES) for key in names.split()]
        fields+=BALANCE_FIELDS+CARD_FIELDS+CARD_PERIOD_FIELDS+PORTFOLIO_FIELDS
        self.assertEqual([key for key in fields if "_" in header(key,"en")],[])
        for language in ("tr","en"):
            for _,_,names in (*TABLES,*OPTIONAL_TABLES):
                titles=[header(key,language) for key in names.split()]
                self.assertEqual(len(titles),len(set(titles)),names)
        names=list(SHEETS_EN.values())
        self.assertTrue(len(names)==len(set(names)) and all(len(name)<=31 for name in names))
        from fields import ACCOUNT_KINDS, CATEGORY_BEHAVIORS
        from investments import ASSET_TYPES, TRADE_TYPES
        from ledger import FREQUENCIES
        for key,codes in (("kind",ACCOUNT_KINDS),("behavior",CATEGORY_BEHAVIORS),("asset_type",ASSET_TYPES),
                          ("trade_type",TRADE_TYPES),("frequency",FREQUENCIES)):
            self.assertEqual(codes-set(CODES[key]),set(),key)
        self.assertLessEqual(FLAGS,set(HEADER_NAMES))

    def test_xlsx_rejects_restore(self):
        status,body,_=self.raw("GET","/api/export.xlsx")
        self.assertEqual(status,200)
        self.assertEqual(self.raw("POST","/api/restore",body,MIME)[0],415)

@unittest.skipUnless("interest_postings" in fixture.config.DATA_TABLES and "account_activity" in fixture.config.DATA_TABLES,
                     "Optional interest and account history schema not installed")
class XlsxOptionalSchemaTests(unittest.TestCase):
    def test_optional_financial_history_and_interest_rules_are_exported(self):
        from datetime import date
        from test_interest import InterestEstimateTests, apply_write
        case=InterestEstimateTests("test_term_deposit_post_once_and_protect_ledger")
        try:
            case.setUp()
            with db.database() as connection:
                account=case.account(connection,case.rule())
                owner=connection.execute("SELECT owner_member_id FROM accounts WHERE id=?",(account,)).fetchone()[0]
                historical=case.add(connection,"accounts",name="QA Account History",kind="banka",owner_member_id=owner,
                                    track_balance=True,opening_date="2026-01-01",opening_balance_minor=123456)
                quote=case.quote(connection,account)
                self.assertEqual(case.approve(connection,quote)[0],201)
                self.assertEqual(case.approve(connection,quote)[0],200)
                case.today=date(2026,12,16)
                apply_write(connection,"PUT","accounts",historical,{"active":False})
                case.today=date(2026,12,17)
                apply_write(connection,"PUT","accounts",historical,{"active":True})
                from backup import export_data
                tables=export_data(connection)["tables"]
                body=financial_workbook(connection)
                specs=financial_tables(connection,tables)
            book=sheets(body)
            for table,title,fields in specs:
                self.assertEqual(len(rows(book[title])),len(tables[table])+1)
                self.assertEqual([value(c) for c in rows(book[title])[0]],[header(k) for k in fields.split()])
            def records(title,fields):
                return [{fields[ord(c.attrib["r"][0])-65]:value(c) for c in r} for r in rows(book[title])[1:]]
            interest=records("Faiz Tahakkukları",OPTIONAL_TABLES[1][2].split())
            self.assertEqual(len(interest),1)
            item=interest[0]
            self.assertEqual((item["gross_minor"],item["withholding_minor"],item["net_minor"]),("10","1.5","8.5"))
            self.assertEqual(item["account_id"],str(account))
            self.assertEqual(item["transaction_id"],str(tables["transactions"][0]["id"]))
            histories=records("Hesap Hareket Geçmişi",OPTIONAL_TABLES[0][2].split())
            self.assertEqual(len(histories),2)
            for actual,day,active in zip(histories,(16,17),("0","1")):
                self.assertEqual(actual["account_id"],str(historical))
                self.assertEqual(actual["effective_date"],str((date(2026,12,day)-date(1899,12,30)).days))
                self.assertEqual(actual["active"],active)
            from xlsx_export import RULE_SHEET_FIELDS
            rule=next(r for r in records("Faiz Kuralları",RULE_SHEET_FIELDS) if r["account_id"]==str(account))
            self.assertEqual((rule["kind"],rule["principal_minor"],rule["annual_rate_bp"],rule["withholding_bp"]),
                             ("Vadeli hesap faizi","1000","0.12","0.15"))
            fields=next(fields.split() for table,_,fields in specs if table=="accounts")
            self.assertIn("interest_rule",fields)
            stored=next(a["interest_rule"] for a in tables["accounts"] if a["id"]==account)
            self.assertTrue(any(value(c)==stored for r in rows(book["Hesaplar ve Kartlar"])[1:] for c in r))
        finally:
            case.doCleanups()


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

    def records(self):
        """Güvenlik kaydı dışındaki bütün tablolar ve 'dışa aktarıldı' satırlarının sayısı."""
        with fixture.db.database() as connection:
            names = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
            tables = {name: sorted(repr(tuple(row)) for row in connection.execute(f'SELECT * FROM "{name}"'))
                      for name in names if name not in ("security_events", "sqlite_sequence")}
            return tables, connection.execute("SELECT COUNT(*) FROM security_events WHERE kind = 'exported'").fetchone()[0]

    def test_encrypted_database_requires_unlock_and_exports_without_changing_it(self):
        admin, _ = self.turn_on()
        original, exports = self.records()
        status, body, _ = self.call("GET", "/api/export.xlsx", cookie=admin)
        self.assertEqual(status, 200)
        self.assertEqual(len(rows(sheets(body)["İşlemler"])), 2)
        self.assertEqual(self.records(), (original, exports + 1))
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
