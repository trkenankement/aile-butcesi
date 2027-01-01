"""Actual local HTTP test for the independently gated FX account candidate."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_server as fixture
from currency_ledger import candidate_schema

SQL=Path(__file__).resolve().parent / "fixtures" / "account_currency_legacy.sql"


class FxCandidateApiTests(unittest.TestCase):
    setUp=fixture.TransactionApiTests.setUp
    tearDown=fixture.TransactionApiTests.tearDown
    request=fixture.TransactionApiTests.request
    json_request=fixture.TransactionApiTests.json_request

    def activate_for_test(self):
        """Use existing active migration or disposable copy, not a real user DB."""
        db=fixture.db
        with db.database() as connection:
            if candidate_schema(connection):
                return
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder=Path(temp.name)
        for _,path in db.migration_files():
            shutil.copyfile(path,folder/path.name)
        latest=db.latest_version()+1
        shutil.copyfile(SQL,folder/f"{latest:03d}_candidate_account_currency.sql")
        change=patch.object(db,"MIGRATIONS_DIR",folder)
        change.start();self.addCleanup(change.stop)
        with db.database() as connection:db.apply_migrations(connection)

    def call(self,method,path,payload=None,expect=200):
        status,data=self.json_request(method,path,payload)
        self.assertEqual(status,expect,(method,path,data))
        return data

    def test_private_bank_native_report_and_backup(self):
        self.activate_for_test()
        source=self.call("POST","/api/accounts",{"name":"QA base tracked","kind":"banka","owner_member_id":1,
                         "currency":"TRY","track_balance":True,"opening_balance_minor":1000000,
                         "opening_date":"2020-01-01"},201)["id"]
        target=self.call("POST","/api/accounts",{"name":"QA USD tracked","kind":"banka","owner_member_id":1,
                         "currency":"USD","track_balance":True,"opening_date":"2020-01-01"},201)["id"]
        move=dict(title="QA FX",transaction_type="transfer",transaction_date="2020-01-02",member_id=1,
                  account_id=source,target_account_id=target,amount_minor=320000,source_native_minor=320000,
                  target_native_minor=10000,transfer_rate_micro=31250,transfer_rate_date="2020-01-02",
                  target_reporting_rate_micro=32000000,target_reporting_rate_date="2020-01-02")
        before=self.call("GET","/api/transactions")
        error=self.call("POST","/api/transactions",move,409)["error"]
        self.assertIn("Fiyat / kur gir",error)
        self.assertIn("yönetici",error)
        self.assertEqual(self.call("GET","/api/transactions"),before)
        self.call("POST","/api/fx",{"currency":"USD","rate_date":"2020-01-01","rate_micro":32000000})
        self.call("POST","/api/transactions",{**move,"target_native_minor":9999},400)
        record=self.call("POST","/api/transactions",move,201)["id"]
        accounts={a["id"]:a for a in self.call("GET","/api/settings")["accounts"]}
        self.assertEqual(accounts[source]["balance_minor"],680000)
        self.assertEqual((accounts[target]["native_balance_minor"],accounts[target]["balance_minor"]),(10000,320000))
        row=next(r for r in self.call("GET","/api/transactions") if r["id"]==record)
        self.assertEqual((row["source_currency"],row["target_currency"],row["target_native_minor"]),("TRY","USD",10000))
        self.call("PUT",f"/api/transactions/{record}",move,409)
        self.call("POST","/api/goals",{"name":"QA forbidden","target_minor":1000,"account_id":target,"member_id":1},409)
        self.call("POST","/api/assets",{"name":"QA forbidden asset","asset_type":"fon","account_id":target},409)
        token=self.call("DELETE",f"/api/transactions/{record}",{})["undo"]
        self.call("POST","/api/transactions/undo",{"undo":token})
        # Shared direct test fixture seeds member rows without historical salary rows.
        # Normalize its existing legacy state before asserting byte-for-field round trip.
        with fixture.db.database() as connection:
            connection.execute("INSERT INTO member_incomes(member_id,effective_month,monthly_income_minor) "
                               "SELECT id,'2000-01',monthly_income_minor FROM members "
                               "WHERE id NOT IN (SELECT member_id FROM member_incomes)")
        export=self.call("GET","/api/export")
        self.call("POST","/api/restore?dry_run=1",export)
        self.call("POST","/api/restore",export)
        after=self.call("GET","/api/export")
        self.assertEqual(after["tables"],export["tables"])
        damaged=export.copy();damaged["tables"]={**export["tables"],"transactions":[{**r,"target_native_minor":10001} if r["id"]==record else r for r in export["tables"]["transactions"]]}
        self.call("POST","/api/restore?dry_run=1",damaged,400)

    def test_base_account_with_fx_history_is_corrected_by_todays_amount_only(self):
        self.activate_for_test()
        add=lambda name,unit,opening:self.call("POST","/api/accounts",{"name":name,"kind":"banka","owner_member_id":1,"currency":unit,
                         "track_balance":True,"opening_balance_minor":opening,"opening_date":"2020-01-01"},201)["id"]
        source,target=add("QA base corrected","TRY",1000000),add("QA USD corrected","USD",0)
        self.call("POST","/api/fx",{"currency":"USD","rate_date":"2020-01-01","rate_micro":32000000})
        self.call("POST","/api/transactions",dict(title="QA FX",transaction_type="transfer",transaction_date="2020-01-02",member_id=1,
                  account_id=source,target_account_id=target,amount_minor=320000,source_native_minor=320000,
                  target_native_minor=10000,transfer_rate_micro=31250,transfer_rate_date="2020-01-02",
                  target_reporting_rate_micro=32000000,target_reporting_rate_date="2020-01-02"),201)
        rows,report=self.call("GET","/api/transactions"),self.call("GET","/api/reports/2020")
        account=lambda key:next(a for a in self.call("GET","/api/settings")["accounts"] if a["id"]==key)
        self.call("PUT",f"/api/accounts/{source}",{"real_balance_minor":681234})
        self.assertEqual((account(source)["balance_minor"],account(source)["opening_balance_minor"]),(681234,1001234))
        self.assertEqual(account(target)["native_balance_minor"],10000)
        self.assertEqual((self.call("GET","/api/transactions"),self.call("GET","/api/reports/2020")),(rows,report))
        for change in ({"kind":"nakit"},{"track_balance":False},{"opening_date":"2020-01-03"},{"opening_balance_minor":5},
                       {"owner_member_id":None},{"is_kasa":True},{"kind":"nakit","real_balance_minor":5}):
            self.call("PUT",f"/api/accounts/{source}",change,409)
        self.call("PUT",f"/api/accounts/{target}",{"real_balance_minor":5},409)
        self.assertEqual(account(source)["balance_minor"],681234)

    def test_account_with_a_recurring_payment_can_buy_foreign_currency(self):
        base,_=self.linked_fx_fixture()
        source=base["account_id"]
        foreign=next(a["id"] for a in self.call("GET","/api/settings")["accounts"] if a["name"]=="QA USD link")
        rule=self.call("POST","/api/recurring",dict(title="QA rent",transaction_type="expense",next_date="2030-01-01",frequency="monthly",
                       member_id=1,account_id=source,category_id=base["category_id"],amount_minor=1000),201)["id"]
        accounts={a["id"]:a for a in self.call("GET","/api/settings")["accounts"]}
        self.assertTrue(accounts[source]["fx_transfer_eligible"])
        buy=dict(title="QA buy",transaction_type="transfer",transaction_date="2024-02-01",member_id=1,account_id=source,
                 target_account_id=foreign,amount_minor=320000,source_native_minor=320000,target_native_minor=10000,
                 transfer_rate_micro=31250,transfer_rate_date="2024-02-01",target_reporting_rate_micro=32000000,
                 target_reporting_rate_date="2024-02-01")
        record=self.call("POST","/api/transactions",buy,201)["id"]
        sell=dict(title="QA sell",transaction_type="transfer",transaction_date="2024-02-02",member_id=1,account_id=foreign,
                  target_account_id=source,amount_minor=160000,source_native_minor=5000,target_native_minor=160000,
                  transfer_rate_micro=32000000,transfer_rate_date="2024-02-02",source_reporting_rate_micro=32000000,
                  source_reporting_rate_date="2024-02-02")
        self.call("POST","/api/transactions",sell,201)
        accounts={a["id"]:a for a in self.call("GET","/api/settings")["accounts"]}
        self.assertEqual((accounts[source]["balance_minor"],accounts[foreign]["native_balance_minor"]),(1000000-320000+160000,15000))
        self.assertIn(rule,[r["id"] for r in self.call("GET","/api/settings")["recurring"]])
        token=self.call("DELETE",f"/api/transactions/{record}",{})["undo"]
        self.call("POST","/api/transactions/undo",{"undo":token})
        self.call("POST","/api/restore?dry_run=1",self.call("GET","/api/export"))

    def test_selector_eligibility_and_migrated_base_edit(self):
        self.activate_for_test()
        source=self.call("POST","/api/accounts",{"name":"QA eligible","kind":"banka","owner_member_id":1,
                         "currency":"TRY","track_balance":True,"opening_balance_minor":1000000,
                         "opening_date":"2020-01-01"},201)["id"]
        blocked=self.call("POST","/api/accounts",{"name":"QA linked","kind":"banka","owner_member_id":1,
                         "currency":"TRY","track_balance":True,"opening_date":"2020-01-01"},201)["id"]
        foreign=self.call("POST","/api/accounts",{"name":"QA foreign","kind":"nakit","owner_member_id":1,
                         "currency":"USD","track_balance":True,"opening_date":"2020-01-01"},201)["id"]
        self.call("POST","/api/goals",{"name":"QA linked goal","target_minor":1000,"account_id":blocked,"member_id":1},201)
        accounts={a["id"]:a for a in self.call("GET","/api/settings")["accounts"]}
        self.assertEqual([accounts[x]["fx_transfer_eligible"] for x in (source,blocked,foreign)],[True,False,True])
        # A schema-40 transaction's identity metadata is present after migration.
        # Editing must update the scalar amount and never retain the old native value.
        tx=dict(title="QA old transfer",transaction_type="transfer",transaction_date="2020-01-02",member_id=1,
                  account_id=source,target_account_id=blocked,amount_minor=1000)
        row_id=self.call("POST","/api/transactions",tx,201)["id"]
        with fixture.db.database() as connection:
            connection.execute("UPDATE transactions SET source_currency='TRY',target_currency='TRY',reporting_currency='TRY',"
                               "source_native_minor=1000,target_native_minor=1000,transfer_rate_micro=1000000,"
                               "source_reporting_rate_micro=1000000,target_reporting_rate_micro=1000000,target_reporting_minor=1000,"
                               "transfer_rate_date=transaction_date,source_reporting_rate_date=transaction_date,"
                               "target_reporting_rate_date=transaction_date WHERE id=?",(row_id,))
        row=next(r for r in self.call("GET","/api/transactions") if r["id"]==row_id)
        self.call("PUT",f"/api/transactions/{row_id}",{**row,"amount_minor":1200})
        result=next(r for r in self.call("GET","/api/transactions") if r["id"]==row_id)
        self.assertEqual(result["amount_minor"],1200)
        self.assertIsNone(result["source_native_minor"])
        self.assertIsNone(result["target_native_minor"])
        accounts={a["id"]:a for a in self.call("GET","/api/settings")["accounts"]}
        self.assertEqual((accounts[source]["balance_minor"],accounts[blocked]["balance_minor"]),(998800,1200))

    def linked_fx_fixture(self):
        self.activate_for_test()
        source=self.call("POST","/api/accounts",{"name":"QA base link","kind":"banka","owner_member_id":1,
                         "currency":"TRY","track_balance":True,"opening_balance_minor":1000000,
                         "opening_date":"2024-01-01"},201)["id"]
        foreign=self.call("POST","/api/accounts",{"name":"QA USD link","kind":"banka","owner_member_id":1,
                         "currency":"USD","track_balance":True,"opening_date":"2024-01-01"},201)["id"]
        self.call("POST","/api/fx",{"currency":"USD","rate_date":"2024-01-01","rate_micro":32000000})
        categories=self.call("GET","/api/settings")["categories"]
        income=next(c["id"] for c in categories if c["behavior"]=="income")
        expense=next(c["id"] for c in categories if c["behavior"]=="expense")
        self.call("POST","/api/transactions",dict(title="QA funding",transaction_type="income",
                  transaction_date="2024-01-01",member_id=1,account_id=foreign,category_id=income,
                  amount_minor=320000,source_native_minor=10000,source_reporting_rate_micro=32000000,
                  source_reporting_rate_date="2024-01-01"),201)
        base=dict(title="QA source expense",transaction_type="expense",transaction_date="2024-01-02",
                  member_id=1,account_id=source,category_id=expense,amount_minor=6400)
        fx={**base,"account_id":foreign,"source_native_minor":200,
            "source_reporting_rate_micro":32000000,"source_reporting_rate_date":base["transaction_date"]}
        return base,fx

    def test_existing_recurring_transaction_cannot_be_converted_to_fx(self):
        base,fx=self.linked_fx_fixture()
        created=self.call("POST","/api/transactions",{**base,"repeat":"monthly"},201)
        row_id=created["id"]
        old=self.call("GET","/api/export")
        self.call("POST","/api/restore?dry_run=1",old)
        error=self.call("PUT",f"/api/transactions/{row_id}",fx,409)
        self.assertIn("Tekrar kuralına bağlı",error["error"])
        after=self.call("GET","/api/export")
        self.assertEqual(old["tables"],after["tables"])
        self.call("POST","/api/restore?dry_run=1",after)
        # Existing base-only edits remain valid.
        self.call("PUT",f"/api/transactions/{row_id}",{**base,"amount_minor":6300})
        # Foreign standalone row is valid; an old corrupt recurring link cannot be restored.
        foreign_id=self.call("POST","/api/transactions",fx,201)["id"]
        data=self.call("GET","/api/export")
        self.call("POST","/api/restore?dry_run=1",data)
        import copy
        damaged=copy.deepcopy(data)
        rule_id=next(r["recurring_id"] for r in data["tables"]["transactions"] if r["id"]==row_id)
        next(r for r in damaged["tables"]["transactions"] if r["id"]==foreign_id)["recurring_id"]=rule_id
        err=self.call("POST","/api/restore?dry_run=1",damaged,400)
        self.assertIn("tekrar kuralına bağlı döviz",err["error"])
        self.assertEqual(self.call("GET","/api/export")["tables"],data["tables"])

    def test_existing_refund_link_cannot_be_converted_to_fx(self):
        base,fx=self.linked_fx_fixture()
        original=self.call("POST","/api/transactions",base,201)["id"]
        refund=self.call("POST","/api/transactions",{**base,"title":"QA refund",
                         "transaction_type":"refund","transaction_date":"2024-01-03",
                         "amount_minor":1000,"refund_of":original},201)["id"]
        old=self.call("GET","/api/export")
        self.call("POST","/api/restore?dry_run=1",old)
        for row_id in (original,refund):
            error=self.call("PUT",f"/api/transactions/{row_id}",fx,409)
            self.assertIn("İade bağlantısı",error["error"])
        self.assertEqual(self.call("GET","/api/export")["tables"],old["tables"])
        self.call("POST","/api/restore?dry_run=1",old)
        foreign_id=self.call("POST","/api/transactions",fx,201)["id"]
        self.call("POST","/api/transactions",{**base,"transaction_type":"refund",
            "transaction_date":"2024-01-03","amount_minor":1000,"refund_of":foreign_id},409)
        data=self.call("GET","/api/export")
        import copy
        damaged=copy.deepcopy(data)
        next(r for r in damaged["tables"]["transactions"] if r["id"]==refund)["refund_of"]=foreign_id
        error=self.call("POST","/api/restore?dry_run=1",damaged,400)
        self.assertIn("iade bağlantısı olan döviz",error["error"])
        self.assertEqual(self.call("GET","/api/export")["tables"],data["tables"])
        # Removing a link explicitly keeps the original base amount and allows repair.
        self.call("PUT",f"/api/transactions/{refund}",{**base,"title":"QA refund",
                  "transaction_type":"refund","transaction_date":"2024-01-03",
                  "amount_minor":1000,"refund_of":None})
        row=next(r for r in self.call("GET","/api/transactions") if r["id"]==refund)
        self.assertEqual(row["amount_minor"],-1000)
        self.assertIsNone(row["refund_of"])
        self.call("POST","/api/restore?dry_run=1",self.call("GET","/api/export"))

    def test_market_rate_overflow_rejected_and_legacy_quote_recoverable(self):
        from datetime import date
        from unittest.mock import patch
        import clock
        from test_xlsx_export import sheets, rows, value, N
        self.activate_for_test()
        with patch.object(clock,"today",lambda:date(2026,12,31)):
            foreign=self.call("POST","/api/accounts",{"name":"QA USD range","kind":"banka","owner_member_id":1,
                              "currency":"USD","track_balance":True,"opening_date":"2024-01-01"},201)["id"]
            category=next(r["id"] for r in self.call("GET","/api/settings")["categories"] if r["behavior"]=="income")
            for day in ("2024-01-01","2025-01-01","2026-01-01"):
                self.call("POST","/api/fx",{"currency":"USD","rate_date":day,"rate_micro":900000})
            self.call("POST","/api/transactions",dict(title="QA ordinary USD income",transaction_type="income",
                member_id=1,account_id=foreign,category_id=category,transaction_date="2024-01-02",
                amount_minor=1800000,source_native_minor=2000000,source_reporting_rate_micro=900000,
                source_reporting_rate_date="2024-01-02"),201)
            data=self.call("GET","/api/export")
            for day in ("2024-01-01","2025-06-01","2026-12-31"):
                error=self.call("POST","/api/fx",{"currency":"USD","rate_date":day,"rate_micro":9000000000000000},400)
                self.assertIn("güvenli sayısal sınır",error["error"])
                self.assertEqual(self.call("GET","/api/export")["tables"],data["tables"])
            # No exposure before the first movement: do not reject all high quotes globally.
            self.call("POST","/api/fx",{"currency":"USD","rate_date":"2023-12-31","rate_micro":9000000000000000})
            # Simulate a quote previously accepted by 2.4.0, without altering stored ledger amounts.
            with fixture.db.database() as connection:
                connection.execute("UPDATE fx_rates SET rate_micro=9000000000000000 WHERE currency='USD' AND rate_date IN ('2025-01-01','2026-01-01')")
            old=self.call("GET","/api/export")
            account=next(a for a in self.call("GET","/api/settings")["accounts"] if a["id"]==foreign)
            self.assertEqual(account["native_balance_minor"],2000000)
            self.assertIsNone(account["balance_minor"])
            self.assertEqual(account["valuation_problem"],"out_of_range")
            worth=self.call("GET","/api/net-worth")["all"]
            self.assertTrue(worth[-1]["valuation_range"])
            self.assertIsNone(worth[-1]["total_minor"])
            self.assertTrue(next(r for r in worth if r["date"]=="2025-01-31")["valuation_range"])
            status,raw=self.request("GET","/api/export.xlsx")
            self.assertEqual(status,200)
            table=rows(sheets(raw)["Hesap Bakiyeleri"])
            def column(cell):
                return "".join(ch for ch in cell.attrib["r"] if ch.isalpha())
            head={column(c):value(c) for c in table[0].findall("s:c",N)}
            parsed=[]
            for rr in table[1:]:
                cells={column(c):value(c) for c in rr.findall("s:c",N)}
                parsed.append({label:cells.get(col) for col,label in head.items()})
            row=next(r for r in parsed if r["Ad"]=="QA USD range")
            self.assertEqual(row["Bakiye (tutar)"],None)
            self.assertEqual(float(row["Yerel bakiye (tutar)"]),20000)
            self.assertEqual(row["Değerleme sorunu"],"Değerleme sınır dışında")
            self.call("POST","/api/restore?dry_run=1",old)
            # Correct the actual rate, not the historical movement.
            self.call("POST","/api/fx",{"currency":"USD","rate_date":"2026-01-01","rate_micro":920000})
            recovered=next(a for a in self.call("GET","/api/settings")["accounts"] if a["id"]==foreign)
            self.assertEqual(recovered["native_balance_minor"],2000000)
            self.assertEqual(recovered["balance_minor"],1840000)
            self.assertNotIn("valuation_problem",recovered)
            self.assertEqual(self.call("GET","/api/export")["tables"]["transactions"],old["tables"]["transactions"])

    def test_safe_individual_fx_balances_do_not_overflow_aggregate(self):
        from datetime import date
        import clock
        self.activate_for_test()
        with patch.object(clock,"today",lambda:date(2026,12,31)):
            self.call("POST","/api/accounts",dict(name="QA one cent",kind="banka",owner_member_id=1,
                currency="TRY",track_balance=True,opening_date="2024-01-01",opening_balance_minor=1),201)
            accounts=[self.call("POST","/api/accounts",dict(name=f"QA USD aggregate {i}",kind="banka",
                owner_member_id=1,currency="USD",track_balance=True,opening_date="2024-01-01"),201)["id"] for i in range(2)]
            category=next(r["id"] for r in self.call("GET","/api/settings")["categories"] if r["behavior"]=="income")
            self.call("POST","/api/fx",dict(currency="USD",rate_date="2024-01-01",rate_micro=900000))
            for account in accounts:
                self.call("POST","/api/transactions",dict(title="QA native",transaction_type="income",transaction_date="2024-01-02",member_id=1,account_id=account,category_id=category,amount_minor=900000,source_native_minor=1000000,source_reporting_rate_micro=900000,source_reporting_rate_date="2024-01-02"),201)
            self.call("POST","/api/fx",dict(currency="USD",rate_date="2026-12-31",rate_micro=9000000000000000))
            current=self.call("GET","/api/settings")["accounts"]
            self.assertEqual([a["balance_minor"] for a in current if a["id"] in accounts],[9000000000000000]*2)
            point=self.call("GET","/api/net-worth")["all"][-1]
            self.assertTrue(point["valuation_range"])
            self.assertIsNone(point["total_minor"])
            self.assertIsNone(point["cash_minor"])
            self.call("POST","/api/fx",dict(currency="USD",rate_date="2026-12-31",rate_micro=920000))
            self.assertEqual(self.call("GET","/api/net-worth")["all"][-1]["total_minor"],1840001)

    def test_automatic_rate_cannot_make_existing_fx_balance_unreadable(self):
        from datetime import date
        import clock,market
        self.activate_for_test()
        with patch.object(clock,"today",lambda:date(2026,12,31)):
            account=self.call("POST","/api/accounts",dict(name="QA USD provider",kind="banka",owner_member_id=1,
                currency="USD",track_balance=True,opening_date="2024-01-01"),201)["id"]
            category=next(c["id"] for c in self.call("GET","/api/settings")["categories"] if c["behavior"]=="income")
            self.call("POST","/api/fx",dict(currency="USD",rate_date="2024-01-01",rate_micro=900000))
            self.call("POST","/api/transactions",dict(title="QA native",transaction_type="income",transaction_date="2024-01-02",member_id=1,account_id=account,category_id=category,amount_minor=1800000,source_native_minor=2000000,source_reporting_rate_micro=900000,source_reporting_rate_date="2024-01-02"),201)
            self.call("PUT","/api/household",dict(auto_fx=True))
            old=self.call("GET","/api/export")
            state=dict(market.TCMB_STATE);self.addCleanup(lambda:market.TCMB_STATE.update(state))
            market.TCMB_STATE["last_attempt"]=0
            with patch.object(market,"read_tcmb_xml",return_value=b"<synthetic/>"), patch.object(market,"parse_tcmb",return_value=("2026-12-31",{"USD":9000000000000000})):
                with self.assertRaises(fixture.access.ApiError) as error:
                    market.fetch_tcmb(True)
                self.assertEqual(error.exception.status,502)
            self.assertEqual(self.call("GET","/api/export")["tables"],old["tables"])
            market.TCMB_STATE["last_attempt"]=0
            with patch.object(market,"read_tcmb_xml",return_value=b"<synthetic/>"), patch.object(market,"parse_tcmb",return_value=("2026-12-31",{"USD":920000})):
                self.assertEqual(market.fetch_tcmb(True)["rates"]["USD"],920000)
            recovered=next(a for a in self.call("GET","/api/settings")["accounts"] if a["id"]==account)
            self.assertEqual(recovered["balance_minor"],1840000)
