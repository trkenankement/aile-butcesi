from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = PROJECT_ROOT / "app" / "src" / "web"
DATA_DIR = PROJECT_ROOT / "local-data"
DATABASE_PATH = DATA_DIR / "aile-butcesi.sqlite3"
MAX_REQUEST_BYTES = 16_384
TRANSACTION_TYPES = {"income", "expense", "transfer"}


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


def initialize_database() -> None:
    with database() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                member_name TEXT NOT NULL,
                account_name TEXT NOT NULL,
                transaction_date TEXT NOT NULL,
                amount_minor INTEGER NOT NULL,
                transaction_type TEXT NOT NULL CHECK (transaction_type IN ('income', 'expense', 'transfer')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )


class RequestHandler(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/transactions":
            with database() as connection:
                rows = connection.execute(
                    "SELECT id, title, category, member_name, account_name, transaction_date, amount_minor, transaction_type FROM transactions ORDER BY id DESC"
                ).fetchall()
            self.send_json(200, [dict(row) for row in rows])
            return

        if path == "/":
            path = "/index.html"
        requested = (WEB_ROOT / path.lstrip("/")).resolve()
        if WEB_ROOT.resolve() not in requested.parents:
            self.send_error(404)
            return
        if not requested.is_file():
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
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/transactions":
            self.send_error(404)
            return

        if self.headers.get_content_type() != "application/json":
            self.close_connection = True
            self.send_json(415, {"error": "Content-Type application/json olmalıdır"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            self.send_json(400, {"error": "Content-Length geçersiz"})
            return
        if length <= 0:
            self.send_json(400, {"error": "İstek gövdesi boş olamaz"})
            return
        if length > MAX_REQUEST_BYTES:
            self.close_connection = True
            self.send_json(413, {"error": "İstek gövdesi izin verilen boyutu aşıyor"})
            return

        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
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

            text_limits = {"title": 80, "category": 80, "member_name": 80, "account_name": 40}
            values = {}
            for field, max_length in text_limits.items():
                value = payload[field]
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
                    raise ValueError(f"{field} alanı 1-{max_length} karakter olmalıdır")
                values[field] = value.strip()

            transaction_date = payload["transaction_date"]
            if not isinstance(transaction_date, str) or date.fromisoformat(transaction_date).isoformat() != transaction_date:
                raise ValueError("Tarih YYYY-MM-DD biçiminde olmalıdır")

            with database() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO transactions
                    (title, category, member_name, account_name, transaction_date, amount_minor, transaction_type)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        values["title"],
                        values["category"],
                        values["member_name"],
                        values["account_name"],
                        transaction_date,
                        amount,
                        transaction_type,
                    ),
                )
            self.send_json(201, {"id": cursor.lastrowid})
        except (TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})

    def do_DELETE(self) -> None:
        path_parts = urlparse(self.path).path.strip("/").split("/")
        if len(path_parts) != 3 or path_parts[:2] != ["api", "transactions"]:
            self.send_error(404)
            return
        if not path_parts[2].isdecimal():
            self.send_json(400, {"error": "İşlem kimliği pozitif tam sayı olmalıdır"})
            return

        transaction_id = int(path_parts[2])
        with database() as connection:
            cursor = connection.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        if cursor.rowcount == 0:
            self.send_json(404, {"error": "İşlem bulunamadı"})
            return
        self.send_json(200, {"deleted_id": transaction_id})

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")


if __name__ == "__main__":
    initialize_database()
    server = ThreadingHTTPServer(("127.0.0.1", 8765), RequestHandler)
    print("Aile Bütçesi: http://127.0.0.1:8765")
    print("Veritabanı:", DATABASE_PATH)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
