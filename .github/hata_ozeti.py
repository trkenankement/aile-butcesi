"""Başarısız testin son satırlarını GitHub'da hata notu olarak gösterir."""
import re
import sys
from pathlib import Path

lines = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace").splitlines()
starts = [number for number, line in enumerate(lines) if re.match(r"(ERROR|FAIL):|Traceback", line)]
picked = [line for start in starts[:4] for line in lines[start:start + 25]] or lines[-60:]
message = "\n".join(picked)[:6000].replace("%", "%25").replace("\n", "%0A")
for stream in (sys.stdout,):
    stream.reconfigure(errors="replace")
print(f"::error title=Test çıktısı::{message}")
