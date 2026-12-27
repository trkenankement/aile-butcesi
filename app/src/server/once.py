"""Aynı kaydın iki kez yazılmasını önler: yanıt yolda kaybolunca tarayıcı aynı isteği aynı anahtarla yeniden yollar.
Anahtarlar kısa süre yalnız bellekte tutulur; dosyaya yazılmaz."""

from __future__ import annotations

import re
import threading
import time

KEEP_SECONDS = 900
MAX_KEPT = 500

_lock = threading.Lock()
_done: dict[tuple, tuple[float, int, dict]] = {}


def key_of(viewer_id: int | None, address: str, sent: str | None) -> tuple | None:
    return (viewer_id, address, sent) if sent and re.fullmatch(r"[0-9a-f-]{16,40}", sent) else None


def answer(key: tuple | None) -> tuple[int, dict] | None:
    """İstek daha önce kaydedildiyse o günkü yanıt."""
    with _lock:
        kept = _done.get(key)
    return kept[1:] if kept and time.monotonic() - kept[0] <= KEEP_SECONDS else None


def remember(key: tuple | None, status: int, body: dict) -> None:
    if key is None:
        return
    with _lock:
        while len(_done) >= MAX_KEPT:
            _done.pop(next(iter(_done)))
        _done[key] = (time.monotonic(), status, body)


def forget(key: tuple | None) -> None:
    """Yazma tamamlanamadı; aynı istek yeniden denenebilir."""
    with _lock:
        _done.pop(key, None)


def forget_all() -> None:
    with _lock:
        _done.clear()
