"""Ekran denemesinin sunucusu: geçici klasörde boş kurulum ya da örnek aile açar, kapısını yazar, girişi kapanınca biter.

    python app/tests/ekran/sunucu.py bos | ornek"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest import mock

SECRET = "123456"


def main(kind: str, folder: str) -> None:
    os.environ["AILE_BUTCESI_MARKET"] = "0" if kind == "bos" else "1"
    os.environ["AILE_BUTCESI_DATA_DIR"] = folder  # config yüklenmeden önce
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "server"))
    import access
    import db
    import market
    import seed_demo_data
    import server
    import web
    server.prepare()
    members = []
    if kind == "ornek":
        seed_demo_data.seed_family_demo()
        with db.database() as connection:
            admins = {row["id"] for row in access.admin_members(connection)}
            for row in connection.execute("SELECT id, name FROM members WHERE active = 1").fetchall():
                access.store_secret(connection, row["id"], access.hash_secret(SECRET, row["id"] in admins), row["id"] in admins)
                members.append(row["name"])
    # Kur ve fiyat kaynaklarına çıkılmaz.
    with mock.patch.object(market.urllib.request, "urlopen", side_effect=OSError("ağ kapalı")):
        service = server.Server(("127.0.0.1", 0), web.RequestHandler)
        threading.Thread(target=service.serve_forever, daemon=True).start()
        print(json.dumps({"port": service.server_address[1], "members": members}), flush=True)
        sys.stdin.read()
        service.shutdown()
        service.server_close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        main(sys.argv[1], directory)
