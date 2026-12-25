"""Kayıt dosyası açılamadığında gösterilen sayfa ve yedekten dönüş.

Sunucu kapanmaz: hangi sorunun olduğunu ve eldeki yedekleri gösterir. Açılamayan dosya silinmez, yanına
"acilamayan-..." adıyla konur. Dönülen yedekteki üye girişleri geçerlidir; bu sayfa hiçbir kaydı göstermez."""

from __future__ import annotations

import html
import os
import sys
from datetime import datetime

import access
import config
import db
import vault
from access import ApiError

problem: str | None = None
offer_backups = False
restart = None  # sunucu, açılış adımlarını buraya yazar

NOT_FOUND = "Kayıt dosyası bulunamadı, ama yedekleriniz duruyor."
BROKEN = "Kayıt dosyası açılamıyor; dosya bozulmuş görünüyor."
NO_KEYS = "Kayıt dosyası şifreli ya da bozuk ve anahtar dosyası (sifre-anahtarlari.json) yerinde değil."
BLOCKED = "Kayıt dosyası açılamadı. Diskte yer kalmamış ya da veri klasörüne yazılamıyor olabilir."
KINDS = {"elle": "elle alınan", "gunluk": "günlük", "geri-yukleme-oncesi": "geri yüklemeden önce"}


def report(message: str, offer: bool) -> None:
    global problem, offer_backups
    problem, offer_backups = message, offer
    print(message, file=sys.stderr)


def open_records(steps) -> None:
    """Açılış adımlarını çalıştırır; kayıtlar açılamazsa nedenini saklar."""
    global problem
    problem = None
    path = config.DATABASE_PATH
    try:
        if (not path.exists() or path.stat().st_size == 0) and db.backup_files():
            report(NOT_FOUND, True)
        elif vault.encrypted() and not vault.key_file().exists():
            report(NO_KEYS, True)
        else:
            steps()
    except ApiError as error:
        report(str(error), "Anahtar bilgisi" in str(error))
    except (vault.OperationalError, OSError) as error:
        report(f"{BLOCKED} ({type(error).__name__})", False)
    except vault.IntegrityError as error:
        report(f"Güncelleme tamamlanamadı; kayıtlarınız değişmedi. ({type(error).__name__})", False)
    except vault.DatabaseError:
        report(BROKEN, True)


def return_to(name: str) -> None:
    """Seçilen yedeği kayıt dosyası yapar ve uygulamayı yeniden açar."""
    if problem is None or not offer_backups:
        raise ApiError(409, "Kayıtlar açık; yedekten dönmek için Ayarlar'ı kullanın")
    source = next((path for path in db.backup_files() if path.name == name), None)
    if source is None:
        raise ApiError(404, "Yedek bulunamadı")
    body, keys = source.read_bytes(), None
    if body.startswith(vault.BACKUP_HEADER):
        if vault.sqlcipher is None:
            raise ApiError(409, vault.UNAVAILABLE)
        keys, body = vault.unpack_backup(body)
    temporary = config.DATA_DIR / "aile-butcesi.donusum.tmp"
    try:
        vault.write_file(temporary, body, private=True)
        if keys is None:
            copy = vault.connect(temporary)
            try:
                sound = db.healthy(copy)
            finally:
                copy.close()
            if not sound:
                raise ApiError(409, "Bu yedek de bozuk; başka bir yedek seçin")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        if config.DATABASE_PATH.exists():
            os.replace(config.DATABASE_PATH, config.DATA_DIR / f"acilamayan-{stamp}.sqlite3")
        if keys is not None:
            if vault.key_file().exists():
                os.replace(vault.key_file(), config.DATA_DIR / f"acilamayan-{stamp}-anahtarlar.json")
            vault.write_keys(keys)
        os.replace(temporary, config.DATABASE_PATH)
    finally:
        temporary.unlink(missing_ok=True)
    vault.set_key(None)
    access.SESSIONS.clear()
    restart()


def page(error: str = "") -> bytes:
    choices = ""
    if offer_backups:
        rows = []
        for path in db.backup_files()[:30]:
            day, clock, reason = path.stem[13:21], path.stem[22:28], path.stem[29:]
            kind = next((label for key, label in KINDS.items() if reason.endswith(key)), "güncellemeden önce")
            label = f"{day[6:]}.{day[4:6]}.{day[:4]} {clock[:2]}:{clock[2:4]}, {kind}{', şifreli' if path.suffix == vault.BACKUP_SUFFIX else ''}"
            rows.append(f'<li>{html.escape(label)} <button name="yedek" value="{html.escape(path.name)}">Bu yedeğe dön</button></li>')
        choices = ("<h2>Yedekler</h2><p>Seçtiğiniz yedekten sonra girilen kayıtlar bu yedekte yoktur. Açılamayan dosya silinmez, veri klasöründe saklanır.</p>"
                   f'<form method="post" action="yedekten-don"><ul>{"".join(rows)}</ul></form>'
                   "<p>Sıfırdan başlamak istiyorsanız veri klasöründeki dosyaları ve <b>yedekler</b> klasörünü başka bir yere taşıyıp uygulamayı yeniden başlatın.</p>"
                   if rows else "<p>Bu cihazda yedek bulunamadı. Başka bir yerde sakladığınız bir yedek varsa onu veri klasöründeki <b>yedekler</b> klasörüne koyup bu sayfayı yenileyin.</p>")
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Aile Bütçesi: kayıtlar açılamadı</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:42rem;margin:2rem auto;padding:0 1rem;color:#1f2937;background:#fff}}h1{{font-size:1.4rem}}h2{{font-size:1.1rem}}
ul{{list-style:none;padding:0}}li{{display:flex;flex-wrap:wrap;gap:.5rem;justify-content:space-between;align-items:center;padding:.5rem 0;border-top:1px solid #d1d5db}}
button{{font:inherit;padding:.5rem .9rem;border:1px solid #6b7280;border-radius:4px;background:#fff;cursor:pointer}}.hata{{color:#b42318}}</style></head>
<body><h1>Kayıtlar açılamadı</h1><p>{html.escape(problem or "")}</p>{f'<p class="hata" role="alert">{html.escape(error)}</p>' if error else ""}{choices}</body></html>""".encode("utf-8")
