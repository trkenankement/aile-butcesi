"""HTTP istekleri: adres çözümleme, oturum çerezi, yanıtlar."""

from __future__ import annotations

import gzip
import hashlib
import ipaddress
import json
import re
import socket
import sqlite3
import sys
import threading
import time
import traceback
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import access
import clock
import config
import demo_mode
import encryption
import once
import second_factor
import security_log
import recovery
import undo
import vault
from access import ApiError
from backup import export_data, restore_from, without_logins
from xlsx_export import MIME as XLSX_MIME, financial_workbook
from config import (ALLOWED_HOSTS, BACKUP_NAME, INGRESS_PATH_PATTERN, MAX_REQUEST_BYTES, MAX_RESTORE_BYTES, PORT,
    WEB_ROOT)
from db import backup_dir, backup_files, create_backup, database, delete_backup, delete_unreadable, demo_active, is_manual, records_id, size_of
from family import (approve_join_request, check_join_request, create_first_admin, create_join_request, load_settings, save_household,
    save_me, session_info)
from fields import MAX_DATE, MIN_DATE, TRANSACTION_QUERY, clean_name, require_object
from currency_ledger import METADATA, candidate_schema
from investments import portfolio, upsert_fx, upsert_price
from networth import net_worth
from market import check_price, fetch_inflation, fetch_prices, fetch_tcmb
from plan import reopen_year, report_csv, year_report, year_summary
from planning import add_year, change_group, remove_year, set_inflation
from writes import RESOURCES, apply_write, close_and_move, distribute

# Sayfa yalnız kendi dosyalarını çalıştırır; başka bir site onu çerçeve içine alamaz (Home Assistant aynı adrestedir).
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none';"
                               " base-uri 'none'; form-action 'self'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "no-referrer",
}

# Yalnız bu biçimdeki adlar diske sorulur: ".." yoktur, Windows'ta "\\sunucu\paylaşım" ya da "C:" ile başka yere gidilemez.
STATIC_PATH = re.compile(r"(?:/[A-Za-z0-9_-][A-Za-z0-9._-]*)+")

_static: dict[Path, tuple[int, str, bytes, bytes | None]] = {}


def static_file(path: Path) -> tuple[str, bytes, bytes | None]:
    """Arayüz dosyasının özeti, içeriği ve sıkıştırılmış hâli; dosya değişmedikçe bellekten verilir."""
    stamp = path.stat().st_mtime_ns
    kept = _static.get(path)
    if kept is None or kept[0] != stamp:
        body = path.read_bytes()
        packed = None if path.suffix in (".woff2", ".png") else gzip.compress(body, 6)
        kept = _static[path] = (stamp, f'"{hashlib.sha256(body).hexdigest()[:32]}"', body, packed)
    return kept[1:]


def is_ip_address(name: str) -> bool:
    try:
        ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        return False
    return True


PROXY_SECONDS = 10
_proxies: tuple[tuple[str, ...], float, frozenset[str]] = ((), 0.0, frozenset())
_proxy_lock = threading.Lock()


def from_trusted_proxy(address: str) -> bool:
    """Bağlantı, ayarda adı yazan ters vekilden mi geliyor? Kap yeniden başlayınca adresi değişebildiği için ad
    en çok 10 saniyede bir yeniden çözülür."""
    global _proxies
    names = config.TRUSTED_PROXIES
    if not names:
        return False
    with _proxy_lock:
        known, checked, addresses = _proxies
        now = time.monotonic()
        if known != names or (address not in addresses and now - checked > PROXY_SECONDS):
            found = set()
            for name in names:
                try:
                    found.update(entry[4][0] for entry in socket.getaddrinfo(name, None, type=socket.SOCK_STREAM))
                except OSError:
                    continue
            addresses = frozenset(found)
            _proxies = names, now, addresses
    return address in addresses


SIGN_IN = {"error": "Önce giriş yapın", "login": True}


OTHER_RECORDS = {"error": "Kayıtlar geri yüklendi ya da demo verisi açılıp silindi; sayfa yenileniyor. Bu işlem kaydedilmedi.", "records": True}


class OtherRecords(Exception):
    """İstek, sayfanın açıldığı kayıt dosyasından başkasına gidiyor; aynı numara orada başka bir kaydındır."""


class SignedOut(Exception):
    """İstek sürerken oturum kapandı. Bilerek ApiError değildir: yazma geri alınır ve yanıtı `guarded` verir."""


def guarded(handler):
    """Beklenmeyen girdi ya da hata bağlantıyı yanıtsız koparmasın. Yarım yazma database() bağlamında geri alınır.
    Günlüğe yalnız hatanın türü ve satırı yazılır; kayıt içeriği yazılmaz."""
    def wrapper(self) -> None:
        try:
            if (self.command, self.path) == ("GET", "/api/health"):
                if self.host_allowed():
                    self.send_json(200, {"ok": True})
                return
            if recovery.problem is not None:
                self.recovery_action()
                return
            if vault.locked() and self.locked_action():
                return
            handler(self)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            raise
        except SignedOut:
            self.close_connection = True
            self.send_json(401, SIGN_IN)
        except OtherRecords:
            self.close_connection = True
            self.send_json(409, OTHER_RECORDS)
        except Exception as error:
            last = traceback.extract_tb(error.__traceback__)[-1]
            print(f"Beklenmeyen hata: {self.command} {ascii(self.path.split('?')[0])[1:-1]}: "
                  f"{type(error).__name__} ({Path(last.filename).name}:{last.lineno})", file=sys.stderr)
            self.close_connection = True
            if isinstance(error, vault.OperationalError) and "locked" in str(error):
                self.send_json(503, {"error": "Uygulama meşgul; birkaç saniye sonra yeniden deneyin. Kayıt değişmedi."})
                return
            if isinstance(error, OSError) or (isinstance(error, vault.OperationalError) and re.search("full|readonly|unable to open|disk", str(error))):
                self.send_json(507, {"error": "Kayıt yazılamadı: diskte yer kalmamış ya da kayıt klasörüne yazılamıyor. Önceki kayıtlar duruyor."})
                return
            wrong_shape = isinstance(error, (TypeError, OverflowError)) \
                or (isinstance(error, vault.BindingError) and "binding parameter" in str(error))
            self.send_json(400 if wrong_shape else 500,
                           {"error": "İstek beklenen biçimde değil" if wrong_shape else "İstek işlenemedi; kayıt değişmedi"})
        finally:
            security_log.flush()
    return wrapper


class RequestHandler(BaseHTTPRequestHandler):
    referrer = SECURITY_HEADERS["Referrer-Policy"]
    timeout = 30  # saniye; yarım kalan bağlantı sunucuda beklemesin (süre her okumada yeniden başlar)
    server_version, sys_version = "AileButcesi", ""  # yanıtlar Python sürümünü duyurmaz

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        if config.INGRESS_PROXY and self.client_address[0] != config.INGRESS_PROXY:
            self.close_connection = True
            self.send_error(403)
            return False
        # Yalnız "/yol" biçimi kabul edilir. "api/..." ya da "http://ad//api/..." gibi hedefler giriş denetimine
        # başka, yönlendiriciye başka görünür. Tarayıcı ve ara sunucular hedefi her zaman tek "/" ile yazar.
        if not self.path.startswith("/") or self.path.startswith("//"):
            self.close_connection = True
            self.send_error(400)
            return False
        # Home Assistant'ta bütün istekler aynı ara sunucudan gelir; yanlış PIN bekletmesi herkesi birden
        # etkilemesin diye ara sunucunun bildirdiği kullanıcı ayrı "cihaz" sayılır (üye başına toplam sınır durur).
        user = (self.headers.get("X-Remote-User-Id") or "").strip()[:64] if config.INGRESS_PROXY else ""
        access.client.address = f"ha:{user}" if user else self.device_address()
        name = (self.headers.get("X-Remote-User-Display-Name") or "").encode("latin-1", "replace").decode("utf-8", "replace")
        name = "".join(letter for letter in name if letter.isprintable()).strip()[:40]
        access.client.label = f"Home Assistant{f' ({name})' if name else ''}" if config.INGRESS_PROXY else self.device_address()
        return True

    def device_address(self) -> str:
        """İsteği gönderen cihaz. Ters vekil arkasında bütün istekler vekilin adresinden gelir; o zaman vekilin
        X-Forwarded-For'a eklediği son adres geçerlidir. Öncekileri isteği gönderen de yazmış olabilir."""
        address = self.client_address[0]
        if config.INGRESS_PROXY or not from_trusted_proxy(address):
            return address
        last = ",".join(self.headers.get_all("X-Forwarded-For") or []).rsplit(",", 1)[-1].strip()
        return last if is_ip_address(last) else address

    def recovery_action(self) -> None:
        """Kayıt dosyası açılamadıysa yalnız durumu anlatan sayfa ve yedekten dönüş çalışır."""
        path = urlparse(self.path).path
        self.close_connection = True
        if not self.host_allowed() or (self.command != "GET" and not self.same_origin()):
            return
        error = ""
        if (self.command, path) == ("POST", "/yedekten-don"):
            length = self.body_length()
            form = parse_qs(self.rfile.read(length).decode("utf-8", "replace")) if 0 <= length < 1000 else {}
            try:
                recovery.return_to(form.get("yedek", [""])[0], form.get("kod", [""])[0])
                self.send_response(303)
                self.send_header("Location", "./")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            except ApiError as problem:
                error = str(problem)
        elif path.startswith("/api/"):
            self.send_json(503, {"error": recovery.problem})
            return
        language = (self.headers.get("Accept-Language") or "tr").strip().lower()
        body = recovery.page(error, english=not language.startswith("tr"))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # Düğme düz bir formdur. "no-referrer" ile tarayıcı formu "Origin: null" diye gönderir ve istek geri çevrilir.
        self.referrer = "same-origin"
        self.end_headers()
        self.wfile.write(body)

    def locked_action(self) -> bool:
        """Kayıtlar şifreli ve kilitliyken yalnız sayfa dosyaları ve kilidi açma isteği çalışır."""
        path = urlparse(self.path).path
        if self.command == "GET" and path.strip("/").split("/")[0] != "api":
            return False
        if not self.host_allowed() or (self.command != "GET" and not self.same_origin()):
            return True
        if (self.command, path) == ("GET", "/api/session"):
            self.send_json(200, {"sealed": True, "locked": True, "has_admin": True, "members": [], "member_id": None, "family": ""})
        elif (self.command, path) == ("POST", "/api/unlock"):
            self.unlock_action()
        else:
            self.close_connection = True
            self.send_json(401, {"error": vault.LOCKED, "login": True})
        return True

    def unlock_action(self) -> None:
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            data = require_object(payload)
            member_id = encryption.unlock(data.get("secret"), data.get("reset_admin") is True)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        except (*vault.OperationalError, *vault.IntegrityError):
            raise
        except vault.DatabaseError:
            # Şifre doğru, dosya bozuk: şifresiz kayıtlarda açılışta olduğu gibi yedeğe dönme sayfasına geçilir.
            recovery.report(recovery.BROKEN, True)
            self.send_json(503, {"error": recovery.problem, "recovery": True})
            return
        if isinstance(member_id, list):
            self.send_json(200, {"member_id": None, "codes": dict(member_id)})
            return
        if member_id is not None:
            with database() as connection:
                if second_factor.is_on(connection, member_id):
                    member_id = None
        if member_id is None:
            self.send_json(200, {"member_id": None})
        else:
            self.start_session(200, member_id)

    def encryption_action(self, path: str) -> None:
        """Şifrelemeyi açma (hazırla, onayla) ve açıkken değiştirme."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            data = require_object(payload)
            confirming = path.endswith("/confirm")
            events = []
            with database() as connection:
                viewer = self.signed_in(connection)
                if not confirming:
                    stored = encryption.check_password(connection, viewer, data.get("password"))
                elif viewer is None or not viewer.is_admin or demo_active():
                    raise ApiError(403, "Şifrelemeyi yalnız yönetici değiştirebilir")
            if confirming:
                body = encryption.finish(data.get("last"), data.get("understood"))
                events = ["encryption_on"]
            elif self.command == "POST":
                body = {"recovery_key": encryption.start(stored, data["password"])}
            else:
                body = encryption.change(data)
                events = ["encryption_off" if data.get("on") is False else "recovery_key_renewed" if "recovery_key" in body
                          else "auto_open_on" if data["auto_open"] else "auto_open_off"]
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        for event in events:
            security_log.later(event, viewer.id)
        self.send_json(200, body)

    def session_cookie(self, token: str) -> str:
        # Home Assistant altında çerez yalnız bu uygulamanın adresine gönderilsin.
        # parse_request, yapılandırılmış ingress vekili dışındaki istemcileri zaten reddeder.
        path = "; Path=/"
        if config.INGRESS_PROXY:
            sent = [(self.headers.get(name) or "").strip().rstrip("/") for name in ("X-Forwarded-Prefix", "X-Ingress-Path")]
            prefix = next((value for value in sent if INGRESS_PATH_PATTERN.fullmatch(value)), "")
            # Vekil yolu bildirmiyorsa tarayıcının istek klasörünü kullan; tüm HA köküne yayma.
            path = f"; Path={prefix}/" if prefix else ""
        secure = "; Secure" if (self.headers.get("X-Forwarded-Proto") or "").strip().lower() == "https" else ""
        return f"ab_oturum_{PORT}={token}; HttpOnly; SameSite=Strict{path}{secure}"

    def end_headers(self) -> None:
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, self.referrer if name == "Referrer-Policy" else value)
        super().end_headers()

    def session_token(self) -> str | None:
        # Aynı adresteki başka uygulamaların çerezleri de gelir; biçimleri bozuk olsa da bizimki bulunmalı.
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == f"ab_oturum_{PORT}" and value:
                return value
        return None

    def current_viewer(self, connection: sqlite3.Connection) -> access.Viewer | None:
        row = connection.execute("SELECT session_minutes FROM household WHERE id = 1").fetchone()
        # Sayfanın kendiliğinden yaptığı istekler (fiyat yenileme) oturumu uzatmaz.
        member = access.SESSIONS.member_for(self.session_token(), row[0] if row else 720, urlparse(self.path).query != "auto=1")
        if member is None:
            return None
        if member == access.ADMIN_ID:
            return access.Viewer(connection, member) if access.admin_account(connection) is not None else None
        if connection.execute("SELECT 1 FROM members WHERE id = ? AND active = 1", (member,)).fetchone() is None:
            return None
        return access.Viewer(connection, member)

    def signed_in(self, connection: sqlite3.Connection) -> access.Viewer | None:
        """Veri yollarında üye. Baştaki giriş denetiminden sonra oturum kapanmış olabilir: gövdesi ağır ağır gönderilen
        istek sürerken çıkış yapılırsa üye "yok" görünür. Yok, giriş kullanılmayan kurulumda her şeye izin demektir;
        giriş kullanılıyorsa istek burada durur. None yalnız girişsiz çalışan kurulumda döner."""
        viewer = self.current_viewer(connection)
        if viewer is None and (access.is_locked(connection) or config.network_access()):
            raise SignedOut
        self.check_records(connection)
        return viewer

    def check_records(self, connection: sqlite3.Connection) -> None:
        """Sayfa, açılırken öğrendiği kimliği gönderir; göndermeyen istemci eskisi gibi çalışır."""
        opened = self.headers.get("X-Records")
        if opened is not None and opened != records_id(connection):
            raise OtherRecords

    def require_manager(self, connection: sqlite3.Connection) -> access.Viewer | None:
        viewer = self.signed_in(connection)
        access.check_manager(viewer)
        return viewer

    def budget_hidden(self, connection: sqlite3.Connection) -> bool:
        """Yıl özeti ve raporlar bütün ailenin gelir ve giderini içerir; bütçeyi görmeyen üyeye 403 döner."""
        viewer = self.signed_in(connection)
        if viewer is None or viewer.sees_budget:
            return False
        self.send_json(403, {"error": access.BUDGET_HIDDEN})
        return True

    def authorized(self, path: str) -> bool:
        """PIN kullanılıyorsa veri yolları oturum ister; yedek ve dışa aktarma yalnız yöneticiye açıktır."""
        # Yol, yönlendiricilerin ayırdığı gibi ayrılır: onların API saydığı her yol burada da API'dir.
        if path.strip("/").split("/")[0] != "api" or path == "/api/session":
            return True
        with database() as connection:
            viewer = self.current_viewer(connection)
            locked = access.is_locked(connection)
            if viewer is not None or not (locked or config.network_access()):
                self.check_records(connection)
        # Ağa açık serviste veri, hiç PIN yokken de girişsiz verilmez.
        if viewer is None and (locked or config.network_access()):
            self.close_connection = True
            self.send_json(401, SIGN_IN)
            return False
        if viewer is None:
            return True
        data_file = path in ("/api/export", "/api/export.xlsx", "/api/restore", "/api/unreadable-files") or path.startswith("/api/backups")
        if data_file and not viewer.is_admin:
            self.close_connection = True
            self.send_json(403, {"error": "Yedek ve dışa aktarma yalnız yöneticiye açıktır"})
            return False
        if data_file and path != "/api/backups" and demo_active() or (path == "/api/backups" and self.command == "POST" and demo_active()):
            self.close_connection = True
            self.send_json(409, {"error": demo_mode.BLOCKED})
            return False
        # Verinin tamamını okuyan ya da değiştiren istekler: PIN kullanılıyorsa yöneticide de PIN olmalı.
        if data_file and locked and path != "/api/backups" and not viewer.account:
            with database() as connection:
                protected = access.has_pin(connection, viewer.id)
            if not protected:
                self.close_connection = True
                self.send_json(403, {"error": access.ADMIN_NEEDS_PIN})
                return False
        return True

    def session_action(self, method: str) -> None:
        if not self.host_allowed() or (method != "GET" and not self.same_origin()):
            return
        if method == "DELETE":
            access.SESSIONS.drop(self.session_token())
            self.close_connection = True
            self.send_json(200, {"member_id": None}, {"Set-Cookie": self.session_cookie("") + "; Max-Age=0"})
            return
        if method == "GET":
            with database() as connection:
                self.send_json(200, session_info(connection, self.current_viewer(connection)))
            return
        payload = self.read_json_body()
        if payload is None:
            return
        login = None
        try:
            data = require_object(payload)
            member_id = data.get("member_id")
            stored = None  # doğrulanan giriş özeti; oturum açılırken değişmemiş olmalı
            if isinstance(member_id, bool) or not isinstance(member_id, int):
                raise ApiError(400, "Üye bulunamadı")
            with database() as connection:
                account = access.admin_account(connection)
                row = connection.execute("SELECT id, pin_hash, login_code_hash, login_code_date FROM members WHERE id = ? AND active = 1", (member_id,)).fetchone()
                admin = access.is_admin_member(connection, member_id)
                has_admin = access.has_admin(connection)
                needs_code = row is not None and access.needs_login_code(connection, member_id)
                factor = second_factor.identity(connection, member_id)
            familiar = access.SESSIONS.knows(access.second_step_id(member_id) if factor is not None else member_id)
            # Şifre özeti bilerek yavaştır; veritabanı açık tutulmadan hesaplanır ki öteki üyelerin kaydı beklemesin.
            if member_id == access.ADMIN_ID:
                if account is None:
                    raise ApiError(400, "Yönetici hesabı kurulmamış")
                access.SESSIONS.require_pin(member_id, data.get("password"), account["password_hash"], "Şifre yanlış")
                stored = account["password_hash"]
                login = (stored, data["password"])
            elif row is None:
                raise ApiError(400, "Üye bulunamadı")
            elif row["pin_hash"] is not None:
                access.SESSIONS.require_pin(member_id, data.get("pin"), row["pin_hash"], "Şifre yanlış" if admin else "PIN yanlış")
                stored = row["pin_hash"]
                if admin and data.get("pin"):
                    login = (stored, data["pin"])
                if factor is not None:
                    self.second_step(member_id, data.get("otp"), factor)
            elif has_admin or row["login_code_hash"] is not None:
                # İlk giriş: üye, yöneticinin verdiği kodla kendi PIN'ini (yönetici ise şifresini) belirler.
                if data.get("new_pin") is None:
                    raise ApiError(409, "Önce kendinize bir şifre belirleyin" if admin else "Önce kendinize bir PIN belirleyin")
                if needs_code:
                    if row["login_code_hash"] is None:
                        raise ApiError(403, "İlk giriş için yöneticiden giriş kodu isteyin (Aile ve Hesaplar sayfasında verilir)")
                    given = row["login_code_date"]
                    if given and clock.today() > date.fromisoformat(given) + timedelta(days=access.LOGIN_CODE_DAYS):
                        raise ApiError(403, "Giriş kodunun süresi doldu; yöneticiden yeni kod isteyin")
                    access.SESSIONS.require_pin(member_id, data.get("code"), row["login_code_hash"], "Giriş kodu yanlış")
                if factor is not None:
                    self.second_step(member_id, data.get("otp"), factor)
                # Yavaş özet, kod doğrulanmadan hesaplanmaz: girişsiz istekler sunucuyu oyalayamasın.
                secret_hash = access.hash_secret(data["new_pin"], admin)
                with database() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    same = connection.execute("SELECT 1 FROM members WHERE id = ? AND active = 1 AND pin_hash IS NULL AND login_code_hash IS ?",
                                              (member_id, row["login_code_hash"])).fetchone()
                    if same is None or access.is_admin_member(connection, member_id) != admin:
                        raise ApiError(409, "Bu üyenin girişi az önce değişti; sayfayı yenileyip yeniden deneyin")
                    access.store_secret(connection, member_id, secret_hash, password=admin)
                    security_log.add(connection, "first_login", member_id)
                stored, familiar = secret_hash, True
            elif config.network_access():
                # Ağa açık serviste kimse şifresiz oturum açamaz; önce yönetici kurulur. Yöneticisi olmayan eski
                # kurulumda PIN'i olmayan ilk üye kodunu yönetici sıfırlama komutundan alır.
                raise ApiError(403, "Önce yönetici hesabı kurulmalı")
        except ApiError as error:
            self.send_json(error.status, {"error": str(error), **error.details})
            return
        if login and vault.encrypted() and not demo_active():
            # Şifreleme açıldıktan sonra ilk kez giren yöneticinin şifresi de kilidi açabilsin.
            vault.prepare(*login)
            with database() as connection:
                vault.sync(connection)
        with database() as connection:
            # Şifre doğrulanırken yönetici onu sıfırlamış olabilir. Oturum yazma sırası beklenerek açılır: değişiklik
            # önce bittiyse burada görülür, sonra başlarsa bu oturumu da kapatır.
            connection.execute("BEGIN IMMEDIATE")
            same = access.current_secret(connection, member_id) == (stored,)
            factor_same = second_factor.identity(connection, member_id) == factor
            token = access.SESSIONS.create(member_id) if same and factor_same else None
            if token is not None and stored is not None and not familiar:
                security_log.add(connection, "new_device", member_id)
        if token is None:
            self.send_json(409, {"error": "Bu üyenin girişi az önce değişti; sayfayı yenileyip yeniden deneyin"})
            return
        self.start_session(200, member_id, token)

    @staticmethod
    def second_step(member_id: int, given: object, factor: str) -> None:
        """PIN/şifre doğrulandıktan sonra ikinci, bağımsız bir denetim gerekir."""
        if given in (None, ""):
            raise ApiError(401, second_factor.NEEDED, second_factor=True)
        try:
            RequestHandler.spend_code(member_id, given, factor)
        except ApiError as error:
            raise ApiError(error.status, str(error), second_factor=True) from None

    @staticmethod
    def spend_code(member_id: int, given: object, factor: str) -> None:
        def check() -> bool:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if second_factor.identity(connection, member_id) != factor:
                    return False
                kind = second_factor.use(connection, member_id, given)
                if kind == "backup":
                    security_log.add(connection, "backup_code_used", member_id,
                                     detail=str(second_factor.status(connection, member_id)["backup_left"]))
                return kind is not None
        second_factor.require(member_id, given, check)

    def start_session(self, status: int, member_id: int, token: str | None = None) -> None:
        access.SESSIONS.drop(self.session_token())
        cookie = self.session_cookie(token or access.SESSIONS.create(member_id))
        with database() as connection:
            row = connection.execute("SELECT session_minutes FROM household WHERE id = 1").fetchone()
        if row is not None and row[0] > 1440:
            # Süre gün olarak seçildiyse giriş, tarayıcı kapanınca da sürer; süreyi yine sunucu denetler.
            cookie += f"; Max-Age={access.SESSION_MAX_SECONDS}"
        self.send_json(status, {"member_id": member_id}, {"Set-Cookie": cookie})

    def admin_action(self, method: str) -> None:
        """İlk yöneticiyi kurar (POST, bir kez); yönetici bir aile üyesidir. PUT ve DELETE, eski kurulumdan
        kalan aileden bağımsız yönetici hesabını değiştirir ya da kaldırır."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload: object = {}
        if method == "DELETE":
            self.close_connection = True
        else:
            payload = self.read_json_body()
            if payload is None:
                return
        try:
            data = require_object(payload)
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.current_viewer(connection)
                account = access.admin_account(connection)
                if method == "POST":
                    member_id = create_first_admin(connection, viewer, data)
                    security_log.add(connection, "admin_created", member_id)
                elif method == "DELETE":
                    if viewer is None or not viewer.sees_all:
                        raise ApiError(403, "Yönetici hesabını yalnız yönetici kaldırabilir")
                    if not any(row["pin_hash"] for row in access.admin_members(connection)):
                        raise ApiError(409, "Önce bir aile üyesine Yönetici rolü verin")
                    connection.execute("DELETE FROM admin_account")
                else:
                    if viewer is None or not viewer.account:
                        raise ApiError(403, "Yönetici hesabını yalnız o hesapla giren değiştirebilir")
                    access.SESSIONS.require_pin(access.ADMIN_ID, data.get("current_password"), account["password_hash"], "Şifre yanlış")
                    connection.execute("UPDATE admin_account SET name = ?, password_hash = ? WHERE id = 1", (
                        clean_name(data.get("name") or account["name"], "Yönetici adı"),
                        access.hash_password(data["password"]) if data.get("password") else account["password_hash"]))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        if method == "POST":
            access.SESSIONS.recognize(member_id)
            self.start_session(201, member_id)
            return
        if method == "DELETE":
            access.SESSIONS.drop_member(access.ADMIN_ID)
            self.send_json(200, {})
            return
        access.SESSIONS.drop_member(access.ADMIN_ID, keep=self.session_token())
        self.send_json(200, {"member_id": access.ADMIN_ID})

    def join_action(self, method: str, request_id: int | None) -> None:
        """Katılma isteği: giriş yapmadan açılır (id yok); yönetici onaylar (POST) ya da reddeder (DELETE)."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload = None
        # Onayda gövde isteğe bağlıdır (verilecek rol); reddetmede kullanılmaz.
        if request_id is None or (method == "POST" and self.body_length() != 0):
            payload = self.read_json_body()
            if payload is None:
                return
        else:
            self.close_connection = True
        try:
            pin_hash = ""
            if request_id is None:
                with database() as connection:
                    check_join_request(connection, payload)
                pin_hash = access.hash_pin(payload.get("pin"))  # yavaş hesap yazma kilidinden önce yapılır
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if request_id is None:
                    status, body = 201, create_join_request(connection, payload, pin_hash)
                else:
                    viewer = self.signed_in(connection)
                    if viewer is None or not viewer.is_admin:
                        raise ApiError(403, "Katılma isteklerini yalnız yönetici onaylar")
                    if method == "POST":
                        status, body = 201, approve_join_request(connection, request_id, viewer, payload)
                        security_log.member_changed(connection, viewer, None, body["id"])
                    else:
                        connection.execute("DELETE FROM join_requests WHERE id = ?", (request_id,))
                        status, body = 200, {"deleted_id": request_id}
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        except vault.IntegrityError:
            self.send_json(409, {"error": "Bu adla bir üye zaten var"})
            return
        self.send_json(status, body)

    def me_action(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.signed_in(connection)
                if viewer is None:
                    raise ApiError(401, "Önce giriş yapın")
                body = save_me(connection, viewer, payload)
                if "pin" in payload:
                    security_log.add(connection, "secret_changed", viewer.id)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        if "pin" in payload:
            access.SESSIONS.drop_member(viewer.id, keep=self.session_token())
        self.send_json(200, body)

    def second_factor_action(self, step: str) -> None:
        """Yalnız oturumu açık üye kendi ikinci faktörünü yönetebilir."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            data = require_object(payload)
            with database() as connection:
                viewer = self.signed_in(connection)
                if viewer is None:
                    raise ApiError(401, "Önce giriş yapın")
                if demo_active():
                    raise ApiError(409, "Demo verisi açıkken iki adımlı giriş açılamaz; önce demo verisini silin")
                if viewer.account:
                    raise ApiError(409, "İki adımlı giriş aile üyeleri içindir; önce bir üyeye Yönetici rolü verin")
                stored = access.current_secret(connection, viewer.id)[0]
                if not stored:
                    raise ApiError(409, "Önce kendinize bir PIN belirleyin")
                admin = access.is_admin_member(connection, viewer.id)
                factor = second_factor.identity(connection, viewer.id)
            if step == "cancel":
                second_factor.cancel_pending(viewer.id, self.session_token(), stored, data.get("setup_id"))
                self.send_json(200, {})
                return
            if step in ("codes", "off") and factor is None:
                raise ApiError(409, second_factor.NOT_ON)
            if step != "confirm":
                access.SESSIONS.require_pin(viewer.id, data.get("password"), stored, "Şifre yanlış" if admin else "PIN yanlış")
            if step in ("codes", "off"):
                self.spend_code(viewer.id, data.get("code"), factor)
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                current = self.signed_in(connection)
                if (current is None or current.id != viewer.id or
                        access.current_secret(connection, viewer.id) != (stored,) or
                        second_factor.identity(connection, viewer.id) != factor):
                    raise ApiError(409, "Bu üyenin girişi az önce değişti; sayfayı yenileyip yeniden deneyin")
                if step == "begin":
                    body = second_factor.begin(connection, viewer.id, self.session_token(), stored)
                elif step == "confirm":
                    body = {"backup_codes": second_factor.finish(connection, viewer.id, data.get("code"), self.session_token(), stored)}
                    security_log.add(connection, "second_factor_on", viewer.id)
                    access.SESSIONS.drop_member(viewer.id, keep=self.session_token())
                elif step == "codes":
                    body = {"backup_codes": second_factor.renew_backup_codes(connection, viewer.id)}
                    security_log.add(connection, "backup_codes_renewed", viewer.id)
                else:
                    second_factor.remove(connection, viewer.id)
                    security_log.add(connection, "second_factor_off", viewer.id)
                    access.SESSIONS.drop_member(viewer.id, keep=self.session_token())
                    body = {}
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        if step == "confirm":
            access.SESSIONS.recognize(access.second_step_id(viewer.id))
        self.send_json(200, body)

    def second_factor_reset(self, member_id: int) -> None:
        """Telefonunu ve yedek kodlarını kaybeden üye için yalnız yönetici."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.signed_in(connection)
                if viewer is None or not viewer.is_admin:
                    raise ApiError(403, "İki adımlı girişi yalnız yönetici kaldırabilir")
                if not viewer.account and not access.has_pin(connection, viewer.id):
                    raise ApiError(403, access.ADMIN_NEEDS_PIN)
                if member_id == viewer.id:
                    raise ApiError(400, "Kendi iki adımlı girişinizi Benim Sayfam'dan kapatın")
                if not second_factor.remove(connection, member_id):
                    raise ApiError(404, second_factor.NOT_ON)
                security_log.add(connection, "second_factor_reset", member_id, viewer.id)
                access.SESSIONS.drop_member(member_id)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        access.SESSIONS.forgive(member_id)
        access.SESSIONS.forgive(access.second_step_id(member_id))
        self.send_json(200, {"id": member_id})

    def pin_reset(self, member_id: int) -> None:
        """Yönetici, PIN'ini unutan üyenin PIN'ini kaldırır."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True
        with database() as connection:
            viewer = self.signed_in(connection)
            if viewer is None or not viewer.is_admin:
                self.send_json(403, {"error": "PIN sıfırlamak yalnız yöneticiye açıktır"})
                return
            # PIN'siz yönetici hesabına herkes girebilir; o zaman başkasının PIN'i kaldırılamamalı.
            if not viewer.account and not access.has_pin(connection, viewer.id):
                self.send_json(403, {"error": access.ADMIN_NEEDS_PIN})
                return
            if access.is_admin_member(connection, member_id):
                self.send_json(403, {"error": "Yönetici şifresi sıfırlanmaz; başka bir yönetici üyeyi düzenleyip yeni şifre verir"})
                return
            changed = connection.execute("UPDATE members SET pin_hash = NULL, has_password = 0 WHERE id = ?", (member_id,)).rowcount
            if changed:
                security_log.add(connection, "secret_reset", member_id, viewer.id)
        if not changed:
            self.send_json(404, {"error": "Üye bulunamadı"})
            return
        access.SESSIONS.drop_member(member_id, keep=self.session_token())
        access.SESSIONS.forgive(member_id)
        self.send_json(200, {"id": member_id})

    def login_code(self, member_id: int) -> None:
        """Yönetici, henüz girişi olmayan üyeye ilk giriş kodu verir; kod yalnız bu yanıtta görünür."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True
        try:
            with database() as connection:
                viewer = self.signed_in(connection)
                if viewer is None or not viewer.is_admin:
                    raise ApiError(403, "Giriş kodunu yalnız yönetici verir")
                body = {"id": member_id, "code": access.new_login_code(connection, member_id)}
                security_log.add(connection, "code_given", member_id, viewer.id)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(201, body)

    def demo_action(self, method: str) -> None:
        """Demo verisini açar (POST) ya da siler (DELETE)."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True  # gövde kullanılmaz
        try:
            with database() as connection:
                secret_hash = demo_mode.secret_of(connection, self.current_viewer(connection))
            if method == "POST":
                self.start_session(201, demo_mode.open_demo(secret_hash))
                return
            if not demo_active():
                raise ApiError(409, "Demo verisi açık değil")
            demo_mode.close_demo()
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, {})

    def body_length(self) -> int:
        """İstek gövdesinin bayt sayısı; başlık bozuksa -1."""
        length = self.headers.get("Content-Length") or "0"
        return int(length) if length.isascii() and length.isdecimal() and len(length) < 16 else -1

    def accepts_gzip(self) -> bool:
        return "gzip" in (self.headers.get("Accept-Encoding") or "")

    def send_list(self, payload: object) -> None:
        """Uzun liste: tarayıcı elindekinin özetini gönderir, değişmediyse liste yeniden inmez."""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        tag = f'"{hashlib.sha256(body).hexdigest()[:32]}"'
        if tag in (self.headers.get("If-None-Match") or ""):
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        self.send_json(200, body, {"ETag": tag})

    def send_json(self, status: int, payload: object, headers: dict[str, str] | None = None) -> None:
        security_log.flush()
        body = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if len(body) > 2048 and self.accepts_gzip():
            body = gzip.compress(body, 1)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_download(self, body: bytes, content_type: str, filename: str) -> None:
        security_log.flush()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def same_origin(self) -> bool:
        """Başka bir siteden gelen form ya da betik isteklerini reddeder (tarayıcı Origin gönderir)."""
        origin = self.headers.get("Origin")
        fetch_site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        hosts = {(self.headers.get("Host") or "").strip().lower()}
        if config.INGRESS_PROXY:
            hosts.add((self.headers.get("X-Forwarded-Host") or "").strip().lower())
        hosts.discard("")  # gelmeyen başlık, adresi olmayan kaynakla ("null", "file://") eşleşmesin
        if fetch_site in ("cross-site", "same-site") or (origin and urlparse(origin).netloc.lower() not in hosts):
            self.close_connection = True
            self.send_json(403, {"error": "Bu istek uygulamanın kendi sayfasından gelmedi"})
            return False
        return True

    def host_allowed(self) -> bool:
        if config.INGRESS_PROXY:  # adresi Home Assistant belirler; bağlantı zaten yalnız ara sunucudan gelir
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            name = host.split("]", 1)[0] + "]"
        else:
            name = host.rsplit(":", 1)[0] if ":" in host else host
        # Ağa açık serviste adres IP ile yazılmışsa DNS rebinding olamaz; o saldırı bir alan adı gerektirir.
        if name in ALLOWED_HOSTS or (config.network_access() and is_ip_address(name)):
            return True
        self.close_connection = True
        self.send_json(421, {"error": "Bu adres üzerinden erişime izin verilmiyor"})
        return False

    def route(self) -> tuple[str, int | None] | None:
        """/api/{kaynak} ya da /api/{kaynak}/{id} yolunu çözer; tanınmayan yolda 404 gönderir."""
        parts = urlparse(self.path).path.strip("/").split("/")
        action = parts.pop() if len(parts) == 4 and parts[1] == "recurring" and parts[3] in ("post", "skip") else None
        if len(parts) not in (2, 3) or parts[0] != "api" or (parts[1] != "transactions" and parts[1] not in RESOURCES):
            self.send_error(404)
            return None
        if len(parts) == 2:
            return parts[1], None
        if not parts[2].isdecimal() or len(parts[2]) > 18 or int(parts[2]) <= 0:
            self.send_json(400, {"error": "Kimlik pozitif tam sayı olmalıdır"})
            return None
        return (f"recurring/{action}" if action else parts[1]), int(parts[2])

    def write(self, method: str) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        route = self.route()
        if route is None:
            return
        resource, item_id = route
        is_action = resource.startswith("recurring/")
        if (method == "POST") != (item_id is None or is_action) or (is_action and method != "POST"):
            self.send_json(405, {"error": "Bu yöntem bu adreste kullanılamaz"})
            return
        payload = None
        if is_action and self.body_length() == 0:
            payload = {}
        elif method != "DELETE" or self.body_length() != 0:
            payload = self.read_json_body()
            if payload is None:
                return
            if method == "DELETE":
                # Eski gövdesiz istemciler çalışır; yeni arayüzün gönderdiği
                # sürüm, mevcut yazma denetiminde aynı işlem içinde karşılaştırılır.
                if (not isinstance(payload, dict) or set(payload) - {"version"}
                        or ("version" in payload and (type(payload["version"]) is not int or payload["version"] <= 0))):
                    self.send_json(400, {"error": "Silme isteğinde kayıt sürümü pozitif tam sayı olmalıdır"})
                    return
        try:
            status, body = self.run_once(resource if item_id is None else None,
                lambda connection, viewer: self.apply_logged_write(connection, method, resource, item_id, payload, viewer))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        except vault.IntegrityError:
            self.send_json(409, {"error": "Bu adla bir kayıt zaten var"})
            return
        self.send_json(status, body)

    @staticmethod
    def apply_logged_write(connection, method: str, resource: str, item_id: int | None, payload: object, viewer) -> tuple[int, dict]:
        before = connection.execute(f"SELECT * FROM {resource} WHERE id = ?", (item_id,)).fetchone() if resource in ("members", "roles") else None
        status, body = apply_write(connection, method, resource, item_id, payload, viewer)
        if resource == "members":
            security_log.member_changed(connection, viewer, before, item_id or body["id"])
        elif resource == "roles":
            security_log.role_changed(connection, viewer, before, item_id or body["id"])
        return status, body

    def run_once(self, address: str | None, action) -> tuple[int, dict]:
        """`action(connection, viewer)` açık işlem içinde çalışır; durum kodunu ve yanıtı verir. Yanıtı yolda kaybolan
        istek aynı anahtarla yeniden gelirse iş ikinci kez yapılmaz, ilk yanıt döner."""
        key = None
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.signed_in(connection)
                if address is not None:
                    key = once.key_of(viewer.id if viewer else None, address, self.headers.get("X-Request-Key"))
                answer = once.answer(key)
                if answer is None:
                    answer = action(connection, viewer)
                    once.remember(key, *answer)
            return answer
        except Exception:
            once.forget(key)  # yazma geri alındı; aynı istek yeniden denenebilmeli
            raise

    def read_json_body(self, limit: int = MAX_REQUEST_BYTES) -> object | None:
        if self.headers.get_content_type() != "application/json":
            self.close_connection = True
            self.send_json(415, {"error": "Content-Type application/json olmalıdır"})
            return None
        length = self.body_length()
        if length < 0:
            self.close_connection = True
            self.send_json(400, {"error": "Content-Length geçersiz"})
            return None
        if length == 0:
            self.send_json(400, {"error": "İstek gövdesi boş olamaz"})
            return None
        if length > limit:
            self.close_connection = True
            self.send_json(413, {"error": "İstek gövdesi izin verilen boyutu aşıyor"})
            return None
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            json.dumps(body, ensure_ascii=False).encode("utf-8")  # yarım kalmış vekil karakter saklanamaz
        except (ValueError, RecursionError):  # bozuk yazım, aşırı uzun sayı, aşırı iç içe dizi
            self.send_json(400, {"error": "Geçersiz JSON"})
            return None
        if body is None:  # "null": yanıtsız kalmasın
            self.send_json(400, {"error": "İstek gövdesi JSON nesnesi olmalıdır"})
        return body

    @guarded
    def do_GET(self) -> None:
        if not self.host_allowed():
            return
        path = urlparse(self.path).path
        if path == "/api/session":
            self.session_action("GET")
            return
        if not self.authorized(path):
            return
        if path == "/api/transactions":
            with database() as connection:
                viewer = self.signed_in(connection)
                query=TRANSACTION_QUERY
                if candidate_schema(connection):
                    query=query.replace("t.version", "t.version, " + ", ".join("t."+field for field in METADATA))
                rows = [dict(row) for row in connection.execute(query + " ORDER BY t.transaction_date DESC, t.id DESC")]
                if viewer is not None and candidate_schema(connection):
                    for row in rows:
                        if not viewer.sees_account(row["account_id"]) or (row["target_account_id"] is not None and not viewer.sees_account(row["target_account_id"])):
                            for field in METADATA:
                                row.pop(field,None)
            if viewer is not None:
                shown, totals, _ = access.hidden_totals(viewer, rows)
                rows = shown + totals
            self.send_list(rows)
            return
        if path == "/api/settings":
            with database() as connection:
                body = load_settings(connection, self.signed_in(connection))
            self.send_json(200, body)
            return
        year = self.year_route(path)
        if year is not None:
            with database() as connection:
                if self.budget_hidden(connection):
                    return
                summary = year_summary(connection, year)
                viewer = self.signed_in(connection)
                if viewer is not None and not viewer.can_manage:
                    summary["remaining"] = []  # birikim tutarları kasa bilgisidir; yılı da yalnız yetkili kapatır
                self.send_json(200, summary)
            return
        match = re.fullmatch(r"/api/reports/(\d{4})(\.csv)?", path)
        if match:
            report_year = int(match.group(1))
            if not MIN_DATE.year <= report_year <= MAX_DATE.year:
                self.send_json(400, {"error": "Yıl 2000-2100 aralığında olmalıdır"})
                return
            with database() as connection:
                if self.budget_hidden(connection):
                    return
                report = year_report(connection, report_year, self.signed_in(connection))
            if match.group(2):
                self.send_download(report_csv(report), "text/csv; charset=utf-8", f"aile-butcesi-rapor-{report_year}.csv")
            else:
                self.send_json(200, report)
            return
        if path == "/api/portfolio":
            with database() as connection:
                self.send_json(200, portfolio(connection, clock.today().isoformat(), self.signed_in(connection)))
            return
        if path == "/api/net-worth":
            with database() as connection:
                self.send_json(200, net_worth(connection, clock.today().isoformat(), self.signed_in(connection)))
            return
        if path == "/api/export.xlsx":
            with database() as connection:
                viewer = self.signed_in(connection)
                body = financial_workbook(connection, "en" if parse_qs(urlparse(self.path).query).get("lang") == ["en"] else "tr")
            security_log.later("exported", viewer.id if viewer else None)
            self.send_download(body, XLSX_MIME, f"aile-butcesi-{clock.today().isoformat()}.xlsx")
            return
        if path == "/api/export":
            with database() as connection:
                viewer = self.signed_in(connection)
                data = export_data(connection)
            security_log.later("exported", viewer.id if viewer else None)
            body = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")
            self.send_download(body, "application/json; charset=utf-8", f"aile-butcesi-{clock.today().isoformat()}.json")
            return
        if path == "/api/security-events":
            with database() as connection:
                viewer = self.signed_in(connection)
                if viewer is None or not viewer.is_admin or (not viewer.account and not access.has_pin(connection, viewer.id)):
                    self.send_json(403, {"error": "Güvenlik kaydını yalnız şifreli yönetici görür"})
                    return
                self.send_json(200, security_log.events(connection))
            return
        if path == "/api/backups":
            self.send_json(200, [
                {"name": p.name, "size": size, "manual": is_manual(p)} for p in backup_files() if (size := size_of(p))
            ])
            return
        if path.startswith("/api/backups/"):
            name = path.rsplit("/", 1)[1]
            target = backup_dir() / name
            if not BACKUP_NAME.match(name) or not target.is_file():
                self.send_json(404, {"error": "Yedek bulunamadı"})
                return
            encrypted = target.suffix == vault.BACKUP_SUFFIX
            try:
                body = target.read_bytes() if encrypted else without_logins(target)
            except FileNotFoundError:  # az önce silindi
                self.send_json(404, {"error": "Yedek bulunamadı"})
                return
            except ApiError as error:
                self.send_json(error.status, {"error": str(error)})
                return
            with database() as connection:
                viewer = self.signed_in(connection)
            security_log.later("backup_downloaded", viewer.id if viewer else None, detail=name)
            self.send_download(body, "application/octet-stream" if encrypted else "application/vnd.sqlite3", name)
            return

        if path == "/":
            path = "/index.html"
        if not STATIC_PATH.fullmatch(path):
            self.send_error(404)
            return
        requested = (WEB_ROOT / path.lstrip("/")).resolve()
        if WEB_ROOT.resolve() not in requested.parents or not requested.is_file():
            self.send_error(404)
            return

        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".woff2": "font/woff2",
            ".txt": "text/plain; charset=utf-8",
            ".png": "image/png",
            ".webmanifest": "application/manifest+json; charset=utf-8",
        }
        tag, body, packed = static_file(requested)
        if tag in (self.headers.get("If-None-Match") or ""):
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("ETag", tag)
        self.send_header("Vary", "Accept-Encoding")
        if packed and self.accepts_gzip():
            body = packed
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", content_types.get(requested.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def year_route(path: str) -> int | None:
        parts = path.strip("/").split("/")
        if len(parts) == 4 and parts[:2] == ["api", "years"] and parts[3] == "close" and parts[2].isdecimal() and len(parts[2]) == 4:
            year = int(parts[2])
            return year if MIN_DATE.year <= year <= MAX_DATE.year else None
        return None

    def year_action(self, year: int, method: str) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload: object = {}
        if method == "POST" and self.body_length() != 0:
            payload = self.read_json_body()
            if payload is None:
                return
        self.close_connection = True
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.require_manager(connection)
                body = close_and_move(connection, year, payload, viewer) if method == "POST" else reopen_year(connection, year)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    def plan_action(self, action) -> None:
        """Yıl ekleme, yıl silme ve kategori grupları; `action` açık işlem içinde çağrılır."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload: object = {}
        if self.command == "DELETE":
            self.close_connection = True  # gövde kullanılmaz
        else:
            payload = self.read_json_body()
            if payload is None:
                return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                body = action(connection, payload, self.require_manager(connection))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        except vault.IntegrityError:
            self.send_json(409, {"error": "Bu adla bir kategori zaten var"})
            return
        self.send_json(201 if self.command == "POST" else 200, body)

    def market_action(self, path: str) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if path == "/api/prices":
                    access.check_price_write(self.signed_in(connection), require_object(payload).get("asset_id"))
                    body = upsert_price(connection, payload)
                else:
                    self.require_manager(connection)  # kur bütün ailenin değerlemesini değiştirir
                    body = upsert_fx(connection, payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    @guarded
    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/session":
            self.session_action("POST")
            return
        # Giriş yapmadan kullanılan iki adres: yönetici kurulumu ve katılma isteği.
        if path == "/api/admin":
            self.admin_action("POST")
            return
        if path == "/api/join":
            self.join_action("POST", None)
            return
        if not self.authorized(path):
            return
        join = re.fullmatch(r"/api/join/([0-9]{1,9})", path)
        if join:
            self.join_action("POST", int(join.group(1)))
            return
        if not config.MARKET_ENABLED and path in ("/api/fx/tcmb", "/api/prices/fetch", "/api/prices/check", "/api/inflation/fetch"):
            self.close_connection = True
            if self.host_allowed() and self.same_origin():
                self.send_json(403, {"error": "Çevrimdışı modda internetten veri alınamaz."})
            return
        if path in ("/api/fx/tcmb", "/api/prices/fetch"):
            self.tcmb_action(path)
            return
        if path in ("/api/prices", "/api/fx"):
            self.market_action(path)
            return
        if path == "/api/prices/check":
            self.price_check_action()
            return
        if path == "/api/inflation/fetch":
            self.inflation_fetch()
            return
        if path == "/api/demo":
            self.demo_action("POST")
            return
        if path in ("/api/encryption", "/api/encryption/confirm"):
            self.encryption_action(path)
            return
        second = re.fullmatch(r"/api/me/second-factor(?:/(confirm|codes|off|cancel))?", path)
        if second:
            self.second_factor_action(second.group(1) or "begin")
            return
        code = re.fullmatch(r"/api/members/([0-9]{1,9})/code", path)
        if code:
            self.login_code(int(code.group(1)))
            return
        if path == "/api/years":
            self.plan_action(add_year)
            return
        year = self.year_route(path)
        if year is not None:
            self.year_action(year, "POST")
            return
        if path in ("/api/backups", "/api/restore") or (path.startswith("/api/backups/") and path.endswith("/restore")):
            self.data_action(path)
            return
        if path in ("/api/interest/quote", "/api/interest/post", "/api/interest/auto"):
            if not self.host_allowed() or not self.same_origin():
                return
            payload = self.read_json_body()
            if payload is None:
                return
            import interest
            try:
                status, body = self.run_once(None, lambda connection, viewer: (200, interest.quote(connection, viewer, payload))
                    if path.endswith("/quote") else interest.configure_auto(connection, viewer, payload)
                    if path.endswith("/auto") else interest.post(connection, viewer, payload))
            except ApiError as error:
                self.send_json(error.status, {"error": str(error)})
                return
            except vault.IntegrityError:
                self.send_json(409, {"error": "Faiz dönemi daha önce kaydedildi"})
                return
            self.send_json(status, body)
            return
        if path == "/api/kasa/distribute":
            self.once_action(path, distribute, status=201)
            return
        if path == "/api/transactions/undo":
            self.once_action(path, lambda connection, viewer, payload: undo.restore(
                connection, viewer, payload.get("undo") if isinstance(payload, dict) else None))
            return
        self.write("POST")

    def once_action(self, path: str, action, limit: int = MAX_REQUEST_BYTES, status: int = 200) -> None:
        """Birden çok kaydı birlikte yazan işler: geri alma, birikimlere dağıtma."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body(limit)
        if payload is None:
            return
        try:
            _, body = self.run_once(path, lambda connection, viewer: (status, action(connection, viewer, payload)))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(status, body)

    def viewer_name(self) -> str:
        with database() as connection:
            viewer = self.signed_in(connection)
            if viewer is None:
                return ""
            return access.admin_account(connection)["name"] if viewer.account else viewer.names[viewer.id]

    def backup_secret(self) -> str:
        """Şifreli yedeğin şifresi ya da kurtarma anahtarı; gövde dosyanın kendisi olduğundan başlıkla gelir."""
        return unquote(self.headers.get("X-Backup-Key") or "")

    def data_action(self, path: str) -> None:
        """Yedek alma ve geri yükleme. Geri yüklemeden önce mevcut veri her zaman yedeklenir."""
        if not self.host_allowed() or not self.same_origin():
            return
        query = urlparse(self.path).query
        dry_run = query == "dry_run=1"
        try:
            if path == "/api/backups":
                self.close_connection = True  # gövde kullanılmaz; bağlantı kapatılarak okunmadan bırakılır
                name = create_backup("elle").name
                security_log.later("backup_taken", self.viewer_name(), detail=name)
                self.send_json(201, {"name": name})
                return
            if path == "/api/restore":
                content_type = self.headers.get_content_type()
                kinds = {"application/json": "json", "application/vnd.sqlite3": "sqlite", "application/octet-stream": "sqlite"}
                if content_type not in kinds:
                    self.close_connection = True
                    self.send_json(415, {"error": "Dosya .json, .sqlite3 ya da .aile-yedek olmalıdır"})
                    return
                length = self.body_length()
                if length <= 0 or length > MAX_RESTORE_BYTES:
                    self.close_connection = True
                    self.send_json(413 if length > 0 else 400, {"error": "Dosya boş ya da 50 MB'tan büyük"})
                    return
                body = self.rfile.read(length)
                if not self.authorized(path):  # dosya yüklenirken oturum kapanmış ya da yöneticilik alınmış olabilir
                    return
                self.send_json(200, restore_from(kinds[content_type], body, dry_run, self.backup_secret(), self.viewer_name()))
                return
            name = path.split("/")[3]
            target = backup_dir() / name
            if not BACKUP_NAME.match(name) or not target.is_file():
                self.send_json(404, {"error": "Yedek bulunamadı"})
                return
            try:
                body = target.read_bytes()
            except FileNotFoundError:  # az önce silindi
                raise ApiError(404, "Yedek bulunamadı") from None
            self.send_json(200, restore_from("sqlite", body, dry_run, self.backup_secret(), self.viewer_name()))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})

    def file_delete(self, path: str) -> None:
        """Elle alınan bir yedeği ya da açılamadığı için kenara konmuş kayıt dosyalarını siler."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True  # gövde kullanılmaz
        try:
            if path == "/api/unreadable-files":
                self.send_json(200, {"deleted": delete_unreadable()})
                return
            name = path[len("/api/backups/"):]
            delete_backup(name)
            security_log.later("backup_deleted", self.viewer_name(), detail=name)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, {"deleted": 1})

    def inflation_fetch(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                self.require_manager(connection)
            body = fetch_inflation(payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    def price_check_action(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            body = check_price(payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    def tcmb_action(self, path: str) -> None:
        """Merkez Bankası kurlarını ya da varlık fiyatlarını kaynaklarından alır."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True  # gövde kullanılmaz
        query = parse_qs(urlparse(self.path).query)
        automatic = query.get("auto") == ["1"]
        asset = query.get("asset", [""])[0]
        try:
            body = fetch_tcmb(automatic) if path == "/api/fx/tcmb" else fetch_prices(automatic, int(asset) if asset.isdecimal() and len(asset) < 18 else None)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        if path == "/api/prices/fetch":
            with database() as connection:
                body = access.filter_prices(connection, self.signed_in(connection), body)
        self.send_json(200, body)

    def household_action(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.require_manager(connection)
                if viewer is not None and not viewer.is_admin and {"hidden_pages", "page_visibility", "session_minutes"} & set(require_object(payload)):
                    raise ApiError(403, "Bu ayarı yalnız yönetici değiştirir")
                body = save_household(connection, payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error), **error.details})
            return
        self.send_json(200, body)

    @guarded
    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if not self.authorized(path):
            return
        if path == "/api/encryption":
            self.encryption_action(path)
            return
        if path == "/api/me":
            self.me_action()
            return
        if path == "/api/admin":
            self.admin_action("PUT")
            return
        if path == "/api/household":
            self.household_action()
            return
        if path == "/api/category-groups":
            self.plan_action(change_group)
            return
        if path == "/api/inflation":
            self.plan_action(set_inflation)
            return
        self.write("PUT")

    @guarded
    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/session":
            self.session_action("DELETE")
            return
        if not self.authorized(path):
            return
        if path == "/api/admin":
            self.admin_action("DELETE")
            return
        join = re.fullmatch(r"/api/join/([0-9]{1,9})", path)
        if join:
            self.join_action("DELETE", int(join.group(1)))
            return
        reset = re.fullmatch(r"/api/members/([0-9]{1,9})/pin", path)
        if reset:
            self.pin_reset(int(reset.group(1)))
            return
        reset = re.fullmatch(r"/api/members/([0-9]{1,9})/second-factor", path)
        if reset:
            self.second_factor_reset(int(reset.group(1)))
            return
        if path == "/api/demo":
            self.demo_action("DELETE")
            return
        if path == "/api/unreadable-files" or path.startswith("/api/backups/"):
            self.file_delete(path)
            return
        added = re.fullmatch(r"/api/years/([0-9]{4})", path)
        if added:
            self.plan_action(lambda connection, _, __: remove_year(connection, int(added.group(1))))
            return
        year = self.year_route(path)
        if year is not None:
            self.year_action(year, "DELETE")
            return
        self.write("DELETE")

    def log_request(self, code: object = "-", size: object = "-") -> None:
        # Kabın 30 saniyede bir yaptığı sağlık denetimi günlüğü doldurmasın.
        if (self.command, getattr(self, "path", None), code) == ("GET", "/api/health", 200):
            return
        if (self.command, getattr(self, "path", None), code, self.client_address[0]) != ("GET", "/api/session", 200, "127.0.0.1"):
            # Adresteki soru işaretinden sonrası istemcinin yazdığıdır; günlüğe geçmez.
            self.requestline = " ".join(part.split("?", 1)[0] for part in self.requestline.split(" "))
            super().log_request(code, size)

    def log_message(self, format: str, *args: object) -> None:
        # Yalnız yöntem, yol ve durum kodu yazılır; tutar ve açıklama loglanmaz.
        # Adresteki denetim karakterleri kaçışlı yazılır; günlüğe sahte satır ya da terminal komutu sokulamaz.
        line = "".join(letter if letter.isprintable() else f"\\x{ord(letter):02x}" for letter in format % args)
        print(f"{self.address_string()} - {line}")
