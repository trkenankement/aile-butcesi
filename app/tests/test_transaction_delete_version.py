"""Transaction DELETE uses the same version guard as transaction edit."""
import unittest

import test_server


class TransactionDeleteVersionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_server.TransactionApiTests("test_create_list_and_delete_transaction")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.request = self.fixture.json_request
        self.raw = self.fixture.raw

    def test_stale_delete_preserves_latest_edit_and_current_version_can_undo(self):
        data = self.fixture.valid_transaction(title="Stale delete regression", amount_minor=1000)
        status, created = self.request("POST", "/api/transactions", data)
        self.assertEqual(status, 201)
        path = f"/api/transactions/{created['id']}"
        rows = lambda: self.request("GET", "/api/transactions")[1]
        old = rows()[0]
        self.assertEqual(self.request("PUT", path, {**data, "amount_minor": 1500, "version": old["version"]})[0], 200)
        current = rows()[0]
        self.assertEqual(current["amount_minor"], 1500)
        self.assertGreater(current["version"], old["version"])
        status, response = self.request("DELETE", path, {"version": old["version"]})
        self.assertEqual(status, 409, response)
        self.assertIn("değiştirilmiş", response["error"])
        self.assertEqual(rows(), [current])
        for invalid in (None, True, False, "2", 2.0, 0, -1):
            with self.subTest(version=invalid):
                self.assertEqual(self.request("DELETE", path, {"version": invalid})[0], 400)
                self.assertEqual(rows(), [current])
        for body in (b"null", b"[]", b"{", b'{"bad":1}'):
            with self.subTest(body=body):
                self.assertEqual(self.raw("DELETE", path, body, "application/json")[0], 400)
                self.assertEqual(rows(), [current])
        status, deleted = self.request("DELETE", path, {"version": current["version"]})
        self.assertEqual(status, 200)
        self.assertEqual(rows(), [])
        self.assertEqual(self.request("POST", "/api/transactions/undo", {"undo": deleted["undo"]})[0], 200)
        restored = rows()[0]
        self.assertEqual((restored["id"], restored["amount_minor"], restored["title"]),
                         (current["id"], current["amount_minor"], current["title"]))

    def test_legacy_bodyless_and_empty_object_delete_supported(self):
        for body in (None, {}):
            with self.subTest(body=body):
                code, created = self.request("POST", "/api/transactions", self.fixture.valid_transaction())
                self.assertEqual(code, 201)
                self.assertEqual(self.request("DELETE", f"/api/transactions/{created['id']}", body)[0], 200)
                self.assertEqual(self.request("GET", "/api/transactions")[1], [])

    def test_group_delete_checks_edited_group_version(self):
        cat = [c["id"] for c in self.request("GET", "/api/settings")[1]["categories"] if c["behavior"] == "expense"]
        card = self.request("POST", "/api/accounts", {"name": "QA Card", "kind": "kredi_karti", "credit_limit_minor": 1000000})[1]["id"]
        base = self.fixture.valid_transaction(account_id=card, amount_minor=1000)
        base.pop("account_name")
        for group in ("split", "installment"):
            with self.subTest(group=group):
                if group == "split":
                    new = {**base, "splits": [{"category_id": cat[0], "amount_minor": 600},
                                              {"category_id": cat[1], "amount_minor": 400}]}
                    revised = {**new, "amount_minor": 1500, "splits": [{"category_id": cat[0], "amount_minor": 900},
                                                                     {"category_id": cat[1], "amount_minor": 600}]}
                else:
                    new = {**base, "installments": 2}
                    revised = {**new, "amount_minor": 1500}
                status, created = self.request("POST", "/api/transactions", new)
                self.assertEqual(status, 201, created)
                rows = lambda: sorted(self.request("GET", "/api/transactions")[1], key=lambda r: r["id"])
                old = rows()
                self.assertEqual(len(old), 2)
                self.assertEqual(self.request("PUT", f"/api/transactions/{old[0]['id']}", {**revised, "version": old[0]["version"]})[0], 200)
                edited = rows()
                self.assertTrue(all(x["version"] > old[0]["version"] for x in edited))
                path = f"/api/transactions/{edited[1]['id']}"
                self.assertEqual(self.request("DELETE", path, {"version": old[1]["version"]})[0], 409)
                self.assertEqual(rows(), edited)
                code, deleted = self.request("DELETE", path, {"version": edited[1]["version"]})
                self.assertEqual(code, 200)
                self.assertEqual(sorted(deleted["deleted_ids"]), [x["id"] for x in edited])
                self.assertEqual(rows(), [])
