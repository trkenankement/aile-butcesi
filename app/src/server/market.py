"""İnternetten kur ve fiyat okuma (Merkez Bankası, TEFAS, Yahoo, CoinGecko)."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import http.client
import urllib.error
import urllib.request
import xml.etree.ElementTree as ElementTree
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import config
import vault
from access import ApiError
from config import APP_VERSION
from db import database
from fields import MAX_SCALED, div_round, require_object

def open_market(request: urllib.request.Request):
    """Yeni bir fiyat kaynağı eklense de çevrimdışı kullanım tercihini koru."""
    if not config.MARKET_ENABLED:
        raise ApiError(403, "Çevrimdışı modda internetten veri alınamaz.")
    return urllib.request.urlopen(request, timeout=10)


# ---- Yatırımlar ----
PRICE_SOURCES = {"elle", "tefas", "yahoo", "coingecko"}


PRICE_CODE_PATTERNS = {"tefas": re.compile(r"[A-Z0-9]{2,6}"), "yahoo": re.compile(r"[A-Z0-9][A-Z0-9.=^-]{0,19}"),
                       "coingecko": re.compile(r"[a-z0-9][a-z0-9-]{0,79}")}


PRICE_CODE_HINTS = {"tefas": "TEFAS fon kodu 2-6 harf ya da rakam olmalıdır (örn. AFT)",
                    "yahoo": "Yahoo Finance sembolü girilmelidir (örn. THYAO.IS, VOO)",
                    "coingecko": "CoinGecko kimliği küçük harf ve tire olmalıdır (örn. bitcoin)"}


CURRENCIES = {"TRY", "USD", "EUR", "GBP"}


def base_currency(connection) -> str:
    """Ailenin para birimi; bütün tutarlar ve kurlar buna göredir."""
    row = connection.execute("SELECT currency FROM household WHERE id = 1").fetchone()
    return row[0] if row else "TRY"


def rates_in(base: str, lira: dict[str, int]) -> dict[str, int]:
    """Merkez Bankası'nın TL kurlarını (1 birim = TL) ailenin parasına çevirir."""
    if base == "TRY":
        return lira
    if base not in lira:
        raise PriceError(f"Merkez Bankası dosyasında {base} kuru yok")
    return {code: div_round(value * MICRO, lira[base]) for code, value in {**lira, "TRY": MICRO}.items() if code != base}


MICRO = 1_000_000


def clean_price_source(price_source: object, raw_code: object, currency: str) -> str | None:
    """Fiyat kaynağı ve kaynaktaki kod; elle girilen fiyatta kod yoktur."""
    if price_source not in PRICE_SOURCES:
        raise ApiError(400, "Fiyat kaynağı elle, TEFAS, Yahoo Finance ya da CoinGecko olmalıdır")
    if price_source == "elle":
        return None
    raw = raw_code.strip() if isinstance(raw_code, str) else ""
    price_code = raw.lower() if price_source == "coingecko" else raw.upper()
    if not PRICE_CODE_PATTERNS[price_source].fullmatch(price_code):
        raise ApiError(400, PRICE_CODE_HINTS[price_source])
    if price_source == "tefas" and currency != "TRY":
        raise ApiError(400, "TEFAS fon fiyatları TL'dir; varlığın para birimi TRY olmalıdır")
    return price_code


# Merkez Bankası günlük kurları: hafta sonu ve tatilde son iş gününün dosyası gelir.
# Test ve çevrimdışı deneme için ortam değişkeniyle başka bir adres (ör. file://) verilebilir.
TCMB_URL = os.environ.get("AILE_BUTCESI_TCMB_URL", "https://www.tcmb.gov.tr/kurlar/today.xml")


TCMB_SOURCE = "TCMB"


TCMB_MAX_BYTES = 512 * 1024


TCMB_AUTO_INTERVAL = 3 * 60 * 60  # başarılı alımdan sonra kendiliğinden deneme en fazla 3 saatte bir


TCMB_RETRY_INTERVAL = 15 * 60  # başarısız denemeden sonra 15 dakikada bir


TURKEY_TZ = timezone(timedelta(hours=3))  # Türkiye 2016'dan beri yaz saati uygulamıyor


TCMB_STATE: dict[str, object] = {"last_attempt": 0.0, "last_error": None, "last_success": None, "running": False}


TCMB_LOCK = threading.Lock()


class PriceError(ValueError):
    """Kullanıcıya gösterilecek kısa neden."""


def read_within(response, limit: int) -> bytes:
    """Yanıtı boyut ve toplam süre sınırıyla okur."""
    until = time.monotonic() + READ_DEADLINE
    parts, size = [], 0
    while True:
        part = response.read1(65536) if hasattr(response, "read1") else response.read(65536)
        if not part:
            return b"".join(parts)
        parts.append(part)
        size += len(part)
        if size > limit:
            raise PriceError("yanıt beklenenden büyük")
        if time.monotonic() > until:
            raise TimeoutError("yanıt çok uzun sürdü")


def read_tcmb_xml() -> bytes:
    """today.xml dosyasını indirir (testlerde değiştirilir)."""
    request = urllib.request.Request(TCMB_URL, headers={"User-Agent": "aile-butcesi"})
    with open_market(request) as response:
        return read_within(response, TCMB_MAX_BYTES)


def parse_tcmb(body: bytes) -> tuple[str, dict[str, int]]:
    """Kur tarihini ve USD, EUR, GBP için döviz alış kurunu (1 birim = TL, milyonda bir) döner."""
    # Varlık (entity) tanımı içeren dosya ayrıştırılmaz; Merkez Bankası dosyasında yoktur.
    if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise ValueError("kur dosyası beklenmeyen biçimde")
    root = ElementTree.fromstring(body)
    raw_date = root.get("Tarih") or ""
    try:
        rate_date = datetime.strptime(raw_date, "%d.%m.%Y").date()
    except ValueError:
        raise ValueError("kur dosyasında tarih okunamadı") from None
    today = datetime.now(TURKEY_TZ).date()
    if rate_date > today or rate_date < today - timedelta(days=14):
        raise ValueError("kur dosyasının tarihi beklenen aralıkta değil")
    rates: dict[str, int] = {}
    for currency in root.iter("Currency"):
        code = currency.get("CurrencyCode") or currency.get("Kod")
        if code not in ("USD", "EUR", "GBP"):
            continue
        try:
            unit = int((currency.findtext("Unit") or "1").strip())
            value = Decimal((currency.findtext("ForexBuying") or "").strip())
        except (ValueError, InvalidOperation):
            continue
        if unit <= 0 or not value.is_finite() or value <= 0:
            continue
        micro = int((value * MICRO / unit).to_integral_value())
        if 0 < micro <= MAX_SCALED:
            rates[code] = micro
    if not rates:
        raise ValueError("kur dosyasında USD, EUR ya da GBP bulunamadı")
    return rate_date.isoformat(), rates


def fetch_tcmb(automatic: bool) -> dict[str, object]:
    """Kurları alır ve kaydeder. Kendiliğinden çağrı kapalıysa hiç, yakın zamanda denendiyse yeniden denenmez.
    İndirme kilit dışında yapılır; aynı anda ikinci bir alım başlatılmaz."""
    with TCMB_LOCK:
        if TCMB_STATE["running"]:
            if automatic:
                return {"skipped": "alım sürüyor", **tcmb_status()}
            raise ApiError(409, "Kurlar şu anda alınıyor; birkaç saniye sonra yeniden deneyin.")
        if automatic:
            with database() as connection:
                row = connection.execute("SELECT auto_fx FROM household WHERE id = 1").fetchone()
            if row is not None and not row["auto_fx"]:
                return {"skipped": "kapalı", **tcmb_status()}
            interval = TCMB_RETRY_INTERVAL if TCMB_STATE["last_error"] else TCMB_AUTO_INTERVAL
            # Saati geri alınan cihazda son deneme gelecekte görünür; yok sayılır.
            if 0 <= time.time() - float(TCMB_STATE["last_attempt"]) < interval:
                return {"skipped": "yakın zamanda denendi", **tcmb_status()}
        TCMB_STATE["last_attempt"] = time.time()
        TCMB_STATE["running"] = True
    try:
        try:
            rate_date, lira = parse_tcmb(read_tcmb_xml())
        except urllib.error.HTTPError as error:
            reason = source_problem("Merkez Bankası", error)
            TCMB_STATE["last_error"] = reason
            raise ApiError(502, f"{reason}. Kurları elle de girebilirsiniz.") from None
        except Exception as error:  # bağlantı ve ayrıştırma aynı kullanıcı mesajına iner
            print(f"Merkez Bankası kurları alınamadı: {type(error).__name__}", file=sys.stderr)
            TCMB_STATE["last_error"] = "Merkez Bankası kurları alınamadı"
            raise ApiError(502, "Merkez Bankası kurları alınamadı; internet bağlantısını kontrol edip yeniden deneyin. "
                                "Kurları elle de girebilirsiniz.") from None
        kept_manual = []
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                base = base_currency(connection)
                rates = rates_in(base, lira)
                from currency_projection import validate_market_rate
                import clock
                for currency, rate in rates.items():
                    if not 0 < rate <= MAX_SCALED:
                        raise PriceError("Alınan kur güvenli sayısal sınırın dışında")
                    # A manual quote for this date will not be overwritten.
                    manual = connection.execute(
                        "SELECT 1 FROM fx_rates WHERE currency=? AND rate_date=? AND source='elle'",
                        (currency,rate_date)).fetchone()
                    if manual:
                        kept_manual.append(currency)
                        continue
                    try:
                        validate_market_rate(connection,currency,rate_date,rate,clock.today().isoformat())
                    except ApiError as error:
                        raise PriceError(str(error)) from None
                    # Aynı gün için elle girilmiş kur korunur.
                    cursor = connection.execute(
                        "INSERT INTO fx_rates (currency, rate_date, rate_micro, source) VALUES (?, ?, ?, ?)"
                        " ON CONFLICT (currency, rate_date) DO UPDATE SET rate_micro = excluded.rate_micro, source = excluded.source"
                        " WHERE fx_rates.source <> 'elle'", (currency, rate_date, rate, TCMB_SOURCE))
                    if cursor.rowcount == 0:
                        kept_manual.append(currency)
        except PriceError as error:
            TCMB_STATE["last_error"] = str(error)
            raise ApiError(502, f"{error}. Kurları elle de girebilirsiniz.") from None
        except vault.AnyError:
            TCMB_STATE["last_error"] = "Kurlar kaydedilemedi (veritabanı meşgul)"
            raise ApiError(503, "Kurlar alındı ama kaydedilemedi; birkaç saniye sonra yeniden deneyin.") from None
        TCMB_STATE["last_error"] = None
        TCMB_STATE["last_success"] = datetime.now().astimezone().isoformat(timespec="seconds")
        return {"rate_date": rate_date, "rates": rates, "kept_manual": kept_manual,
                "missing": sorted(CURRENCIES - {base} - set(rates)), **tcmb_status()}
    finally:
        TCMB_STATE["running"] = False


def tcmb_status() -> dict[str, object]:
    return {"last_error": TCMB_STATE["last_error"], "last_success": TCMB_STATE["last_success"]}


# Merkez Bankası'nın "Tüketici Fiyatları" sayfası (TÜİK TÜFE): her ay için yıllık ve aylık yüzde değişim. Anahtar istemez.
TUFE_URL = os.environ.get("AILE_BUTCESI_TUFE_URL", "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/"
                          "Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari")
TUFE_MAX_BYTES = 2 * 1024 * 1024
TUFE_ROW = re.compile(r"<tr[^>]*>\s*<td[^>]*>\s*(\d{2})-(\d{4})\s*</td>\s*<td[^>]*>\s*(-?\d+(?:\.\d+)?)\s*</td>"
                      r"\s*<td[^>]*>\s*(-?\d+(?:\.\d+)?)\s*</td>")


def read_tufe_page() -> bytes:
    """Enflasyon sayfasını indirir (testlerde değiştirilir)."""
    request = urllib.request.Request(TUFE_URL, headers={"User-Agent": "aile-butcesi"})
    with open_market(request) as response:
        return read_within(response, TUFE_MAX_BYTES)


def twelve_month_average(body: bytes, year: int) -> tuple[int, str]:
    """Yılın "on iki aylık ortalamalara göre" TÜFE değişimi (onbinde) ve hangi aya kadar olduğu.
    Aylık değişimlerden endeks kurulur; son 12 ayın ortalaması bir önceki 12 ayınkine bölünür."""
    monthly: dict[tuple[int, int], Decimal] = {}
    for month, row_year, _, change in TUFE_ROW.findall(body.decode("utf-8", "replace")):
        monthly[(int(row_year), int(month))] = Decimal(change)
    months = [month for (row_year, month) in monthly if row_year == year]
    if not months:
        raise PriceError(f"Merkez Bankası sayfasında {year} yılı yok")
    last = year * 12 + max(months) - 1
    wanted = [divmod(number, 12) for number in range(last - 23, last + 1)]
    index, level = [], Decimal(100)
    for row_year, month in wanted:
        change = monthly.get((row_year, month + 1))
        if change is None or not Decimal(-50) < change < Decimal(100):
            raise PriceError(f"{year} yılı ortalaması için yeterli ay yok")
        level *= 1 + change / 100
        index.append(level)
    rate = int(((sum(index[12:]) / sum(index[:12]) - 1) * 10000).to_integral_value())
    return rate, f"{year}-{max(months):02d}"


def fetch_inflation(payload: object) -> dict[str, object]:
    """Yılın enflasyonunu Merkez Bankası'ndan alır; yıl bitmediyse açıklanan son aya kadarki ortalamadır."""
    year = require_object(payload).get("year")
    if isinstance(year, bool) or not isinstance(year, int) or not 2000 <= year <= 2100:
        raise ApiError(400, "Yıl 2000-2100 aralığında olmalıdır")
    try:
        rate, through = twelve_month_average(read_tufe_page(), year)
    except PriceError as error:
        raise ApiError(502, f"{error}. Oranı elle yazabilirsiniz.") from None
    except (OSError, http.client.HTTPException) as error:
        raise ApiError(502, f"{source_problem('Merkez Bankası', error)}. Oranı elle yazabilirsiniz.") from None
    with database() as connection:
        connection.execute("INSERT INTO inflation_rates (year, rate_bp) VALUES (?, ?)"
                           " ON CONFLICT (year) DO UPDATE SET rate_bp = excluded.rate_bp", (year, rate))
    return {"year": year, "rate_bp": rate, "through": through}


PRICE_SCALE = 10 ** 10  # price_e10 = birim fiyat × 10^10 (çok ucuz kripto ve 6 ondalıklı fonlar için)


PRICE_E10_PER_MINOR = PRICE_SCALE // 100


PRICE_E10_MAX = 9_000_000_000_000_000_000  # SQLite 64 bit sınırının altında


PRICE_MAX_BYTES = 512 * 1024


PRICE_MAX_AGE_DAYS = 14


TEFAS_URL = os.environ.get("AILE_BUTCESI_TEFAS_URL", "https://www.tefas.gov.tr/api/funds/fonFiyatBilgiGetir")


YAHOO_URL = os.environ.get("AILE_BUTCESI_YAHOO_URL", "https://query1.finance.yahoo.com/v8/finance/chart/{code}?range=5d&interval=1d")


COINGECKO_URL = os.environ.get(
    "AILE_BUTCESI_COINGECKO_URL",
    "https://api.coingecko.com/api/v3/simple/price?ids={code}&vs_currencies={currency}&include_last_updated_at=true&precision=full")


PRICE_SOURCE_LABELS = {"tefas": "TEFAS", "yahoo": "Yahoo Finance", "coingecko": "CoinGecko"}


# Uygulama kendini olduğu gibi tanıtır; bir kaynak isteği geri çevirirse o varlık için hata gösterilir.
# HTTP başlığında Türkçe harf gönderilemez; yalnız ASCII kullanın, yoksa her fiyat isteği düşer.
CLIENT_HEADERS = {"User-Agent": f"aile-butcesi/{APP_VERSION}", "Accept": "application/json"}


PRICE_STATE: dict[str, object] = {"last_attempt": 0.0, "last_error": None, "last_success": None, "running": False, "failed": [],
                                  "all_failed": False}


PRICE_LOCK = threading.Lock()


# Bir kaynağın yanıtı en çok bu kadar sürer; damla damla gelen yanıt öteki fiyatları bekletmesin.
READ_DEADLINE = 20


def http_read(url: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> bytes:
    """Bir fiyat kaynağını okur (testlerde değiştirilir)."""
    request = urllib.request.Request(url, data=data, headers={**CLIENT_HEADERS, **(headers or {})})
    with open_market(request) as response:
        return read_within(response, PRICE_MAX_BYTES)


def source_problem(label: str, error: Exception) -> str:
    """Kaynak yanıt vermediğinde kullanıcıya gösterilecek neden: engel, kota, arıza ya da bağlantı."""
    if isinstance(error, urllib.error.HTTPError):
        if error.code == 429:
            return f"{label} çok sık istek aldığını söylüyor; bir süre sonra yeniden deneyin"
        if error.code >= 500:
            return f"{label} şu anda arızalı (HTTP {error.code}); daha sonra yeniden deneyin"
        return f"{label} isteği geri çevirdi (HTTP {error.code})"
    return f"{label} kaynağına ulaşılamadı"


def checked_price(value: object, day: date) -> tuple[str, int]:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise PriceError("fiyat okunamadı") from None
    if not number.is_finite() or number <= 0:
        raise PriceError("fiyat okunamadı")
    today = datetime.now(TURKEY_TZ).date()
    if day > today + timedelta(days=1) or day < today - timedelta(days=PRICE_MAX_AGE_DAYS):
        raise PriceError(f"son {PRICE_MAX_AGE_DAYS} günde fiyat yok")
    scaled = int((number * PRICE_SCALE).to_integral_value())
    if not 0 < scaled <= PRICE_E10_MAX:
        raise PriceError("fiyat beklenen aralıkta değil")
    return min(day, today).isoformat(), scaled


def json_object(body: bytes) -> dict:
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise PriceError("yanıt okunamadı") from None
    if not isinstance(data, dict):
        raise PriceError("yanıt okunamadı")
    return data


def tefas_day(value: object) -> date:
    """TEFAS tarihi "2026-12-24" biçiminde verir; "24.12.2026" da okunur."""
    text = str(value)[:10]
    return datetime.strptime(text, "%d.%m.%Y" if "." in text else "%Y-%m-%d").date()


def price_from_tefas(code: str, currency: str) -> tuple[str, int]:
    """Fonun son bir aylık fiyat listesinden en yenisini alır."""
    body = http_read(TEFAS_URL.replace("{code}", quote(code, safe="")),
                     json.dumps({"fonKodu": code, "dil": "TR", "periyod": 1}).encode(), {"Content-Type": "application/json"})
    rows = json_object(body).get("resultList")
    best = None
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or str(row.get("fonKodu") or code).upper() != code:
            continue
        try:
            day = tefas_day(row.get("tarih"))
        except ValueError:
            continue
        if row.get("fiyat") and (best is None or day > best[0]):
            best = (day, row["fiyat"])
    if best is None:
        raise PriceError("TEFAS'ta bu kodla son günlerde fiyat yok")
    price = best[1]
    if isinstance(price, str) and "," in price:  # "1.234,567890" biçimi
        price = price.replace(".", "").replace(",", ".")
    return checked_price(price, best[0])


def price_from_yahoo(code: str, currency: str) -> tuple[str, int]:
    try:
        body = http_read(YAHOO_URL.replace("{code}", quote(code, safe="")))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise PriceError("Yahoo Finance'te bu sembol yok") from None
        raise
    chart = json_object(body).get("chart")
    results = chart.get("result") if isinstance(chart, dict) else None
    meta = results[0].get("meta") if isinstance(results, list) and results and isinstance(results[0], dict) else None
    if not isinstance(meta, dict) or meta.get("regularMarketPrice") is None:
        raise PriceError("Yahoo Finance'te bu sembol yok")
    if meta.get("currency") != currency:
        raise PriceError(f"Yahoo Finance fiyatı {meta.get('currency') or 'bilinmeyen'} para biriminde, varlık {currency}")
    try:
        moment = int(meta.get("regularMarketTime")) + int(meta.get("gmtoffset") or 0)
        day = datetime.fromtimestamp(moment, timezone.utc).date()
    except (TypeError, ValueError, OverflowError, OSError):
        raise PriceError("fiyat tarihi okunamadı") from None
    return checked_price(meta["regularMarketPrice"], day)


def price_from_coingecko(code: str, currency: str) -> tuple[str, int]:
    body = http_read(COINGECKO_URL.replace("{code}", quote(code, safe="")).replace("{currency}", currency.lower()))
    item = json_object(body).get(code)
    if not isinstance(item, dict) or item.get(currency.lower()) is None:
        raise PriceError("CoinGecko'da bu kimlik yok")
    try:
        day = datetime.fromtimestamp(int(item.get("last_updated_at")), TURKEY_TZ).date()
    except (TypeError, ValueError, OverflowError, OSError):
        raise PriceError("fiyat tarihi okunamadı") from None
    return checked_price(item[currency.lower()], day)


PRICE_READERS = {"tefas": price_from_tefas, "yahoo": price_from_yahoo, "coingecko": price_from_coingecko}


def check_price(payload: object) -> dict[str, object]:
    """Kaydetmeden dener: seçilen kaynak bu kodla fiyat veriyor mu."""
    payload = require_object(payload)
    source = payload.get("price_source")
    currency = payload.get("currency", "TRY")
    if currency not in CURRENCIES:
        raise ApiError(400, "Para birimi TRY, USD, EUR ya da GBP olmalıdır")
    code = clean_price_source(source, payload.get("price_code"), currency)
    if code is None:
        raise ApiError(400, "Elle girilen fiyatta denenecek kod yoktur")
    label = PRICE_SOURCE_LABELS[source]
    try:
        price_date, scaled = PRICE_READERS[source](code, currency)
    except PriceError as error:
        raise ApiError(502, str(error)) from None
    except (OSError, http.client.HTTPException) as error:
        raise ApiError(502, source_problem(label, error)) from None
    except Exception:
        raise ApiError(502, f"{label} yanıtı işlenemedi") from None
    return {"price_code": code, "price_date": price_date, "price_e10": scaled, "source": label}


def fetch_prices(automatic: bool, asset_id: int | None = None) -> dict[str, object]:
    """Fiyat kaynağı seçilmiş etkin varlıkların fiyatını alır. Bir varlıktaki hata diğerlerini durdurmaz;
    aynı gün elle girilmiş fiyat korunur. asset_id verilirse yalnız yeni eklenen o varlık sorulur. Zamanlama ve kilit Merkez Bankası kurlarıyla aynı kurala uyar."""
    with PRICE_LOCK:
        if PRICE_STATE["running"]:
            if automatic:
                return {"skipped": "alım sürüyor", **prices_status()}
            raise ApiError(409, "Fiyatlar şu anda alınıyor; birkaç saniye sonra yeniden deneyin.")
        with database() as connection:
            household = connection.execute("SELECT auto_fx FROM household WHERE id = 1").fetchone()
            assets = [dict(row) for row in connection.execute(
                "SELECT id, name, currency, price_source, price_code FROM assets WHERE price_source <> 'elle'"
                # Elde kalan varlık pasif de olsa değeri güncellenir; tamamı satılmış varlık sorulmaz.
                " AND CASE WHEN EXISTS (SELECT 1 FROM investment_trades WHERE asset_id = assets.id)"
                " THEN (SELECT SUM(CASE WHEN trade_type IN ('buy', 'bonus') THEN quantity_micro WHEN trade_type IN ('sell', 'merge')"
                " THEN -quantity_micro ELSE 0 END) FROM investment_trades WHERE asset_id = assets.id) > 0 ELSE active = 1 END"
                " AND (:id IS NULL OR id = :id) ORDER BY name", {"id": asset_id})]
        if not assets:
            if asset_id is None:
                PRICE_STATE.update(failed=[], last_error=None, all_failed=False)
            return {"updated": [], "kept_manual": [], "failed": [], **prices_status()}
        if automatic:
            if household is not None and not household["auto_fx"]:
                return {"skipped": "kapalı", **prices_status()}
            # Bir varlığın kodu yanlışsa diğerleri yüzünden sık deneme yapılmaz; yalnızca hiçbiri alınamadıysa 15 dakikada bir.
            interval = TCMB_RETRY_INTERVAL if PRICE_STATE["all_failed"] else TCMB_AUTO_INTERVAL
            if asset_id is None and 0 <= time.time() - float(PRICE_STATE["last_attempt"]) < interval:
                return {"skipped": "yakın zamanda denendi", **prices_status()}
        if asset_id is None:
            PRICE_STATE["last_attempt"] = time.time()
        PRICE_STATE["running"] = True
    try:
        fetched, failed = [], []
        silent: dict[str, int] = {}  # art arda iki kez yanıt vermeyen kaynağın öteki varlıkları bu turda beklenmez
        for asset in assets:
            label = PRICE_SOURCE_LABELS[asset["price_source"]]
            try:
                if not asset["price_code"]:
                    raise PriceError("kaynaktaki kodu girilmemiş")
                if silent.get(label, 0) >= 2:
                    raise PriceError(f"{label} yanıt vermediği için sorulmadı")
                price_date, scaled = PRICE_READERS[asset["price_source"]](asset["price_code"], asset["currency"])
                fetched.append((asset, price_date, scaled))
                silent[label] = 0
            except PriceError as error:
                failed.append({"name": asset["name"], "error": str(error)})
            except (OSError, http.client.HTTPException) as error:  # ağ, zaman aşımı, yarım yanıt
                reason = source_problem(label, error)
                if not isinstance(error, urllib.error.HTTPError) or error.code in (403, 429) or error.code >= 500:
                    silent[label] = silent.get(label, 0) + 1
                failed.append({"name": asset["name"], "error": reason})
            except Exception:
                failed.append({"name": asset["name"], "error": f"{label} yanıtı işlenemedi"})
        updated, kept_manual = [], []
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                for asset, price_date, scaled in fetched:
                    # Alım sürerken silinen ya da kaynağı değişen varlık atlanır; ötekilerin fiyatı kaydedilir.
                    if connection.execute("SELECT 1 FROM assets WHERE id = ? AND currency = ? AND price_source = ? AND price_code = ?",
                                          (asset["id"], asset["currency"], asset["price_source"], asset["price_code"])).fetchone() is None:
                        continue
                    cursor = connection.execute(
                        "INSERT INTO asset_prices (asset_id, price_date, price_minor, price_e10, source) VALUES (?, ?, ?, ?, ?)"
                        " ON CONFLICT (asset_id, price_date) DO UPDATE SET price_minor = excluded.price_minor,"
                        " price_e10 = excluded.price_e10, source = excluded.source WHERE asset_prices.source <> 'elle'",
                        (asset["id"], price_date, max(1, div_round(scaled, PRICE_E10_PER_MINOR)), scaled,
                         PRICE_SOURCE_LABELS[asset["price_source"]]))
                    if cursor.rowcount:
                        updated.append({"name": asset["name"], "price_date": price_date})
                    else:
                        kept_manual.append(asset["name"])
        except vault.AnyError:
            PRICE_STATE["last_error"] = "Fiyatlar kaydedilemedi (veritabanı meşgul)"
            raise ApiError(503, "Fiyatlar alındı ama kaydedilemedi; birkaç saniye sonra yeniden deneyin.") from None
        if asset_id is not None:
            return {"updated": updated, "kept_manual": kept_manual, "failed": failed, **prices_status()}
        PRICE_STATE["failed"] = failed
        PRICE_STATE["all_failed"] = bool(failed) and not fetched
        PRICE_STATE["last_error"] = (f"{len(failed)} varlığın fiyatı alınamadı: " + ", ".join(item["name"] for item in failed)) if failed else None
        if fetched:
            PRICE_STATE["last_success"] = datetime.now().astimezone().isoformat(timespec="seconds")
        return {"updated": updated, "kept_manual": kept_manual, "failed": failed, **prices_status()}
    finally:
        PRICE_STATE["running"] = False


def prices_status() -> dict[str, object]:
    return {"last_error": PRICE_STATE["last_error"], "last_success": PRICE_STATE["last_success"], "failed": PRICE_STATE["failed"]}
