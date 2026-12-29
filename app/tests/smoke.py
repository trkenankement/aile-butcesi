"""Çalışan bir kuruluma dışarıdan deneme: Windows paketi, Docker ve Home Assistant imajı aynı adımlardan geçer.

    python app/tests/smoke.py http://adres:port          boş kurulumda yönetici, hesap ve harcama ekler, şifrelemeyi açar
    python app/tests/smoke.py http://adres:port --oku    yeniden başlatmadan sonra kayıt duruyor mu
    python app/tests/smoke.py http://adres:port --yedekte    Home Assistant yedeği sürerken okunuyor, yazma bekliyor mu
    python app/tests/smoke.py http://adres:port --reddedilmeli   bu adresten bağlantı kabul edilmemeli

Kayıt eklediği için yalnız boş bir deneme kurulumunda çalışır; yöneticisi olan bir kurulumda durur."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "src" / "server" / "config.py"
VERSION = re.search(r'^APP_VERSION = "([^"]+)"', CONFIG.read_text(encoding="utf-8"), re.MULTILINE).group(1)
NAME, PASSWORD = "Deneme", "duman-testi-1"
TITLE = "Duman testi: ğüşıöç İĞÜŞÖÇ"

# İstekler doğrudan sunucuya gider; ortamdaki vekil ayarı kullanılmaz.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(base: str, method: str, path: str, payload: object | None = None, cookie: str | None = None):
    headers = {"Cookie": cookie} if cookie else {}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif method == "POST":
        data = b""
    request = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(request, timeout=20) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as error:
        return error.code, error.read(), error.headers


def check(condition: object, message: str) -> None:
    if not condition:
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::error title=Deneme başarısız::{message}")
        raise SystemExit(f"BAŞARISIZ: {message}")
    print("tamam:", message)


def wait_for(base: str) -> None:
    for _ in range(120):
        try:
            if call(base, "GET", "/api/session")[0] == 200:
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise SystemExit(f"BAŞARISIZ: {base} yanıt vermedi")


def check_pages(base: str) -> None:
    status, body, _ = call(base, "GET", "/")
    page = body.decode("utf-8")
    check(status == 200 and "Aile Bütçesi" in page, "ana sayfa açılıyor")
    files = [name for name in re.findall(r'(?:src|href)="([^"]+)"', page) if not name.startswith(("data:", "#", "http", "api/"))]
    missing = [name for name in files if call(base, "GET", "/" + name)[0] != 200]
    check(len(files) > 10 and not missing, f"sayfanın {len(files)} dosyası geliyor {missing or ''}")


def first_run(base: str) -> None:
    session = json.loads(call(base, "GET", "/api/session")[1])
    check(not session["has_admin"] and not session["members"], "kurulum boş (dolu kurulumda deneme yapılmaz)")
    status, body, headers = call(base, "POST", "/api/admin", {"name": NAME, "password": PASSWORD})
    check(status == 201, f"yönetici oluşturuldu ({status})")
    cookie = headers["Set-Cookie"].split(";")[0]
    check(call(base, "GET", "/api/settings")[0] == 401, "girişsiz veri verilmiyor")
    settings = json.loads(call(base, "GET", "/api/settings", cookie=cookie)[1])
    check(settings["app_version"] == VERSION, f"sürüm {VERSION} (kurulu: {settings['app_version']})")
    category = next(c for c in settings["categories"] if c["behavior"] == "expense" and c["active"])
    status, body, _ = call(base, "POST", "/api/accounts", {"name": "Duman hesabı", "kind": "banka"}, cookie)
    check(status == 201, f"hesap eklendi ({status})")
    status, body, _ = call(base, "POST", "/api/transactions", {
        "title": TITLE, "transaction_date": date.today().isoformat(), "amount_minor": 12345, "transaction_type": "expense",
        "member_id": json.loads(call(base, "GET", "/api/session", cookie=cookie)[1])["member_id"],
        "account_id": json.loads(body)["id"], "category_id": category["id"]}, cookie)
    check(status == 201, f"harcama eklendi ({status} {body.decode('utf-8')[:200]})")
    check(call(base, "POST", "/api/backups", cookie=cookie)[0] == 201, "elle yedek alınıyor")
    status, body, _ = call(base, "GET", "/api/export", cookie=cookie)
    check(status == 200 and TITLE in body.decode("utf-8"), "dışa aktarma kaydı içeriyor")
    check(call(base, "GET", f"/api/reports/{date.today().year}", cookie=cookie)[0] == 200, "yıl raporu hazırlanıyor")
    status, body, _ = call(base, "POST", "/api/encryption", {"password": PASSWORD}, cookie)
    check(status == 200, f"kurtarma anahtarı verildi ({status} {'' if status == 200 else body.decode('utf-8')[:200]})")
    last = json.loads(body)["recovery_key"][-4:]
    status, body, _ = call(base, "POST", "/api/encryption/confirm", {"last": last, "understood": True}, cookie)
    result = json.loads(body)
    check(status == 200 and result["on"] and not result["failed_backups"] and not result["plain_backups"], f"kayıtlar ve yedekler şifrelendi ({status})")
    check(TITLE in call(base, "GET", "/api/transactions", cookie=cookie)[1].decode("utf-8"), "şifreli kayıtlar okunuyor")
    check(call(base, "POST", "/api/backups", cookie=cookie)[0] == 201, "şifreli yedek alınıyor")


def unlock(base: str) -> None:
    check(json.loads(call(base, "GET", "/api/session")[1]).get("sealed"), "yeniden başlayınca kayıtlar kilitli")
    check(call(base, "GET", "/api/transactions")[0] == 401, "kilitliyken veri verilmiyor")
    check(call(base, "POST", "/api/unlock", {"secret": PASSWORD})[0] == 200, "yönetici şifresi kilidi açıyor")


def read_back(base: str) -> None:
    session = json.loads(call(base, "GET", "/api/session")[1])
    member = next((m for m in session["members"] if m["name"] == NAME), None)
    check(member, "yönetici üye duruyor")
    status, _, headers = call(base, "POST", "/api/session", {"member_id": member["id"], "pin": PASSWORD})
    check(status == 200, "aynı şifreyle giriliyor")
    rows = json.loads(call(base, "GET", "/api/transactions", cookie=headers["Set-Cookie"].split(";")[0])[1])
    check(any(row["title"] == TITLE and row["amount_minor"] == 12345 for row in rows), "harcama yerinde, Türkçe harfler bozulmamış")


def during_backup(base: str) -> None:
    session = json.loads(call(base, "GET", "/api/session")[1])
    member = next((m for m in session["members"] if m["name"] == NAME), None)
    check(member and not session.get("sealed"), "yedek sürerken şifreli kayıtlar açık ve okunuyor")
    status = call(base, "POST", "/api/session", {"member_id": member["id"], "pin": PASSWORD})[0]
    check(status == 503, f"yedek sürerken yazma bekletiliyor ({status})")


def main(arguments: list[str]) -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    base = arguments[0].rstrip("/")
    if "--reddedilmeli" in arguments:
        check(call(base, "GET", "/")[0] == 403, "bu adresten gelen bağlantı reddediliyor")
        return
    wait_for(base)
    check_pages(base)
    if "--yedekte" in arguments:
        during_backup(base)
        return
    if "--oku" in arguments and "--acik" not in arguments:  # --acik: aynı çalışma ikinci bir adresten okunuyor
        unlock(base)
    (read_back if "--oku" in arguments else first_run)(base)
    print("Bütün adımlar geçti.")


if __name__ == "__main__":
    main(sys.argv[1:])
