"""Yollar, sürüm ve sunucu ayarları. Testler ve deneme modu bu modüldeki adları değiştirir."""

from __future__ import annotations

import os
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


WEB_ROOT = PROJECT_ROOT / "app" / "src" / "web"


MIGRATIONS_DIR = PROJECT_ROOT / "app" / "migrations"


# Veri dizini ortam değişkeniyle seçilir; HA add-on'da örneğin /data verilir.
DATA_DIR = Path(os.environ.get("AILE_BUTCESI_DATA_DIR") or PROJECT_ROOT / "local-data")


DATABASE_PATH = DATA_DIR / "aile-butcesi.sqlite3"


# Her türden en yeni bu kadar otomatik yedek tutulur; elle alınan yedeklere dokunulmaz. Sınır tür başınadır:
# arka arkaya geri yükleme ya da güncelleme denemeleri günlük yedekleri silmez.
# Günlük yedeklerden ayrıca her ayın ilki bu kadar ay saklanır.
MONTHLY_BACKUP_KEEP = 24
AUTO_BACKUP_KEEP = {"gunluk": 30, "goc-oncesi": 5, "geri-yukleme-oncesi": 10}


BACKUP_NAME = re.compile(r"^aile-butcesi-\d{8}-\d{6}(?:-\d+)?-[a-z0-9-]+\.(?:sqlite3|aile-yedek)$")


# Dışa aktarma dosyası ve yedek yükleme için üst sınır.
MAX_RESTORE_BYTES = 50 * 1024 * 1024


EXPORT_FORMAT = 1


# Tablolar yabancı anahtar sırasıyla yazılır.
DATA_TABLES = ("household", "roles", "members", "member_incomes", "kasa_expectations", "accounts", "account_activity", "categories", "member_limits", "plan_years", "year_rates", "recurring", "transactions", "interest_postings", "year_closings", "plan_rates", "plan_limits", "inflation_rates",
               "assets", "investment_trades", "asset_prices", "fx_rates", "scenarios", "scenario_rules", "goals", "goal_entries",
               "admin_account")
# Eski dışa aktarma dosyalarında bulunabilen, artık olmayan tablolar da okunur (yabancı anahtar sırasındaki yerlerinde).
IMPORT_TABLES = DATA_TABLES[:DATA_TABLES.index("recurring")] + ("member_shares",) + DATA_TABLES[DATA_TABLES.index("recurring"):]


APP_VERSION = "2.4.0"
MARKET_ENABLED = os.environ.get("AILE_BUTCESI_MARKET", "1") == "1"


# Home Assistant eklentisi: ağ bağlantısı yalnız Home Assistant'ın ara sunucusundan (ingress) kabul edilir.
INGRESS_PROXY = os.environ.get("AILE_BUTCESI_INGRESS_PROXY", "").strip()


# Önünde ters vekil (örn. Caddy) çalışan kurulumda vekilin adı ya da IP adresi; birden çoksa virgülle. Yalnız bu
# adreslerden gelen isteğin X-Forwarded-For başlığına güvenilir.
TRUSTED_PROXIES = tuple(name.strip() for name in os.environ.get("AILE_BUTCESI_TRUSTED_PROXY", "").split(",") if name.strip())


INGRESS_PATH_PATTERN = re.compile(r"/api/hassio_ingress/[A-Za-z0-9_-]+")


# Varsayılan yalnız bu bilgisayardır. Docker ya da ev sunucusunda servis olarak çalışırken AILE_BUTCESI_HOST=0.0.0.0 verilir.
HOST = os.environ.get("AILE_BUTCESI_HOST", "").strip() or ("0.0.0.0" if INGRESS_PROXY else "127.0.0.1")


def network_access() -> bool:
    """Ev ağına açık servis mi? O zaman veriye girişsiz ulaşılamaz (Home Assistant'ta kapıyı ara sunucu tutar)."""
    return not INGRESS_PROXY and HOST not in ("127.0.0.1", "localhost", "::1")


PORT = int(os.environ.get("AILE_BUTCESI_PORT", "8765"))


MAX_REQUEST_BYTES = 16_384


MAX_JOIN_REQUESTS = 10


# DNS rebinding'e karşı yalnız yerel adlarla gelen isteklere yanıt verilir. Ağa açık serviste IP adresiyle
# yazılan istekler de kabul edilir; sunucuya adla (örn. sunucum.local) ulaşılacaksa ad buraya virgülle eklenir.
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"} | {
    host.strip().lower() for host in os.environ.get("AILE_BUTCESI_ALLOWED_HOSTS", "").split(",") if host.strip()
}
