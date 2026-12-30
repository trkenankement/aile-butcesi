import assert from "node:assert/strict";
import { test } from "node:test";
import { Page, startServer } from "./sayfa.mjs";

test("kurulumda geri dönüp para birimini değiştirmek dinamik etiketleri günceller", async () => {
  const server = await startServer("bos");
  const page = new Page(server, "tr");
  try {
    await page.open();
    for (const [id, value] of [["admin-name", "Ayşe"], ["admin-password", "sifre-1"], ["admin-again", "sifre-1"]]) page.fill(id, value);
    await page.submit("login-admin-form"); await page.reloaded();
    page.fill("setup-family", "Örnek aile");
    page.fill("setup-currency", "EUR");
    await page.submit("setup-form");
    await page.press("setup-add-member");
    const incomes = () => [...page.get("setup-members").querySelectorAll(".setup-member-income")];
    assert(incomes().every((i) => i.closest("label").textContent.includes("(EUR)")));
    await page.press("setup-back");
    page.fill("setup-currency", "TRY"); await page.submit("setup-form");
    assert(incomes().every((i) => i.closest("label").textContent.includes("(TL)")));
    assert.equal((await page.api("/api/settings")).household.currency, "TRY");
    page.done();
  } finally { page.close(); await server.stop(); }
});
