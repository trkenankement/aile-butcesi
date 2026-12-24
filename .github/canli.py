"""Geçici: kur ve fiyat kaynakları gerçek internette yanıt veriyor mu (yalnız herkese açık kodlar sorulur)."""
import sys

sys.path.insert(0, "app/src/server")
import market

CHECKS = (
    ("TCMB kurları", lambda: market.parse_tcmb(market.read_tcmb_xml())),
    ("TEFAS fon (AFT)", lambda: market.price_from_tefas("AFT", "TRY")),
    ("Yahoo hisse (THYAO.IS)", lambda: market.price_from_yahoo("THYAO.IS", "TRY")),
    ("Yahoo ETF (VOO)", lambda: market.price_from_yahoo("VOO", "USD")),
    ("CoinGecko (bitcoin)", lambda: market.price_from_coingecko("bitcoin", "TRY")),
)
for name, run in CHECKS:
    try:
        print(f"::notice title={name}::çalışıyor {str(run())[:120]}")
    except Exception as error:
        print(f"::warning title={name}::{type(error).__name__}: {str(error)[:200]}")
