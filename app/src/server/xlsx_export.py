"""Read-only financial workbook; not a backup format.

The workbook uses the standard Office Open XML format without new dependencies.
Only explicitly listed financial columns are exported. Inline strings are always
literal text (including strings beginning with spreadsheet formula characters).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO
from re import sub
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

import json
import clock
from backup import export_data
from family import load_settings
from investments import portfolio
from currency_ledger import METADATA, candidate_schema
from xlsx_labels import ABOUT_EN, CODES, FLAGS, HEADERS_EN, SHEETS_EN, SUFFIXES_EN

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_ROWS = 1_048_576
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"

# Explicit allowlist: never include credentials, login codes, device keys, session
# settings, 2FA data, security logs, or separate administrator account records.
# IDs are retained for joining sheets; original names remain unchanged.
TABLES = (
    ("household", "Aile", "id name owner_name currency"),
    ("roles", "Rol Adları", "id name"),
    ("members", "Üyeler", "id name monthly_income_minor active created_at kasa_expected_minor kasa_expected_from role_id inactive_from"),
    ("member_incomes", "Üye Gelirleri", "member_id effective_month monthly_income_minor"),
    ("kasa_expectations", "Kasa Katkı Planı", "member_id effective_month amount_minor"),
    ("accounts", "Hesaplar ve Kartlar", "id name kind owner_member_id payment_day active created_at track_balance opening_balance_minor opening_date statement_day credit_limit_minor is_kasa saving_category_id"),
    ("categories", "Kategoriler", "id name group_name behavior rate_bp sort_order active created_at is_family is_regular inactive_from"),
    ("member_limits", "Üye Limitleri", "member_id category_id effective_month amount_minor"),
    ("plan_years", "Plan Yılları", "year"),
    ("year_rates", "Yıllık Oranlar", "year category_id rate_bp"),
    ("recurring", "Tekrarlayan İşlemler", "id title transaction_type amount_minor member_id account_id target_account_id category_id frequency anchor_day next_date end_date active created_at is_family outside_budget"),
    ("transactions", "İşlemler", "id title category member_name account_name transaction_date amount_minor transaction_type created_at target_account_name updated_at member_id account_id target_account_id category_id recurring_id split_group refund_of installment_group installment_no installment_count is_family outside_budget"),
    ("year_closings", "Yıl Kapanışları", "year closed_at income_minor allocated_minor spent_minor leftover_minor transfer_minor target_category_id moved_minor"),
    ("plan_rates", "Plan Oranları", "year category_id rate_bp"),
    ("plan_limits", "Plan Limitleri", "year limit_month member_id category_id amount_minor"),
    ("inflation_rates", "Enflasyon", "year rate_bp"),
    ("assets", "Yatırım Varlıkları", "id name symbol asset_type currency owner_member_id account_id active created_at price_source price_code is_cash"),
    ("investment_trades", "Yatırım İşlemleri", "id asset_id trade_type trade_date quantity_micro price_minor amount_minor fee_minor fx_rate_micro note created_at price_e10 transfer_id"),
    ("asset_prices", "Varlık Fiyatları", "id asset_id price_date price_minor source price_e10"),
    ("fx_rates", "Döviz Kurları", "id currency rate_date rate_micro source"),
    ("scenarios", "Senaryolar", "id name income_drop_bp extra_income_minor note created_at member_id active_since"),
    ("scenario_rules", "Senaryo Kuralları", "scenario_id category_id cut_bp"),
    ("goals", "Hedefler", "id name member_id target_minor target_date account_id active created_at completed_date"),
    ("goal_entries", "Hedef Hareketleri", "id goal_id entry_date amount_minor note created_at"),
)
# These financial features were added in later schema migrations. Explicitly
# allowlist them when present; older package versions still export correctly.
# No private/security table is discovered or exported automatically.
OPTIONAL_TABLES = (
    ("account_activity", "Hesap Hareket Geçmişi", "account_id effective_date active prior_visible"),
    ("interest_postings", "Faiz Tahakkukları", "id account_id transaction_id member_id category_id period_start period_end posted_date kind currency principal_minor annual_rate_bp day_basis withholding_bp principal_days gross_minor withholding_minor net_minor fingerprint posting_mode authorized_member_id authorized_date"),
)
RULE_FIELDS = "kind principal_minor annual_rate_bp start_date end_date day_basis withholding_bp".split()
RULE_SHEET_FIELDS = ["account_id", "name", *RULE_FIELDS]

def financial_tables(connection, tables):
    result = list(TABLES)
    if any(row[1] == "interest_rule" for row in connection.execute("PRAGMA table_info(accounts)")):
        result = [(table,name,fields + " interest_rule" if table == "accounts" else fields)
                  for table,name,fields in result]
    if candidate_schema(connection):
        result = [(table,name,fields + (" currency" if table=="accounts" else
                   " " + " ".join(METADATA) if table=="transactions" else ""))
                  for table,name,fields in result]
    return result + [spec for spec in OPTIONAL_TABLES if spec[0] in tables]


BALANCE_FIELDS = "id name kind owner_member_id currency track_balance balance_minor active opening_date opening_balance_minor".split()
CARD_FIELDS = "id name owner_member_id currency statement_date due_date statement_minor paid_minor remaining_minor overdue_minor used_minor credit_limit_minor available_minor period_start period_end period_due_date period_spent_minor".split()
CARD_PERIOD_FIELDS = "account_id name currency period_start period_end spent_minor".split()
PORTFOLIO_FIELDS = "asset_id name symbol asset_type currency owner_member_id account_id active quantity_micro cost_minor value_minor unrealized_minor realized_minor income_minor fees_minor price_minor price_e10 price_date price_source fx_rate_micro fx_date stale stale_price stale_fx trade_count".split()

# Excel cells use base units, not internal scaled integers. Header suffixes
# explicitly describe the scaling; source IDs and dates stay reconstructable.
HEADER_NAMES = {
    "native_balance":"Yerel bakiye", "reporting_currency":"Raporlama para birimi",
    "source_currency":"Kaynak para birimi", "target_currency":"Hedef para birimi",
    "source_native":"Kaynak yerel tutar", "target_native":"Hedef yerel tutar", "target_reporting":"Hedef rapor tutarı",
    "source_reporting_rate":"Kaynak raporlama kuru", "target_reporting_rate":"Hedef raporlama kuru",
    "transfer_rate":"Transfer kuru", "source_reporting_rate_date":"Kaynak rapor kur tarihi",
    "target_reporting_rate_date":"Hedef rapor kur tarihi", "transfer_rate_date":"Transfer kur tarihi",
    "valuation_rate_date":"Değerleme kur tarihi", "valuation_missing":"Değerleme kuru eksik",
    "valuation_problem":"Değerleme sorunu",
    "id":"ID", "name":"Ad", "title":"Açıklama", "note":"Not", "owner_name":"Aile sahibi",
    "currency":"Para birimi", "role_id":"Rol ID", "member_id":"Üye ID", "owner_member_id":"Sahip üye ID",
    "account_id":"Hesap ID", "target_account_id":"Hedef hesap ID", "category_id":"Kategori ID",
    "saving_category_id":"Birikim kategorisi ID", "target_category_id":"Hedef kategori ID",
    "asset_id":"Varlık ID", "goal_id":"Hedef ID", "scenario_id":"Senaryo ID", "recurring_id":"Tekrar ID",
    "transfer_id":"Transfer ID", "refund_of":"İade edilen işlem ID", "category":"Kategori",
    "member_name":"Üye", "account_name":"Hesap", "target_account_name":"Hedef hesap", "kind":"Tür",
    "transaction_type":"İşlem türü", "behavior":"Kategori türü", "group_name":"Kategori grubu",
    "active":"Aktif", "created_at":"Oluşturulma", "updated_at":"Güncellenme", "inactive_from":"Pasif başlangıç",
    "closed_at":"Kapanış zamanı", "completed_date":"Tamamlanma tarihi", "effective_month":"Geçerli ay",
    "transaction_date":"İşlem tarihi", "opening_date":"Açılış tarihi", "price_date":"Fiyat tarihi",
    "trade_date":"Yatırım işlem tarihi", "rate_date":"Kur tarihi", "entry_date":"Kayıt tarihi",
    "target_date":"Hedef tarihi", "next_date":"Sonraki tarih", "end_date":"Bitiş tarihi", "active_since":"Aktif başlangıç",
    "year":"Yıl", "limit_month":"Limit ayı", "sort_order":"Sıra", "frequency":"Sıklık", "anchor_day":"Tekrar günü",
    "statement_day":"Kesim günü", "payment_day":"Ödeme günü", "statement_date":"Ekstre tarihi",
    "due_date":"Son ödeme tarihi", "period_start":"Dönem başlangıcı", "period_end":"Dönem sonu",
    "period_due_date":"Dönem ödeme tarihi", "track_balance":"Bakiye izleniyor", "is_kasa":"Aile kasası",
    "is_family":"Ortak aile", "is_regular":"Düzenli", "outside_budget":"Bütçe dışı", "is_cash":"Nakit varlık",
    "split_group":"Bölme grubu", "installment_group":"Taksit grubu", "installment_no":"Taksit sıra",
    "installment_count":"Taksit sayısı", "symbol":"Sembol", "asset_type":"Varlık türü", "trade_type":"Alım/satım türü",
    "source":"Kaynak", "price_source":"Fiyat kaynağı", "price_code":"Fiyat kodu", "fx_date":"Kur tarihi",
    "stale":"Veri eski", "stale_price":"Fiyat eski", "stale_fx":"Kur eski", "trade_count":"İşlem sayısı",
    "monthly_income":"Aylık gelir", "kasa_expected":"Beklenen kasa katkısı", "kasa_expected_from":"Beklenen katkı başlangıcı", "opening_balance":"Açılış bakiyesi",
    "credit_limit":"Kart limiti", "amount":"Tutar", "income":"Gelir", "allocated":"Ayrılan", "spent":"Harcama",
    "leftover":"Kalan", "transfer":"Transfer", "moved":"Aktarılan", "rate":"Oran", "income_drop":"Gelir düşüşü",
    "extra_income":"Ek gelir", "cut":"Kesinti", "target":"Hedef", "quantity":"Miktar", "price":"Fiyat",
    "fee":"Komisyon", "fx_rate":"Döviz kuru", "balance":"Bakiye", "statement":"Ekstre borcu", "paid":"Ödenen",
    "remaining":"Kalan borç", "overdue":"Gecikmiş borç", "used":"Kullanılan limit", "available":"Kalan limit",
    "period_spent":"Dönem harcaması", "cost":"Maliyet", "value":"Değer", "unrealized":"Gerçekleşmemiş kâr/zarar",
    "realized":"Gerçekleşen kâr/zarar", "fees":"Komisyonlar",
    "interest_rule":"Faiz kuralı (JSON)", "effective_date":"Geçerli tarih", "prior_visible":"Önceki kayıtlar görünür",
    "transaction_id":"İşlem ID", "posted_date":"Tahakkuk tarihi", "principal":"Ana para",
    "posting_mode":"Kayıt yöntemi", "authorized_member_id":"Onaylayan üye ID", "authorized_date":"Onay tarihi",
    "annual_rate":"Yıllık faiz", "day_basis":"Gün esası", "withholding":"Stopaj", "principal_days":"Ana para-gün (kuruş×gün)",
    "gross":"Brüt faiz", "net":"Net faiz", "fingerprint":"Tahakkuk benzersiz ID", "start_date":"Başlangıç tarihi",
    "alan":"Alan", "değer":"Değer",
}


def header(key: str, language: str = "tr") -> str:
    names = HEADERS_EN if language == "en" else HEADER_NAMES
    for suffix, label in (("_minor", " (tutar)"), ("_micro", " (birim)"), ("_e10", " (hassas birim)"), ("_bp", " (%)")):
        if key.endswith(suffix):
            base = key[:-len(suffix)]
            if key == "amount_minor":  # "Tutar (tutar)" diye yinelenmez
                return names[base]
            return names.get(base, base) + (SUFFIXES_EN[label] if language == "en" else label)
    return names.get(key,key)


def _text(value: str) -> str:
    # OOXML escapes literal _xNNNN_ sequences first, then illegal XML controls.
    value = sub(r"(?i)_x[0-9a-f]{4}_", lambda m: "_x005F_" + m.group()[1:], value)
    return escape(sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]",
                      lambda m: f"_x{ord(m.group()):04X}_", value))


def _inline(ref: str, value: str, style: int = 0) -> str:
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{_text(value)}</t></is></c>'


def _column(i: int) -> str:
    out = ""
    while i:
        i, rem = divmod(i - 1, 26)
        out = chr(65 + rem) + out
    return out


def _numeric(ref: str, value: Decimal, style: int = 0) -> str:
    # Excel's numeric precision is 15 significant digits. Preserve exceptionally
    # precise values as literal, exact decimal text rather than silently rounding.
    digits = len(value.normalize().as_tuple().digits)
    if digits > 15:
        return _inline(ref, format(value, "f"))
    return f'<c r="{ref}" s="{style}"><v>{format(value, "f")}</v></c>'


def _cell(ref: str, key: str, value: object, language: str = "tr") -> str:
    if value is None:
        return ""
    if key in FLAGS and value in (0, 1):
        value = bool(value)
    elif isinstance(value, str) and value in CODES.get(key, ()):
        value = CODES[key][value][language == "en"]
    if isinstance(value, bool):
        return f'<c r="{ref}" t="b"><v>{int(value)}</v></c>'
    if isinstance(value, int):
        for suffix, denominator, style in (("_minor", 100, 2), ("_micro", 1_000_000, 3),
                                           ("_e10", 10_000_000_000, 4), ("_bp", 10_000, 5)):
            if key.endswith(suffix):
                return _numeric(ref, Decimal(value)/denominator, style)
        return _numeric(ref, Decimal(value))
    if isinstance(value, str) and (key.endswith("_date") or key in {"active_since", "inactive_from", "opening_date", "period_start", "period_end"}):
        try:
            if len(value) == 10:
                day = date.fromisoformat(value)
                if day >= date(1900, 3, 1):
                    return _numeric(ref, Decimal((day-date(1899, 12, 30)).days), 6)
        except ValueError:
            pass  # Preserve unexpected date text rather than losing a value.
    return _inline(ref, str(value))


STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{NS}">
<numFmts count="4"><numFmt numFmtId="164" formatCode="0.000000"/><numFmt numFmtId="165" formatCode="0.0000000000"/><numFmt numFmtId="166" formatCode="0.00%"/><numFmt numFmtId="167" formatCode="yyyy-mm-dd"/></numFmts>
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF205B83"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="7"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
<xf numFmtId="2" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="167" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def _sheet(keys: list[str], rows: list[dict], language: str = "tr") -> str:
    last = f"{_column(len(keys))}{len(rows)+1}"
    headings = "".join(_inline(f"{_column(i)}1", header(k, language), 1) for i,k in enumerate(keys,1))
    contents = [f'<row r="1">{headings}</row>']
    for r, row in enumerate(rows, 2):
        cells = "".join(_cell(f"{_column(i)}{r}", key, row.get(key), language) for i,key in enumerate(keys,1))
        contents.append(f'<row r="{r}">{cells}</row>')
    widths = "".join(f'<col min="{i}" max="{i}" width="{min(42,max(14,len(header(key, language))+3))}" customWidth="1"/>'
                     for i,key in enumerate(keys,1))
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{NS}">'
            f'<dimension ref="A1:{last}"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
            'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
            f'<cols>{widths}</cols><sheetData>{"".join(contents)}</sheetData><autoFilter ref="A1:{last}"/></worksheet>')


def financial_workbook(connection, language: str = "tr") -> bytes:
    """Create one consistent point-in-time financial export from the existing DB."""
    data = export_data(connection)  # begins one read snapshot across all tables
    tables = data["tables"]
    currency = tables["household"][0]["currency"] if tables["household"] else "TRY"
    timestamp = data["exported_at"]
    records: list[tuple[str,list[str],list[dict]]] = [
        ("Bilgi", ["alan","değer"], [
            {"alan":"Uygulama", "değer":data["app_version"]},
            {"alan":"Dışa aktarım", "değer":timestamp},
            {"alan":"Aile para birimi", "değer":currency},
            {"alan":"Amaç", "değer":"Mali analiz içindir; geri yükleme için JSON veya SQLite yedeği kullanın."},
            {"alan":"Gizlilik", "değer":"Bu dosya şifresizdir. PIN, parola, 2FA ve oturum bilgileri içermez."},
            {"alan":"Birimler", "değer":"Tutarlar kuruş değil para birimi, oranlar yüzde, miktarlar gerçek birimdir. Varlık fiyat para birimi Varlıklar sayfasındadır."},
            {"alan":"Hassasiyet", "değer":"15 anlamlı basamaktan uzun sayılar kayıpsız metin olarak saklanır."},
            {"alan":"Bağlar", "değer":"Sayfalar arası ilişkiler ID sütunlarıyla kurulabilir; boş değerler boştur."},
        ])
    ]
    fx_enabled=candidate_schema(connection)
    specs = financial_tables(connection, tables)
    for table, name, fields in specs:
        rows=tables[table]
        if fx_enabled and table=="accounts":
            rows=[{**row,"currency":row.get("currency") or currency} for row in rows]
        elif fx_enabled and table=="transactions":
            # Legacy/generated base-only rows represent the base unit; do not
            # expose a blank unit as though the amount were ambiguous.
            def base_fields(row):
                if row.get("reporting_currency") is not None:
                    return row
                values={**row,"source_currency":currency,"reporting_currency":currency,
                        "source_native_minor":row["amount_minor"],"source_reporting_rate_micro":1_000_000,
                        "source_reporting_rate_date":row["transaction_date"]}
                if row["transaction_type"]=="transfer":
                    values.update(target_currency=currency,target_native_minor=row["amount_minor"],
                                  transfer_rate_micro=1_000_000,transfer_rate_date=row["transaction_date"],
                                  target_reporting_rate_micro=1_000_000,target_reporting_rate_date=row["transaction_date"],
                                  target_reporting_minor=row["amount_minor"])
                return values
            rows=[base_fields(row) for row in rows]
        records.append((name, fields.split(), rows))
    if any(table == "accounts" and "interest_rule" in fields.split() for table,_,fields in specs):
        rules = []
        for account in tables["accounts"]:
            if not account.get("interest_rule"):
                continue
            # Stored rules are validated by the account API; use only financial
            # fields, not generic object expansion in the analysis sheet.
            rule = json.loads(account["interest_rule"])
            rules.append({"account_id":account["id"], "name":account["name"],
                          **{key:rule.get(key) for key in RULE_FIELDS}})
        records.append(("Faiz Kuralları", RULE_SHEET_FIELDS, rules))
    accounts = load_settings(connection)["accounts"]
    balances = [{**a, "currency":a.get("currency") or currency,
                 "reporting_currency":currency,
                 "native_balance_minor":a.get("native_balance_minor",a["balance_minor"]),
                 "valuation_missing":a.get("valuation_missing",False),
                 "valuation_problem":a.get("valuation_problem")} for a in accounts] if fx_enabled else [{**a, "currency":currency} for a in accounts]
    cards = [{**a, **a["card"], "currency":currency} for a in accounts if a.get("card")]
    periods = [{"account_id":card["id"], "name":card["name"], "currency":currency,
                "period_start":period["start"], "period_end":period["end"], "spent_minor":period["spent_minor"]}
               for card in cards for period in card.get("periods", [])]
    p = portfolio(connection, clock.today().isoformat())
    balance_fields = BALANCE_FIELDS + ["reporting_currency","native_balance_minor","valuation_rate_date","valuation_missing","valuation_problem"] if fx_enabled else BALANCE_FIELDS
    if fx_enabled:
        records[0][2].append({"alan":"Döviz birimleri","değer":"İşlemler Tutar alanında kaynak rapor tutarı; yerel kaynak ve hedef tutarları kendi para birimleriyle ayrı. Hesap bakiyesi aile raporlama biriminde; yerel bakiye hesap biriminde. Eksik kur rapor tutarı boş bırakılır."})
    records.extend((("Hesap Bakiyeleri", balance_fields, balances),
                    ("Kart Durumları", CARD_FIELDS, cards),
                    ("Kart Dönemleri", CARD_PERIOD_FIELDS, periods),
                    ("Portföy Özeti", PORTFOLIO_FIELDS, p["assets"])))
    if language == "en":
        about = [{key: ABOUT_EN.get(text, text) for key, text in row.items()} for row in records[0][2]]
        records = [(SHEETS_EN[name], keys, about if name == "Bilgi" else rows) for name, keys, rows in records]
    sheets = []
    for name, keys, rows in records:
        # Excel row limit includes the header. Never silently truncate.
        for start in range(0, max(1,len(rows)), MAX_ROWS-1):
            suffix = "" if start == 0 else f" {start//(MAX_ROWS-1)+1}"
            sheets.append((name[:31-len(suffix)]+suffix, keys, rows[start:start+MAX_ROWS-1]))
    names = [name for name,_,_ in sheets]
    assert len(names)==len(set(names))
    result = BytesIO()
    with ZipFile(result,"w",ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'<Types xmlns="{TYPES}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,len(sheets)+1)) + "</Types>")
        z.writestr("_rels/.rels", f'<Relationships xmlns="{PACKAGE_REL}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{NS}" xmlns:r="{REL}"><bookViews><workbookView/></bookViews><sheets>'
                   + "".join(f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="rId{i}"/>' for i,name in enumerate(names,1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="{PACKAGE_REL}">'
                   + "".join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,len(sheets)+1))
                   + f'<Relationship Id="rId{len(sheets)+1}" Type="{REL}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", STYLES)
        for i,(_,keys,rows) in enumerate(sheets,1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _sheet(keys,rows,language))
    return result.getvalue()
