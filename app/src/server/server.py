from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = PROJECT_ROOT / "app" / "src" / "web"
MIGRATIONS_DIR = PROJECT_ROOT / "app" / "migrations"
# Veri dizini ortam değişkeniyle seçilir; HA add-on'da örneğin /data verilir.
DATA_DIR = Path(os.environ.get("AILE_BUTCESI_DATA_DIR") or PROJECT_ROOT / "local-data")
DATABASE_PATH = DATA_DIR / "aile-butcesi.sqlite3"
HOST = "127.0.0.1"
PORT = int(os.environ.get("AILE_BUTCESI_PORT", "8765"))
MAX_REQUEST_BYTES = 16_384
TRANSACTION_TYPES = {"income", "expense", "transfer"}
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)
# DNS rebinding'e karşı yalnız yerel adlarla gelen isteklere yanıt verilir.
# Telefondan ağ üzerinden erişim gerekirse ek adlar virgülle eklenebilir.
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"} | {
    host.strip().lower() for host in os.environ.get("AILE_BUTCESI_ALLOWED_HOSTS", "").split(",") if host.strip()
}
SELECT_COLUMNS = (
    "id, title, category, member_name, account_name, target_account_name, "
    "transaction_date, amount_minor, transaction_type"
)
TEXT_LIMITS = {"title": 80, "category": 80, "member_name": 80, "account_name": 40}


@contextmanager
def database() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def migration_files() -> list[tuple[int, Path]]:
    files = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        number = path.name.split("_", 1)[0]
        if number.isdecimal():
            files.append((int(number), path))
    return files


def initialize_database() -> None:
    """Sürümlü şemayı uygular. Her dosya bir kez çalışır; sürüm PRAGMA user_version'da tutulur."""
    with database() as connection:
        current = connection.execute("PRAGMA user_version").fetchone()[0]
        for version, path in migration_files():
            if version <= current:
                continue
            connection.executescript("BEGIN;\n" + path.read_text(encoding="utf-8") + f"\nPRAGMA user_version = {version};\nCOMMIT;")


def turkish_fold(value: str) -> str:
    """Türkçe büyük/küçük harf farkını yok sayarak karşılaştırma anahtarı üretir (İ→i, I→ı)."""
    return value.replace("İ", "i").replace("I", "ı").lower()


def validate_transaction(payload: object) -> dict[str, object]:
    if not isinstance(payload, dict):
        raise ValueError("İstek gövdesi JSON nesnesi olmalıdır")

    required_fields = ("title", "category", "member_name", "account_name", "transaction_date", "amount_minor", "transaction_type")
    for field in required_fields:
        if field not in payload:
            raise ValueError(f"{field} alanı zorunludur")

    amount = payload["amount_minor"]
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ValueError("Tutar kuruş cinsinden pozitif tam sayı olmalıdır")
    if amount > 9_000_000_000_000_000:
        raise ValueError("Tutar izin verilen üst sınırı aşıyor")

    transaction_type = payload["transaction_type"]
    if transaction_type not in TRANSACTION_TYPES:
        raise ValueError("Geçersiz işlem türü")

    values: dict[str, object] = {"amount_minor": amount, "transaction_type": transaction_type}
    for field, max_length in TEXT_LIMITS.items():
        value = payload[field]
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
            raise ValueError(f"{field} alanı 1-{max_length} karakter olmalıdır")
        values[field] = value.strip()

    transaction_date = payload["transaction_date"]
    if not isinstance(transaction_date, str):
        raise ValueError("Tarih YYYY-MM-DD biçiminde olmalıdır")
    parsed_date = date.fromisoformat(transaction_date)
    if parsed_date.isoformat() != transaction_date:
        raise ValueError("Tarih YYYY-MM-DD biçiminde olmalıdır")
    if not MIN_DATE <= parsed_date <= MAX_DATE:
        raise ValueError("Tarih 2000-2100 aralığında olmalıdır")
    values["transaction_date"] = transaction_date

    target = payload.get("target_account_name")
    if transaction_type == "transfer":
        if not isinstance(target, str) or not target.strip() or len(target.strip()) > 40:
            raise ValueError("Transfer için hedef hesap 1-40 karakter olmalıdır")
        if turkish_fold(target.strip()) == turkish_fold(str(values["account_name"])):
            raise ValueError("Transferde kaynak ve hedef hesap farklı olmalıdır")
        values["target_account_name"] = target.strip()
    else:
        if target not in (None, ""):
            raise ValueError("Hedef hesap yalnız transferde kullanılır")
        values["target_account_name"] = None
    return values


class RequestHandler(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def host_allowed(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            name = host.split("]", 1)[0] + "]"
        else:
            name = host.rsplit(":", 1)[0] if ":" in host else host
        if name in ALLOWED_HOSTS:
            return True
        self.close_connection = True
        self.send_json(421, {"error": "Bu adres üzerinden erişime izin verilmiyor"})
        return False

    def transaction_id(self) -> int | None:
        """/api/transactions/{id} yolundaki kimliği döndürür; yol farklıysa None."""
        parts = urlparse(self.path).path.strip("/").split("/")
        if len(parts) != 3 or parts[:2] != ["api", "transactions"]:
            self.send_error(404)
            return None
        if not parts[2].isdecimal() or int(parts[2]) <= 0:
            self.send_json(400, {"error": "İşlem kimliği pozitif tam sayı olmalıdır"})
            return None
        return int(parts[2])

    def read_json_body(self) -> object | None:
        if self.headers.get_content_type() != "application/json":
            self.close_connection = True
            self.send_json(415, {"error": "Content-Type application/json olmalıdır"})
            return None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            self.send_json(400, {"error": "Content-Length geçersiz"})
            return None
        if length <= 0:
            self.send_json(400, {"error": "İstek gövdesi boş olamaz"})
            return None
        if length > MAX_REQUEST_BYTES:
            self.close_connection = True
            self.send_json(413, {"error": "İstek gövdesi izin verilen boyutu aşıyor"})
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(400, {"error": "Geçersiz JSON"})
            return None

    def do_GET(self) -> None:
        if not self.host_allowed():
            return
        path = urlparse(self.path).path
        if path == "/api/transactions":
            with database() as connection:
                rows = connection.execute(
                    f"SELECT {SELECT_COLUMNS} FROM transactions ORDER BY transaction_date DESC, id DESC"
                ).fetchall()
            self.send_json(200, [dict(row) for row in rows])
            return

        if path == "/":
            path = "/index.html"
        requested = (WEB_ROOT / path.lstrip("/")).resolve()
        if WEB_ROOT.resolve() not in requested.parents or not requested.is_file():
            self.send_error(404)
            return

        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
        }
        body = requested.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_types.get(requested.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if not self.host_allowed():
            return
        if urlparse(self.path).path != "/api/transactions":
            self.send_error(404)
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            values = validate_transaction(payload)
        except (TypeError, ValueError) as error:
            self.send_json(400, {"error": str(error)})
            return
        with database() as connection:
            cursor = connection.execute(
                """
                INSERT INTO transactions
                (title, category, member_name, account_name, target_account_name, transaction_date, amount_minor, transaction_type)
                VALUES (:title, :category, :member_name, :account_name, :target_account_name, :transaction_date, :amount_minor, :transaction_type)
                """,
                values,
            )
        self.send_json(201, {"id": cursor.lastrowid})

    def do_PUT(self) -> None:
        if not self.host_allowed():
            return
        transaction_id = self.transaction_id()
        if transaction_id is None:
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            values = validate_transaction(payload)
        except (TypeError, ValueError) as error:
            self.send_json(400, {"error": str(error)})
            return
        with database() as connection:
            cursor = connection.execute(
                """
                UPDATE transactions SET
                    title = :title, category = :category, member_name = :member_name,
                    account_name = :account_name, target_account_name = :target_account_name,
                    transaction_date = :transaction_date, amount_minor = :amount_minor,
                    transaction_type = :transaction_type, updated_at = CURRENT_TIMESTAMP
                WHERE id = :id
                """,
                {**values, "id": transaction_id},
            )
        if cursor.rowcount == 0:
            self.send_json(404, {"error": "İşlem bulunamadı"})
            return
        self.send_json(200, {"id": transaction_id})

    def do_DELETE(self) -> None:
        if not self.host_allowed():
            return
        transaction_id = self.transaction_id()
        if transaction_id is None:
            return
        with database() as connection:
            cursor = connection.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        if cursor.rowcount == 0:
            self.send_json(404, {"error": "İşlem bulunamadı"})
            return
        self.send_json(200, {"deleted_id": transaction_id})

    def log_message(self, format: str, *args: object) -> None:
        # Yalnız yöntem, yol ve durum kodu yazılır; tutar ve açıklama loglanmaz.
        print(f"{self.address_string()} - {format % args}")


if __name__ == "__main__":
    initialize_database()
    server = ThreadingHTTPServer((HOST, PORT), RequestHandler)
    print(f"Aile Bütçesi: http://{HOST}:{PORT}")
    print("Veritabanı:", DATABASE_PATH)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
