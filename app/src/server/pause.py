"""Home Assistant yedeği sürerken kayıt yazmayı bekletir; uygulama açık kalır, okuma ve oturumlar sürer.
Yeni giriş de yazma sırası istediğinden o sırada bekler.

    python pause.py basla    yazmayı durdurur ve hemen döner (config.yaml: backup_pre)
    python pause.py bitir    yazmayı yeniden açar (config.yaml: backup_post)

Bekletme, SQLite'ın kendi dosya kilitleriyle arka planda duran ayrı bir süreçte yapılır. Dosyanın içi okunmaz;
bu yüzden şifreli ve kilitli kayıtlarda da çalışır. "bitir" hiç gelmezse kilit süre sonunda kendiliğinden kalkar."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import config
import db

MAX_SECONDS = 10 * 60
WAIT_SECONDS = 30  # süren bir yazma bu kadar beklenir
LEFTOVER_SECONDS = 5
# SQLite dosya biçimindeki kilit baytları (sqlite.org/fileformat2.html, "lock-byte page").
PENDING, RESERVED, SHARED, SHARED_SIZE = 0x40000000, 0x40000001, 0x40000002, 510


def marker() -> Path:
    """Bekletme sürerken duran dosya; içinde bekleten sürecin numarası yazar. Veri klasöründe değildir, yedeğe girmez."""
    return Path(tempfile.gettempdir()) / "aile-butcesi-yedek-suruyor"


def lock(file) -> bool:
    """BEGIN IMMEDIATE ile aynı kilitler: başkası okur, yazamaz. Şu anda yazan varsa False döner."""
    import fcntl
    try:
        fcntl.lockf(file, fcntl.LOCK_SH | fcntl.LOCK_NB, 1, PENDING)
        fcntl.lockf(file, fcntl.LOCK_SH | fcntl.LOCK_NB, SHARED_SIZE, SHARED)
        fcntl.lockf(file, fcntl.LOCK_UN, 1, PENDING)
        fcntl.lockf(file, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, RESERVED)
        return True
    except OSError:
        fcntl.lockf(file, fcntl.LOCK_UN, SHARED_SIZE + 2, PENDING)
        return False


def unlock(file) -> None:
    import fcntl
    fcntl.lockf(file, fcntl.LOCK_UN, SHARED_SIZE + 2, PENDING)


def hold(path: Path):
    """Dosyayı yazmaya kapatıp açık dosyayı döner; dosya yoksa None. Yarım kalmış yazmanın günlüğü duruyorsa (elektrik
    kesilmiş, kayıtlar henüz açılmamış) kilit konmaz: o dosyalara kimse dokunmuyordur ve yedeğe birlikte girerler."""
    try:
        file = open(path, "rb+")
    except FileNotFoundError:
        return None
    journal = path.with_name(path.name + "-journal")
    start = time.monotonic()
    while True:
        waited = time.monotonic() - start
        if lock(file):
            if not journal.exists() or journal.stat().st_size == 0:
                return file
            unlock(file)
            if waited > LEFTOVER_SECONDS:
                file.close()
                return None
        elif waited > WAIT_SECONDS:
            file.close()
            raise TimeoutError
        time.sleep(0.05)


def keep() -> None:
    """Arka plandaki süreç: kilitleri alır, hazır olduğunu bildirir ve "bitir" gelene kadar bekler."""
    mine = str(os.getpid())
    marker().write_text(mine, encoding="ascii")  # önceki bekletme sürüyorsa kendi numarasını göremez ve biter
    files = []  # dosya kapanınca kilidi de kalkar
    try:
        for path in (config.DATABASE_PATH, db.demo_path()):
            files.append(hold(path))
        print("hazir", flush=True)
        end = time.monotonic() + MAX_SECONDS
        while time.monotonic() < end and marker().read_text(encoding="ascii") == mine:
            time.sleep(0.1)
        if marker().read_text(encoding="ascii") == mine:
            marker().unlink()
    except FileNotFoundError:  # "bitir" işareti sildi
        pass
    finally:
        for file in filter(None, files):
            file.close()


def begin() -> int:
    keeper = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "tut"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    if keeper.stdout.readline().strip() == b"hazir":
        print("Home Assistant yedeği başladı: yedek bitene kadar yeni kayıt yazılmaz, uygulama açık kalır.")
        return 0
    marker().unlink(missing_ok=True)
    print("Kayıtlar yedek için bekletilemedi; yedek alınmadı. Birazdan yeniden deneyin.", file=sys.stderr)
    return 1


def end() -> int:
    marker().unlink(missing_ok=True)
    print("Home Assistant yedeği bitti: kayıt yazma açık.")
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    actions = {"basla": begin, "bitir": end, "tut": keep}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        sys.exit("Kullanım: python pause.py basla | bitir")
    sys.exit(actions[sys.argv[1]]())
