"""Testleri sınar: kodun geçici bir kopyasına tek tek hata koyar, test_rules.py'nin yakalayıp yakalamadığını yazar.
Depodaki dosyalar değişmez. Para hesabı değişince buraya o hesabı bozan bir satır ekleyin."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

APP = Path(__file__).resolve().parents[3] / "app"
# (dosya, doğru kod, bozuk kod). İlki bozulmamış kopyadır: o da düşüyorsa sonuçların hiçbiri geçerli değildir.
CHANGES = [
    ("plan.py", "from __future__", "from __future__"),
    ("balances.py", ">= :start AND", "> :start AND"),
    ("balances.py", "AND target_account_id = :id THEN amount_minor", "AND target_account_id = :id THEN 0"),
    ("balances.py", "max(0, -account_balance(connection, card, previous.isoformat()) - credited(previous))", "-account_balance(connection, card, previous.isoformat())"),
    ("balances.py", "paid = min(paid, statement)", "paid = paid"),
    ("balances.py", "running[key] += rows.get(month, 0)", "running[key] += 0"),
    ("balances.py", "- moved.get(month, 0) + invested", "- moved.get(month, 0)"),
    ("ledger.py", "if refunded + amount > cap:", "if refunded > cap:"),
    ("ledger.py", "total - each * (count - 1) if index == 0 else each", "each"),
    ("ledger.py", "if new_amount < refunded:", "if False:"),
    ("ledger.py", "if new_date is not None and new_date > earliest:", "if False:"),
    ("ledger.py", "for row in group[count:]:", "for row in []:"),
    ("ledger.py", "split_group = ids[0] if len(ids) > 1 else None", "split_group = ids[0]"),
    ("ledger.py", '"amount_minor": -amount if refund else amount', '"amount_minor": amount'),
    ("plan.py", "shares = [total * rate // 10000 for rate in rates]", "shares = [total * rate // 10000 + 1 for rate in rates]"),
    ("plan.py", "(len(present) - len(own)))", "len(present) + 1)"),
    ("plan.py", "amount_minor * (1 - outside_budget)", "amount_minor"),
    ("plan.py", "salary = any(amount > 0", "salary = all(amount > 0"),
    ("investments.py", "cost -= removed", "cost -= 0"),
    ("investments.py", 'return -(gross + trade["fee_minor"])', "return -gross"),
    ("investments.py", "if held < 0:", "if False:"),
    ("undo.py", 'for refund, original, version in kept["refunds"]:', "for refund, original, version in []:"),
    ("undo.py", "and not fits(connection, row)", "and False"),
    ("backup.py", "rows = tables.get(table, [])", "rows = tables.get(table, [])[:60]"),
    ("writes.py", 'DELETE FROM transactions WHERE installment_group = ?", (current["installment_group"],)', 'DELETE FROM transactions WHERE id = ?", (item_id,)'),
    ("writes.py", '"amount_minor": amount, "transaction_type": "transfer"', '"amount_minor": amount + 1, "transaction_type": "transfer"'),
    ("networth.py", "if month <= day[:7])", "if month < day[:7])"),
    ("networth.py", 'account["opening_balance_minor"] + moved', "moved"),
]


def attempt(change: tuple[str, str, str]) -> str:
    name, right, wrong = change
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "app"
        shutil.copytree(APP, copy, ignore=shutil.ignore_patterns("__pycache__"))
        path = copy / "src" / "server" / name
        text = path.read_bytes().decode("utf-8")
        if right not in text:
            return "satır bulunamadı"
        path.write_bytes(text.replace(right, wrong, 1).encode("utf-8"))
        run = subprocess.run([sys.executable, str(copy / "tests" / "test_rules.py")], capture_output=True, timeout=300)
        return "yakalandı" if run.returncode else "KAÇTI"


def main() -> int:
    with ThreadPoolExecutor(4) as pool:
        control, *results = pool.map(attempt, CHANGES)
    if control != "KAÇTI":
        print("Bozulmamış kopyada test düşüyor; önce testleri düzeltin.")
        return 2
    missed = [(result, change) for result, change in zip(results, CHANGES[1:]) if result != "yakalandı"]
    for result, (name, right, _) in missed:
        print(f"{result}: {name}: {right}")
    print(f"{len(results)} hatanın {len(results) - len(missed)} tanesi yakalandı.")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
