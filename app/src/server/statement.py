"""Banka ve kart ekstresi: CSV, Excel (.xlsx) ya da bankaların .xls adıyla verdiği HTML tablo okunur, satırlar işleme çevrilir."""

from __future__ import annotations

import csv
import io
import itertools
import re
import sqlite3
import threading
import unicodedata
import zipfile
from datetime import date, timedelta
from html.parser import HTMLParser
from xml.etree import ElementTree

import access
from access import ApiError
from fields import MAX_AMOUNT_MINOR, MAX_DATE, MIN_DATE, TRANSACTION_QUERY, clean_int, require_object, turkish_fold, visible
from market import base_currency
from writes import apply_write

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 10 * 1024 * 1024
MAX_ROWS = 1000
MAX_LINES = MAX_ROWS * 3  # başlık, toplam ve açıklama satırlarıyla birlikte; boş satır sayılmaz
MAX_DEPTH = 100
READ_WAIT_SECONDS = 30
MAX_COLUMNS = 40
MAX_TAGS = 300_000  # 1.000 satırlık HTML ekstre bunun çok altındadır
MAX_IMPORT_BYTES = 1024 * 1024
NEAR_DAYS = 3  # banka işlemi birkaç gün sonra yazabilir
UNREADABLE = "Dosya okunamadı. Bankanızdan CSV ya da Excel (.xlsx) olarak indirip yeniden deneyin"

MONTHS = {name: number for number, name in enumerate(
    ("oca", "şub", "mar", "nis", "may", "haz", "tem", "ağu", "eyl", "eki", "kas", "ara"), 1)}
MONTHS.update({name: number for number, name in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)})
SLASH_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?!\d)")
# Başlık satırındaki sözcükler; önce yazılan önce aranır.
HEADERS = {
    "date": ("işlem tarihi", "tarih", "date"),
    "text": ("açıklama", "işlem adı", "işyeri", "üye işyeri", "detay", "description", "işlem"),
    "out": ("borç", "çıkan", "çekilen", "harcama tutarı", "debit", "paid out", "money out", "withdrawal"),
    "in": ("alacak", "giren", "yatan", "credit", "paid in", "money in", "deposit"),
    "amount": ("işlem tutarı", "tutar", "miktar", "amount"),
}
CURRENCY_MARKS = {"TRY": "TL|TRY|₺", "USD": r"USD|\$", "EUR": "EURO?|€", "GBP": "GBP|£"}
CURRENCY_HEADINGS = ("para birimi", "döviz", "currency", "pb", "ccy")
# Harcamanın yapıldığı paradaki ilk tutar; yanında asıl tutar sütunu varsa o okunur.
ORIGINAL_HEADINGS = ("döviz", "orijinal", "orjinal", "yurt dışı", "yurtdışı", "yabancı", "original", "foreign")
# Tutarı işaretsiz yazan ekstrede yönü gösteren ayrı sütunun değerleri.
MONEY_OUT = ("b", "borç", "d", "dr", "debit", "çıkan", "çıkış", "giden", "gider")
MONEY_IN = ("a", "alacak", "c", "cr", "credit", "giren", "giriş", "gelen", "gelir")


# Dosya okumak bellek ister; küçük cihazda birkaç kişi birlikte yüklese de dosyalar sırayla okunur.
_reading = threading.Lock()


# ---- Dosyayı satırlara çevirme ----
def table_of(body: bytes) -> list[list[object]]:
    """Dosyanın satırları; hücreler metin, Excel'deki sayılar sayı olarak gelir."""
    if not _reading.acquire(timeout=READ_WAIT_SECONDS):
        raise ApiError(503, "Uygulama meşgul; birazdan yeniden deneyin")
    try:
        return read_table(body)
    finally:
        _reading.release()


def too_large() -> ApiError:
    return ApiError(413, "Dosya çok büyük; daha kısa bir dönem indirin")


def filled(row: list[object]) -> bool:
    return any(str(cell).strip() for cell in row)


def read_table(body: bytes) -> list[list[object]]:
    if body[:4] == b"PK\x03\x04":
        return read_xlsx(body)
    if body[:4] == b"\xd0\xcf\x11\xe0":
        raise ApiError(400, "Eski Excel biçimi (.xls) okunamıyor. Dosyayı Excel'de açıp .xlsx ya da CSV olarak kaydedin")
    if body[:5] == b"%PDF-":
        raise ApiError(400, "PDF okunamıyor. Bankanızdan CSV ya da Excel (.xlsx) olarak indirin")
    text = decode(body)
    if re.search(r"<t(able|r)\b", text[:200_000], re.IGNORECASE):
        if text.count("<") > MAX_TAGS:
            raise too_large()
        reader = HtmlTable()
        reader.feed(text)
        return reader.rows
    return read_csv(text)


def decode(body: bytes) -> str:
    if body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return body.decode("utf-16", "replace")
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("cp1254", "replace")  # Türkçe Windows


def read_csv(text: str) -> list[list[object]]:
    tables = []
    for delimiter in ";\t,|":
        try:
            rows = (row[:MAX_COLUMNS] for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
            tables.append(list(itertools.islice(filter(filled, rows), MAX_LINES + 1)))
        except csv.Error:
            continue

    def score(rows: list[list[object]], width: int) -> int:
        return sum(1 for row in rows if len(row) >= width and any(to_date(cell) or to_date(cell, True) for cell in row)
                   and (width > 2 or any(to_minor(cell) is not None for cell in row)))
    # Açıklaması olmayan iki sütunlu dosya, ancak daha geniş bir tablo çıkmıyorsa kabul edilir.
    for width in (3, 2):
        best = max(tables, key=lambda rows: score(rows, width), default=[])
        if score(best, width):
            if len(best) > MAX_LINES:
                raise too_large()
            return best
    return []


class HtmlTable(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[object]] = []
        self.cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self.close_cell()
            self.cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th", "tr", "table"):
            self.close_cell()

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)

    def close_cell(self) -> None:
        if self.cell is not None and self.rows:
            self.rows[-1].append(" ".join("".join(self.cell).split()))
        self.cell = None


def read_xlsx(body: bytes) -> list[list[object]]:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            wanted = {info.filename: info for info in archive.infolist() if info.filename == "xl/sharedStrings.xml"
                      or re.fullmatch(r"xl/worksheets/[^/]+\.xml", info.filename)}
            if sum(info.file_size for info in wanted.values()) > MAX_UNPACKED_BYTES:
                raise too_large()
            shared = wanted.pop("xl/sharedStrings.xml", None)
            strings = parse_xml(archive.read(shared), SharedStrings()) if shared else []
            best: list[list[object]] = []
            for name in sorted(wanted):
                best = max(best, parse_xml(archive.read(wanted[name]), SheetRows(strings)), key=len)
            return best
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, RuntimeError, OSError, EOFError):
        raise ApiError(400, UNREADABLE) from None


def parse_xml(data: bytes, reader: SharedStrings) -> list:
    # Excel bu bildirimleri yazmaz; bellek şişiren iç içe tanımlar buradan gelir.
    if b"\x00" in data[:200] or b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ApiError(400, UNREADABLE)
    parser = ElementTree.XMLParser(target=reader)
    parser.feed(data)
    return parser.close()


class SharedStrings:
    """Excel'in ortak metinleri. Dosya, ağaç kurulmadan baştan sona okunur; bellekte yalnız sonuç kalır."""
    item = "si"

    def __init__(self) -> None:
        self.found: list = []
        self.pieces: list[str] | None = None  # okunan metnin ya da hücrenin parçaları
        self.wanted = "t"  # metni alınacak etiket
        self.taking = False
        self.depth = self.phonetic = 0

    def start(self, tag: str, attributes: dict[str, str]) -> None:
        name = local(tag)
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise ApiError(400, UNREADABLE)
        if name == self.item:
            self.pieces = []
        elif name == "rPh":  # okunuş yardımı metne katılmaz
            self.phonetic += 1
        self.taking = name == self.wanted and self.pieces is not None and not self.phonetic

    def data(self, text: str) -> None:
        if self.taking:
            self.pieces.append(text)

    def end(self, tag: str) -> None:
        name = local(tag)
        self.depth -= 1
        self.taking = False
        if name == "rPh":
            self.phonetic -= 1
        elif name == self.item and self.pieces is not None:
            self.finish("".join(self.pieces))
            self.pieces = None

    def finish(self, text: str) -> None:
        self.found.append(text)

    def close(self) -> list:
        return self.found


class SheetRows(SharedStrings):
    """Bir sayfanın dolu satırları."""
    item = "c"

    def __init__(self, strings: list[str]) -> None:
        super().__init__()
        self.strings = strings
        self.row: list[object] | None = None
        self.kind, self.place, self.past_end = "n", 0, False

    def start(self, tag: str, attributes: dict[str, str]) -> None:
        name = local(tag)
        if name == "row":
            self.row, self.past_end = [], False
        elif name == "c" and self.row is not None:
            self.kind = attributes.get("t") or "n"
            self.wanted = "t" if self.kind == "inlineStr" else "v"
            self.place = len(self.row)
            if letters := re.match(r"[A-Z]{1,3}", attributes.get("r") or ""):
                self.place = 0
                for letter in letters.group():
                    self.place = self.place * 26 + ord(letter) - 64
                self.place -= 1
        super().start(tag, attributes)

    def end(self, tag: str) -> None:
        super().end(tag)
        if local(tag) == "row" and self.row is not None:
            if filled(self.row):
                self.found.append(self.row)
                if len(self.found) > MAX_LINES:
                    raise too_large()
            self.row = None

    def finish(self, text: str) -> None:
        self.past_end = self.past_end or self.place >= MAX_COLUMNS
        if self.row is None or self.past_end:
            return
        self.row += [""] * (self.place + 1 - len(self.row))
        self.row[self.place] = cell_value(self.kind, text, self.strings)


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def cell_value(kind: str, value: str, strings: list[str]) -> object:
    try:
        if kind == "s":
            return strings[int(value)]
        if kind == "n" and value:
            number = float(value)
            return number if abs(number) < 1e15 else ""
    except (ValueError, IndexError):
        return ""
    return value


# ---- Hücreleri anlama ----
def heading(value: object) -> str:
    """Başlık karşılaştırması: büyük harfli İngilizce başlıkta I, Türkçe kuralla ı olur; ikisi bir sayılır."""
    return turkish_fold(str(value)).replace("ı", "i").strip()


DIRECTIONS = {**{heading(word): -1 for word in MONEY_OUT}, **{heading(word): 1 for word in MONEY_IN}}


def month_first(table: list[list[object]]) -> bool:
    """Eğik çizgili tarihler ay/gün/yıl mı yazılmış? Dosyada ikinci sayı 12'yi aşıyor ve ilki hiç aşmıyorsa öyledir."""
    second = False
    for row in table:
        for cell in row:
            if isinstance(cell, str) and (match := SLASH_DATE.match(cell.strip())):
                if int(match[1]) > 12:
                    return False
                second = second or int(match[2]) > 12
    return second


def to_date(cell: object, us_order: bool = False) -> date | None:
    try:
        if isinstance(cell, float):  # Excel tarihi: 1900'den beri geçen gün
            found = date(1899, 12, 30) + timedelta(days=int(cell)) if 36526 <= cell < 73416 else None
        else:
            text = str(cell).strip()[:40]
            if match := re.match(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})(?!\d)", text) or re.fullmatch(r"(\d{4})(\d\d)(\d\d)", text):
                found = date(*map(int, match.groups()))
            elif match := re.match(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)", text):
                day, month, year = map(int, match.groups())
                if us_order and "/" in match[0]:
                    day, month = month, day
                found = date(year if year > 99 else 2000 + year, month, day)
            elif match := re.match(r"(\d{1,2})[\s-]+([^\W\d_]{3,})\.?[\s-]+(\d{4}|\d{2})(?![\d:.])", text):
                name, year = turkish_fold(match[2])[:3], int(match[3])
                found = date(year if year > 99 else 2000 + year, MONTHS[name if name in MONTHS else name.replace("ı", "i")], int(match[1]))
            elif match := re.match(r"([^\W\d_]{3,})\.?\s+(\d{1,2}),?\s+(\d{4})(?!\d)", text):
                name = turkish_fold(match[1])[:3]
                found = date(int(match[3]), MONTHS[name if name in MONTHS else name.replace("ı", "i")], int(match[2]))
            else:
                found = None
    except (ValueError, KeyError, OverflowError):
        return None
    return found if found is not None and MIN_DATE <= found <= MAX_DATE else None


def to_minor(cell: object) -> int | None:
    """Tutar, kuruş olarak. "1.234,56", "1,234.56", "-50,00 TL", "50,00-", "(50,00)" ve "50,00 B" anlaşılır.
    Binlik mi ondalık mı olduğu anlaşılmayan yazım ("1.234,567") tahmin edilmez."""
    if isinstance(cell, float):
        minor = round(cell * 100)
    else:
        text = re.sub(r"\s|['’]|₺|\$|€|£|TL|TRY|USD|EUR|GBP", "", str(cell), flags=re.IGNORECASE).translate({0x2212: "-", 0x2013: "-"})
        side = re.search(r"(?<=[.,]\d\d)\(?(B|A|DR|CR)\)?$", text, re.IGNORECASE)  # "50,00 B": borç, "50,00 (A)": alacak
        match = re.fullmatch(r"(\()?([+-])?(\d[\d.,]*|[.,]\d{1,2})([+-])?(\))?", text[:side.start()] if side else text)
        if not match:
            return None
        digits = match[3]
        tail = re.search(r"[.,](\d{1,2})$", digits)
        whole = digits[:tail.start()] if tail else digits
        if not re.fullmatch(r"\d*|[1-9]\d{0,2}(\.\d{3})+|[1-9]\d{0,2}(,\d{3})+", whole) or (tail and tail[0][0] in whole):
            return None
        minor = int(re.sub(r"\D", "", whole) or 0) * 100 + (int(tail[1].ljust(2, "0")) if tail else 0)
        if side:
            minor = -minor if direction_of(side[1]) == -1 else minor
        elif match[1] or "-" in (match[2], match[4]):
            minor = -minor
    return minor if abs(minor) <= MAX_AMOUNT_MINOR else None


def direction_of(cell: object) -> int | None:
    """"B", "Borç", "Debit": hesaptan çıkan (-1); "A", "Alacak", "Credit": hesaba giren (1)."""
    return DIRECTIONS.get(heading(cell).strip(" ()."))


def direction_column(lines: list[list[object]], names: list[str], others: list[int], headed: bool) -> int | None:
    """Her satırda yönü söyleyen sütun. Tek harfler (A, B, C, D) şube ya da sınıf da olabilir: sütunun başlığı yönü
    anlatmalı; başlığı boş bırakılmışsa iki yön de geçmelidir."""
    untitled = None
    for i in others:
        cells = [line[i] for line in lines]
        found = {direction_of(cell) for cell in cells}
        if None in found:
            continue
        if all(len(str(cell).strip(" ().")) > 2 for cell in cells) \
                or re.search(r"borç|alacak|debit|credit|[bd] ?/ ?[ac]\b|[ac] ?/ ?[bd]\b|yön|tip|tür|type", heading(names[i])):
            return i
        if headed and not names[i] and len(found) == 2 and untitled is None:
            untitled = i
    return untitled


def currency_of(cell: object) -> str | None:
    """Hücrede yazan para birimi; yazmıyorsa ya da birden çok yazıyorsa None."""
    found = [code for code, marks in CURRENCY_MARKS.items() if re.search(rf"(?<![^\W\d_])(?:{marks})(?![^\W\d_])", str(cell), re.IGNORECASE)]
    return found[0] if len(found) == 1 else None


def simple(title: str) -> str:
    """Aynı işyerinin satırlarını eşleyen ad: rakam, noktalama ve harf büyüklüğü sayılmaz."""
    return " ".join(re.sub(r"[\W\d_]+", " ", turkish_fold(title)).split())


def card_payment(title: str, incoming: bool, on_card: bool) -> bool:
    """Satır kart borcu ödemesi mi: kartın ekstresinde karta giren ödeme, banka hesabında karta giden para."""
    text = turkish_fold(title).translate(str.maketrans("ıöüşçğ", "iouscg"))
    if re.search(r"iade|iptal|banka kart", text) or incoming != on_card:
        return False
    if on_card:
        return re.search(r"odeme|tahsilat|payment", text) is not None
    return re.search(r"(kredi kart|\bkart|\bkk\b|k\.kart).*(odeme|borc|tahsilat)|ekstre.*odeme|odeme.*kredi kart", text) is not None


def into_card(title: str) -> bool:
    """Kart ekstresinde karta giren para: borç ödemesi, iade ya da iptal. Karttan ödenen fatura harcamadır."""
    text = turkish_fold(title).translate(str.maketrans("ıöüşçğ", "iouscg"))
    purchase = re.search(r"fatura|odeme (kurulus|hizmet|sistem)", text)  # "Ödeme Hizmetleri A.Ş." bir işyeridir
    return re.search(r"\b(iade|iptal|refund)", text) is not None or (not purchase and card_payment(title, True, True))


def guess_columns(table: list[list[object]], us_order: bool = False, currency: str = "TRY") -> tuple[int, dict[str, int]]:
    """Başlık satırının sırası (yoksa -1) ve hangi sütunun ne olduğu. "Döviz Tutarı" ancak başka tutar sütunu yoksa seçilir."""
    undated = None  # tarih sütununun başlığı tanınmayan tablo: tarihi içerikten bulunur
    dated = [row for row in table if any(to_date(cell, us_order) for cell in row)][:50]
    for index, row in enumerate(table[:60]):
        names = [heading(cell) for cell in row]
        found: dict[str, int] = {}
        share = next((i for i, name in enumerate(names) if heading("taksit tutar") in name and len(name) < 40 and not is_balance(name)), None)
        for key, words in HEADERS.items():
            places = [(currency_of(name) not in (None, currency) or is_original(name), order, i)
                      for order, word in enumerate(map(heading, words)) for i, name in enumerate(names)
                      if word in name and len(name) < 40 and not is_balance(name) and i not in found.values() and i != share
                      and not (key in ("out", "in") and "borç" in name and "alacak" in name)]  # "Borç/Alacak" yönü söyler
            if places:
                found[key] = min(places)[2]
        # Taksitli alışverişte o ay ödenen tutar taksittir; tek çekim satırlarında boşsa toplam tutar okunur.
        if share is not None and ("amount" not in found or (dated and all(share < len(line) and to_minor(line[share]) for line in dated))):
            found["amount"] = share
        if "in" in found and "out" in found:
            found.pop("amount", None)
        elif "amount" in found:
            found.pop("in", None)
            found.pop("out", None)
        money = [found[key] for key in ("amount", "out", "in") if key in found]
        if "date" in found and ("amount" in found or len(money) == 2):
            return index, found
        if undated is None and dated and ("amount" in found or len(money) == 2):
            place = next((i for i in range(len(row)) if i not in found.values() and all(i < len(line) and to_date(line[i], us_order) for line in dated)), None)
            if place is not None and all(any(i < len(line) and to_minor(line[i]) is not None for i in money) for line in dated):
                undated = index, {**found, "date": place}
    if undated is not None:
        return undated
    # Başlık yoksa içeriğe bakılır: en çok tarih, en çok tutar ve en uzun yazı.
    sample = dated
    if not sample:
        return -1, {}
    width = max(len(row) for row in sample)
    # Bakiye sütunu en dolu sayı sütunu olabilir; tutar sanılmasın.
    balances = {i for row in table[:60] for i, cell in enumerate(row) if len(str(cell)) < 40 and is_balance(heading(cell))}

    def score(test, skip: set[int] = frozenset()) -> int | None:
        totals = [0 if i in skip else sum(test(row[i]) for row in sample if i < len(row)) for i in range(width)]
        return totals.index(max(totals)) if max(totals) else None
    when = score(lambda cell: to_date(cell, us_order) is not None)
    amount = score(lambda cell: to_minor(cell) is not None and to_date(cell, us_order) is None, balances)
    text = score(lambda cell: len(cell) if isinstance(cell, str) and to_date(cell, us_order) is None and to_minor(cell) is None else 0)
    return -1, {key: place for key, place in (("date", when), ("amount", amount), ("text", text)) if place is not None}


def is_original(name: str) -> bool:
    return any(heading(word) in name for word in ORIGINAL_HEADINGS)


def is_balance(name: str) -> bool:
    """İşlemin tutarı olmayan sütun: bakiye ya da kalan borç."""
    return any(word in name for word in ("bakiye", "balance", "kalan", "remaining"))


# ---- Önizleme ----
def preview(connection: sqlite3.Connection, viewer: access.Viewer | None, body: bytes, account_id: int,
            columns: dict[str, int] | None = None, flip: bool | None = None) -> dict[str, object]:
    account = own_account(connection, viewer, account_id)
    table = [row[:MAX_COLUMNS] for row in table_of(body) if filled(row)]
    us_order = month_first(table)
    currency = base_currency(connection)
    head, guessed = guess_columns(table, us_order, currency)
    chosen = columns or guessed
    if not table or not chosen:
        raise ApiError(400, "Dosyada tarih ve tutar içeren satır bulunamadı")
    width = max(len(row) for row in table)
    chosen = {key: place for key, place in chosen.items() if place < width}
    names = [str(table[head][i]).strip()[:40] if head >= 0 and i < len(table[head]) else "" for i in range(width)]

    def cell(row: list[object], key: str) -> object:
        place = chosen.get(key)
        return row[place] if place is not None and place < len(row) else ""
    lines, skipped = [], 0
    for row in table[head + 1:]:
        when = to_date(cell(row, "date"), us_order)
        if "amount" in chosen:
            amount = to_minor(cell(row, "amount"))
        else:
            out, into = to_minor(cell(row, "out")), to_minor(cell(row, "in"))
            amount = None if out is None and into is None else abs(into or 0) - abs(out or 0)
        if when is None or not amount:
            skipped += 1
            continue
        lines.append((row + [""] * (width - len(row)), when, amount))
        if len(lines) > MAX_ROWS:
            raise ApiError(413, f"Dosyada {MAX_ROWS} satırdan fazla işlem var; daha kısa bir dönem indirin")
    others = [i for i in range(width) if i not in chosen.values()]
    abroad = foreign_lines([line[0] for line in lines], names, [chosen[key] for key in ("amount", "out", "in") if key in chosen], others, currency)
    foreign, lines = sum(abroad), [line for line, other in zip(lines, abroad) if not other]
    # Bütün tutarlar işaretsizse yönü "B/A" ya da "Borç/Alacak" sütunu söyler.
    side = direction_column([line[0] for line in lines], names, others, head >= 0) \
        if lines and "amount" in chosen and all(line[2] > 0 for line in lines) else None
    if side is not None:
        flip = bool(flip)
    rows = []
    for row, when, amount in lines:
        title = " ".join("".join(" " if unicodedata.category(c) == "Cc" else c for c in visible(str(cell(row, "text")))).split())[:80].strip()
        rows.append({"date": when.isoformat(), "title": title or "Ekstre kaydı",
                     "amount_minor": amount if side is None else amount * direction_of(row[side])})
    # Kart ekstresinde harcama artı yazılır; hesap özetinde eksi. Ödeme ve iade satırları ters yöndedir; kısa ekstrede
    # harcamalardan çok olabilirler.
    if flip is None:
        flip = "amount" in chosen and account["kind"] == "kredi_karti" and sum(
            (1 if row["amount_minor"] > 0 else -1) * (-1 if into_card(row["title"]) else 1) for row in rows) > 0
    if flip and "amount" in chosen:
        for row in rows:
            row["amount_minor"] = -row["amount_minor"]
    compare(connection, viewer, account, rows)
    return {"names": names, "columns": chosen, "flip": flip, "rows": rows, "skipped": skipped, "foreign": foreign}


def foreign_lines(lines: list[list[object]], names: list[str], places: list[int], others: list[int], currency: str) -> list[bool]:
    """Hangi satırlar ailenin para biriminde değil: 50 dolarlık harcama 50 lira diye yazılmasın. Birim tutarın yanında,
    tutar sütununun başlığında ("TL Tutarı") ya da ayrı bir sütunda yazar."""
    def unit(cell: object) -> str | None:
        text = str(cell).strip().upper()
        return currency_of(text) or text or None
    if not lines or not places:
        return []
    titles = {currency_of(names[i]) for i in places} - {None}
    # Ayrı bir "Döviz Tutarı" sütunu varsa para birimi sütunu okunan tutarı değil onu anlatır.
    paired = not any(is_original(heading(names[i])) for i in places) and any(
        is_original(heading(names[i])) and any(to_minor(line[i]) is not None for line in lines) for i in others)
    units = []
    for i in others if not titles and not paired else ():
        cells = {str(line[i]).strip() for line in lines} - {""}
        titled = any(heading(word) in heading(names[i]) for word in CURRENCY_HEADINGS) and all(re.fullmatch(r"[^\W\d_]{2,4}|[₺$€£]", c) for c in cells)
        beside = min(abs(i - place) for place in places) == 1 and all(len(c) < 5 and currency_of(c) for c in cells)
        if titled or beside:
            units.append(i)
    # Önce tutarın yanında yazana, sonra ayrı sütuna, en son başlığa bakılır.
    written = [({currency_of(line[i]) for i in places} - {None}) or ({unit(line[i]) for i in units} - {None}) or titles for line in lines]
    return [found not in (set(), {currency}) for found in written]


def own_account(connection: sqlite3.Connection, viewer: access.Viewer | None, account_id: object) -> sqlite3.Row:
    account = connection.execute("SELECT * FROM accounts WHERE id = ? AND active = 1", (account_id,)).fetchone()
    if account is None or (viewer is not None and not viewer.controls_account(account["id"])):
        raise ApiError(400, "Kayıt girebileceğiniz bir hesap seçin")
    return account


def compare(connection: sqlite3.Connection, viewer: access.Viewer | None, account: sqlite3.Row, rows: list[dict]) -> None:
    """Satırlara, daha önce girilmiş aynı kaydı aynı adlı eski kayıtların kategorisini ve kart ödemesini ekler."""
    account_id, on_card = account["id"], account["kind"] == "kredi_karti"
    cards = [row[0] for row in connection.execute("SELECT id FROM accounts WHERE active = 1 AND kind = 'kredi_karti'")
             if viewer is None or viewer.controls_account(row[0])]
    moved: dict[str, int] = {}  # aynı adlı eski aktarmanın öteki hesabı
    last_source = None
    paid: set[int] = set()  # bu hesaptan borcu ödenen kartlar
    visible = [row for row in connection.execute(TRANSACTION_QUERY + " ORDER BY t.transaction_date, t.id")
               if viewer is None or viewer.sees_movement(row)]
    known: dict[str, int] = {}
    movements: dict[object, dict] = {}
    for row in visible:
        if row["category_id"] is not None:
            known[(row["transaction_type"] == "income", simple(row["title"]))] = row["category_id"]
        if account_id not in (row["account_id"], row["target_account_id"]):
            continue
        effect = row["amount_minor"] if row["transaction_type"] == "income" or row["target_account_id"] == account_id else -row["amount_minor"]
        if row["transaction_type"] == "transfer":
            other = row["account_id"] if row["target_account_id"] == account_id else row["target_account_id"]
            moved[(effect > 0, simple(row["title"]))] = other
            if on_card and effect > 0:
                last_source = other
            if effect < 0 and other in cards:
                paid.add(other)
        # Bölünmüş harcama ekstrede tek satırdır.
        key = ("bölünmüş", row["split_group"]) if row["split_group"] is not None else row["id"]
        item = movements.setdefault(key, {"date": date.fromisoformat(row["transaction_date"]), "title": row["title"], "amount": 0})
        item["amount"] += effect
    waiting: dict[int, list[dict]] = {}
    for item in movements.values():
        waiting.setdefault(item["amount"], []).append(item)
    closed = {row[0] for row in connection.execute("SELECT year FROM year_closings")}
    # Her eski kayıt yalnız bir satırla eşlenir; önce aynı gün, sonra yakın gün.
    for limit in (0, NEAR_DAYS):
        for row in rows:
            if "same" in row:
                continue
            day = date.fromisoformat(row["date"])
            near = [item for item in waiting.get(row["amount_minor"], []) if abs((item["date"] - day).days) <= limit]
            if near:
                item = min(near, key=lambda other: abs((other["date"] - day).days))
                waiting[row["amount_minor"]].remove(item)
                row["same"] = {"date": item["date"].isoformat(), "title": item["title"]}
    active = {row[0] for row in connection.execute("SELECT id FROM categories WHERE active = 1")}
    for row in rows:
        row["key"] = simple(row["title"])
        category = known.get((row["amount_minor"] > 0, row["key"])) if row["key"] else None
        row["card_payment"] = card_payment(row["title"], row["amount_minor"] > 0, on_card)
        # Kart borcu ödemesi harcama değildir: kategori yerine öteki hesap önerilir.
        other = moved.get((row["amount_minor"] > 0, row["key"])) if row["key"] else None
        if other is None and row["card_payment"]:
            choices = list(paid) or cards
            other = last_source if on_card else choices[0] if len(choices) == 1 else None
        usable = other is not None and connection.execute("SELECT 1 FROM accounts WHERE id = ? AND active = 1", (other,)).fetchone()
        row["other_account_id"] = other if usable and (row["amount_minor"] < 0 or viewer is None or viewer.controls_account(other)) else None
        row["category_id"] = category if category in active and not row["card_payment"] and row["other_account_id"] is None else None
        row["closed"] = int(row["date"][:4]) in closed


# ---- Kaydetme ----
def import_rows(connection: sqlite3.Connection, viewer: access.Viewer | None, payload: object) -> dict[str, object]:
    """Seçilen satırları tek seferde yazar; biri geçersizse hiçbiri yazılmaz."""
    data = require_object(payload)
    account_id = own_account(connection, viewer, data.get("account_id"))["id"]
    rows = data.get("rows")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ApiError(400, "Aktarılacak satır seçilmedi")
    ids = []
    lines = [(number, require_object(row)) for number, row in enumerate(rows, 1)]
    if str(lines[0][1].get("date")) > str(lines[-1][1].get("date")):
        lines.reverse()  # yeniden eskiye sıralı ekstre: aynı günün işlemleri listede bankadaki sırayla dursun
    for number, row in lines:
        amount = clean_int(row.get("amount_minor"), "Tutar", -MAX_AMOUNT_MINOR, MAX_AMOUNT_MINOR)
        record = {"title": row.get("title"), "transaction_date": row.get("date"), "amount_minor": abs(amount),
                  "member_id": data.get("member_id"), "account_id": account_id}
        other = row.get("other_account_id")
        if other is not None:
            record.update(transaction_type="transfer", target_account_id=other)
            if amount > 0:
                record.update(account_id=other, target_account_id=account_id)
        else:
            record["category_id"] = row.get("category_id")
            found = connection.execute("SELECT behavior FROM categories WHERE id = ?", (record["category_id"],)).fetchone() \
                if isinstance(record["category_id"], int) else None
            income = found is not None and found[0] == "income"
            if income and amount < 0:
                raise ApiError(400, f"{number}. satır ({row.get('title')}): hesaptan çıkan para gelir olamaz")
            record["transaction_type"] = "income" if income else "expense" if amount < 0 else "refund"
        try:
            ids.append(apply_write(connection, "POST", "transactions", None, record, viewer)[1]["id"])
        except ApiError as error:
            raise ApiError(error.status, f"{number}. satır ({row.get('title')}): {error}") from None
    return {"ids": ids}


def remove_rows(connection: sqlite3.Connection, viewer: access.Viewer | None, payload: object) -> dict[str, object]:
    """Son aktarmayı bütün olarak geri alır; bu arada silinmiş satır atlanır."""
    ids = require_object(payload).get("ids")
    if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_ROWS or any(isinstance(i, bool) or not isinstance(i, int) for i in ids):
        raise ApiError(400, "Geri alınacak kayıt belirtilmedi")
    removed = 0
    for item in dict.fromkeys(ids):
        if connection.execute("SELECT 1 FROM transactions WHERE id = ?", (item,)).fetchone():
            apply_write(connection, "DELETE", "transactions", item, None, viewer)
            removed += 1
    return {"removed": removed}
