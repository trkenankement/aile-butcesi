"""Kayıt dosyası açılamadığında gösterilen sayfa ve yedekten dönüş.

Sunucu kapanmaz: hangi sorunun olduğunu ve eldeki yedekleri gösterir. Açılamayan dosya silinmez, yanına
"acilamayan-..." adıyla konur. Dönülen yedekteki üye girişleri geçerlidir; bu sayfa hiçbir kaydı göstermez."""

from __future__ import annotations

import hmac
import html
import os
import secrets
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
code = ""  # ağa açık serviste ve Home Assistant'ta yedeğe dönmek için sunucu günlüğüne yazılan tek kullanımlık kod

NOT_FOUND = "Kayıt dosyası bulunamadı, ama yedekleriniz duruyor."
BROKEN = "Kayıt dosyası açılamıyor; dosya bozulmuş görünüyor."
NO_KEYS = "Kayıt dosyası şifreli ya da bozuk ve anahtar dosyası (sifre-anahtarlari.json) yerinde değil."
BLOCKED = ("Kayıt dosyası açılamadı. Diskte yer kalmamış ya da veri klasörüne yazılamıyor olabilir. "
           "Sorunu giderip uygulamayı yeniden başlatın.")
KINDS = {"elle": "elle alınan", "gunluk": "günlük", "geri-yukleme-oncesi": "geri yüklemeden önce"}


def report(message: str, offer: bool) -> None:
    global problem, offer_backups, code
    problem, offer_backups = message, offer
    print(message, file=sys.stderr)
    # Sayfa girişsiz açılır; evdeki herhangi bir cihaz ya da Home Assistant kullanıcısı kayıtları geri sarmasın.
    code = secrets.token_hex(4) if offer and (config.network_access() or config.INGRESS_PROXY) else ""
    if code:
        print(f"Yedeğe dönmek için kurtarma kodu / recovery code: {code}", file=sys.stderr, flush=True)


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
            if vault.encrypted():
                vault.read_keys()  # bozuk anahtar dosyasında da yedekler sunulur
            steps()
    except ApiError as error:
        report(str(error), "Anahtar bilgisi" in str(error))
    except (*vault.OperationalError, OSError) as error:
        report(f"{BLOCKED} ({type(error).__name__})", False)
    except vault.IntegrityError as error:
        report(f"Güncelleme tamamlanamadı; kayıtlarınız değişmedi. ({type(error).__name__})", False)
    except vault.DatabaseError:
        report(BROKEN, True)


def consent_reset_marker():
    """Crash-safe local interlock: recovered backups must never re-arm consent."""
    return config.DATA_DIR / "otomatik-faiz-onayi-sifirla"


def auto_disarm_pending() -> bool:
    return consent_reset_marker().exists()


def disarm_restored_interest() -> None:
    if not auto_disarm_pending():
        return
    # Called after migrations and (for encrypted data) while the vault is not ready.
    with db.using(config.DATABASE_PATH), db.database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("DELETE FROM interest_auto_rules")
        db.renew_records_id(connection)
    # Only remove after committed disarm; crash before removal replays a safe DELETE.
    consent_reset_marker().unlink(missing_ok=True)


def return_to(name: str, given: str = "") -> None:
    """Seçilen yedeği kayıt dosyası yapar ve uygulamayı yeniden açar."""
    if problem is None or not offer_backups:
        raise ApiError(409, "Kayıtlar açık; yedekten dönmek için Ayarlar'ı kullanın")
    if code and not hmac.compare_digest(given.strip().lower().encode(), code.encode()):
        raise ApiError(403, "Kurtarma kodu yanlış. Kod, sunucunun günlüğünde yazar")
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
        # Lock automatic postings before the recovered file can become live.
        vault.write_file(consent_reset_marker(), b"1", private=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        if config.DATABASE_PATH.exists():
            os.replace(config.DATABASE_PATH, config.DATA_DIR / f"acilamayan-{stamp}.sqlite3")
        # Yarım kalan yazmanın günlüğü eski dosyaya aittir; kalırsa dönülen yedeğin üstüne uygulanıp onu bozar.
        for tail in ("-journal", "-wal", "-shm"):
            leftover = config.DATABASE_PATH.with_name(config.DATABASE_PATH.name + tail)
            if leftover.exists():
                os.replace(leftover, config.DATA_DIR / f"acilamayan-{stamp}.sqlite3{tail}")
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


ENGLISH = {
    NOT_FOUND: "The data file is missing, but your backups are still here.",
    BROKEN: "The data file cannot be opened; it appears to be damaged.",
    NO_KEYS: "The data file is encrypted or damaged, and the key file (sifre-anahtarlari.json) is missing.",
    BLOCKED: "The data file could not be opened. The disk may be full or the data folder may be read only. Fix that and restart the app.",
    "Kurtarma kodu yanlış. Kod, sunucunun günlüğünde yazar": "Wrong recovery code. The code is written in the server log",
    "Kayıtlar açık; yedekten dönmek için Ayarlar'ı kullanın": "Your records are open; use Settings to restore a backup",
    "Yedek bulunamadı": "Backup not found",
    "Bu yedek de bozuk; başka bir yedek seçin": "This backup is damaged too; choose another one",
}


def english_text(message: str) -> str:
    for turkish, english in ENGLISH.items():
        if message.startswith(turkish):
            return english + message[len(turkish):]
    return message


def page(error: str = "", english: bool = False) -> bytes:
    choices = ""
    if offer_backups:
        rows = []
        for path in db.backup_files()[:30]:
            day, clock, reason = path.stem[13:21], path.stem[22:28], path.stem[29:]
            kind = next((label for key, label in KINDS.items() if reason.endswith(key)), "güncellemeden önce")
            locked = path.suffix == vault.BACKUP_SUFFIX
            if english:
                kind = {"elle alınan": "manual", "günlük": "daily", "geri yüklemeden önce": "before a restore"}.get(kind, "before an update")
            label = f"{day[6:]}.{day[4:6]}.{day[:4]} {clock[:2]}:{clock[2:4]}, {kind}{(', encrypted' if english else ', şifreli') if locked else ''}"
            button = "Restore this backup" if english else "Bu yedeğe dön"
            rows.append(f'<li>{html.escape(label)} <button name="yedek" value="{html.escape(path.name)}">{button}</button></li>')
        label = "Recovery code (in the server log; the Log tab of the add-on in Home Assistant, gunluk.log on Windows)" if english \
            else "Kurtarma kodu (sunucu günlüğünde; Home Assistant'ta eklentinin Günlük sekmesinde, Windows'ta gunluk.log dosyasında)"
        field = f'<p><label>{label} <input name="kod" autocomplete="off" required></label></p>' if code else ""
        head, note, fresh, none = (
            ("Backups", "Entries made after the backup you choose are not in it. The unreadable file is not deleted; it stays in the data folder.",
             "To start over, move the files in the data folder and the <b>yedekler</b> folder elsewhere, then restart the app.",
             "No backup was found on this device. If you keep one elsewhere, put it in the <b>yedekler</b> folder inside the data folder and reload this page.")
            if english else
            ("Yedekler", "Seçtiğiniz yedekten sonra girilen kayıtlar bu yedekte yoktur. Açılamayan dosya silinmez, veri klasöründe saklanır.",
             "Sıfırdan başlamak istiyorsanız veri klasöründeki dosyaları ve <b>yedekler</b> klasörünü başka bir yere taşıyıp uygulamayı yeniden başlatın.",
             "Bu cihazda yedek bulunamadı. Başka bir yerde sakladığınız bir yedek varsa onu veri klasöründeki <b>yedekler</b> klasörüne koyup bu sayfayı yenileyin."))
        choices = (f'<h2>{head}</h2><p>{note}</p><form method="post" action="yedekten-don">{field}<ul>{"".join(rows)}</ul></form><p>{fresh}</p>'
                   if rows else f"<p>{none}</p>")
    title = "Your records could not be opened" if english else "Kayıtlar açılamadı"
    text, error = (english_text(problem or ""), english_text(error)) if english else (problem or "", error)
    return f"""<!DOCTYPE html>
<html lang="{'en' if english else 'tr'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Aile Bütçesi: {title}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:42rem;margin:2rem auto;padding:0 1rem;color:#1f2937;background:#fff}}h1{{font-size:1.4rem}}h2{{font-size:1.1rem}}
ul{{list-style:none;padding:0}}li{{display:flex;flex-wrap:wrap;gap:.5rem;justify-content:space-between;align-items:center;padding:.5rem 0;border-top:1px solid #d1d5db}}
button{{font:inherit;padding:.5rem .9rem;border:1px solid #6b7280;border-radius:4px;background:#fff;cursor:pointer}}.hata{{color:#b42318}}</style></head>
<body><h1>{title}</h1><p>{html.escape(text)}</p>{f'<p class="hata" role="alert">{html.escape(error)}</p>' if error else ""}{choices}</body></html>""".encode("utf-8")
