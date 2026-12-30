"""Hedef birikiminin bileşenleri ve güncel varlık toplamı."""
import unittest
import test_review

class GoalValuationTests(test_review.ReviewCase):
    def test_linked_bank_goal_has_distinct_cash_and_asset_amounts(self):
        bank=self.add("accounts",{"name":"Kişisel banka", "kind":"banka","owner_member_id":1,
                                  "track_balance":True,"opening_date":"2026-01-01","opening_balance_minor":100_000})["id"]
        goal=self.add("goals",{"name":"Banka hedefi","member_id":1,"account_id":bank,"target_minor":200_000})["id"]
        mine=self.add("assets",{"name":"Fon","asset_type":"fon","owner_member_id":1,"account_id":bank})["id"]
        self.add("trades",{"asset_id":mine,"trade_type":"buy","trade_date":"2026-01-05","quantity_micro":2_000_000,"price_minor":10000})
        get=lambda: next(g for g in self.settings()["goals"] if g["id"]==goal)
        self.assertEqual((get()["linked_balance_minor"],get()["linked_assets_minor"],get()["saved_minor"]),(80_000,20_000,100_000))
        self.add("prices",{"asset_id":mine,"price_date":"2026-02-01","price_minor":15000},200)
        self.assertEqual((get()["linked_balance_minor"],get()["linked_assets_minor"],get()["saved_minor"],get()["remaining_minor"]),(80_000,30_000,110_000,90_000))

    def test_manual_and_untracked_goals_do_not_claim_missing_components(self):
        bank=self.add("accounts",{"name":"Banka hesap","kind":"banka","track_balance":True})["id"]
        linked=self.add("goals",{"name":"Bağlı hedef","account_id":bank,"target_minor":100})["id"]
        manual=self.add("goals",{"name":"El ile hedef","target_minor":100})["id"]
        self.add("goal_entries",{"goal_id":manual,"entry_date":"2026-01-01","amount_minor":50})
        self.change(f"accounts/{bank}",{"track_balance":False})
        goals={g["id"]:g for g in self.settings()["goals"]}
        for key in ("linked_balance_minor","linked_assets_minor"):
            self.assertIsNone(goals[linked][key])
            self.assertIsNone(goals[manual][key])
        self.assertIsNone(goals[linked]["saved_minor"])
        self.assertEqual(goals[manual]["saved_minor"],50)

    def test_shared_goal_excludes_other_owner_investment_values(self):
        bank=self.add("accounts",{"name":"Ortak banka","kind":"banka","track_balance":True,
                                  "opening_date":"2026-01-01","opening_balance_minor":100_000})["id"]
        gid=self.add("goals",{"name":"Ortak hedef","account_id":bank,"target_minor":200_000})["id"]
        a=self.add("assets",{"name":"Ortak fon","asset_type":"fon","account_id":bank})["id"]
        b=self.add("assets",{"name":"Kişisel fon","asset_type":"fon","account_id":bank,"owner_member_id":1})["id"]
        for aid in (a,b):
            self.add("trades",{"asset_id":aid,"trade_type":"buy","trade_date":"2026-01-05","quantity_micro":1_000_000,"price_minor":10_000})
            self.add("prices",{"asset_id":aid,"price_date":"2026-02-01","price_minor":15_000},200)
        g=next(g for g in self.settings()["goals"] if g["id"]==gid)
        self.assertEqual((g["linked_balance_minor"],g["linked_assets_minor"],g["saved_minor"]),(80_000,15_000,95_000))
