"""Hesap para birimi geçişi için kesin tutar sözleşmesi.

Henüz kayıt yollarına bağlanmaz: bütün bakiye, bütçe, rapor ve yedek
tüketicileri aynı anda yeni sözleşmeye uymadan farklı birim açılmaz.
"""
from __future__ import annotations

from dataclasses import dataclass

from access import ApiError
from fields import MAX_AMOUNT_MINOR, MAX_SCALED, clean_int, div_round, parse_iso_date
from market import CURRENCIES, MICRO


def currency(value: object) -> str:
    if not isinstance(value, str) or value not in CURRENCIES:
        raise ApiError(400, "Para birimi TRY, USD, EUR ya da GBP olmalıdır")
    return value


@dataclass(frozen=True)
class DatedRate:
    """Bir kaynak birimi başına hedef birimi; milyonda ölçekli, tarih ile sabit."""
    rate_micro: int
    rate_date: str

    def validate(self, as_of: str, source: str, target: str) -> None:
        clean_int(self.rate_micro, "Kur", 1, MAX_SCALED)
        day = parse_iso_date(self.rate_date, "Kur tarihi")
        if day > parse_iso_date(as_of, "İşlem tarihi"):
            raise ApiError(400, "Kur tarihi işlem tarihinden sonra olamaz")
        if source == target and self.rate_micro != MICRO:
            raise ApiError(400, "Aynı para biriminde kur 1 olmalıdır")


def rate_for(source: str, target: str, as_of: str, rate: DatedRate | None) -> DatedRate:
    """Aynı para birimi dışında eksik değer kur 1 olarak alınmaz."""
    currency(source)
    currency(target)
    parse_iso_date(as_of, "İşlem tarihi")
    if rate is None and source == target:
        return DatedRate(MICRO, as_of)
    if not isinstance(rate, DatedRate):
        raise ApiError(400, "Kur ve kur tarihi zorunludur")
    rate.validate(as_of, source, target)
    return rate


def convert_minor(amount_minor: int, source: str, target: str, as_of: str,
                  rate: DatedRate | None = None) -> int:
    """İki ondalık birimler için tam sayı hesap, yarımlar sıfırdan uzağa."""
    clean_int(amount_minor, "Tutar", -MAX_AMOUNT_MINOR, MAX_AMOUNT_MINOR)
    used = rate_for(source, target, as_of, rate)
    converted = div_round(amount_minor * used.rate_micro, MICRO)
    return clean_int(converted, "Çevrilen tutar", -MAX_AMOUNT_MINOR, MAX_AMOUNT_MINOR)


@dataclass(frozen=True)
class TransferQuote:
    """İki ayrı yerel kayıt etkisi, değişmez işlem kuru ve rapor karşılıkları.

    Rapor karşılıkları gelir veya gider değildir; virman ile ayrı izlenir.
    """
    source_currency: str
    target_currency: str
    reporting_currency: str
    transaction_date: str
    source_minor: int
    target_minor: int
    transfer_rate: DatedRate
    source_reporting_rate: DatedRate
    target_reporting_rate: DatedRate
    source_reporting_minor: int
    target_reporting_minor: int

    @property
    def native_debit_minor(self) -> int:
        return -self.source_minor

    @property
    def native_credit_minor(self) -> int:
        return self.target_minor

    @property
    def reporting_difference_minor(self) -> int:
        """Kur farkı ve yuvarlama; ayrıca gösterilir, bütçe nakit akışı değildir."""
        return self.target_reporting_minor - self.source_reporting_minor


def quote_transfer(*, source_currency: str, target_currency: str, reporting_currency: str,
                   transaction_date: str, source_minor: int, target_minor: int | None = None,
                   transfer_rate: DatedRate | None = None,
                   source_reporting_rate: DatedRate | None = None,
                   target_reporting_rate: DatedRate | None = None,
                   source_opening_date: str | None = None,
                   target_opening_date: str | None = None) -> TransferQuote:
    """İşlem kaydedilmeden önce iki bacağın ve rapor kurlarının uyumunu denetler.

    Farklı para birimlerinde hedef tutar ve tarihli kur açıkça verilmelidir.
    Kur ve tutar uyuşmazsa düzeltme istenir; komisyon ayrı kayıttır.
    """
    day = parse_iso_date(transaction_date, "İşlem tarihi")
    for opening in (source_opening_date, target_opening_date):
        if opening is not None and day < parse_iso_date(opening, "Açılış tarihi"):
            raise ApiError(400, "Transfer hesapların açılış tarihinden önce olamaz")
    clean_int(source_minor, "Kaynak tutar", 1, MAX_AMOUNT_MINOR)
    used = rate_for(source_currency, target_currency, transaction_date, transfer_rate)
    expected = convert_minor(source_minor, source_currency, target_currency, transaction_date, used)
    if target_minor is None and source_currency == target_currency:
        target_minor = source_minor
    clean_int(target_minor, "Hedef tutar", 1, MAX_AMOUNT_MINOR)
    # Kur 6 ondalıkla saklanır. Bankadaki iki tutarın oranı bu kura yuvarlanıyorsa tutarlar doğrudur: 42.300 TRY → 1.000 USD (0,023641).
    if expected != target_minor and (source_currency == target_currency
                                     or (2 * target_minor * 1_000_000 + source_minor) // (2 * source_minor) != used.rate_micro):
        raise ApiError(400, "Hedef tutar ve transfer kuru uyuşmuyor")
    source_rate = rate_for(source_currency, reporting_currency, transaction_date, source_reporting_rate)
    if source_currency == target_currency and target_reporting_rate is None:
        target_reporting_rate = source_rate
    target_rate = rate_for(target_currency, reporting_currency, transaction_date, target_reporting_rate)
    if source_currency == target_currency and source_rate != target_rate:
        raise ApiError(400, "Aynı para birimindeki transferin rapor kurları eşit olmalıdır")
    source_report = convert_minor(source_minor, source_currency, reporting_currency, transaction_date, source_rate)
    target_report = convert_minor(target_minor, target_currency, reporting_currency, transaction_date, target_rate)
    return TransferQuote(source_currency, target_currency, reporting_currency, transaction_date,
                         source_minor, target_minor, used, source_rate, target_rate, source_report, target_report)
