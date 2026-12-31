"""Real Chromium stale recurring action regression.
Run: python -B app/tests/ekran/recurring_stale_snapshot_headless.py
The repository temporary server, separate tabs and synthetic tracked accounts only.
"""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect


def run() -> None:
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen(
            [sys.executable, "-B", str(Path(__file__).with_name("sunucu.py")), "ornek"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True,
        )
        try:
            ready = json.loads(server.stdout.readline())
            threading.Thread(target=lambda: server.stdout.read(), daemon=True).start()
            origin = f"http://127.0.0.1:{ready['port']}"
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                ctx = browser.new_context(locale="tr-TR", service_workers="block", viewport={"width":1600,"height":1000})
                ctx.route("**/*", lambda route: route.continue_()
                          if route.request.url.startswith(origin + "/") else route.abort())
                a = ctx.new_page()
                a.goto(origin)
                a.locator("#login-members button").filter(has_text=ready["members"][0]).click()
                a.locator("#login-pin").fill("123456")
                a.locator("#login-form button[type=submit]").click()
                expect(a.locator("#profile-name")).to_have_text(ready["members"][0], timeout=30000)
                def settings():
                    return ctx.request.get(origin + "/api/settings").json()
                data = settings()
                member = next(m for m in data["members"] if m["name"] == ready["members"][0])
                category = next(c for c in data["categories"] if c["behavior"] == "expense")
                today = data.get("today") or date.today().isoformat()
                accounts = []
                for name in ("QA recurring B1", "QA recurring B2"):
                    response = ctx.request.post(origin + "/api/accounts", data={
                        "name": name, "kind": "banka", "track_balance": True,
                        "opening_balance_minor": 5000, "opening_date": today,
                    })
                    assert response.status == 201, response.text()
                    accounts.append(response.json()["id"])
                b1, b2 = accounts
                title = "QA recurring stale version"
                response = ctx.request.post(origin + "/api/recurring", data={
                    "title": title, "transaction_type": "expense", "amount_minor": 1000,
                    "member_id": member["id"], "account_id": b1, "category_id": category["id"],
                    "frequency": "monthly", "next_date": today,
                })
                assert response.status == 201, response.text()
                rid = response.json()["id"]
                def rule():
                    return next(r for r in settings()["recurring"] if r["id"] == rid)
                def balances():
                    return {a["id"]: a["balance_minor"] for a in settings()["accounts"] if a["id"] in accounts}
                def transactions():
                    return ctx.request.get(origin + "/api/transactions").json()
                b = ctx.new_page()
                b.goto(origin)
                expect(b.locator("#profile-name")).to_have_text(ready["members"][0], timeout=30000)
                b.wait_for_load_state("networkidle")
                due = b.locator("#due-list")
                save = due.get_by_role("button", name=title+" işlemini kaydet")
                expect(save).to_be_visible()
                old = rule()
                old_amount = due.get_by_role("textbox", name=re.compile(title)).input_value()
                assert old["amount_minor"] == 1000 and old["account_id"] == b1
                # Separate actor edits while B keeps the old rendered occurrence.
                response = ctx.request.put(origin + f"/api/recurring/{rid}", data={
                    "account_id": b2, "amount_minor": 1500, "version": old["version"],
                })
                assert response.status == 200, response.text()
                current = rule()
                assert current["version"] != old["version"] and current["next_date"] == old["next_date"]
                before, count = balances(), len(transactions())
                with b.expect_response(lambda r:r.url.endswith(f"/api/recurring/{rid}/post") and r.request.method == "POST") as rb:
                    save.click()
                response = rb.value
                assert response.status == 409, (response.status, response.request.post_data_json, response.json())
                assert response.request.post_data_json["version"] == old["version"]
                assert balances() == before and len(transactions()) == count and rule() == current
                # The conflict refreshes current data: correct amount and exact version on retry.
                field = due.get_by_role("textbox", name=re.compile(title))
                expect(field).not_to_have_value(old_amount)
                expect(save).to_be_visible()
                field.fill("17,00")
                with b.expect_response(lambda r:r.url.endswith(f"/api/recurring/{rid}/post") and r.request.method == "POST") as rb2:
                    save.click()
                posted = rb2.value
                assert posted.status == 201, posted.text()
                assert posted.request.post_data_json["version"] == current["version"]
                row = next(t for t in transactions() if t["id"] == posted.json()["transaction_id"])
                assert (row["account_id"], row["amount_minor"]) == (b2, 1700)
                assert balances() == {b1: before[b1], b2: before[b2] - 1700}
                assert len(transactions()) == count+1
                assert rule()["next_date"] != old["next_date"]
                # Exact same snapshot replay does not post the next occurrence.
                replay = ctx.request.post(origin + f"/api/recurring/{rid}/post", data=posted.request.post_data_json)
                assert replay.status == 409 and len(transactions()) == count+1
                print("PASS stale recurring future action rejected, UI refreshed, current override posted once to correct account")
                ctx.close()
                browser.close()
        finally:
            server.stdin.close()
            server.wait(timeout=15)


if __name__ == "__main__":
    run()
