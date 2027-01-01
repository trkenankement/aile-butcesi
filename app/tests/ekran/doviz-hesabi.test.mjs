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

test("döviz transferinde kurlar tutarlardan dolar, sonra hesap bugünkü tutarla düzeltilir", () => using("ornek", async (_, newPage) => {
  const page = newPage("tr");
  await page.login("Elif", "123456");
  const me = (await page.api("/api/settings")).members.find((row) => row.name === "Elif").id;
  const add = async (name, currency) => {
    const response = await page.send(page.dom.window, "/api/accounts", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, kind: "banka", owner_member_id: me, track_balance: true, currency, opening_date: "2026-01-01", opening_balance_minor: currency === "TRY" ? 10000000 : 0 }) });
    assert.equal(response.status, 201);
    return (await response.json()).id;
  };
  const lira = await add("Deneme TL", "TRY"), dollar = await add("Deneme USD", "USD");
  const account = async (id) => (await page.api("/api/settings")).accounts.find((row) => row.id === id);
  await page.open();
  await page.press("open-transaction");
  page.fill("transaction-type", "transfer");
  page.fill("transaction-member", me);
  page.fill("transaction-account", lira);
  page.fill("transaction-target", dollar);
  page.fill("transaction-amount", "42.300");
  page.fill("fx-target-amount", "1.000");
  assert.deepEqual(["fx-transfer-rate", "fx-target-rate"].map((id) => page.get(id).value), ["0,023641", "42,3"]);
  page.fill("transaction-amount", "42.000");
  assert.deepEqual(["fx-transfer-rate", "fx-target-rate"].map((id) => page.get(id).value), ["0,02381", "42"]);
  // Elle yazılan kur, tutar değişince silinmez.
  page.fill("fx-target-rate", "41,9");
  page.fill("transaction-amount", "42.300");
  assert.deepEqual(["fx-transfer-rate", "fx-target-rate"].map((id) => page.get(id).value), ["0,023641", "41,9"]);
  page.fill("transaction-description", "Dolar aldım");
  await page.submit("transaction-form");
  assert.equal(page.get("transaction-dialog").open, false, page.get("toast").textContent);
  assert.deepEqual([(await account(lira)).balance_minor, (await account(dollar)).native_balance_minor], [5770000, 100000]);

  const before = await page.api("/api/transactions");
  page.dom.window.eval(`openSettingsDialog("accounts", settings.accounts.find((row) => row.id === ${lira}))`);
  assert(page.visible(page.get("settings-real")) && page.visible(page.get("settings-fx-locked")));
  assert.match(page.get("settings-fx-locked").textContent, /bugünkü tutarı yazın/);
  assert(page.get("settings-opening").disabled && page.get("settings-owner").disabled);
  page.fill("settings-real", "57.812,34");
  await page.submit("settings-form");
  assert.equal(page.get("settings-dialog").open, false, page.get("toast").textContent);
  assert.equal((await account(lira)).balance_minor, 5781234);
  assert.deepEqual(await page.api("/api/transactions"), before);

  page.dom.window.eval(`openSettingsDialog("accounts", settings.accounts.find((row) => row.id === ${dollar}))`);
  assert(!page.visible(page.get("settings-real")));
  assert.match(page.get("settings-fx-locked").textContent, /gelir ya da gider/);
  page.done();
}));
