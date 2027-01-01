"""Windows paketinin başlatıcısı. Paketteki python klasörüyle çalışır; bilgisayara Python kurmak gerekmez.

    baslat.py                    yalnız bu bilgisayardan açılır, tarayıcıyı da açar
    baslat.py --piyasa           internetten kur, fiyat ve enflasyon almaya izin verir
    baslat.py --ag               ev ağındaki telefon ve bilgisayarlardan da açılır
    baslat.py --tarayicisiz      tarayıcı açmaz (bilgisayar açılırken kendiliğinden başlatma)
    baslat.py --yonetici-sifirla unutulan yönetici şifresini kaldırır

Kayıtlar program klasöründe değil %LOCALAPPDATA%\\AileButcesi içindedir; güncelleme ve kaldırma onlara dokunmaz."""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

# Pakette baslat.py program klasörünün köküdür; depoda deployment/windows içindedir.
HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "app").is_dir() else HERE.parents[1]
DEFAULT_PORT = 8765
TITLE = "Aile Bütçesi"


def data_dir() -> Path:
    chosen = os.environ.get("AILE_BUTCESI_DATA_DIR")
    if chosen:
        return Path(chosen)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "AileButcesi"


def lan_address() -> str | None:
    """Ev ağındaki adres. UDP "bağlantısı" paket göndermez; yalnız hangi arayüzün seçileceğini söyler."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        address = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()
    return None if address.startswith("127.") or address == "0.0.0.0" else address


def is_our_app(address: str, port: int) -> bool:
    """O adreste Aile Bütçesi mi yanıt veriyor? Vekil ayarı yok sayılır: istek bu bilgisayardan çıkmaz."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{address}:{port}/api/session", timeout=2) as response:
            data = json.loads(response.read(65536))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and {"members", "has_admin", "locked"} <= data.keys()


def say(*lines: str) -> None:
    """Penceredeki metin. Penceresiz çalıştırmada (pythonw) yazacak yer yoktur."""
    if sys.__stdout__ is not None:
        print(*lines, sep="\n", file=sys.__stdout__, flush=True)


def wait_for_key() -> None:
    """Hata iletisi okunmadan pencere kapanmasın."""
    if sys.__stdin__ is not None and sys.__stdin__.isatty():
        try:
            input("\nKapatmak için Enter'a basın.")
        except (EOFError, KeyboardInterrupt):
            pass


def addresses(port: int, lan: bool) -> list[str]:
    lines = [f"Bu bilgisayarda:  http://127.0.0.1:{port}"]
    if lan:
        address = lan_address()
        lines.append(f"Telefondan ve evdeki diğer bilgisayarlardan:  http://{address}:{port}" if address else
                     "Ev ağı adresi bulunamadı; bilgisayarın ağa bağlı olduğundan emin olun.")
    return lines


def open_when_ready(port: int, show: bool) -> None:
    for _ in range(100):
        if is_our_app("127.0.0.1", port):
            say("", "Uygulama çalışıyor. Bu pencere açık kaldığı sürece açık kalır.",
                "Kapatmak için pencereyi kapatın.")
            if show:
                webbrowser.open(f"http://127.0.0.1:{port}")
            return
        time.sleep(0.2)


def prepare_environment(port: int, lan: bool, folder: Path) -> None:
    os.environ["AILE_BUTCESI_DATA_DIR"] = str(folder)
    os.environ["AILE_BUTCESI_PORT"] = str(port)
    os.environ["AILE_BUTCESI_HOST"] = "0.0.0.0" if lan else "127.0.0.1"
    if lan and not os.environ.get("AILE_BUTCESI_ALLOWED_HOSTS"):
        # Sunucuya bilgisayarın adıyla da ulaşılabilsin (örn. http://evpc:8765).
        name = socket.gethostname().lower()
        os.environ["AILE_BUTCESI_ALLOWED_HOSTS"] = f"{name},{name}.local"
    sys.path.insert(0, str(ROOT / "app" / "src" / "server"))


def already_open(port: int, lan: bool, show: bool) -> int:
    """İkinci kez çalıştırıldı: yeni sunucu açılmaz, var olanın adresi gösterilir."""
    address = lan_address()
    if lan and not (address and is_our_app(address, port)):
        say("Aile Bütçesi zaten açık ama yalnız bu bilgisayara.",
            "Ev ağına açmak için önce açık olan Aile Bütçesi penceresini kapatın, sonra bunu yeniden çalıştırın.")
        wait_for_key()
        return 1
    say("Aile Bütçesi zaten açık.", *addresses(port, lan))
    if show:
        webbrowser.open(f"http://127.0.0.1:{port}")
    return 0


def main(arguments: list[str]) -> int:
    for stream in (sys.__stdout__, sys.__stderr__):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # eski kod sayfalı konsolda Türkçe harf çökertmesin
    lan = "--ag" in arguments
    # Yalnız bu çalıştırma için açıkça izin verilir. Kayıtlı aile tercihleri değişmez.
    online = "--piyasa" in arguments
    os.environ["AILE_BUTCESI_MARKET"] = "1" if online else "0"
    show = "--tarayicisiz" not in arguments
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(TITLE)
    port = DEFAULT_PORT
    try:
        port = int(os.environ.get("AILE_BUTCESI_PORT") or DEFAULT_PORT)
        folder = data_dir()
        folder.mkdir(parents=True, exist_ok=True)

        if "--yonetici-sifirla" in arguments:
            prepare_environment(port, lan, folder)
            import server
            if sys.__stdin__ is not None and sys.__stdin__.isatty():
                answer = input("Yönetici şifresi kaldırılacak; kayıtlara dokunulmaz. Devam edilsin mi? (e/h) ")
                if answer.strip().lower() not in ("e", "evet"):
                    say("Vazgeçildi.")
                    return 0
            server.reset_admin()
            say("", "Uygulama açıksa penceresini kapatıp yeniden başlatın.")
            wait_for_key()
            return 0

        if is_our_app("127.0.0.1", port):
            return already_open(port, lan, show)

        prepare_environment(port, lan, folder)
        say("İnternetten kur ve fiyat alma açık." if online else "Çevrimdışı çalışıyor. Kur, fiyat ve enflasyon elle girilir.")
        log_path = folder / "gunluk.log"
        say(TITLE, "", *addresses(port, lan), f"Kayıtlarınız:  {folder}")
        # Sunucunun istek satırları pencereyi doldurmasın; hata ayıklamak için dosyaya yazılır.
        if log_path.exists():  # çökmeden önceki günlük, sorunu anlamak için saklanır
            os.replace(log_path, folder / "gunluk-onceki.log")
        log = open(log_path, "w", encoding="utf-8", errors="replace", buffering=1)
        sys.stdout = sys.stderr = log
        import server
        threading.Thread(target=open_when_ready, args=(port, show), daemon=True).start()
        server.run()
        return 0
    except OSError as error:
        if is_our_app("127.0.0.1", port):  # iki kez birden tıklanmış: öteki kopya kapıyı az önce aldı
            return already_open(port, lan, show)
        # Klasör başka kopyada açıksa ileti nedeni zaten söyler; kapı hatasını işletim sistemi numarasıyla verir.
        say("", f"Uygulama açılamadı: {error}",
            *([] if error.errno is None else [f"{port} numaralı kapıyı başka bir program kullanıyor olabilir."]))
    except Exception as error:  # pencere sessizce kapanmasın
        say("", f"Uygulama açılamadı: {type(error).__name__}: {error}")
    wait_for_key()
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
