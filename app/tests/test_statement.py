"""Ekstre aktarma, bütçe dışı gelir ve enflasyon (1.16.0)."""

from __future__ import annotations

import http.client
import io
import json
import unittest
import zipfile

import test_server
from test_review import ReviewCase
from test_server import clock, db

import statement

CSV = ("Hesap No;TR00\r\n\r\nTarih;Açıklama;Tutar;Bakiye\r\n"
       "05.11.2026;MARKET A.Ş. 0042;-1.234,56;5.000,00\r\n"
       "05.11.2026;KAHVE;-80,00;4.920,00\r\n05.11.2026;KAHVE;-80,00;4.840,00\r\n"
       "07.11.2026;MAAŞ;50.000,00;54.840,00\r\nToplam;;;\r\n")


def xlsx(rows: str, shared: str = "") -> bytes:
    buffer = io.BytesIO()
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", f"<worksheet {space}><sheetData>{rows}</sheetData></worksheet>")
        archive.writestr("xl/sharedStrings.xml", f"<sst {space}>{shared}</sst>")
    return buffer.getvalue()


class StatementTests(ReviewCase):
    def read(self, body: bytes, account: int, query: str = "") -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request("POST", f"/api/statement/read?account={account}{query}", body=body, headers={"Content-Type": "application/octet-stream"})
        response = connection.getresponse()
        answer = json.loads(response.read())
        connection.close()
        return response.status, answer

    def account(self, kind: str = "banka", name: str = "Ekstre hesabı") -> int:
        return self.add("accounts", {"name": name, "kind": kind, "owner_member_id": 1})["id"]

    def test_cells(self) -> None:
        for text, value in {"1.234,56": 123456, "1,234.56": 123456, "-50,00 TL": -5000, "50,00-": -5000, "(50,00)": -5000, "1.234": 123400,
                            "1500": 150000, "+12,5": 1250, "₺ 20": 2000, "0,00": 0}.items():
            self.assertEqual(statement.to_minor(text), value, text)
        for text in ("", "abc", "12.34.56", "1,2,3", "05.11.2026", "9" * 30):
            self.assertIsNone(statement.to_minor(text), text)
        for text in ("05.11.2026", "5/11/2026 13:45", "2026-11-05", "05.11.26", "5 Kasım 2026", "5 KAS 2026", 46331.0):
            self.assertEqual(str(statement.to_date(text)), "2026-11-05", text)
        for text in ("31.02.2026", "13/13/2026", "", "1234", 12.0):
            self.assertIsNone(statement.to_date(text), text)

    def test_csv_import_marks_what_is_already_there(self) -> None:
        account = self.account()
        market = self.named("categories", "Mutfak")["id"]
        salary = next(c["id"] for c in self.settings()["categories"] if c["is_regular"])
        for encoding in ("utf-8-sig", "cp1254", "utf-16"):
            status, first = self.read(CSV.encode(encoding), account)
            self.assertEqual((status, [r["amount_minor"] for r in first["rows"]]), (200, [-123456, -8000, -8000, 5000000]), encoding)
        self.assertEqual((first["rows"][0]["title"], first["skipped"], [r.get("same") for r in first["rows"]]), ("MARKET A.Ş. 0042", 1, [None] * 4))
        rows = [{**{k: r[k] for k in ("date", "title", "amount_minor")}, "category_id": salary if r["amount_minor"] > 0 else market} for r in first["rows"]]
        status, saved = self.json_request("POST", "/api/statement/import", {"account_id": account, "member_id": 1, "rows": rows[:2] + rows[3:]})
        self.assertEqual((status, len(saved["ids"])), (200, 3), saved)
        # Aynı gün iki kahveden yalnız biri kayıtlı: ikincisi yeni sayılır. Kategori önceki kayıttan gelir.
        again = self.read(CSV.replace("0042", "0077").encode(), account)[1]["rows"]
        self.assertEqual([bool(r.get("same")) for r in again], [True, True, False, True])
        self.assertEqual([r["category_id"] for r in again], [market, market, market, salary])
        # Banka işlemi iki gün sonra yazmış olabilir; başka hesapta aynı tutar eşlenmez.
        late = self.read(CSV.replace("05.11", "07.11").encode(), account)[1]["rows"]
        self.assertTrue(late[0]["same"])
        self.assertFalse(any(r.get("same") for r in self.read(CSV.encode(), self.account(name="Öteki"))[1]["rows"]))
        self.assertEqual(self.json_request("POST", "/api/statement/undo", {"ids": saved["ids"]}), (200, {"removed": 3}))
        self.assertFalse(any(r.get("same") for r in self.read(CSV.encode(), account)[1]["rows"]))

    def test_one_bad_row_stops_the_whole_import(self) -> None:
        account = self.account()
        market = self.named("categories", "Mutfak")["id"]
        good = {"date": "2026-11-05", "title": "Market", "amount_minor": -100, "category_id": market}
        count = lambda: len(self.json_request("GET", "/api/transactions")[1])
        before = count()
        for bad in ({"category_id": None}, {"date": "2026-02-31"}, {"amount_minor": 0}, {"title": ""}, {"category_id": 999999}):
            status, body = self.json_request("POST", "/api/statement/import", {"account_id": account, "member_id": 1, "rows": [good, {**good, **bad}]})
            self.assertEqual((status, body["error"][:9]) if "amount_minor" not in bad else (status, "2. satır "), (400, "2. satır "), body)
        self.assertEqual(count(), before)

    def test_split_transfer_and_card(self) -> None:
        bank, card = self.account(), self.account("kredi_karti", "Ekstre kartı")
        market, dress = self.named("categories", "Mutfak")["id"], self.named("categories", "Faturalar")["id"]
        status, body = self.json_request("POST", "/api/transactions", {"title": "Market", "transaction_date": "2026-11-03", "amount_minor": 30000,
            "transaction_type": "expense", "member_id": 1, "account_id": card,
            "splits": [{"category_id": market, "amount_minor": 10000}, {"category_id": dress, "amount_minor": 20000}]})
        self.assertEqual(status, 201, body)
        # Kart ekstresinde harcama artı yazılır; bölünmüş harcama tek satırla eşlenir.
        data = "İşlem Tarihi,Açıklama,Tutar\n03/11/2026,MARKET,300.00\n04/11/2026,BENZİN,\"1,250.00\"\n10/11/2026,ÖDEME,-400.00\n"
        rows = self.read(data.encode(), card)[1]["rows"]
        self.assertEqual([(r["amount_minor"], bool(r.get("same"))) for r in rows], [(-30000, True), (-125000, False), (40000, False)])
        self.assertEqual([(r["card_payment"], r["other_account_id"]) for r in rows], [(False, None), (False, None), (True, None)])
        self.assertEqual(self.json_request("POST", "/api/statement/import", {"account_id": card, "member_id": 1, "rows": [
            {"date": "2026-11-10", "title": "Kart ödemesi", "amount_minor": 40000, "other_account_id": bank}]})[0], 200)
        paid = next(t for t in self.json_request("GET", "/api/transactions")[1] if t["title"] == "Kart ödemesi")
        self.assertEqual((paid["transaction_type"], paid["account_id"], paid["target_account_id"]), ("transfer", bank, card))
        # Bankanın ekstresinde aynı ödeme zaten girilmiş görünür.
        self.assertTrue(self.read("Tarih;Açıklama;Borç;Alacak\n11.11.2026;Kart;400,00;\n".encode(), bank)[1]["rows"][0]["same"])

        # Kart ödemesi tanınır: bankada daha önce ödenen kart, kartta son ödenen hesap hazır gelir; kategori önerilmez.
        pay = "Tarih;Açıklama;Tutar\n20.12.2026;{};{}\n21.12.2026;Fırın;-5\n".format
        row = self.read(pay("KREDI KARTI ODEMESI", "-900,00").encode(), bank)[1]["rows"][0]
        self.assertEqual((row["card_payment"], row["other_account_id"], row["category_id"]), (True, card, None))
        self.assertEqual(self.read(pay("ÖDEME", "-900,00").encode(), card, "&date=0&text=1&amount=2&flip=1")[1]["rows"][0]["other_account_id"], bank)
        self.assertEqual(self.read(pay("Kart ödemesi", "-900,00").encode(), bank)[1]["rows"][0]["other_account_id"], card)  # adı daha önce kullanıldı

    def test_card_payment_words(self) -> None:
        for title in ("KREDİ KARTI ÖDEMESİ", "KREDI KARTI BORC ODEME", "4543**1234 K.Kartı Ödeme", "KK Ödemesi", "Ekstre ödemesi", "Kart borcu"):
            self.assertTrue(statement.card_payment(title, False, False), title)
        for title in ("KARTAL MARKET", "Banka kartı ödemesi", "FATURA ÖDEMESİ", "Kira ödemesi", "Kredi kartı iade"):
            self.assertFalse(statement.card_payment(title, False, False), title)
        self.assertTrue(statement.card_payment("HESAPTAN ÖDEME", True, True))
        self.assertFalse(statement.card_payment("ÖDEME İADESİ", True, True))

    def test_excel_and_html(self) -> None:
        account = self.account()
        head = "".join(f'<c r="{c}1" t="s"><v>{i}</v></c>' for i, c in enumerate("ABD"))
        body = xlsx(f'<row r="1">{head}</row><row r="2"><c r="A2"><v>46331</v></c><c r="B2" t="inlineStr"><is><t>Fırın</t></is></c><c r="D2"><v>-45.5</v></c></row>',
                    "<si><t>Tarih</t></si><si><r><t>Açık</t></r><r><t>lama</t></r></si><si><t>Tutar</t></si>")
        row = self.read(body, account)[1]["rows"][0]
        self.assertEqual((row["date"], row["title"], row["amount_minor"]), ("2026-11-05", "Fırın", -4550))
        page = "<html><table><tr><th>Tarih</th><th>Açıklama</th><th>Borç</th><th>Alacak</th></tr><tr><td>05.11.2026</td><td>Fırın&amp;Pasta</td><td>45,50</td><td></td></tr></table>"
        row = self.read(page.encode(), account)[1]["rows"][0]
        self.assertEqual((row["title"], row["amount_minor"]), ("Fırın&Pasta", -4550))
        # Başlıksız dosyada sütunlar içerikten bulunur; kişi düzeltebilir.
        plain = "05.11.2026;Fırın;-45,50\n06.11.2026;Kasap;-90,00\n".encode()
        self.assertEqual([r["amount_minor"] for r in self.read(plain, account)[1]["rows"]], [-4550, -9000])
        self.assertEqual([r["amount_minor"] for r in self.read(plain, account, "&date=0&text=1&amount=2&flip=1")[1]["rows"]], [4550, 9000])

    def test_unreadable_files(self) -> None:
        account = self.account()
        bomb = xlsx("").replace(b"nothing", b"")
        doctype = io.BytesIO()
        with zipfile.ZipFile(doctype, "w") as archive:
            archive.writestr("xl/worksheets/sheet1.xml", '<!DOCTYPE x [<!ENTITY a "b">]><worksheet>&a;</worksheet>')
        for body in (b"", b"merhaba", b"PK\x03\x04bozuk", b"\xd0\xcf\x11\xe0eski", b"%PDF-1.7", bomb, doctype.getvalue(), b"\x00" * 50):
            self.assertEqual(self.read(body, account)[0], 400, body[:20])
        self.assertEqual(self.read(CSV.encode(), 999999)[0], 400)


class StatementAccessTests(unittest.TestCase):
    """Elif (1) ve Mert (2) girişli; "Elif vadesiz" Elif'indir."""
    setUp = test_server.PrivacyTests.setUp
    tearDown = test_server.PrivacyTests.tearDown
    call = test_server.PrivacyTests.call
    login = test_server.PrivacyTests.login

    def read(self, account: int, cookie: str | None) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request("POST", f"/api/statement/read?account={account}", body=CSV.encode(),
                           headers={"Content-Type": "application/octet-stream", **({"Cookie": cookie} if cookie else {})})
        response = connection.getresponse()
        answer = json.loads(response.read())
        connection.close()
        return response.status, answer

    def test_only_own_accounts_and_own_history(self) -> None:
        accounts = {row["name"]: row["id"] for row in self.call("GET", "/api/settings", cookie=self.elif_cookie)[1]["accounts"]}
        own, shared = accounts["Elif vadesiz"], accounts["Ortak hesap"]
        self.assertEqual(self.read(own, self.mert_cookie)[0], 400)
        row = {"date": "2026-11-05", "title": "MARKET A.Ş. 0001", "amount_minor": -123456, "category_id": self.personal}
        send = lambda cookie, **fields: self.call("POST", "/api/statement/import", {"account_id": own, "member_id": 1, "rows": [row], **fields}, cookie)
        self.assertEqual(send(self.mert_cookie)[0], 400)
        status, saved, _ = send(self.elif_cookie)
        self.assertEqual(status, 200, saved)
        # Elif'in paylaşmadığı kaydın kategorisi Mert'e önerilmez; kaydı da geri alamaz.
        self.assertEqual(self.read(own, self.elif_cookie)[1]["rows"][0]["category_id"], self.personal)
        self.assertIsNone(self.read(shared, self.mert_cookie)[1]["rows"][0]["category_id"])
        self.assertIn(self.call("POST", "/api/statement/undo", saved, self.mert_cookie)[0], (403, 404))
        # Başkasının hesabından kendi ekstresine para çekilmiş gibi gösteremez.
        pull = {"date": "2026-11-05", "title": "Aktarma", "amount_minor": 1000, "other_account_id": own}
        self.assertIn(send(self.mert_cookie, account_id=shared, member_id=2, rows=[pull])[0], (400, 403))
        self.assertEqual(self.call("POST", "/api/statement/undo", saved, self.elif_cookie)[1], {"removed": 1})
        # PIN kullanılıyorsa girişsiz okunmaz ve yazılmaz.
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "4821"}, self.mert_cookie)[0], 200)
        self.assertEqual((self.read(own, None)[0], send(None)[0]), (401, 401))


class OutsideBudgetTests(ReviewCase):
    def test_one_off_income_does_not_grow_the_limits(self) -> None:
        month, year = clock.today().strftime("%Y-%m"), clock.today().year
        regular, extra = (next(c["id"] for c in self.settings()["categories"] if c["behavior"] == "income" and bool(c["is_regular"]) is kind) for kind in (True, False))
        before = self.settings()["limits"][month], self.json_request("GET", f"/api/years/{year}/close")[1]["income_minor"]
        income = {"title": "İkramiye", "transaction_date": clock.today().isoformat(), "amount_minor": 20_000_000, "transaction_type": "income",
                  "member_id": 1, "account_id": 1, "category_id": extra, "outside_budget": True}
        made = self.add("transactions", income)["id"]
        summary = self.json_request("GET", f"/api/years/{year}/close")[1]
        self.assertEqual((self.settings()["limits"][month], summary["income_minor"], summary["outside_minor"]), (*before, 20_000_000))
        report = self.json_request("GET", f"/api/reports/{year}")[1]
        self.assertGreaterEqual(report["income_minor"], 20_000_000)
        body = {key: value for key, value in income.items() if key != "outside_budget"}
        self.change(f"transactions/{made}", body)  # alan gönderilmezse işaret korunur
        self.assertEqual(self.settings()["limits"][month], before[0])
        self.change(f"transactions/{made}", {**body, "outside_budget": False})
        self.assertNotEqual(self.settings()["limits"][month], before[0])
        self.add("transactions", {**income, "category_id": regular}, 400)
        self.add("transactions", {**income, "transaction_type": "expense", "category_id": self.named("categories", "Mutfak")["id"]}, 400)

    def test_income_month_by_month(self) -> None:
        year, member = clock.today().year, 1
        self.change(f"members/{member}", {"monthly_income_minor": 10_000_000, "income_from": "2000-01"})
        rows = lambda: {r["effective_month"]: r["monthly_income_minor"] for r in self.settings()["member_incomes"] if r["member_id"] == member}
        at = lambda month: [amount for since, amount in sorted(rows().items()) if since <= month][-1]
        # Brüt maaş: net tutar aydan aya düşer, mayısta iş biter, on ay ödenek, sonra 0.
        this = [9_800_000, 9_700_000, 9_700_000, 9_500_000] + [2_000_000] * 8
        self.change(f"members/{member}", {"incomes": {str(year): this, str(year + 1): [2_000_000] * 2 + [0] * 10}})
        self.assertEqual([at(f"{year}-{m:02d}") for m in range(1, 13)], this)
        self.assertEqual([at(f"{year + 1}-{m:02d}") for m in (1, 2, 3, 12)] + [at(f"{year + 2}-06")], [2_000_000, 2_000_000, 0, 0, 0])
        self.assertEqual(at(f"{year - 1}-12"), 10_000_000)
        self.assertNotIn(f"{year}-03", rows())  # değişmeyen ay ayrıca yazılmaz
        now = clock.today().month
        self.assertEqual(self.named("members", "Elif")["monthly_income_minor"], this[now - 1])
        # Kişisel sınır o ayın gelirini izler.
        limits = self.settings()["limits"]
        key = next(iter(limits[f"{year}-12"]))
        self.assertNotEqual(limits[f"{year}-12"][key], limits.get(f"{year + 1}-03", {}).get(key))
        # Aralık sonradan değişince gelecek yıl için girilenler kaymaz.
        self.change(f"members/{member}", {"incomes": {str(year): this[:11] + [3_000_000]}})
        self.assertEqual([at(f"{year}-12"), at(f"{year + 1}-01"), at(f"{year + 1}-02")], [3_000_000, 2_000_000, 2_000_000])
        # Geçmiş yılı düzeltmek bugünü değiştirmez.
        self.change(f"members/{member}", {"incomes": {str(year - 1): [1_000_000] * 12}})
        self.assertEqual((at(f"{year - 1}-12"), at(f"{year}-01")), (1_000_000, 9_800_000))
        self.change(f"members/{member}", {"incomes": {str(year - 3): [500_000] * 12}})
        self.assertEqual((at(f"{year - 3}-12"), at(f"{year - 2}-01")), (500_000, 10_000_000))
        for bad in ([], {"2026": [1] * 11}, {"26": [1] * 12}, {str(year): [-1] * 12}, {str(year): ["1"] * 12}, {"1999": [0] * 12}):
            self.change(f"members/{member}", {"incomes": bad}, 400)
        with db.database() as connection:
            connection.execute("INSERT INTO year_closings (year, income_minor, allocated_minor, spent_minor, leftover_minor, transfer_minor, moved_minor) VALUES (?, 0, 0, 0, 0, 0, 0)", (year - 1,))
        self.change(f"members/{member}", {"incomes": {str(year - 1): [0] * 12}}, 409)

    def test_inflation_is_kept_and_reported(self) -> None:
        self.change("inflation", {"year": 2026, "rate_bp": 3250})
        self.assertEqual(self.json_request("GET", "/api/reports/2026")[1]["inflation_bp"], 3250)
        self.assertIn("bu yılın parasıyla", self.request("GET", "/api/reports/2026.csv")[1].decode("utf-8-sig"))
        exported = json.loads(self.request("GET", "/api/export")[1])
        self.assertEqual(exported["tables"]["inflation_rates"], [{"year": 2026, "rate_bp": 3250}])
        self.assertEqual(self.request("POST", "/api/restore", exported)[0], 200)
        self.change("inflation", {"year": 2026, "rate_bp": None})
        self.assertIsNone(self.json_request("GET", "/api/reports/2026")[1]["inflation_bp"])
        for bad in ({"year": 1990, "rate_bp": 1}, {"year": 2026, "rate_bp": "10"}, {"year": 2026, "rate_bp": 100001}):
            self.change("inflation", bad, 400)


if __name__ == "__main__":
    unittest.main()
