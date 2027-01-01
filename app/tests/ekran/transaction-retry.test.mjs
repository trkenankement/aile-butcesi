import assert from "node:assert/strict";
import { test } from "node:test";
import { Page, startServer } from "./sayfa.mjs";

// Gerçek HTTP isteği tamamlandıktan sonra yalnızca ilk yanıtı düşür.
// Böylece hem sunucunun tekilleştirmesini hem formun tekrar gönderimini sınarız.
for (const language of ["tr", "en"]) {
  test(`yanıt kaybı ve çift tıklama aynı gideri ikinci kez yazmaz (${language})`, async () => {
    const server = await startServer("ornek");
    const page = new Page(server, language);
    try {
      await page.login("Elif", "123456");
      const settings = await page.api("/api/settings");
      const member = settings.members.find(m => m.name === "Elif");
      const account = settings.accounts.find(a => a.active && a.track_balance && a.kind === "banka"
        && a.owner_member_id === member.id
        && a.currency === settings.household.currency);
      assert.ok(account, "Örnek ailede Elif'in banka hesabı olmalı");
      const category = settings.categories.find(c => c.active && c.behavior === "expense");
      const title = "Çarşı – Ölçü kabı ve çay süzgeci";
      const purchases = async () => (await page.api("/api/transactions")).filter(t => t.title === title);
      await page.press("open-transaction");
      page.fill("transaction-account", account.id);
      page.fill("transaction-category", category.id);
      page.fill("transaction-description", title);
      page.fill("transaction-amount", language === "tr" ? "123,45" : "123.45");
      const fields = ["account", "category", "description", "amount", "date", "member"];
      const draft = () => fields.map(name => page.get("transaction-" + name).value);
      const before = draft();
      const send = page.send.bind(page);
      const attempts = [];
      page.send = async (win, address, options) => {
        if (options?.method !== "POST" || new URL(address, win.location.href).pathname !== "/api/transactions") {
          return send(win, address, options);
        }
        attempts.push(options.headers["X-Request-Key"]);
        const response = await send(win, address, options);
        if (attempts.length === 1 && response.ok) throw new Error("Yanıt iletilemedi");
        return response;
      };

      const form = page.get("transaction-form");
      form.requestSubmit();
      form.requestSubmit();
      await page.settle();
      assert.equal(attempts.length, 1);
      assert.ok(attempts[0]);
      assert.equal(page.get("transaction-dialog").open, true);
      assert.deepEqual(draft(), before);
      assert.equal(form.querySelector('button[type="submit"]').disabled, false);
      assert.match(page.get("toast").textContent, language === "tr" ? /formda korundu/i : /kept in the form/i);
      assert.equal(page.problems.length, 1);
      assert.match(page.problems[0], /Sunucuya ulaşılamıyor|reach the server/i);
      page.problems.shift();
      const committed = await purchases();
      assert.equal(committed.length, 1);
      assert.equal(committed[0].amount_minor, 12345);

      await page.submit("transaction-form");
      assert.equal(attempts.length, 2);
      assert.equal(attempts[1], attempts[0]);
      assert.equal(page.get("transaction-dialog").open, false);
      assert.deepEqual(await purchases(), committed);
      const updated = (await page.api("/api/settings")).accounts.find(a => a.id === account.id);
      assert.equal(updated.balance_minor, account.balance_minor - 12345);
      page.done();
    } finally {
      page.close();
      await server.stop();
    }
  });
}
