import assert from "node:assert/strict";
import { test } from "node:test";
import { Page, startServer } from "./sayfa.mjs";

test("yıl değişince eski hata ve görüntüleme kaynaklı uyarı kalmaz", async () => {
  const server = await startServer("ornek");
  const page = new Page(server, "tr");
  try {
    await page.login(server.members[0], "123456");
    await page.show("plan");
    await page.press("plan-year-add");
    const year = page.get("year-new"), existing = page.get("plan-year").value;
    page.fill(year, existing);
    await page.submit("year-form");
    assert.equal(page.get("year-error").hidden, false);
    // The duplicate is intentional; it is not an unexpected API failure.
    page.failed = page.failed.filter((e) => !e.startsWith("POST /api/years "));
    page.fill(year, Math.max(...Array.from(page.get("plan-year").options, (o) => Number(o.value))) + 1);
    assert.equal(page.get("year-error").hidden, true);
    await page.press("year-close");

    await page.show("members");
    await page.press(/aylık gelirler/i);
    const view = page.get("income-year");
    const other = Array.from(view.options).find((o) => o.value !== view.value);
    assert(other);
    let confirmations = 0;
    page.dom.window.confirm = () => { confirmations++; return false; };
    page.fill(view, other.value);
    await page.press("incomes-close");
    assert.equal(confirmations, 0);
    assert.equal(page.get("incomes-dialog").open, false);
    await page.press(/aylık gelirler/i);
    const first = page.get("income-months").querySelector("input");
    page.fill(first, "123,45");
    await page.press("incomes-close");
    assert.equal(confirmations, 1);
    assert.equal(page.get("incomes-dialog").open, true);
    page.done();
  } finally { page.close(); await server.stop(); }
});
