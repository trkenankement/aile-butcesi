// Bütün sayfaları ve pencereleri bilgisayar ve telefon genişliğinde, açık ve koyu görünümde açıp denetler.
// Kullanım: node tara.cjs <adres> <üye adı> <şifre>   (playwright ve axe-core gerekir)
const { chromium } = require("playwright");
const axe = require("axe-core").source;

const [base = "http://127.0.0.1:8766/", name = "Elif", secret = "aile1234"] = process.argv.slice(2);
const RULES = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa", "best-practice"];
// Boş açılınca anlamsız kalan pencereler uygulamanın kendi işleviyle açılır.
const OPENERS = {
  "transaction-dialog": "openDialog()",
  "incomes-dialog": "openIncomes(viewerId())",
  "settings-dialog": "openSettingsDialog('accounts', settings.accounts[0])"
};

(async () => {
  const browser = await chromium.launch();
  const problems = new Map();
  let views = 0;
  const report = (text, where) => problems.set(text, [...(problems.get(text) || []), where]);

  const scan = async (label, viewport, colorScheme) => {
    // Pencere açılırken yarı saydam yazı ölçülmesin diye animasyonlar kapalıdır.
    const context = await browser.newContext({ viewport, colorScheme, reducedMotion: "reduce", bypassCSP: true });
    const page = await context.newPage();
    page.on("pageerror", (error) => report(`sayfa hatası: ${error.message}`, label));
    page.on("dialog", (dialog) => dialog.accept());
    const check = async (where) => {
      views += 1;
      const found = await page.evaluate(async (rules) => (await axe.run(document, { runOnly: rules, resultTypes: ["violations"] })).violations
        .flatMap((rule) => rule.nodes.slice(0, 3).map((node) => `${rule.id}: ${rule.help} (${node.target.join(" ")})${rule.id === "color-contrast" ? ` ${node.any[0]?.data?.fgColor} / ${node.any[0]?.data?.bgColor}` : ""}`)), RULES);
      found.forEach((text) => report(text, `${label}/${where}`));
      if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)) report("sayfa yana taşıyor", `${label}/${where}`);
    };
    const open = async () => { await page.goto(base); await page.evaluate(axe); await page.waitForTimeout(400); };

    await open();
    await check("giriş");
    const { members } = await (await page.request.get(`${base}api/session`)).json();
    const answer = await page.request.post(`${base}api/session`, { data: { member_id: members.find((member) => member.name === name).id, pin: secret },
      headers: { Origin: new URL(base).origin } });
    if (!answer.ok()) throw new Error("Giriş yapılamadı; üye adını ve şifreyi denetleyin.");
    await open();
    await page.waitForFunction("transactionsLoaded");
    for (const target of await page.evaluate(() => [...new Set([...document.querySelectorAll("[data-page]")].map((item) => item.dataset.page))])) {
      await page.evaluate((value) => window.showPage(value), target);
      await page.waitForTimeout(400);
      await check(target);
    }
    for (const id of await page.evaluate(() => [...document.querySelectorAll("dialog")].map((item) => item.id))) {
      await page.evaluate(() => document.querySelectorAll("dialog[open]").forEach((item) => item.close()));
      await page.evaluate(OPENERS[id] || `document.getElementById("${id}").showModal()`);
      await page.waitForTimeout(200);
      await check(id);
    }
  };

  const wide = { width: 1280, height: 900 }, phone = { width: 390, height: 844 };
  await Promise.all([scan("bilgisayar", wide, "light"), scan("telefon", phone, "light"), scan("bilgisayar koyu", wide, "dark"), scan("telefon koyu", phone, "dark")]);
  await browser.close();
  for (const [text, where] of problems) console.log(`- ${text}\n    ${where.length} yerde: ${where.slice(0, 5).join(", ")}`);
  console.log(`${views} görünüm denetlendi; ${problems.size ? `${problems.size} kusur var` : "kusur yok"}.`);
  process.exit(problems.size ? 1 : 0);
})().catch((error) => { console.error(error.message); process.exit(2); });
