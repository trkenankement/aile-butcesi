"""Rol yetkileri: her rol, kendisinin, ailenin ve başkasının kayıtlarında neyi yapabilir."""

from __future__ import annotations

import http.client
import json
import re
import unittest
from pathlib import Path

import test_server
from test_server import access, db

FULL, MEMBER, LIMITED = 3, 4, 5  # Tam yetkili, Üye, Sınırlı üye
DAY = "2026-01-05"


class RoleTests(unittest.TestCase):
    tearDown = test_server.TransactionApiTests.tearDown
    call = test_server.PrivacyTests.call
    login = test_server.PrivacyTests.login

    def setUp(self) -> None:
        test_server.TransactionApiTests.setUp(self)
        access.SESSIONS.clear()
        with db.database() as connection:
            for number, role in ((FULL, 1), (MEMBER, 2), (LIMITED, 3)):
                connection.execute("INSERT INTO members (id, name, role_id) VALUES (?, ?, ?)", (number, f"Üye {number}", role))
            # 60 Elif'in, 61 ailenin, 60 + üye numarası üyenin kendi varlığı; hesap, hedef ve hareketler de böyle.
            for number, owner in ((60, 1), (61, None), *((60 + m, m) for m in (FULL, MEMBER, LIMITED))):
                connection.execute("INSERT INTO accounts (id, name, kind, owner_member_id) VALUES (?, ?, 'banka', ?)", (number, f"Hesap {number}", owner))
                connection.execute("INSERT INTO assets (id, name, asset_type, owner_member_id) VALUES (?, ?, 'fon', ?)", (number, f"Fon {number}", owner))
                connection.execute("INSERT INTO investment_trades (id, asset_id, trade_type, trade_date, quantity_micro, price_minor) VALUES (?, ?, 'buy', ?, 1000000, 100)",
                                   (number, number, DAY))
                connection.execute("INSERT INTO goals (id, name, member_id, target_minor) VALUES (?, ?, ?, 1000)", (number, f"Hedef {number}", owner))
                connection.execute("INSERT INTO goal_entries (id, goal_id, entry_date, amount_minor) VALUES (?, ?, ?, 100)", (number, number, DAY))
        self.cookies = {number: self.login(number) for number in (1, FULL, MEMBER, LIMITED)}

    def attempts(self, number: int) -> list[tuple[str, str, dict | None]]:
        """`number` numaralı kayıtlara yapılabilecek değişiklikler; silmeler sonda."""
        trade = {"asset_id": number, "trade_type": "buy", "trade_date": DAY, "quantity_micro": 1_000_000, "price_minor": 100}
        entry = {"goal_id": number, "entry_date": DAY, "amount_minor": 50}
        return [("PUT", f"/api/assets/{number}", {"name": f"Yeni fon {number}", "asset_type": "fon"}),
                ("POST", "/api/trades", trade), ("PUT", f"/api/trades/{number}", {**trade, "price_minor": 200}),
                ("POST", "/api/prices", {"asset_id": number, "price_date": DAY, "price_minor": 150}),
                ("PUT", f"/api/goals/{number}", {"name": f"Yeni hedef {number}", "target_minor": 2000}),
                ("POST", "/api/goal_entries", entry), ("PUT", f"/api/goal_entries/{number}", {**entry, "amount_minor": 70}),
                ("PUT", f"/api/accounts/{number}", {"name": f"Yeni hesap {number}", "kind": "banka"}),
                ("DELETE", f"/api/goal_entries/{number}", None), ("DELETE", f"/api/goals/{number}", None),
                ("DELETE", f"/api/trades/{number}", None), ("DELETE", f"/api/assets/{number}", None), ("DELETE", f"/api/accounts/{number}", None)]

    def run_all(self, member: int, number: int) -> dict[str, int]:
        return {f"{method} {path}": self.call(method, path, body, self.cookies[member])[0] for method, path, body in self.attempts(number)}

    def snapshot(self) -> list[tuple]:
        with db.database() as connection:
            return [tuple(row) for table in ("accounts", "assets", "investment_trades", "goals", "goal_entries", "asset_prices", "transactions")
                    for row in connection.execute(f"SELECT * FROM {table} ORDER BY 1, 2")]

    def share(self) -> None:
        self.assertEqual(self.call("PUT", "/api/me", {"sharing": True}, self.cookies[1])[0], 200)

    def test_everyone_manages_their_own_records(self) -> None:
        for member in (FULL, MEMBER, LIMITED):
            results = self.run_all(member, 60 + member)
            self.assertEqual({key: status for key, status in results.items() if status not in (200, 201)}, {}, member)

    def test_nobody_changes_another_members_records(self) -> None:
        before = self.snapshot()
        for member in (FULL, MEMBER, LIMITED):
            for key, status in self.run_all(member, 60).items():
                self.assertIn(status, (400, 403, 404), (member, key))
        self.share()  # paylaşılan kayıt görünür ama yine yalnız sahibinindir
        for member in (FULL, MEMBER, LIMITED):
            for key, status in self.run_all(member, 60).items():
                self.assertIn(status, (400, 403, 404), (member, key))
        self.assertEqual(self.snapshot(), before)

    def test_family_records_are_changed_only_with_permission(self) -> None:
        before = self.snapshot()
        for member in (MEMBER, LIMITED):
            for key, status in self.run_all(member, 61).items():
                self.assertIn(status, (400, 403, 404), (member, key))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual({key: status for key, status in self.run_all(FULL, 61).items() if status not in (200, 201)}, {})

    def test_own_records_cannot_be_moved_onto_someone_else(self) -> None:
        with db.database() as connection:  # girişi olmayan üyeye hesap tanımlamak serbesttir
            connection.execute("UPDATE members SET pin_hash = ? WHERE id = 1", (access.hash_pin("1111"),))
        for member in (FULL, MEMBER, LIMITED):
            own = 60 + member
            before = self.snapshot()
            trade = {"asset_id": 60, "trade_type": "buy", "trade_date": DAY, "quantity_micro": 1_000_000, "price_minor": 100}
            for path, body in ((f"assets/{own}", {"name": "Fon", "asset_type": "fon", "owner_member_id": 1}),
                               (f"assets/{own}", {"name": "Fon", "asset_type": "fon", "account_id": 60}),
                               (f"trades/{own}", trade),
                               (f"goals/{own}", {"name": "Hedef", "target_minor": 1000, "member_id": 1}),
                               (f"goals/{own}", {"name": "Hedef", "target_minor": 1000, "account_id": 60}),
                               (f"goal_entries/{own}", {"goal_id": 60, "entry_date": DAY, "amount_minor": 50}),
                               (f"accounts/{own}", {"name": "Hesap", "kind": "banka", "owner_member_id": 1})):
                status, body, _ = self.call("PUT", f"/api/{path}", body, self.cookies[member])
                self.assertIn(status, (400, 403), (member, path, body))
            self.assertEqual(self.snapshot(), before, member)

    def test_account_written_by_name_is_checked_too(self) -> None:
        before = self.snapshot()
        for member in (FULL, MEMBER, LIMITED):
            entry = {"title": "Adıyla", "transaction_type": "expense", "amount_minor": 100, "transaction_date": DAY, "member_id": member, "category": "Mutfak"}
            for account in ({"account_name": "Hesap 60"}, {"account_name": " Hesap 60 "}, {"account_id": 60}):
                self.assertIn(self.call("POST", "/api/transactions", {**entry, **account}, self.cookies[member])[0], (400, 403), (member, account))
            self.assertEqual(self.snapshot(), before)
            self.assertEqual(self.call("POST", "/api/transactions", {**entry, "account_name": f"Hesap {60 + member}"}, self.cookies[member])[0], 201)
            before = self.snapshot()

    def test_only_admin_gives_a_password_or_the_admin_role(self) -> None:
        with db.database() as connection:
            admin = access.admin_role_id(connection)
            before = [tuple(row) for row in connection.execute("SELECT * FROM members ORDER BY id")]
        for member in (FULL, MEMBER, LIMITED):
            name = {"name": f"Üye {member}"}
            for target in (1, member):
                for body in ({"new_password": "yeni-sifre"}, {"role_id": admin}, {"role_id": admin, "new_password": "yeni-sifre"}):
                    self.assertIn(self.call("PUT", f"/api/members/{target}", {**name, **body}, self.cookies[member])[0], (400, 403), (member, target, body))
        # Yönetici de yönetici olmayan üyeye şifre veremez; o üye PIN kullanır.
        self.assertEqual(self.call("PUT", f"/api/members/{MEMBER}", {"name": "Üye 4", "new_password": "yeni-sifre"}, self.cookies[1])[0], 400)
        with db.database() as connection:
            self.assertEqual([tuple(row) for row in connection.execute("SELECT * FROM members ORDER BY id")], before)

    def test_bulk_writes_follow_the_role_and_answer_only_their_sender(self) -> None:
        """Aktarma, geri alma ve dağıtma: yetkisi olmayan yapamaz; aynı anahtarı yollayan başkası ilk yanıtı alamaz."""
        def send(member: int, path: str, body: dict) -> tuple[int, dict]:
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request("POST", path, json.dumps(body), {"Content-Type": "application/json", "Cookie": self.cookies[member], "X-Request-Key": "ab" * 16})
            response = connection.getresponse()
            answer = response.status, json.loads(response.read())
            connection.close()
            return answer
        with db.database() as connection:
            category = connection.execute("SELECT id FROM categories WHERE name = 'Mutfak'").fetchone()[0]
        count = lambda: sum(row[0] == "Ekstre" for row in self.titles())
        payload = {"account_id": 61, "member_id": 1, "rows": [{"date": DAY, "title": "Ekstre", "amount_minor": -100, "category_id": category}]}
        first = send(1, "/api/statement/import", payload)
        self.assertEqual((first[0], send(1, "/api/statement/import", payload), count()), (200, first, 1))
        self.assertNotEqual(send(MEMBER, "/api/statement/import", {**payload, "account_id": 60 + MEMBER, "member_id": MEMBER}), first)
        # Aynı anahtar başka işin yanıtını getirmez.
        self.assertEqual(send(1, "/api/statement/undo", first[1]), (200, {"removed": 1}))
        items = {"source_account_id": 61, "date": DAY, "items": [{"category_id": category, "account_id": 60 + MEMBER, "amount_minor": 1}]}
        before = self.snapshot()
        for member in (MEMBER, LIMITED):
            self.assertEqual(send(member, "/api/kasa/distribute", items)[0], 403)
        self.assertEqual(self.snapshot(), before)

    def titles(self) -> list[tuple]:
        with db.database() as connection:
            return [tuple(row) for row in connection.execute("SELECT title FROM transactions")]

    def test_hidden_record_answers_like_a_missing_one(self) -> None:
        with db.database() as connection:
            category = connection.execute("SELECT id FROM categories WHERE name = 'Kişisel Bakım'").fetchone()[0]
            connection.execute("INSERT INTO recurring (id, title, transaction_type, amount_minor, category_id, account_id, member_id, frequency, anchor_day, next_date)"
                               " VALUES (60, 'Gizli', 'expense', 500, ?, 60, 1, 'monthly', 5, ?)", (category, DAY))
        spent = {"title": "Gizli", "transaction_type": "expense", "amount_minor": 1000, "transaction_date": DAY, "member_id": 1, "account_id": 60, "category_id": category}
        status, body, _ = self.call("POST", "/api/transactions", spent, self.cookies[1])
        self.assertEqual(status, 201, body)
        hidden = {"transactions": body["id"]}

        def answers(member: int, number_of) -> list:
            refund = {**spent, "title": "İade", "transaction_type": "refund", "amount_minor": 100, "member_id": member, "account_id": 60 + member,
                      "refund_of": number_of("transactions")}
            calls = [("POST", "/api/transactions", refund), ("DELETE", f"/api/transactions/{number_of('transactions')}", None),
                     *((method, f"/api/recurring/{number_of('recurring')}{end}", {} if method == "POST" else None)
                       for method, end in (("POST", "/post"), ("POST", "/skip"), ("DELETE", ""))),
                     *((method, path.replace("60", str(number_of("x"))), {key: number_of("x") if value == 60 else value for key, value in body.items()} if body else None)
                       for method, path, body in self.attempts(60) if "accounts" not in path)]
            return [self.call(method, path, body, self.cookies[member])[:2] for method, path, body in calls]

        for member in (FULL, MEMBER, LIMITED):
            self.assertEqual(answers(member, lambda table: hidden.get(table, 60)), answers(member, lambda table: 9999), member)

    def test_only_admin_changes_another_members_income(self) -> None:
        incomes = {"incomes": {"2026": [100] * 12}}
        self.assertEqual(self.call("PUT", "/api/members/2", incomes, self.cookies[1])[0], 200)
        self.assertEqual(self.call("PUT", f"/api/members/{FULL}", incomes, self.cookies[FULL])[0], 200)
        for member in (FULL, MEMBER, LIMITED):
            self.assertEqual(self.call("PUT", "/api/members/2", incomes, self.cookies[member])[0], 403)
        # Ekran da aynı kurala uyar: değiştiremeyen üye pencereyi salt okunur görür.
        source = (Path(test_server.__file__).resolve().parents[1] / "src" / "web" / "js" / "gelir.js").read_text(encoding="utf-8")
        self.assertIn("const editsIncomes = () => isAdmin() || incomeMember.id === viewerId();", source)
        self.assertIn("readOnly: !editsIncomes()", source)


class SignOutTests(unittest.TestCase):
    """Ortak bilgisayar: bir sekmede çıkış yapılınca kayıtlar öbür sekmede de kalmaz."""

    def test_other_tabs_are_told_about_the_sign_out(self) -> None:
        web = Path(test_server.__file__).resolve().parents[1] / "src" / "web"
        leave = re.search(r"async function leaveSession\(\) \{.*?\n\}", (web / "session.js").read_text(encoding="utf-8"), re.S).group()
        self.assertLess(leave.index('"DELETE"'), leave.index('shareTab("giren", "")'))
        self.assertLess(leave.index('shareTab("giren", "")'), leave.index("reloadPage()"))
        listener = (web / "js" / "preferences.js").read_text(encoding="utf-8")
        self.assertIn("if (event.persisted) reloadPage();", listener)


class LogTests(unittest.TestCase):
    setUp = test_server.TransactionApiTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown

    def test_query_string_is_not_logged(self) -> None:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request("GET", "/api/settings?maas=98765")
            connection.getresponse().read()
            connection.close()
        self.assertIn("/api/settings", out.getvalue())
        self.assertNotIn("98765", out.getvalue())


if __name__ == "__main__":
    unittest.main()
