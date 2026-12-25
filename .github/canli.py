"""Geçici: kur ve fiyat kaynakları gerçek internette yanıt veriyor mu (yalnız herkese açık kodlar sorulur)."""
import sys

sys.path.insert(0, "app/src/server")
import market

CHECKS = (
    ("TCMB kurları", lambda: market.parse_tcmb(market.read_tcmb_xml())),
    ("TEFAS fon (AFT)", lambda: market.price_from_tefas("AFT", "TRY")),
    ("Yahoo hisse (THYAO.IS)", lambda: market.price_from_yahoo("THYAO.IS", "TRY")),
    ("Altın S1 (ALTINS1.IS)", lambda: market.price_from_yahoo("ALTINS1.IS", "TRY")),
    ("Altın S1 ham", lambda: market.http_read(market.YAHOO_URL.format(code="ALTINS1.IS"))[:600]),
    ("Yahoo ETF (VOO)", lambda: market.price_from_yahoo("VOO", "USD")),
    ("CoinGecko (bitcoin)", lambda: market.price_from_coingecko("bitcoin", "TRY")),
)
import json

for code in ("AFT", "AEA", "AH5", "ALZ"):
    try:
        body = market.http_read(market.TEFAS_URL, json.dumps({"fonKodu": code, "dil": "TR", "periyod": 1}).encode(), {"Content-Type": "application/json"})
        print(f"::notice title=TEFAS ham yanıt {code}::{body[:250].decode('utf-8', 'replace')!r} ({len(body)} bayt)")
    except Exception as error:
        print(f"::warning title=TEFAS ham yanıt {code}::{type(error).__name__}: {str(error)[:200]}")
for name, run in CHECKS:
    try:
        print(f"::notice title={name}::çalışıyor {str(run())[:120]}")
    except Exception as error:
        print(f"::warning title={name}::{type(error).__name__}: {str(error)[:200]}")
