// Arayüzdeki saf hesaplar. Çalıştırma: node --test app/tests/web.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

// Sayfa yoktur: betiklerin ilk satırlarında dokunduğu öğelerin yerini her şeye yanıt veren bir vekil tutar.
const stub = () => new Proxy(function () {}, {
  get: (_, key) => (key === Symbol.toPrimitive ? () => "" : key === Symbol.iterator ? function* () {} : stub()),
  set: () => true, apply: () => stub(), construct: () => stub()
});
const page = vm.createContext({ document: stub(), window: stub(), sessionStorage: stub(), localStorage: stub(), location: { hash: "" }, history: stub(),
  fetch: () => new Promise(() => {}), console, ResizeObserver: stub(), Option: stub(), Event: stub(), Intl, URL, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {} });
const order = [...readFileSync(new URL("../src/web/index.html", import.meta.url), "utf8").matchAll(/<script src="(js\/[^"]+)"/g)].map((match) => match[1]);
for (const file of order.filter((name) => !/data\.js|dates\.js/.test(name))) {
  vm.runInContext(readFileSync(new URL(`../src/web/${file}`, import.meta.url), "utf8"), page, { filename: file });
}
const run = (code) => vm.runInContext(code, page);

test("tutar yazımı", () => {
  for (const [text, value] of [["1.234,56", 1234.56], ["50.000", 50000], ["12,5", 12.5], ["1500", 1500], ["₺ 20", 20]]) assert.equal(run(`parseAmount(${JSON.stringify(text)})`), value, text);
  for (const text of ["", "abc", "1,2,3"]) assert.ok(!(run(`parseAmount(${JSON.stringify(text)})`) > 0), text);
});

test("adet, fiyat ve kur yazımı", () => {
  assert.equal(run('parseDecimal("0.125", 6)'), 0.125);
  assert.equal(run('parseDecimal("1.250", 6)'), 1250);
  assert.ok(Number.isNaN(run('parseDecimal("1,234.5", 6)')));
  assert.equal(run('toMinor("19,99")'), 1999);
  assert.equal(run('toRate("42.123")'), 42123000);
});

test("ay yazımı", () => {
  for (const text of ["2026-11", "11/2026", "11.2026", "Kasım 2026", "kas 2026"]) assert.equal(run(`parseMonth(${JSON.stringify(text)})`), "2026-11", text);
  for (const text of ["", "13/2026", "Kasım", "2026"]) assert.equal(run(`parseMonth(${JSON.stringify(text)})`), "", text);
});

test("cümle sonu", () => {
  assert.equal(run('sentence("Kayıt silinemedi")'), "Kayıt silinemedi.");
  assert.equal(run('sentence("Olmadı!")'), "Olmadı!");
});
