import assert from "node:assert/strict";
import { test } from "node:test";
import { Page, startServer } from "./sayfa.mjs";

// Deneme yarıda kalsa da sayfa ve sunucu kapanır; açık kalan sayfa denemenin bitmesini engellerdi.
async function using(kind, action) {
  const server = await startServer(kind);
  const pages = [];
  try {
    await action(server, (language) => {
      pages.push(new Page(server, language));
      return pages.at(-1);
    });
  } finally {
    pages.forEach((page) => page.close());
    await server.stop();
  }
}

test("İngilizce sözlüğü yalnız İngilizce kullanan indirir", () => using("bos", async (_, newPage) => {
  for (const [language, expected] of [["tr", []], ["en", ["en.js", "i18n.js"]]]) {
    const page = newPage(language);
    await page.open();
    const scripts = [...page.document.scripts].map((script) => script.getAttribute("src"));
    assert.deepEqual(scripts.includes("en.js") ? scripts.slice(scripts.indexOf("en.js")).filter((name) => ["en.js", "i18n.js"].includes(name)) : [], expected);
    assert.equal(Boolean(page.dom.window.EN_TEXT), language === "en");
    page.done();
  }
}));

test("İngilizce sözlük indirilemezse uygulama Türkçe açılır, seçim saklı kalır", () => using("ornek", async (_, newPage) => {
  const page = newPage("en");
  page.stored = { lang: "en" };
  page.prepare = (window) => Object.defineProperty(window, "EN_TEXT", { get: () => undefined, set() {} });
  await page.login("Elif", "123456");
  assert.equal(page.document.documentElement.lang, "tr");
  assert.equal(page.get("page-title").textContent, "Genel Bakış");
  await page.show("transactions");
  page.done();
  page.prepare = null;  // bağlantı düzeldi
  await page.open();
  assert.equal(page.document.documentElement.lang, "en");
  page.done();
}));
