// Ekranların uçtan uca denemesi. Kurulum ve çalıştırma:
//   npm ci --ignore-scripts --prefix app/tests/ekran && npm test --prefix app/tests/ekran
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

test("ilk kurulumdan geri yüklemeye", () => using("bos", async (_, newPage) => {
  const page = newPage("tr");
  const step = async (name, action) => { page.place = name; await action(); };
  const balance = async (id) => (await page.api("/api/settings")).accounts.find((account) => account.id === id).balance_minor;
  const count = async () => (await page.api("/api/transactions")).length;
  const entry = async (fields) => {
    await page.press("open-transaction");
    Object.entries(fields).forEach(([name, value]) => page.fill(`transaction-${name}`, value));
  };
  const saveEntry = async () => {
    await page.submit("transaction-form");
    assert.equal(page.get("transaction-dialog").open, false, page.get("toast").textContent);
  };
  let bank, cash, card, food, bills;

  await step("yönetici", async () => {
    await page.open();
    for (const [id, value] of [["admin-name", "Ayşe"], ["admin-password", "sifre-1"], ["admin-again", "sifre-1"]]) page.fill(id, value);
    await page.submit("login-admin-form");
    await page.reloaded();
  });

  await step("sihirbaz", async () => {
    assert(page.get("setup-dialog").open);
    page.fill("setup-family", "Kaya Ailesi");
    await page.submit("setup-form");
    const [me, partner] = page.get("setup-members").children;
    page.fill(me.querySelector(".setup-member-income"), "60.000");
    page.fill(partner.querySelector(".setup-member-name"), "Can");
    page.fill(partner.querySelector(".setup-member-income"), "40.000,50");
    await page.submit("setup-form");
    await page.press("setup-add-account");
    const [shared, wallet, third] = page.get("setup-accounts").children;
    page.fill(shared.querySelector(".setup-account-balance"), "100.000");
    page.fill(wallet.querySelector(".setup-account-balance"), "1.500");
    page.fill(third.querySelector(".setup-account-name"), "Kart");
    page.fill(third.querySelector(".setup-account-kind"), "kredi_karti");
    page.fill(third.querySelector(".setup-account-balance"), "5.000");
    page.fill(third.querySelector(".setup-account-day"), "15");
    await page.submit("setup-form");
    assert.equal(page.get("setup-step-label").textContent, "4 / 4", page.get("setup-error").textContent);
    await page.submit("setup-form");
    await page.reloaded();
    const settings = await page.api("/api/settings");
    assert.deepEqual(settings.members.map((member) => member.monthly_income_minor), [6000000, 4000050]);
    [bank, cash, card] = ["ortak", "nakit", "kredi_karti"].map((kind) => settings.accounts.find((account) => account.kind === kind).id);
    assert.deepEqual(await Promise.all([bank, cash, card].map(balance)), [10000000, 150000, -500000]);
    [food, bills] = ["Mutfak", "Faturalar"].map((name) => settings.categories.find((category) => category.name === name).id);
  });

  await step("harcama, hemen yenisi ve bölme", async () => {
    await entry({ amount: "1.234,56", category: food, account: bank, description: "Market" });
    await page.press("save-again");
    page.fill("transaction-amount", "300");
    page.fill("transaction-category", food);
    await page.press("split-toggle");
    const parts = page.get("split-rows").children;
    page.fill(parts[0].querySelector("input"), "180");
    page.fill(parts[1].querySelector("select"), bills);
    page.fill(parts[1].querySelector("input"), "120");
    await saveEntry();
    assert.equal(await balance(bank), 10000000 - 123456 - 30000);
  });

  await step("taksit ve iade", async () => {
    await entry({ amount: "1.000", category: food, account: card, installments: "3", description: "Tencere" });
    await saveEntry();
    const plan = (await page.api("/api/transactions")).filter((row) => row.title === "Tencere");
    assert.deepEqual(plan.map((row) => row.amount_minor).sort(), [33333, 33333, 33334]);
    await page.show("transactions");
    await page.press(/^Tencere işlemini düzenle/);
    assert.equal(page.get("transaction-amount").value, "1.000,00");
    await page.press("refund-from");
    page.fill("transaction-amount", "250");
    await saveEntry();
    assert((await page.api("/api/transactions")).some((row) => row.refund_of && row.amount_minor === -25000));
  });

  await step("silme ve geri alma", async () => {
    const before = await count();
    await page.press(/^Market işlemini sil/);
    assert.equal(await count(), before - 1);
    await page.press(/^Geri al$/);
    assert.equal(await count(), before);
  });

  await step("ekstre", async () => {
    const before = await count();
    await page.press("statement-open");
    page.fill("statement-account", card);
    const day = (await page.api("/api/settings")).today.split("-").reverse().join(".");
    const content = new TextEncoder().encode(`Tarih;Açıklama;Tutar\n${day};MARKET A;-250,75\n${day};BENZİNLİK;-900,00\n${day};MARKET A;-10,00\n`);
    const input = page.get("statement-file");
    Object.defineProperty(input, "files", { value: [{ name: "ekstre.csv", size: content.length, arrayBuffer: async () => content }] });
    input.dispatchEvent(new page.dom.window.Event("change", { bubbles: true }));
    await page.settle();
    const choices = page.all("#statement-rows select");
    assert.equal(choices.length, 3, page.get("statement-error").textContent);
    page.fill(choices[0], `c${food}`);
    assert.equal(choices[2].value, `c${food}`);  // aynı işyeri aynı kategoriyi alır
    page.fill(choices[1], `c${bills}`);
    await page.submit("statement-form");
    assert.equal(await count(), before + 3);
    await page.press("statement-undo");
    assert.equal(await count(), before);
    await page.press("statement-close");
  });

  await step("yedek ve geri yükleme", async () => {
    await page.show("settings");
    await page.press("backup-now");
    const kept = await count();
    await entry({ amount: "50", category: food, account: cash });
    await saveEntry();
    await page.press(/yedeğini geri yükle$/);
    assert.match(page.question, /2 üye, 3 hesap/);
    assert.match(page.message, /^Geri yüklendi/);
    await page.reloaded();
    await page.login("Ayşe", "sifre-1");
    assert.equal(await count(), kept);
    assert.equal(await balance(cash), 150000);
  });
  page.done();
}));

// Örnek ailede her üyenin gördüğü bütün sayfalar; Genel Bakış'ın rakamları kayıtlardan ayrıca hesaplanır.
for (const language of ["tr", "en"]) {
  test(`örnek ailenin bütün sayfaları (${language})`, () => using("ornek", async (server, newPage) => {
    assert.equal(server.members.length, 3);
    for (const name of server.members) {
      const page = newPage(language);
      await page.login(name, "123456");
      const { categories } = await page.api("/api/settings");
      const spending = new Set(categories.filter((row) => ["expense", "donation", "reserve", "personal_goal"].includes(row.behavior)).map((row) => row.id));
      const records = await page.api("/api/transactions");
      const money = (minor) => page.dom.window.eval(`formatMoney(${minor / 100})`);
      const pages = page.all(".nav-link").map((link) => link.dataset.page);
      assert(pages.length >= 5, pages.join());
      for (const item of pages) {
        page.place = `${name}, ${item}`;
        await page.show(item);
        for (let month = 0; month < 3 && !page.get("month-nav").hidden; month += 1) {
          if (item === "overview") {
            const shown = page.dom.window.eval("selectedMonth");
            const own = records.filter((row) => row.transaction_date.startsWith(shown));
            const total = (rows) => money(rows.reduce((sum, row) => sum + row.amount_minor, 0));
            const cards = page.text("#page-overview");
            const [income, spent] = language === "tr" ? ["Gelir", "Harcama"] : ["Income", "Spending"];
            assert.equal(cards[cards.indexOf(income) + 1], total(own.filter((row) => row.transaction_type === "income" && !row.outside_budget)), page.place);
            assert.equal(cards[cards.indexOf(spent) + 1], total(own.filter((row) => row.transaction_type === "expense" && spending.has(row.category_id))), page.place);
          }
          await page.press("month-prev");
          page.check();
        }
        if (!page.get("month-nav").hidden) await page.press("month-next");
      }
      page.done();
    }
  }));
}
