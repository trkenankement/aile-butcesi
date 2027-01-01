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

test("işlemde üye değişince önceki üyenin hesabı seçili kalmaz", () => using("ornek", async (_, newPage) => {
  const page = newPage("tr");
  await page.login("Elif", "123456");
  const { accounts, members } = await page.api("/api/settings");
  const own = accounts.find((row) => row.owner_member_id && !row.is_kasa && row.active && row.kind !== "kredi_karti");
  const shared = accounts.find((row) => row.is_kasa && row.active);
  const other = members.find((row) => row.active && row.id !== own.owner_member_id);
  const source = page.get("transaction-account");
  await page.press("open-transaction");
  for (const type of ["expense", "income", "transfer"]) {
    page.fill("transaction-type", type);
    page.fill("transaction-member", own.owner_member_id);
    page.fill("transaction-account", own.id);
    page.fill("transaction-member", other.id);
    assert.equal(source.value, "", type);
    assert.equal(source.checkValidity(), false, type);
    // Ödemeyi yine o hesap yaptıysa bilerek yeniden seçilebilir.
    page.fill("transaction-account", own.id);
    assert.equal(source.value, String(own.id), type);
  }
  page.fill("transaction-type", "expense");
  page.fill("transaction-account", shared.id);
  page.fill("transaction-member", own.owner_member_id);
  assert.equal(source.value, String(shared.id));
  page.done();
}));
