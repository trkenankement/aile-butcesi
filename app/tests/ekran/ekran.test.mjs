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
    assert.equal(page.get("setup-session").value, "60");
    page.fill("setup-session", "15");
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
    assert.equal(settings.household.session_minutes, 15);
    assert.deepEqual(settings.members.map((member) => member.monthly_income_minor), [6000000, 4000050]);
    [bank, cash, card] = ["ortak", "nakit", "kredi_karti"].map((kind) => settings.accounts.find((account) => account.kind === kind).id);
    assert.deepEqual(await Promise.all([bank, cash, card].map(balance)), [10000000, 150000, -500000]);
    [food, bills] = ["Mutfak", "Faturalar"].map((name) => settings.categories.find((category) => category.name === name).id);
  });

  await step("harcama, hemen yenisi ve bölme", async () => {
    await entry({ amount: "1.234,56", category: food, account: bank, description: "Market" });
    page.get("save-again").click();
    page.get("transaction-form").requestSubmit();
    await page.settle();
    assert.equal(await count(), 1);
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

  await step("mükerrer işlem iptalinde form korunur", async () => {
    const before = await count();
    await entry({ amount: "1.234,56", category: food, account: bank, description: "Market" });
    const win = page.dom.window;
    const confirm = win.confirm;
    let message = "";
    win.confirm = (text) => { message = text; return false; };
    await page.submit("transaction-form");
    win.confirm = confirm;
    assert.match(message, /ikinci kez/);
    assert.equal(await count(), before);
    assert.equal(page.get("transaction-dialog").open, true);
    assert.equal(page.get("transaction-description").value, "Market");
    await page.press("cancel-dialog");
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

  await step("yedek ve geri yükleme", async () => {
    await page.show("settings");
    assert.equal((await page.api("/api/settings")).market_enabled, false);
    assert.equal(page.get("settings-offline").hidden, false);
    assert.equal(page.get("settings-auto-fx").closest("li").hidden, true);
    assert.equal(page.all("#statement-open, #statement-dialog").length, 0);
    assert.equal(page.get("protection-summary").hidden, false);
    assert.equal(page.get("privacy-market").textContent, "Çevrimdışı mod");
    assert.equal(page.get("privacy-session").textContent, "15 dakika");
    await page.press(page.get("privacy-session").closest("button"));
    assert.equal(page.document.activeElement.id, "session-minutes");
    await page.press("backup-now");
    assert.match(page.get("privacy-backup").textContent, /\d\d:\d\d/);
    const win = page.dom.window;
    const confirm = win.confirm;
    const prompts = [];
    win.confirm = (question) => { prompts.push(question); return false; };
    for (const link of [page.get("export-json"), page.get("report-csv"), page.all("#backup-rows a")[0]]) {
      assert.equal(link.dispatchEvent(new win.MouseEvent("click", { cancelable: true })), false);
      // The application warning is asynchronous; settle each question while
      // the explicit cancel override is active, before opening the next one.
      await page.settle();
    }
    win.confirm = confirm;
    assert.equal(prompts.length, 3);
    assert(prompts.every((text) => text.includes("şifresiz")));
    const fetch = win.fetch;
    win.fetch = async () => ({ ok: false });
    await win.eval("loadBackups()");
    win.fetch = fetch;
    assert.equal(page.get("privacy-backup").textContent, "Liste alınamadı");
    await page.press(/Yedek listesini yeniden yükle/);
    assert.match(page.get("privacy-backup").textContent, /\d\d:\d\d/);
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

  await step("beklemeden dönüşte oturum kapanır, bağlantı yoksa ekran kapalı kalır", async () => {
    const win = page.dom.window;
    const fetch = win.fetch;
    win.fetch = async () => { throw new Error("çevrimdışı"); };
    win.eval("lastUse = Date.now() - 16 * 60000");
    win.dispatchEvent(new win.Event("focus"));
    await page.settle();
    assert.equal(page.get("idle-screen").open, true);
    assert.equal(page.get("idle-retry").hidden, false);
    for (let i = 0; i < 3; i++) {
      const escape = new win.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
      page.get("idle-retry").dispatchEvent(escape);
      assert(escape.defaultPrevented && page.get("idle-screen").open);
    }
    win.fetch = fetch;
    await page.press("idle-retry");
    await page.reloaded();
    assert.equal(page.get("login").hidden, false);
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
        const untitled = page.all(".page.active thead th").filter((cell) => cell.scope !== "col" && cell.scope !== "colgroup");
        assert.deepEqual(untitled.map((cell) => cell.textContent), [], `${page.place}: sütun başlığında scope yok`);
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

test("iki sekmede aynı anda gizlenen sayfalar birlikte saklanır", () => using("ornek", async (_, newPage) => {
  const a = newPage("tr"), b = newPage("tr");
  await a.login("Elif", "123456");
  b.cookie = a.cookie;
  await b.open();
  await Promise.all([a.show("settings"), b.show("settings")]);
  await Promise.all([a.press("toggle-cards"), b.press("toggle-reports")]);
  const hidden = async () => (await a.api("/api/settings")).household.hidden_pages;
  assert.deepEqual(await hidden(), ["cards", "reports"]);
  await a.press("toggle-cards");
  assert.deepEqual(await hidden(), ["reports"]);
  a.done();
  b.done();
}));

test("üye ve ayar yöneticisi yalnız kullanabildikleri seçenekleri görür", () => using("ornek", async (_, newPage) => {
  const admin = newPage("tr"), member = newPage("tr");
  await admin.login("Elif", "123456");
  const family = await admin.api("/api/settings");
  const deniz = family.members.find((row) => row.name === "Deniz");
  const changeRole = async (manager) => {
    const role = family.roles.find((row) => !row.is_admin && row.see_budget && row.see_kasa && Boolean(row.manage_settings) === manager);
    assert(role);
    const response = await admin.send(admin.dom.window, "/api/members/" + deniz.id, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ role_id: role.id })
    });
    assert.equal(response.status, 200);
  };
  await changeRole(false);
  await member.login("Deniz", "123456");
  await member.show("scenarios");
  const cuts = member.all('.scenario-row[data-decision="cut"] .scenario-percent');
  assert(cuts.length > 0 && cuts.every((field) => field.disabled));
  await member.show("kasa");
  assert.equal(member.all('button[aria-label$="için hesap ekle"]').length, 0);
  await member.show("members");
  await member.press("account-note");
  member.fill("settings-kind", "ortak");
  assert.doesNotMatch(member.get("settings-kind-help").textContent, /aile kasası sayılır/);
  await member.press("settings-cancel");
  await changeRole(true);
  await member.open();
  await member.show("members");
  await member.press("family-settings");
  assert(member.get("setup-dialog").open);
  assert(!member.visible(member.get("setup-demo")));
  member.done();
  admin.done();
}));

test("döviz alımında ve satışında birim fiyat 1 gelir", () => using("ornek", async (_, newPage) => {
  const page = newPage("tr");
  await page.login("Elif", "123456");
  const response = await page.send(page.dom.window, "/api/assets", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: "Deneme doları", asset_type: "doviz", currency: "USD" })
  });
  assert.equal(response.status, 201);
  const asset = (await response.json()).id;
  await page.open();
  await page.show("investments");
  await page.press("add-trade");
  page.fill("trade-asset", asset);
  assert.equal(page.get("trade-price").value, "1");
  page.fill("trade-type", "sell");
  assert.equal(page.get("trade-price").value, "1");
  page.fill("trade-price", "1,01");
  page.fill("trade-type", "buy");
  assert.equal(page.get("trade-price").value, "1,01");
  page.done();
}));

// Yetki değişikliği açık bir formu sıfırlamadan menüyü ve hesap seçeneklerini günceller.
test("açık katkı formu rol değişikliğinde güncellenir", () => using("ornek", async (_, newPage) => {
  const admin = newPage("tr");
  const user = newPage("tr");
  await admin.login("Elif", "123456");
  const family = await admin.api("/api/settings");
  const member = family.members.find((row) => row.name === "Deniz");
  const manager = family.roles.find((role) => role.manage_settings && !role.is_admin);
  const limited = family.roles.find((role) => !role.manage_settings && !role.see_kasa && !role.is_admin);
  assert(member && manager && limited);
  const write = (method, path, body) => admin.send(admin.dom.window, path, {
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
  });
  assert.equal((await write("PUT", "/api/members/" + member.id, { role_id: manager.id })).status, 200);
  const made = await write("POST", "/api/accounts", { name: "Ortak kaynak", kind: "ortak" });
  assert.equal(made.status, 201);
  const source = (await made.json()).id;
  const kasa = family.accounts.find((account) => account.is_kasa).id;
  await user.login("Deniz", "123456");
  const count = (await admin.api("/api/transactions")).length;
  await user.show("kasa");
  await user.press("open-transaction");
  user.fill("transaction-type", "transfer");
  user.fill("transaction-member", member.id);
  user.fill("transaction-account", source);
  user.fill("transaction-target", kasa);
  user.fill("transaction-amount", "7,77");
  user.fill("transaction-description", "Kaydedilmemiş katkı");
  const when = user.get("transaction-date").value;
  const win = user.dom.window;
  // Yetki değişmediyse taslak seçeneklerine dokunulmaz.
  assert.equal(await win.eval("checkSessionAccess()"), false);
  assert.equal(user.get("transaction-account").value, String(source));

  assert.equal((await write("PUT", "/api/members/" + member.id, { role_id: limited.id })).status, 200);
  assert.equal(await win.eval("checkSessionAccess()"), true);
  await user.settle();
  assert.equal(user.get("transaction-dialog").open, true);
  assert.equal(user.get("transaction-amount").value, "7,77");
  assert.equal(user.get("transaction-description").value, "Kaydedilmemiş katkı");
  assert.equal(user.get("transaction-date").value, when);
  assert.equal(user.get("transaction-account").value, "");
  assert(![...user.get("transaction-account").options].some((option) => option.value === String(source)));
  assert.equal(user.document.querySelector('.nav-link[data-page="kasa"]').hidden, true);
  assert.equal(user.get("page-kasa").classList.contains("active"), false);
  assert.equal(user.get("transaction-account").required, true);
  assert.equal(user.get("transaction-account").checkValidity(), false);
  assert.equal((await admin.api("/api/transactions")).length, count);
  await user.press("cancel-dialog");
  user.done();
  admin.done();
}));
