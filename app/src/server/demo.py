"""Uydurma bir aileyle deneme. Ayrı bir veri klasörü kullanır, gerçek kayıtlara dokunmaz.

    python app/src/server/demo.py            örnek aileyi ilk seferde kurar, sunucuyu açar
    python app/src/server/demo.py --yenile   deneme verisini silip bugüne göre yeniden kurar
    python app/src/server/demo.py --ac       sunucu açılınca tarayıcıyı da açar
"""
from __future__ import annotations

import os
import sys
import threading
import webbrowser
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parents[3] / "local-data" / "deneme"
# Ortamda başka bir klasör yazsa bile deneme kendi klasöründe çalışır; --yenile yalnız buradaki veritabanını siler.
os.environ["AILE_BUTCESI_DATA_DIR"] = str(DEMO_DIR)
os.environ.setdefault("AILE_BUTCESI_PORT", "8766")

import seed_demo_data  # noqa: E402  (server ayarlarını yukarıdaki ortamdan okur)
import server  # noqa: E402


def main() -> None:
    if "--yenile" in sys.argv[1:]:
        try:
            server.DATABASE_PATH.unlink(missing_ok=True)
        except PermissionError:
            raise SystemExit("Deneme veritabanı kullanımda. Önce açık olan deneme sunucusunu durdurun.") from None
    try:
        count = seed_demo_data.seed_family_demo()
    except RuntimeError:
        print("Deneme klasöründe kayıt var; olduğu gibi açılıyor. Baştan kurmak için --yenile ekleyin.")
    else:
        print(f"Örnek aile kuruldu: {count} uydurma işlem.")
    if "--ac" in sys.argv[1:]:
        # Sunucu dinlemeye başlayana kadar kısa bir pay bırakılır.
        threading.Timer(1.5, webbrowser.open, [f"http://{server.HOST}:{server.PORT}"]).start()
    server.run()


if __name__ == "__main__":
    main()
