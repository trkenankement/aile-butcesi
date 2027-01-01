"""Real browser: no page overflows, no figure is cut and touch targets are large enough on tablet and phone.
Run: python -B app/tests/ekran/layout_headless.py
"""
import json
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import sync_playwright, expect

PROBE = """() => {
  const shown = (selector) => [...document.querySelectorAll(selector)].filter((item) => item.checkVisibility());
  const width = document.documentElement.clientWidth;
  return {
    overflow: document.documentElement.scrollWidth > width ? document.documentElement.scrollWidth : 0,
    cut: shown(".page.active .stat-value").filter((item) => item.scrollWidth > item.clientWidth + 1).map((item) => item.id),
    small: shown(".page.active .text-action, .page.active .row-action, .page.active summary")
      .filter((item) => item.getBoundingClientRect().height < 36).map((item) => item.getAttribute("aria-label") || item.textContent.trim()),
  };
}"""
# While the menu is open: what the message touches, and menu buttons a finger could not reach.
MENU = """() => {
  const toast = document.getElementById("toast").getBoundingClientRect();
  const menu = document.querySelector(".sidebar.more-open .main-nav").getBoundingClientRect();
  const hit = (item, x, y) => item.contains(document.elementFromPoint(x, y));
  return {
    overlap: toast.bottom > menu.top && toast.top < menu.bottom,
    outside: toast.top < 0 || toast.bottom > innerHeight || !toast.height,
    blocked: [...document.querySelectorAll(".sidebar.more-open .nav-link")].filter((item) => item.checkVisibility()).filter((item) => {
      const box = item.getBoundingClientRect();
      return !hit(item, box.left + box.width / 2, box.top + 4) || !hit(item, box.left + box.width / 2, box.bottom - 4);
    }).map((item) => item.dataset.page),
  };
}"""

service = subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("sunucu.py")), "ornek"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
try:
    ready = json.loads(service.stdout.readline())
    origin = f"http://127.0.0.1:{ready['port']}"
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for language, width, height, phone in ((lang, *size) for lang in ("tr", "en") for size in ((820, 1100, False), (390, 844, True))):
            page = browser.new_context(locale="tr-TR", viewport={"width": width, "height": height}, service_workers="block").new_page()
            page.goto(origin)
            page.locator(".login-lang").select_option(language)
            expect(page.locator("html")).to_have_attribute("lang", language, timeout=30000)
            page.locator("#login-members button").filter(has_text=ready["members"][0]).click()
            page.locator("#login-pin").fill("123456")
            page.locator("#login-form button[type=submit]").click()
            expect(page.locator("#page-overview")).to_be_visible()
            page.wait_for_load_state("networkidle")
            names = page.evaluate("[...document.querySelectorAll('.nav-link[data-page]')].filter((item) => !item.hidden).map((item) => item.dataset.page)")
            assert len(names) >= 10, names
            page.evaluate("showPage('settings')")
            page.locator("#backup-now").click()
            expect(page.locator("#backup-rows a.text-action").first).to_be_visible()
            for name in names:
                page.evaluate("(name) => showPage(name)", name)
                page.wait_for_load_state("networkidle")
                found = page.evaluate(PROBE)
                if found["overflow"] or found["cut"] or (phone and found["small"]):
                    problems.append((language, width, name, found["overflow"], found["cut"], found["small"] if phone else []))
            if phone:
                # A message shown after saving must not cover the opened menu, and its undo button must stay reachable.
                page.evaluate("showPage('cards'); showToast('İşlem silindi.', { label: 'Geri al', run: () => { window.undone = true; } })")
                for name in ("goals", "plan", "reports"):
                    page.locator("#nav-more").click()
                    assert page.evaluate(MENU) == {"overlap": False, "outside": False, "blocked": []}, (language, page.evaluate(MENU))
                    page.locator(f'.nav-link[data-page="{name}"]').click(timeout=3000)
                    expect(page.locator(f"#page-{name}")).to_be_visible(timeout=1000)
                page.locator("#nav-more").click()
                expect(page.locator(".sidebar.more-open")).to_be_visible()
                page.locator("#toast .toast-action").click(timeout=3000)
                assert page.evaluate("window.undone === true"), language
        browser.close()
    assert problems == [], problems
    print("layout: PASS")
finally:
    service.stdin.close()
    service.wait(timeout=15)
