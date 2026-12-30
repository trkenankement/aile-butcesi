"""Ekstre aktarma, bütçe dışı gelir ve enflasyon."""

from __future__ import annotations

import http.client
import io
import json
import threading
import tracemalloc
import unittest
import zipfile
from unittest import mock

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
        for text, value in {"1.055,00 ": 105500, "\u22121.234,56": -123456, "\u201350,00": -5000, "1\u202f234,56": 123456, "1'234.56": 123456,
                            "'50,00": 5000, ",50": 50, "50,00 B": -5000, "50,00 A": 5000, "50,00 TL (B)": -5000, "50.00 CR": 5000}.items():
            self.assertEqual(statement.to_minor(text), value, text)
        # Binlik mi ondalık mı belli olmayan yazım bin kat büyük okunmasın.
        for text in ("", "abc", "12.34.56", "1,2,3", "05.11.2026", "9" * 30, "1.234,567", "0,500", "0.500", "1.234.56", "5 B", "."):
            self.assertIsNone(statement.to_minor(text), text)
        for text in ("05.11.2026", "5/11/2026 13:45", "2026-11-05", "05.11.26", "5 Kasım 2026", "5 KAS 2026", 46331.0,
                     "2026/11/05", "2026.11.05", "20261105", "5-Kas-26"):
            self.assertEqual(str(statement.to_date(text)), "2026-11-05", text)
        for text in ("31.02.2026", "13/13/2026", "", "1234", 12.0, "10 Mar 15:30", "20261345"):
            self.assertIsNone(statement.to_date(text), text)

    def amounts(self, text: str, account: int) -> list[int]:
        status, body = self.read(text.encode(), account)
        self.assertEqual(status, 200, body)
        return [row["amount_minor"] for row in body["rows"]]

    def test_direction_column_gives_the_sign(self) -> None:
        bank, card = self.account(), self.account("kredi_karti", "Ekstre kartı")
        for title, out, into in (("B/A", "B", "A"), ("Borç/Alacak", "Borç", "Alacak"), ("Type", "Debit", "Credit"), ("", "(B)", "(A)"), ("İşlem Tipi", "Giden", "Gelen")):
            text = f"Tarih;Açıklama;Tutar;{title}\n10.06.2026;MARKET;100,00;{out}\n11.06.2026;MAAŞ;5.000,00;{into}\n12.06.2026;FIRIN;20,00;{out}\n"
            for account in (bank, card):
                self.assertEqual(self.amounts(text, account), [-10000, 500000, -2000], title)
        # Kartta gelen para çoğunluktaysa da yönü sütun söyler; tutarlar bir kez daha çevrilmez.
        text = "Tarih;Açıklama;Tutar;B/A\n10.06.2026;ÖDEME;100,00;A\n11.06.2026;İADE;50,00;A\n12.06.2026;FIRIN;20,00;B\n"
        self.assertEqual(self.amounts(text, card), [10000, 5000, -2000])
        # Tutar işaretliyse ya da harfler başka bir şeyi anlatıyorsa yön sütunu sayılmaz.
        self.assertEqual(self.amounts("Tarih;Açıklama;Tutar;B/A\n10.06.2026;İPTAL;-100,00;A\n11.06.2026;X;5,00;B\n", bank), [-10000, 500])
        self.assertEqual(self.amounts("Tarih;Açıklama;Tutar;Şube\n10.06.2026;MAAŞ;100,00;B\n11.06.2026;X;5,00;A\n", bank), [10000, 500])
        self.assertEqual(self.amounts("Tarih;Açıklama;Tutar;\n10.06.2026;MAAŞ;100,00;B\n11.06.2026;X;5,00;B\n", bank), [10000, 500])

    def test_payments_and_refunds_do_not_turn_a_short_card_statement(self) -> None:
        card = self.account("kredi_karti", "Kısa ekstre")
        head = "Tarih;Açıklama;Tutar\n"
        self.assertEqual(self.amounts(head + "10.06.2026;ÖDEME - TEŞEKKÜR EDERİZ;-100,00\n11.06.2026;İADE MAĞAZA;-50,00\n12.06.2026;FIRIN;20,00\n", card), [10000, 5000, -2000])
        self.assertEqual(self.amounts(head + "10.06.2026;ÖDEME;100,00\n11.06.2026;İADE;50,00\n12.06.2026;FIRIN;-20,00\n", card), [10000, 5000, -2000])
        self.assertEqual(self.amounts(head + "10.06.2026;ELEKTRİK FATURA ÖDEMESİ;100,00\n11.06.2026;SU FATURASI;50,00\n", card), [-10000, -5000])
        self.assertEqual(self.amounts(head + "10.06.2026;ÖRNEK ÖDEME HİZMETLERİ A.Ş.;100,00\n", card), [-10000])

    def test_instalment_column_is_read_when_every_row_has_it(self) -> None:
        card = self.account("kredi_karti", "Taksitli ekstre")
        for order in (("Toplam Tutar", "Taksit Tutarı"), ("Taksit Tutarı", "Toplam Tutar")):
            def text(first: str, second: str) -> str:
                rows = [{"Toplam Tutar": "300,00", "Taksit Tutarı": first}, {"Toplam Tutar": "20,00", "Taksit Tutarı": second}]
                return "Tarih;Açıklama;" + ";".join(order) + "\n" + "\n".join(f"1{i}.06.2026;MARKET;" + ";".join(row[name] for name in order) for i, row in enumerate(rows))
            self.assertEqual(self.amounts(text("100,00", "20,00"), card), [-10000, -2000], order)
            self.assertEqual(self.amounts(text("100,00", ""), card), [-30000, -2000], order)
        # Kalan borcu anlatan sütun, solda dursa da işlemin tutarı değildir.
        for left in ("Kalan Taksit Tutarı", "Kalan Tutar"):
            self.assertEqual(self.amounts(f"Tarih;Açıklama;{left};Tutar\n10.06.2026;MARKET;900,00;100,00\n11.06.2026;FIRIN;800,00;20,00\n", card), [-10000, -2000], left)

    def test_rows_in_another_currency_are_not_read_as_family_money(self) -> None:
        account = self.account()
        for text in ("Tarih;Açıklama;Tutar;Para Birimi\n10.06.2026;MARKET;-100,00;TL\n11.06.2026;OTEL;-50,00;USD\n12.06.2026;OTEL;-50,00;CHF\n",
                     "PB;Tarih;Tutar;Açıklama\nTL;10.06.2026;-100,00;MARKET\nUSD;11.06.2026;-50,00;OTEL\nEUR;12.06.2026;-50,00;OTEL\n",
                     "Tarih;Açıklama;Tutar\n10.06.2026;MARKET;-100,00 TL\n11.06.2026;OTEL;-50,00 USD\n12.06.2026;OTEL;€ -50,00\n",
                     "Tarih;Açıklama;Tutar;\n10.06.2026;MARKET;-100,00;TL\n11.06.2026;OTEL;-50,00;USD\n12.06.2026;OTEL;-50,00;€\n",
                     "Tarih;Açıklama;Tutar;Bakiye;Döviz Cinsi\n10.06.2026;MARKET;-100,00;900,00;TRY\n11.06.2026;OTEL;-50,00;1,00;EUR\n12.06.2026;OTEL;-50,00;1,00;EUR\n"):
            status, body = self.read(text.encode(), account)
            self.assertEqual((status, [r["amount_minor"] for r in body["rows"]], body["foreign"], body["skipped"]), (200, [-10000], 2, 0), text)
        # Dövizli tutarın yanında TL karşılığı varsa o okunur; bütünü döviz olan dosyadan satır gelmez.
        both = "Tarih;Açıklama;Döviz Tutarı;Döviz Cinsi;TL Tutarı\n11.06.2026;OTEL;-50,00;USD;-1.625,00\n"
        self.assertEqual(self.amounts(both, account), [-162500])
        for title, unit in (("Döviz Tutarı", "Döviz Cinsi"), ("Orijinal Tutar", "Para Birimi"), ("Original Amount", "Currency"), ("Yurt Dışı Tutar", "Döviz")):
            for order in (("Tutar", title, unit), (title, unit, "Tutar")):
                cells = {"Tutar": ("-1.625,00", "-100,00"), title: ("-50,00", ""), unit: ("USD", "")}
                text = "\n".join(";".join(("10.06.2026", "OTEL", *(cells[name][i] for name in order))) for i in (0, 1))
                self.assertEqual(self.amounts(";".join(("Tarih", "Açıklama", *order)) + "\n" + text, account), [-162500, -10000], order)
        self.assertEqual(self.read("Tarih;Açıklama;Tutar (USD)\n11.06.2026;OTEL;-50,00\n".encode(), account)[1]["foreign"], 1)
        # Açıklamada para birimi geçmesi satırı düşürmez.
        self.assertEqual(self.amounts("Tarih;Açıklama;Tutar\n11.06.2026;USD ALIŞ 50 $;-1.625,00\n", account), [-162500])
        with db.database() as connection:
            connection.execute("INSERT INTO household (id, name, currency) VALUES (1, 'Aile', 'USD') ON CONFLICT (id) DO UPDATE SET currency = 'USD'")
        self.assertEqual(self.amounts("Date,Description,Amount\n2026-06-10,SHOP,-$100.00\n2026-06-11,MARKET,-50.00 TL\n", account), [-10000])

    def test_two_columns_and_an_unknown_date_heading(self) -> None:
        account = self.account()
        self.assertEqual(self.amounts("Tarih;Tutar\n10.06.2026;-10,00\n11.06.2026;-1.020,00\n", account), [-1000, -102000])
        # Tarih sütununun başlığı tanınmasa da çıkan ve giren ayrı okunur.
        self.assertEqual(self.amounts("Valör;Açıklama;Borç;Alacak;Bakiye\n10.06.2026;MARKET;100,00;;900,00\n11.06.2026;MAAŞ;;50,00;950,00\n", account), [-10000, 5000])
        # "Borç/Alacak" başlığı tutar değil yön sütunudur; çıkan ya da giren sanılmaz.
        self.assertEqual(self.amounts("Tarih;Açıklama;Borç/Alacak;Borç;Alacak\n10.06.2026;MARKET;B;100,00;\n11.06.2026;MAAŞ;A;;50,00\n", account), [-10000, 5000])

    def test_lost_answer_does_not_import_twice(self) -> None:
        account, market = self.account(), self.named("categories", "Mutfak")["id"]
        count = lambda: len(self.json_request("GET", "/api/transactions")[1])
        rows = [{"date": f"2026-06-{day}", "title": f"Market {day}", "amount_minor": -100, "category_id": market} for day in (10, 11, 12)]
        payload, before = {"account_id": account, "member_id": 1, "rows": rows}, count()
        send = lambda path, body, key: json.loads(self.request("POST", path, body, {"X-Request-Key": key * 16})[1])
        first = send("/api/statement/import", payload, "ab")
        self.assertEqual((send("/api/statement/import", payload, "ab"), count()), (first, before + 3))
        # Yeni açılan pencerenin anahtarı başkadır: aynı satırlar bilerek yeniden aktarılabilir.
        second = send("/api/statement/import", payload, "cd")
        self.assertEqual((second["ids"] == first["ids"], count()), (False, before + 6))
        self.assertEqual([send("/api/statement/undo", {"ids": second["ids"]}, "ef") for _ in range(2)], [{"removed": 3}] * 2)
        # Silineni geri alma da aynı yanıtı verir; başarısız istek anahtarını harcamaz.
        undo = self.json_request("DELETE", f"/api/transactions/{first['ids'][0]}")[1]["undo"]
        self.assertEqual([send("/api/transactions/undo", {"undo": undo}, "01") for _ in range(2)], [{"ids": [first["ids"][0]]}] * 2)
        self.assertIn("error", send("/api/statement/import", {**payload, "member_id": 999}, "23"))
        self.assertIn("ids", send("/api/statement/import", payload, "23"))

    def test_same_day_rows_keep_the_order_of_the_bank(self) -> None:
        account, market = self.account(), self.named("categories", "Mutfak")["id"]
        rows = [{"date": day, "title": title, "amount_minor": -100, "category_id": market}
                for day, title in (("2026-06-12", "Son"), ("2026-06-12", "Orta"), ("2026-06-12", "İlk"), ("2026-06-11", "Önceki"))]
        for given in (rows, rows[::-1]):
            ids = self.json_request("POST", "/api/statement/import", {"account_id": account, "member_id": 1, "rows": given})[1]["ids"]
            listed = [t["title"] for t in self.json_request("GET", "/api/transactions")[1] if t["id"] in ids]
            self.assertEqual(listed, ["Son", "Orta", "İlk", "Önceki"])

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


class StatementMemoryTests(unittest.TestCase):
    """Küçük bir cihazda (Raspberry Pi) tek dosya bütün belleği doldurmasın."""

    def peak(self, body: bytes) -> tuple[float, object]:
        tracemalloc.start()
        try:
            found: object = statement.table_of(body)
        except statement.ApiError as error:
            found = error.status
        finally:
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        return peak / 1024 / 1024, found

    def test_large_empty_files_stay_small_in_memory(self) -> None:
        empty = xlsx("<row/>" * 300_000)
        for name, body in (("boş satırlar", b"\n" * 1_000_000), ("Excel", empty), ("tek satır", xlsx("<row>" + "<c/>" * 300_000 + "</row>"))):
            with self.subTest(name):
                used, found = self.peak(body)
                self.assertEqual(found, [])
                self.assertLess(used, 20)

    def test_file_with_too_many_lines_is_refused(self) -> None:
        line = "05.11.2026;KAHVE;-80,00\n"
        self.assertEqual(len(statement.table_of((line * statement.MAX_LINES).encode())), statement.MAX_LINES)
        cells = '<row><c t="str"><v>05.11.2026</v></c><c><v>5</v></c></row>'
        self.assertEqual(len(statement.table_of(xlsx(cells * statement.MAX_LINES))), statement.MAX_LINES)
        for body in ((line * (statement.MAX_LINES + 1)).encode(), xlsx(cells * (statement.MAX_LINES + 1)),
                     xlsx("<row/>" * (statement.MAX_UNPACKED_BYTES // 6))):
            with self.assertRaises(statement.ApiError) as refused:
                statement.table_of(body)
            self.assertEqual(refused.exception.status, 413)

    def test_empty_lines_do_not_hide_the_records(self) -> None:
        rows = '<row><c s="1"/></row>' * 5000 + '<row><c t="str"><v>05.11.2026</v></c><c><v>-45.5</v></c></row>'
        self.assertEqual(statement.table_of(xlsx(rows)), [["05.11.2026", -45.5]])
        self.assertEqual(statement.table_of(b";;\n" * 5000 + b"05.11.2026;Kasap;-90,00\n"), [["05.11.2026", "Kasap", "-90,00"]])

    def test_files_are_read_one_at_a_time(self) -> None:
        running, most, lock = 0, 0, threading.Lock()
        original = statement.read_table

        def watched(body: bytes) -> list[list[object]]:
            nonlocal running, most
            with lock:
                running += 1
                most = max(most, running)
            try:
                return original(body)
            finally:
                with lock:
                    running -= 1

        with mock.patch.object(statement, "read_table", watched):
            threads = [threading.Thread(target=statement.table_of, args=(CSV.encode() * 50,)) for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(most, 1)
        with statement._reading, mock.patch.object(statement, "READ_WAIT_SECONDS", 0.05), self.assertRaises(statement.ApiError) as busy:
            statement.table_of(CSV.encode())
        self.assertEqual(busy.exception.status, 503)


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
