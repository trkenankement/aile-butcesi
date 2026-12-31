"""Etkinlik değişiklikleri güncel net varlığı etkiler, kapanmış ayları yeniden yazmaz."""
from datetime import date
from unittest import mock
import json
import test_review
from test_server import clock, db


class AccountActivityTests(test_review.ReviewCase):
    def bank(self, name="Sentetik banka", balance=100_000, kind="banka"):
        return self.add("accounts", {"name": name, "kind": kind, "owner_member_id": 1,
                                     "track_balance": True, "opening_date": "2026-01-01",
                                     "opening_balance_minor": balance})["id"]

    def points(self):
        status, data = self.json_request("GET", "/api/net-worth")
        self.assertEqual(status, 200, data)
        return {p["date"]: p["total_minor"] for p in data["all"]}

    def test_deactivate_reactivate_preserves_prior_months(self):
        account = self.bank()
        self.bank("Diğer banka", 50_000)
        with mock.patch.object(clock, "today", return_value=date(2026, 6, 15)):
            self.add("transactions", self.valid_transaction(account_id=account, transaction_date="2026-05-05", amount_minor=10_000))
            before = self.points()
            self.assertEqual((before["2026-04-30"], before["2026-05-31"], before["2026-06-15"]), (150000, 140000, 140000))
            self.change(f"accounts/{account}", {"active": False})
            after = self.points()
            self.assertEqual((after["2026-04-30"], after["2026-05-31"], after["2026-06-15"]), (150000, 140000, 50000))
            # Aynı gün yinelenen PUT kaydı çoğaltmamalı.
            self.change(f"accounts/{account}", {"active": False})
        with mock.patch.object(clock, "today", return_value=date(2026, 7, 15)):
            self.change(f"accounts/{account}", {"active": True})
            after = self.points()
            self.assertEqual((after["2026-05-31"], after["2026-06-30"], after["2026-07-15"]), (140000, 50000, 140000))
        with db.database() as c:
            self.assertEqual([tuple(row)[1:] for row in c.execute("SELECT * FROM account_activity WHERE account_id=? ORDER BY effective_date", (account,))],
                             [("2026-06-15", 0, 1), ("2026-07-15", 1, 0)])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions WHERE account_id=?", (account,)).fetchone()[0], 1)

    def test_delete_used_account_and_debt_same_current_rule(self):
        account = self.bank(); card = self.bank("Borçlu kart", -20_000, "kredi_karti")
        with mock.patch.object(clock, "today", return_value=date(2026, 6, 15)):
            self.add("transactions", self.valid_transaction(account_id=account, transaction_date="2026-05-05", amount_minor=10_000))
            self.change(f"accounts/{card}", {"active": False})
            status, result = self.json_request("DELETE", f"/api/accounts/{account}")
            self.assertEqual((status, result.get("deactivated")), (200, True))
            after = self.points()
            self.assertEqual((after["2026-04-30"], after["2026-05-31"], after["2026-06-15"]), (80000, 70000, -20000))
            with db.database() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM account_activity").fetchone()[0], 2)

    def test_old_inactive_unknown_date_and_export_restore(self):
        legacy = self.bank("Eski pasif", 30_000)
        fresh = self.bank("Yeni pasif", 100_000)
        # Geçiş gününü kaydetmeyen eski şema davranışı, tahmin edilen tarih olmadan korunur.
        with db.database() as c:
            c.execute("UPDATE accounts SET active=0 WHERE id=?", (legacy,))
        with mock.patch.object(clock, "today", return_value=date(2026, 6, 15)):
            before = self.points()
            self.assertEqual(before["2026-05-31"], 100000)
            self.change(f"accounts/{fresh}", {"active": False})
            after = self.points()
            self.assertEqual((after["2026-05-31"], after["2026-06-15"]), (100000, 0))
            status, body = self.request("GET", "/api/export")
            self.assertEqual(status, 200)
            exported = json.loads(body)
            self.assertEqual(len(exported["tables"]["account_activity"]), 1)
            self.assertEqual(exported["tables"]["account_activity"][0]["account_id"], fresh)
            self.change(f"accounts/{fresh}", {"active": True})
            status, result = self.json_request("POST", "/api/restore", exported)
            self.assertEqual(status, 200, result)
            self.assertEqual(self.points(), after)
            old = {**exported, "schema_version": 40, "tables": dict(exported["tables"])}
            old["tables"].pop("account_activity")
            old["tables"].pop("interest_postings")
            old["tables"]["accounts"] = [{k:v for k,v in row.items() if k != "currency"} for row in old["tables"]["accounts"]]
            old["tables"]["transactions"] = [{k:v for k,v in row.items() if k not in ('source_currency', 'target_currency', 'reporting_currency', 'source_native_minor', 'target_native_minor', 'transfer_rate_micro', 'transfer_rate_date', 'source_reporting_rate_micro', 'source_reporting_rate_date', 'target_reporting_rate_micro', 'target_reporting_rate_date', 'target_reporting_minor')} for row in old["tables"]["transactions"]]
            old["tables"]["accounts"] = [{key: value for key, value in row.items() if key != "interest_rule"}
                                           for row in old["tables"]["accounts"]]
            status, result = self.json_request("POST", "/api/restore", old)
            self.assertEqual(status, 200, result)
            with db.database() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM account_activity").fetchone()[0], 0)
            # Tarihsiz eski pasif bakiye eski grafikte de görünmüyordu; uydurma tarih yok.
            self.change(f"accounts/{legacy}", {"active": True})
            latest = self.points()
            self.assertEqual(latest["2026-06-15"], 30000)
            self.assertEqual(latest["2026-05-31"], 0)