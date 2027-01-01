"""Ayıklanmış Tabler dosyası arayüzde kullanılan her Tabler sınıfını içermelidir."""
import re
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
WEB = APP / "src" / "web"
sys.path.insert(0, str(APP / "tools"))

from tabler_sadelestir import classes, subset, without_unused_names


def used_names() -> set[str]:
    """HTML'de class özniteliğinde, betiklerde tırnak içinde geçen sözcükler."""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    scripts = "\n".join(path.read_text(encoding="utf-8") for path in [*WEB.glob("*.js"), *(WEB / "js").glob("*.js")] if path.name != "en.js")
    texts = re.findall(r'class="([^"]*)"', html) + re.findall(r'"([^"\n]*)"|`([^`]*)`', scripts)
    return {word for text in texts for part in ([text] if isinstance(text, str) else text) for word in re.findall(r"[A-Za-z_][\w-]*", part)}


class StyleSubsetTests(unittest.TestCase):
    def test_every_used_tabler_class_is_kept(self):
        removed = set((Path(__file__).parent / "fixtures" / "tabler_cikarilan_siniflar.txt").read_text(encoding="utf-8").split())
        kept = classes((WEB / "vendor" / "tabler.min.css").read_text(encoding="utf-8"))
        self.assertGreater(len(removed), 4000)
        self.assertLessEqual({"btn", "btn-primary", "card", "form-select", "table"}, kept)
        self.assertEqual(sorted(used_names() & removed), [],
                         "Yeni Tabler sınıfı kullanıldı: app/tools/tabler_sadelestir.py ile stil dosyasını yeniden üretin")

    def test_no_variable_lost_its_definition(self):
        css = (WEB / "vendor" / "tabler.min.css").read_text(encoding="utf-8")
        defined = set(re.findall(r"(?<=[{;])(--[\w-]+):", css))
        self.assertLessEqual({"--tblr-body-font-size", "--tblr-body-line-height", "--tblr-border-width", "--tblr-focus-ring-width"}, defined)

    def test_subset_keeps_used_rules_media_and_variables(self):
        css = ('@charset "UTF-8";\n/*! lisans, tabler.io */:root{--a:1px;--b:url("x;}y");--c:var(--a)}.btn,.yok{width:var(--c)}.yok .btn{top:0}'
               '.btn:not(.yok):hover{left:0}:is(.yok,.btn) b{left:1px}:is(.yok) b{left:2px}@media print{.yok{top:0}}@media (min-width:1px){.btn{top:1px}.yok{top:2px}}'
               '@keyframes don{to{top:0}}@keyframes dur{to{top:1px}}.btn{animation:don 1s}')
        kept = without_unused_names(subset(css, {"btn"}), "")
        self.assertEqual(kept, '@charset "UTF-8";/*! lisans, tabler.io */:root{--a:1px;--c:var(--a)}.btn{width:var(--c)}.btn:not(.yok):hover{left:0}:is(.yok,.btn) b{left:1px}'
                               '@media (min-width:1px){.btn{top:1px}}@keyframes don{to{top:0}}.btn{animation:don 1s}')


if __name__ == "__main__":
    unittest.main()
