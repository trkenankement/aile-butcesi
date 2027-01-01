"""Tabler'ın tam stil dosyasından yalnız bu arayüzde geçen sınıfların kurallarını bırakır.

Tabler sürümü değişince ya da arayüzde yeni bir Tabler sınıfı kullanılınca çalıştırılır:

    python app/tools/tabler_sadelestir.py TAM_DOSYA/tabler.min.css

Çıktı app/src/web/vendor/tabler.min.css, kuralları çıkarılan sınıflar app/tests/fixtures/tabler_cikarilan_siniflar.txt olur;
test_style_subset.py sonradan kullanılan sınıfı bu listeden bulur."""
from __future__ import annotations

import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
WEB = APP / "src" / "web"
CLASS = re.compile(r"\.((?:\\.|[A-Za-z_-])(?:\\.|[\w-])*)")


def page_text() -> str:
    files = [WEB / "index.html", *WEB.glob("*.js"), *(WEB / "js").glob("*.js")]
    return "\n".join(path.read_text(encoding="utf-8") for path in files if path.name != "en.js")


def page_words() -> set[str]:
    """Sayfada geçen her sözcük sınıf adı sayılır; gereğinden çok kural kalır ama kullanılan hiçbiri silinmez."""
    return set(re.findall(r"[A-Za-z_][\w-]*", page_text()))


def classes(selector: str) -> set[str]:
    return {re.sub(r"\\(.)", r"\1", name) for name in CLASS.findall(selector)}


def closing(css: str, start: int) -> int:
    """`start` konumundaki ayracın kapanışı; tırnak içindekiler sayılmaz."""
    depth, quote, index = 0, "", start
    while True:
        char = css[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
        elif char in "{(":
            depth += 1
        elif char in "})":
            depth -= 1
            if not depth:
                return index
        index += 1


def statements(css: str):
    """(giriş, gövde) çiftleri; gövdesi olmayan satırda gövde None olur."""
    index = 0
    while index < len(css):
        if css[index].isspace():
            index += 1
            continue
        if css.startswith("/*", index):
            end = css.index("*/", index) + 2
            yield css[index:end], None
            index = end
            continue
        end = index
        while end < len(css) and css[end] not in "{;":
            end = closing(css, end) + 1 if css[end] == "(" else end + 1
        if end >= len(css):
            return
        if css[end] == ";":
            yield css[index:end + 1], None
            index = end + 1
        else:
            stop = closing(css, end)
            yield css[index:end].strip(), css[end + 1:stop]
            index = stop + 1


def selectors(text: str) -> list[str]:
    found, depth = [""], 0
    for char in text:
        depth += (char in "([") - (char in ")]")
        if char == "," and not depth:
            found.append("")
        else:
            found[-1] += char
    return found


def needed(selector: str, words: set[str]) -> bool:
    """:not(.x) sayfada olmayan sınıfı dışlar, kural yine gereklidir; :is(.a, .b) için birinin geçmesi yeter."""
    while found := re.search(r":(not|is|where|has)\(", selector):
        stop = closing(selector, found.end() - 1)
        inside = selector[found.end():stop]
        if found[1] != "not" and not any(needed(item, words) for item in selectors(inside)):
            return False
        selector = selector[:found.start()] + selector[stop + 1:]
    return classes(selector) <= words


def subset(css: str, words: set[str]) -> str:
    kept = []
    for head, body in statements(css):
        if body is None:
            kept.append(head)
        elif re.match(r"@(media|supports|layer|container)\b", head):
            inner = subset(body, words)
            if inner.strip():
                kept.append(f"{head}{{{inner}}}")
        elif head.startswith("@"):
            kept.append(f"{head}{{{body}}}")
        else:
            wanted = [item for item in selectors(head) if needed(item, words)]
            if wanted:
                kept.append(f"{','.join(wanted)}{{{body}}}")
    return "".join(kept)


def without_unused_names(css: str, other: str) -> str:
    """Hiçbir kuralın okumadığı değişkenleri ve hareketleri çıkarır."""
    for name in set(re.findall(r"@keyframes\s+([\w-]+)", css)):
        rule = re.compile(r"@keyframes\s+" + re.escape(name) + r"\{(?:[^{}]*\{[^{}]*\})*\}")
        if not re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", rule.sub("", css) + other):
            css = rule.sub("", css)
    outside = set(re.findall(r"--[\w-]+", other))
    value = r"(?:\"[^\"]*\"|'[^']*'|\([^()]*(?:\([^()]*\)[^()]*)*\)|[^;{}\"'()])*"
    while True:
        used = outside | set(re.findall(r"var\(\s*(--[\w-]+)", css))
        shorter = re.sub(r"(?<=[{;])(--[\w-]+):" + value + r"(;|(?=\}))", lambda found: found[0] if found[1] in used else "", css)
        if shorter == css:
            return css
        css = shorter


def main() -> None:
    full = Path(sys.argv[1]).read_text(encoding="utf-8")
    words = page_words()
    names = sorted(name for name in classes(re.sub(r"\{[^{}]*\}", "{}", full)) - words if re.fullmatch(r"[A-Za-z_-][\w-]*", name))
    (APP / "tests" / "fixtures" / "tabler_cikarilan_siniflar.txt").write_text("\n".join(names) + "\n", encoding="utf-8", newline="\n")
    other = (WEB / "styles.css").read_text(encoding="utf-8") + page_text()
    css = without_unused_names(subset(full, words), other)
    (WEB / "vendor" / "tabler.min.css").write_text(css, encoding="utf-8", newline="\n")
    print(f"{len(full.encode())} → {len(css.encode())} bayt")


if __name__ == "__main__":
    main()
