"""Manual goal balance must remain nonnegative on both sides of an entry move."""
from contextlib import closing
import copy
import json
from pathlib import Path
import sqlite3

import test_review
import test_server
from test_server import db


class GoalEntryIntegrityTests(test_review.ReviewCase):
    raw = test_server.TransactionApiTests.raw

    def goal(self, name):
        return self.add("goals", {"name": name, "member_id": 1, "target_minor": 100000})["id"]

    def entry(self, goal, amount, note="test"):
        return self.add("goal_entries", {"goal_id": goal, "entry_date": "2026-01-01",
                                        "amount_minor": amount, "note": note})["id"]

    def pair(self):
        source, target = self.goal("Kaynak hedef"), self.goal("Hedef hedef")
        contribution = self.entry(source, 10000, "Önceki katkı")
        withdrawal = self.entry(source, -8000, "Önceki çekim")
        self.entry(target, 500)
        return source, target, contribution, withdrawal

    def amounts(self, ids):
        with db.database() as c:
            return [c.execute("SELECT COALESCE(SUM(amount_minor),0) FROM goal_entries WHERE goal_id=?",
                              (goal,)).fetchone()[0] for goal in ids]

    def stored(self):
        with db.database() as c:
            return [tuple(row) for row in c.execute("SELECT * FROM goal_entries ORDER BY id")]

    def test_move_cannot_overdraw_source(self):
        source, target, contribution, _ = self.pair()
        before = self.stored()
        # Same-goal edit and deletion already reject the same loss of backing funds.
        self.assertEqual(self.json_request("DELETE", f"/api/goal_entries/{contribution}")[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/goal_entries/{contribution}", {"amount_minor": 5000})[0], 400)
        status, data = self.json_request("PUT", f"/api/goal_entries/{contribution}", {"goal_id": target})
        self.assertEqual(status, 409, data)
        self.assertEqual(self.amounts((source, target)), [2000, 500])
        self.assertEqual(self.stored(), before)
        goals = {g["id"]: g["saved_minor"] for g in self.settings()["goals"]}
        self.assertEqual((goals[source], goals[target]), (2000, 500))

    def test_valid_moves_allow_zero_and_legitimate_withdrawal(self):
        source, target = self.goal("Kaynak hedef"), self.goal("Hedef hedef")
        first = self.entry(source, 10000)
        second = self.entry(source, 8000)
        withdrawal = self.entry(source, -8000)
        self.entry(target, 500)
        # Source is exactly zero after moving the first contribution.
        self.change(f"goal_entries/{first}", {"goal_id": target})
        self.assertEqual(self.amounts((source, target)), [0, 10500])
        # A legitimate negative entry may move when both balances remain nonnegative.
        self.change(f"goal_entries/{withdrawal}", {"goal_id": target})
        self.assertEqual(self.amounts((source, target)), [8000, 2500])
        self.assertEqual(self.stored()[1][0], second)
        # Moving another negative entry to an insufficient goal still rejects.
        third = self.goal("Küçük hedef")
        self.entry(third, 100)
        before = self.stored()
        self.assertEqual(self.json_request("PUT", f"/api/goal_entries/{withdrawal}", {"goal_id": third})[0], 400)
        self.assertEqual(self.stored(), before)

    def test_legacy_negative_goal_not_silently_altered_and_can_be_repaired(self):
        source, target, contribution, withdrawal = self.pair()
        # Simulate a legacy database produced by the previous bug, not user data.
        with db.database() as c:
            c.execute("UPDATE goal_entries SET goal_id=? WHERE id=?", (target, contribution))
        before = self.stored()
        self.assertEqual(self.amounts((source, target)), [-8000, 10500])
        self.assertEqual(self.stored(), before)
        self.entry(source, 8000, "Düzeltme")
        self.assertEqual(self.amounts((source, target)), [0, 10500])
        # Existing withdrawal and moved contribution remain unmodified.
        self.assertEqual(self.stored()[:len(before)], before)
        self.assertTrue(any(row[0] == withdrawal and row[3] == -8000 for row in self.stored()))

    def test_invalid_legacy_backup_rejected_without_touching_current(self):
        test_server.seed_fixture()
        source, target, contribution, _ = self.pair()
        original = json.loads(self.raw("GET", "/api/export")[1])
        tables = original["tables"]
        backups_before = db.backup_files()
        bad = copy.deepcopy(original)
        next(r for r in bad["tables"]["goal_entries"] if r["id"] == contribution)["goal_id"] = target
        sqlite_path = Path(self.temp_dir.name) / "negative-goal.sqlite3"
        with closing(sqlite3.connect(sqlite_path)) as work:
            with db.database() as conn:
                conn.backup(work)
            work.execute("UPDATE goal_entries SET goal_id=? WHERE id=?", (target, contribution))
            work.commit()
        for body, mime in ((json.dumps(bad).encode(), "application/json"),
                           (sqlite_path.read_bytes(), "application/vnd.sqlite3")):
            for endpoint in ("/api/restore?dry_run=1", "/api/restore"):
                with self.subTest(mime=mime, path=endpoint):
                    status, result, _ = self.raw("POST", endpoint, body, mime)
                    self.assertEqual(status, 400, result)
                    self.assertIn("eksi", json.loads(result)["error"])
                    self.assertEqual(json.loads(self.raw("GET", "/api/export")[1])["tables"], tables)
                    self.assertEqual(db.backup_files(), backups_before)
        # Valid data includes a negative withdrawal but the aggregate is positive.
        self.assertEqual(self.raw("POST", "/api/restore?dry_run=1", json.dumps(original).encode(), "application/json")[0], 200)
        self.assertEqual(self.raw("POST", "/api/restore", json.dumps(original).encode(), "application/json")[0], 200)
        self.assertEqual(json.loads(self.raw("GET", "/api/export")[1])["tables"], tables)
