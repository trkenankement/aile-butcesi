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
// Metin gezgini hemen biter; öteki her şey vekildir.
const emptyDocument = new Proxy(stub(), { get: (target, key) => (key === "createTreeWalker" ? () => ({ nextNode: () => null }) : key === "querySelectorAll" ? () => [] : stub()) });
const page = vm.createContext({ document: emptyDocument, NodeFilter: stub(), navigator: { language: "tr" }, window: stub(), sessionStorage: stub(), localStorage: { getItem: () => null, setItem() {} }, location: { hash: "" }, history: stub(),
  fetch: () => new Promise(() => {}), console, ResizeObserver: stub(), Option: stub(), Event: stub(), Intl, URL, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {} });
const order = [...readFileSync(new URL("../src/web/index.html", import.meta.url), "utf8").matchAll(/<script src="(js\/[^"]+)"/g)].map((match) => match[1]);
vm.runInContext(readFileSync(new URL("../src/web/i18n.js", import.meta.url), "utf8"), page, { filename: "i18n.js" });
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

test("seçili ayın listesi", () => {
  const titles = () => run("transactionsForSelectedMonth().map((t) => t.title).join()");
  run(`selectedMonth = "2026-11"; transactions = [{ id: 1, date: "2026-11-02", title: "a" }, { id: 2, date: "2026-12-01", title: "b" },
    { id: 3, date: "2026-11-05", title: "c" }, { id: 4, date: "2026-11-02", title: "d" }];`);
  assert.equal(titles(), "c,d,a");
  assert.equal(run("transactionsForSelectedMonth() === transactionsForSelectedMonth()"), true);
  run('selectedMonth = "2026-12"');
  assert.equal(titles(), "b");
  run('transactions = transactions.filter((t) => t.id !== 2)');  // silinen kayıt eski listeden okunmaz
  assert.equal(titles(), "");
});

test("ay yazımı", () => {
  for (const text of ["2026-11", "11/2026", "11.2026", "Kasım 2026", "kas 2026"]) assert.equal(run(`parseMonth(${JSON.stringify(text)})`), "2026-11", text);
  for (const text of ["", "13/2026", "Kasım", "2026"]) assert.equal(run(`parseMonth(${JSON.stringify(text)})`), "", text);
});

// Mert'in geliri kesildi: senaryo tek başına da, maaşı ayrıca 0 yazılınca da aynı sonucu verir.
test("senaryo ile maaş değişikliği iki kez sayılmaz", () => {
  run(`members = [{ id: 1, name: "Elif", active: true }, { id: 2, name: "Mert", active: true }];
    categories = [{ id: 5, name: "Harçlık", active: true, rate: 80, is_family: false }]; transactions = [];`);
  const outcome = (rows, scenario) => run(`settings = { today: "2026-12-10", accounts: [], members: [], fixed_limits: { "2026-12": { 2: { 5: 300000 } } }, limits: {},
    member_incomes: ${JSON.stringify(rows)}.map(([member_id, effective_month, tl]) => ({ member_id, effective_month, monthly_income_minor: tl * 100 })) };
    (() => { const o = scenarioOutcome(${JSON.stringify({ member_id: 2, income_drop_bp: 10000, extra_income_minor: 0, ...scenario })}, { 5: 5000 });
      return JSON.stringify([o.base, o.income, o.gap, fixedLimitWarnings(o).length]); })()`);
  const normal = [[1, "2020-01", 60000], [2, "2020-01", 40000]];
  assert.equal(outcome(normal, {}), "[100000,60000,20000,1]");
  assert.equal(outcome([...normal, [2, "2026-12", 0]], {}), "[100000,60000,20000,1]");
  assert.equal(outcome([...normal, [2, "2026-11", 0]], { active_since: "2026-11-15" }), "[100000,60000,20000,1]");
  assert.equal(outcome([...normal, [2, "2026-12", 20000]], { active_since: "2026-12-01", income_drop_bp: 5000 }), "[100000,80000,40000,1]");
  assert.equal(outcome([...normal, [2, "2026-12", 0]], { member_id: null, income_drop_bp: 3000, active_since: "2026-12-01" }), "[100000,42000,2000,1]");
});

test("senaryoda kuruşa yuvarlanan sıfır fark açık değildir", () => {
  run(`members = [{ id: 1, name: "Elif", active: true }]; transactions = [];
    categories = [{id:1,active:true,rate:33.33},{id:2,active:true,rate:33.33},{id:3,active:true,rate:33.34}];
    settings = { today:"2026-12-10", accounts:[], members, member_incomes:[{member_id:1,effective_month:"2020-01",monthly_income_minor:19300050}] };`);
  assert.equal(run('scenarioOutcome({member_id:null,income_drop_bp:0,extra_income_minor:0},{}).gap === 0'), true);
  assert.equal(run('runwayText(0,193000.50)'), "Açık yok; birikim tüketilmiyor.");
  assert.match(run('runwayText(-0.01,193000.50)'), /açık var/);
});

test("net varlık ekseni eksiyi de gösterir", () => {
  const scale = (values) => JSON.parse(run(`JSON.stringify(worthScale(${JSON.stringify(values)}))`));
  assert.deepEqual(scale([0, 40000]), { step: 10000, floor: 0, ceiling: 40000 });
  assert.deepEqual(scale([-5000, 30000]), { step: 10000, floor: -10000, ceiling: 30000 });
  assert.equal(scale([-5000, -100]).ceiling > 0, true);
  assert.equal(run("compactSigned(-15000000)"), "−₺150 bin");
});

test("ödeme takvimi", () => {
  run(`controlsOwner = controlsAccount = () => true; members = [{ id: 1, name: "Elif", active: true }]; regularIncome = new Set([9]);
    const kart = (extra) => ({ id: 3, name: "Kart", kind: "kredi_karti", active: true, track_balance: true, balance_minor: -90000, statement_day: 20, payment_day: 1, owner_member_id: 1,
      card: { statement_date: "2026-12-20", due_date: "2027-01-01", remaining_minor: 60000 }, ...extra });
    settings = { today: "2026-12-25", members, categories: [{ id: 5, name: "Kira" }], member_incomes: [],
      accounts: [{ id: 1, name: "Banka", kind: "banka", active: true, owner_member_id: 1 }, kart()],
      recurring: [
        { id: 1, title: "Kira", active: true, transaction_type: "expense", frequency: "monthly", anchor_day: 31, next_date: "2026-11-30", end_date: "2027-02-28", account_id: 1, category_id: 5, member_id: 1, amount_minor: 100000 },
        { id: 2, title: "Dizi", active: true, transaction_type: "expense", frequency: "monthly", anchor_day: 5, next_date: "2027-01-05", end_date: null, account_id: 3, category_id: 5, member_id: 1, amount_minor: 2000 }] };
    const satir = (date, amount, extra) => ({ date, amount, title: "Taksit", type: "expense", accountId: 3, memberId: 1, installmentGroup: 7, installmentNo: 2, installmentCount: 4, category: "Kira", ...extra });
    transactions = [satir("2026-12-10", 50), satir("2027-01-10", 50), satir("2027-02-10", 50),
      { date: "2026-12-03", amount: 400, title: "Kart ödemesi", type: "transfer", accountId: 1, targetAccountId: 3, memberId: 1 }];`);
  const shown = (month) => JSON.parse(run(`JSON.stringify(calendarEntries("${month}").map((e) => [e.date, e.title, e.amount, e.state, e.kind]))`));
  // Onaylanmamış Kasım kirası Aralık'ta gecikmiş görünür; 31'i olmayan ayda son güne kayar.
  assert.deepEqual(shown("2026-12"), [["2026-11-30", "Kira", 1000, "late", "payment"], ["2026-12-03", "Kart ödemesi", 400, "done", "payment"],
    ["2026-12-10", "Taksit", 50, "done", "oncard"], ["2026-12-31", "Kira", 1000, "wait", "payment"]]);
  assert.deepEqual(shown("2027-01"), [["2027-01-01", "Kart ödemesi", 600, "wait", "payment"], ["2027-01-05", "Dizi", 20, "wait", "oncard"],
    ["2027-01-10", "Taksit", 50, "planned", "oncard"], ["2027-01-31", "Kira", 1000, "wait", "payment"]]);
  // Kesilmemiş ekstre: 21 Aralık - 20 Ocak arasındaki taksit ve abonelik. Kiranın son günü 28 Şubat'tır.
  assert.deepEqual(shown("2027-02").filter((row) => row[4] === "payment"), [["2027-02-01", "Kart ödemesi", 70, "estimate", "payment"], ["2027-02-28", "Kira", 1000, "wait", "payment"]]);
  assert.deepEqual(shown("2027-03").filter((row) => row[1] === "Kira"), []);
  assert.deepEqual(JSON.parse(run('JSON.stringify(calendarTotals(calendarEntries("2027-01")))')), { paid: 0, left: 1600, estimated: false });
  // Maaş girilmediyse beklenen gelir; girildiyse, tekrar kuralı dursa da ikinci kez beklenmez.
  const expected = () => run('calendarIncome("2027-01", calendarEntries("2027-01"))');
  run(`settings.member_incomes = [{ member_id: 1, effective_month: "2026-01", monthly_income_minor: 5000000 }];
    settings.recurring.push({ id: 3, title: "Maaş", active: true, transaction_type: "income", frequency: "monthly", anchor_day: 15, next_date: "2027-01-15", end_date: null, account_id: 1, category_id: 9, member_id: 1, amount_minor: 5000000 },
      { id: 4, title: "Kira geliri", active: true, transaction_type: "income", frequency: "monthly", anchor_day: 7, next_date: "2027-01-07", end_date: null, account_id: 1, category_id: 8, member_id: 1, amount_minor: 300000 })`);
  assert.equal(expected(), 53000);
  run('settings.recurring[2].next_date = "2027-02-15"; transactions.push({ date: "2027-01-02", amount: 50000, title: "Maaş", type: "income", accountId: 1, memberId: 1, categoryId: 9 })');
  assert.equal(expected(), 53000);  // ileri tarihli maaş kaydı da bekleniyor
  // Bugünkü ekstrenin tamamı ileri tarihle ödenmişse ayrıca istenmez.
  run('transactions.push({ date: "2026-12-31", amount: 600, title: "Ödeme", type: "transfer", accountId: 1, targetAccountId: 3, memberId: 1 })');
  assert.deepEqual(shown("2027-01").filter((row) => row[1] === "Kart ödemesi"), []);
});

// Aynı örnekler sunucuda test_rules.py ile denetlenir.
test("aylık bütçe sunucudakiyle aynıdır", () => {
  const { today, cases } = JSON.parse(readFileSync(new URL("butce_ornekleri.json", import.meta.url), "utf8"));
  run("regularIncome = new Set([1])");
  cases.forEach((example, number) => {
    run(`members = ${JSON.stringify(example.members)};
      settings = { today: "${today}", member_incomes: ${JSON.stringify(example.history)}.map(([member_id, effective_month, monthly_income_minor]) => ({ member_id, effective_month, monthly_income_minor })) };
      transactions = ${JSON.stringify(example.income)}.map(([date, memberId, regular, outsideBudget, minor]) => ({ type: "income", date, memberId, categoryId: regular ? 1 : 2, outsideBudget, amount: minor / 100 }));`);
    for (const [month, base] of Object.entries(example.base)) assert.equal(Math.round(run(`budgetBase("${month}").amount * 100`)), base, `örnek ${number}, ${month}`);
  });
  run("regularIncome = new Set()");
});

test("bütçe dışı gelir dağıtılmaz; reel değişim", () => {
  run(`settings = { today: "2026-12-10", member_incomes: [], members: [] }; members = [];
    transactions = [{ type: "income", date: "2026-12-05", amount: 1000, memberId: 1 }, { type: "income", date: "2026-12-06", amount: 9000, memberId: 1, outsideBudget: true }];`);
  assert.equal(run('budgetBase("2026-12").amount'), 1000);
  run("reportData = { inflation_bp: 5000 }");
  assert.equal(Math.round(run("realChange(165, 100)")), 10);
  assert.equal(run("realChange(165, 0)"), null);
});

test("vadesi gelen maaş o ayın geliriyle gelir", () => {
  const due = (incomes, extra = "") => run(`members = [{ id: 1, name: "Elif", active: true }]; regularIncome = new Set([9]);
    settings = { today: "2026-05-20", member_incomes: ${JSON.stringify(incomes)}.map(([effective_month, tl]) => ({ member_id: 1, effective_month, monthly_income_minor: tl * 100 })),
      recurring: [{ id: 1, active: 1, transaction_type: "income", member_id: 1, category_id: 9, frequency: "monthly", next_date: "2026-05-25", amount_minor: 10000000 }${extra}] };
    dueAmount(settings.recurring[0])`);
  assert.equal(due([["2000-01", 100000], ["2026-05", 97250]]), 9725000);
  assert.equal(due([["2000-01", 100000], ["2026-05", 0]]), 10000000);  // gelir 0 yazıldıysa kuralın tutarı kalır; gelmediyse Atla denir
  assert.equal(due([["2000-01", 97250]], ', { id: 2, active: 1, transaction_type: "income", member_id: 1, category_id: 9, frequency: "monthly", next_date: "2026-05-28", amount_minor: 1 }'), 10000000);
});

test("Excel'den aylık gelir yapıştırma", () => {
  const amount = (text) => run(`pastedAmount(${JSON.stringify(text)})`);
  for (const [text, value] of [["98.450,50", 98450.5], ["98,450.50", 98450.5], ["₺98.450,50 ", 98450.5], ["98450,5034", 98450.5], ["98450.567", 98450.57], ["98,450", 98450], ["1.098.450", 1098450],
    ["1,098,450.25", 1098450.25], ["98450", 98450], ["0", 0], ["-", 0], ["98.450,00 TL", 98450]]) assert.equal(amount(text), value, text);
  for (const text of ["-500", "abc", "1.23,45", "#YOK", ""]) assert.ok(Number.isNaN(amount(text)), text);
  const paste = (text, start = 0) => JSON.parse(run(`JSON.stringify(readPasted(${JSON.stringify(text)}, ${start}))`));
  assert.deepEqual(paste("100\r\n200\r\n\r\n300\r\n", 4), { cells: [[4, 100], [5, 200], [6, null], [7, 300]], extra: 0 });
  assert.deepEqual(paste("Net\n100\n200\n"), { cells: [[0, 100], [1, 200]], extra: 0 });
  assert.deepEqual(paste("100\t200\t300\n"), { cells: [[0, 100], [1, 200], [2, 300]], extra: 0 });  // yan yana satır
  assert.deepEqual(paste("Ocak\tŞubat\n100\t200"), { cells: [[0, 100], [1, 200]], extra: 0 });
  assert.deepEqual(paste("Mayıs\t500\nAğu.26\t800\nToplam\t1300", 0), { cells: [[4, 500], [7, 800]], extra: 1 });
  assert.deepEqual(paste("Ay\tMaaş\nOcak\t100\nŞubat\t90"), { cells: [[0, 100], [1, 90]], extra: 0 });
  assert.deepEqual(paste("1\t100\n2\t90", 6), { cells: [[0, 100], [1, 90]], extra: 0 });
  assert.equal(paste("1\n2\n3", 10).extra, 1);
  assert.match(paste("150\t100\n150\t90").error, /Birden çok/);
  assert.match(paste("100\n#YOK\n90").error, /#YOK/);
});

test("cümle sonu", () => {
  assert.equal(run('sentence("Kayıt silinemedi")'), "Kayıt silinemedi.");
  assert.equal(run('sentence("Olmadı!")'), "Olmadı!");
});

// Kullanıcının yazdığı ad çevrilmez, ama bir arayüz cümlesini de bozmaz.
test("İngilizce çeviri: kayıt adı sözcüğün ortasından korunmaz", async () => {
  const shown = [];
  const window = new Proxy({ confirm: (message) => shown.push(message), alert() {}, prompt() {},
    fetch: async () => ({ ok: true, status: 200, clone: () => ({ json: async () => ({ transactions: [{ title: "Maaş" }, { title: "Ortak" }, { title: "Market" }, { title: "Mutfak birikimi" }], accounts: [{ name: "Acil durum birikimi" }] }) }) }) },
    { get: (target, key) => (key in target ? target[key] : stub()) });
  const english = vm.createContext({ document: emptyDocument, NodeFilter: stub(), Node: stub(), navigator: { language: "en" }, window,
    localStorage: { getItem: () => null, setItem() {} }, MutationObserver: class { observe() {} } });
  for (const file of ["en.js", "i18n.js"]) vm.runInContext(readFileSync(new URL(`../src/web/${file}`, import.meta.url), "utf8"), english, { filename: file });
  await window.fetch("api/transactions");
  window.confirm(`Maaşın yattığı, faturaların ödendiği banka hesabı. Sahibi "Ortak" olan hesap ailenindir.`);
  window.confirm("Maaş kaydını sil");
  // Uygulamanın yazdığı açıklama ad sayılmaz; hazır metin seçili dilde doldurulur.
  window.confirm("Market iadesi");
  window.confirm("Mutfak birikimi");
  window.confirm("Acil durum birikimi"); // ailenin hesaba verdiği ad
  assert.deepEqual(shown, ['The bank account receiving salary and paying bills. An account owned by "Shared" belongs to the family.', "Delete the Maaş entry", "Refund: Market", "Groceries savings", "Acil durum birikimi"]);
  assert.equal(vm.runInContext('inLanguage("{0} iadesi", "Market")', english), "Refund: Market");
  shown.length = 0;
  for (const text of ["Dosyada geçersiz işlem tutarı veya iade işareti var", "transactions tablosunda geçersiz Unicode metni var (title)",
    "İşlem başlığı görünmez karakterden oluşamaz", "Üye adı görünmez karakterden oluşamaz"]) window.confirm(text);
  assert.deepEqual(shown, ["The file has an invalid transaction amount or refund mark", "Invalid Unicode text in table transactions (title)",
    "Transaction title cannot consist of invisible characters", "Member name cannot consist of invisible characters"]);
  assert.equal(run('inLanguage("{0} iadesi", "Market")'), "Market iadesi");
});

function entryPage(language, amount = "") {
  const context = vm.createContext({
    document: new Proxy(emptyDocument, { get: (target, key) => key === "getElementById"
      ? (id) => id === "transaction-amount" ? { value: amount } : stub() : target[key] }),
    navigator: { language }, window: { fetch: stub(), confirm: stub(), alert: stub(), prompt: stub() }, NodeFilter: stub(), Node: stub(), Option: stub(),
    localStorage: { getItem: () => null }, MutationObserver: class { observe() {} },
    formatMoneySigned: String
  });
  for (const file of ["en.js", "i18n.js", "js/core.js", "js/budget.js", "js/fx-candidate.js", "js/entry.js", "js/transactions.js"]) {
    vm.runInContext(readFileSync(new URL(`../src/web/${file}`, import.meta.url), "utf8"), context, { filename: file });
  }
  return (code) => vm.runInContext(code, context);
}

test("tutar aramasında binlik ayırıcı isteğe bağlıdır", () => {
  for (const [language, text] of [["en", "1234.56"], ["tr", "1234,56"]]) {
    const evaluate = entryPage(language);
    assert.equal(evaluate(`transactions = [{ type: "expense", amount: 1234.56, date: selectedMonth + "-01" }];
      txFilter.text = "${text}"; filteredTransactions().length`), 1);
  }
});

test("bakiyeye veya limite eşit harcama aşım sayılmaz", () => {
  const evaluate = entryPage("tr", "0,07");
  for (const kind of ["kredi_karti", "banka", "birikim"]) {
    const warning = (balance) => evaluate(`payingFromSavings("expense", { kind: "${kind}", track_balance: true, credit_limit_minor: 0, balance_minor: ${balance} })`);
    assert.doesNotMatch(warning(7), /aşar|eksiye|fazla/);
    assert.match(warning(6), /aşar|eksiye|fazla/);
  }
});

test("kart limiti uyarısı ileri aylardaki taksitleri de sayar", () => {
  const card = (available) => `{ kind: "kredi_karti", track_balance: true, credit_limit_minor: 500000, balance_minor: -150000, card: { available_minor: ${available} } }`;
  assert.match(entryPage("tr", "600")(`payingFromSavings("expense", ${card(50000)})`), /limit 500; .*aşar/);
  assert.equal(entryPage("tr", "500")(`payingFromSavings("expense", ${card(50000)})`), "");
});

test("taksit önizlemesinde kalan kuruşlar ilk taksite eklenir", () => {
  const evaluate = entryPage("tr");
  assert.match(evaluate("installmentHint(100, 3)"), /33,34.*33,33/);
  assert.match(evaluate("installmentHint(99, 3)"), /Ayda .*33,00/);
  assert.match(evaluate("installmentHint(0.02, 3)"), /çok küçük|kadar küçük/);
  assert.match(entryPage("en")("setCurrency('USD'); installmentHint(100, 3)"), /first instalment.*33\.34.*33\.33/i);
});

test("kısmi iadeler kuruş olarak toplanır, düzenlenen iade hariç tutulur", () => {
  const evaluate = entryPage("tr");
  evaluate("transactions = [{id: 1, amount: 0.8}, {id: 2, refundOf: 1, amount: -0.7}, {id: 3, refundOf: 1, amount: -0.1}]");
  assert.equal(evaluate("refundTotals(null).get(1)"), 80);
  assert.equal(evaluate("refundTotals(3).get(1)"), 70);
});

test("takvimdeki son ödeme günü sunucuyla aynı kuraldır", () => {
  const dues = (statement, payment, month) => JSON.parse(run(`JSON.stringify(statementsDueIn({ statement_day: ${statement}, payment_day: ${payment} }, "${month}").map((s) => [s.cut, s.due]))`));
  assert.deepEqual(dues(30, 31, "2027-03"), [["2027-02-28", "2027-03-31"], ["2027-03-30", "2027-03-31"]]);
  assert.deepEqual(dues(30, 31, "2027-04"), []);
  assert.deepEqual(dues(20, 1, "2027-01"), [["2026-12-20", "2027-01-01"]]);
  assert.deepEqual(dues(5, 15, "2027-01"), [["2027-01-05", "2027-01-15"]]);
});

function englishPage(extra = {}) {
  const shown = [];
  const window = { fetch: stub(), confirm: (message) => shown.push(message), alert: stub(), prompt: stub(), ...extra };
  const context = vm.createContext({ document: emptyDocument, NodeFilter: stub(), Node: stub(), navigator: { language: "en" }, window,
    localStorage: { getItem: () => null }, MutationObserver: class { observe() {} } });
  for (const file of ["en.js", "i18n.js"]) vm.runInContext(readFileSync(new URL(`../src/web/${file}`, import.meta.url), "utf8"), context, { filename: file });
  return { window, shown, context };
}

test("İngilizcede hata, onay ve alan uyarıları Türkçe kalmaz", () => {
  const said = [];
  class Input { setCustomValidity(message) { said.push(message); } }
  const { window, shown } = englishPage({ HTMLInputElement: Input });
  window.confirm("Kaydedilemedi: Üye bulunamadı. Bilgiler formda korundu.");
  assert.equal(shown.at(-1).includes("bulunamadı"), false);
  for (const question of ["Kaydedilemedi: Üye bulunamadı", "Üye bulunamadı."]) {
    window.confirm(question);
    assert.equal(/[çğışİ]/.test(shown.at(-1)), false, shown.at(-1));
  }
  new Input().setCustomValidity("Tutarı 1.234,56 biçiminde, sıfırdan büyük girin.");
  new Input().setCustomValidity("");
  assert.deepEqual([/[çğışİ]/.test(said[0]), said[1]], [false, ""]);
});

// Giriş ekranını sahte öğelerle açar; üyenin adına dokunulduktan sonra hangi panelin göründüğünü söyler.
function loginPage(info) {
  const elements = new Map();
  const element = (id = "") => {
    const node = { id, hidden: true, value: "", textContent: "", children: [], listeners: {}, reset() {}, focus() {}, select() {}, setAttribute() {},
      append: (...items) => node.children.push(...items), replaceChildren: (...items) => { node.children = items; },
      addEventListener: (name, action) => { node.listeners[name] = action; }, querySelector: () => null, querySelectorAll: () => [] };
    return node;
  };
  const byId = (id) => elements.get(id) || elements.set(id, element(id)).get(id);
  const document = { getElementById: byId, createElement: () => element(), querySelector: () => element(), querySelectorAll: () => [] };
  const sent = [];
  const listeners = {};
  const location = { hash: "", reloaded: 0, reload() { location.reloaded += 1; } };
  const context = vm.createContext({ document, window: { fetch: stub(), addEventListener: (name, action) => { listeners[name] = action; } },
    tabStore: { getItem: () => null, setItem() {} }, location, Option: stub(), inLanguage: (text) => text,
    localStorage: { setItem() {} }, info, sent, console });
  vm.runInContext(readFileSync(new URL("../src/web/session.js", import.meta.url), "utf8"), context, { filename: "session.js" });
  vm.runInContext("session = info; enter = async (body) => { sent.push(body); }; showLogin();", context);
  return { byId, sent, listeners, location, touch: (index) => byId("login-members").children[index].listeners.click() };
}

test("başka kayıtlarla açılmış sayfa kimliğini gönderir; sunucu geri çevirince yenilenir", async () => {
  const sent = [], kept = {}, location = { reloaded: 0 };
  const answers = [[200, {}], [409, { error: "Bu kayıt değişmiş" }], [409, { error: "Kayıtlar geri yüklendi", records: true }]];
  const window = { addEventListener() {}, fetch: async (url, options) => {
    sent.push([url, options?.method, { ...options?.headers }]);
    const [status, body] = answers.shift();
    return { status, clone: () => ({ json: async () => body }) };
  } };
  const context = vm.createContext({ window, document: emptyDocument, location, crypto, Option: stub(), markSending: () => () => {},
    tabStore: { setItem: (name, value) => { kept[name] = value; } }, reloadPage: () => { location.reloaded += 1; } });
  vm.runInContext(readFileSync(new URL("../src/web/session.js", import.meta.url), "utf8"), context, { filename: "session.js" });
  vm.runInContext('session.records = "41"', context);
  await window.fetch("api/settings");
  await window.fetch("api/accounts/3", { method: "DELETE", headers: { "Content-Type": "application/json" }, body: "{}" });
  assert.deepEqual([location.reloaded, kept], [0, {}]);
  await window.fetch("api/transactions", { method: "POST", headers: {}, body: "{}" });
  assert.deepEqual([location.reloaded, kept], [1, { "new-records": "1" }]);
  assert.deepEqual(sent.map(([, , headers]) => headers["X-Records"]), ["41", "41", "41"]);
  assert.equal(sent[1][2]["Content-Type"], "application/json");
  assert.ok(sent[2][2]["X-Request-Key"]);
});

test("yarım kalan işlem başka kayıtlara açılmaz", () => {
  const opened = (draft, records, replaced = null) => run(`(() => {
    const kept = { draft: ${JSON.stringify(JSON.stringify(draft))}, "new-records": ${JSON.stringify(replaced)} }, said = [];
    const tabStore = { getItem: (name) => kept[name] ?? null, removeItem: (name) => { delete kept[name]; } };
    let shown = 0;
    const showToast = (text) => said.push(text), openDialog = () => { shown += 1; throw new Error("açıldı"); };
    const viewerId = () => 1, session = { records: "${records}" };
    const byId = () => ({ options: [{ value: "expense" }] });
    try { eval("(" + restoreDraft + ")")(); } catch (error) { if (error.message !== "açıldı") throw error; }
    return JSON.stringify([shown, said.length, Object.values(kept).filter(Boolean).length]);
  })()`);
  const draft = { viewer: 1, records: "41", fields: Array(10).fill(""), type: "expense" };
  assert.equal(opened(draft, "42"), "[0,1,0]");       // oturum düştü, girince kayıtlar başkaydı
  assert.equal(opened(draft, "41", "1"), "[0,1,0]");  // sunucu isteği geri çevirdi
  assert.equal(opened(null, "41"), "[0,0,0]");
  assert.equal(opened(draft, "41"), "[1,0,0]");
});

test("kesimden önceki kart ödemesi kesilmemiş ekstreden düşer", () => {
  const due = (balance, remaining, rows, extra = {}) => JSON.parse(run(`(() => {
    controlsOwner = controlsAccount = () => true;
    settings = { today: "2026-12-25", recurring: [], accounts: [{ id: 3, name: "Kart", kind: "kredi_karti", active: true, track_balance: true, balance_minor: ${balance}, statement_day: 20,
      payment_day: 1, owner_member_id: 1, card: { statement_date: "2026-12-20", due_date: "2027-01-01", period_end: "2027-01-20", remaining_minor: ${remaining} }, ...${JSON.stringify(extra)} }] };
    transactions = ${JSON.stringify(rows)}.map(([date, amount, type = "expense"]) => ({ date, amount, type, ...(type === "transfer" ? { accountId: 1, targetAccountId: 3 } : { accountId: 3 }) }));
    return JSON.stringify(["2027-02", "2027-03"].map((month) => calendarEntries(month).filter((row) => row.state === "estimate").map((row) => row.amount)[0] ?? 0));
  })()`));
  const spent = ["2026-12-22", 200], paid = ["2026-12-24", 150, "transfer"], later = ["2027-02-10", 150];
  assert.deepEqual(due(-20000, 0, [spent]), [200, 0]);
  assert.deepEqual(due(-5000, 0, [spent, paid]), [50, 0]);
  assert.deepEqual(due(-65000, 45000, [spent, paid]), [200, 0]);              // ödeme önce kesilmiş ekstreye gider
  assert.deepEqual(due(-20000, 0, [spent, ["2026-12-30", 150, "transfer"]]), [50, 0]);  // ileri tarihli ödeme
  assert.deepEqual(due(10000, 0, [spent, ["2026-12-24", 300, "transfer"], later]), [0, 50]);  // fazlası sonraki ekstreye kalır
  assert.deepEqual(due(-5000, 0, [spent, paid], { track_balance: false }), [200, 0]);
});

test("giriş ekranı açıkken açılan giriş bağlantısı sayfayı yeniler", () => {
  const { listeners, location } = loginPage({ family: "Aile", has_admin: true, admin: null, members: [] });
  location.hash = "#raporlar";
  listeners.hashchange();
  assert.equal(location.reloaded, 0);
  location.hash = "#giris/2/123456";
  listeners.hashchange();
  assert.equal(location.reloaded, 1);
});

test("penceredeki hata yazısı görünür yere kaydırılır", () => {
  const box = { hidden: true, textContent: "", scrolled: 0, scrollIntoView() { box.scrolled += 1; } };
  page.document = new Proxy(emptyDocument, { get: (target, key) => (key === "getElementById" ? () => box : target[key]) });
  try {
    run("setupError('Aile adını yazın.')");
    assert.deepEqual([box.textContent, box.hidden, box.scrolled], ["Aile adını yazın.", false, 1]);
    run("setupError('')");
    assert.deepEqual([box.hidden, box.scrolled], [true, 1]);
  } finally {
    page.document = emptyDocument;
  }
  // Pencerelerin hata kutusuna yazı yalnız bu ortak işlevle konur.
  for (const file of order) {
    const code = readFileSync(new URL(`../src/web/${file}`, import.meta.url), "utf8");
    assert.doesNotMatch(code, /byId\("[a-z-]+-error"\)\.textContent = (?!messages)/, file);
  }
});

test("bekleyen düğme açılınca klavye odağı geri gelir", () => {
  const body = {};
  const button = (name) => ({ name, disabled: false, focus() { page.document.activeElement = this; } });
  const [save, skip, other] = ["kaydet", "atla", "başka"].map(button);
  page.document = new Proxy({ ...emptyDocument, body, activeElement: save }, { get: (target, key) => target[key] ?? emptyDocument[key] });
  try {
    let release = run("holdButtons")(save, skip);
    assert.deepEqual([save.disabled, skip.disabled], [true, true]);
    page.document.activeElement = body; // tarayıcı kapanan düğmenin odağını düşürür
    release();
    assert.deepEqual([save.disabled, skip.disabled, page.document.activeElement.name], [false, false, "kaydet"]);
    release = run("holdButtons")(save);
    other.focus(); // istek sürerken başka yere geçildiyse odak alınmaz
    release();
    assert.equal(page.document.activeElement.name, "başka");
  } finally {
    page.document = emptyDocument;
  }
  // Düğmeler yalnız bu ortak işlevle kapatılır.
  for (const file of order.filter((name) => !name.endsWith("forms.js"))) {
    assert.doesNotMatch(readFileSync(new URL(`../src/web/${file}`, import.meta.url), "utf8"), /\.disabled = true/, file);
  }
  const css = readFileSync(new URL("../src/web/styles.css", import.meta.url), "utf8");
  assert.match(css, /^:root \{ scroll-behavior: auto; \}/m); // sayfa geçişi Tabler'ın kaydırma animasyonunu beklemez
});

test("giriş kodu istenen üyeye kod kutusu her kurulumda açılır", () => {
  const member = { id: 1, name: "Ada", has_pin: false, password: false, admin: false, needs_code: true };
  for (const has_admin of [true, false]) {
    const page = loginPage({ family: "Aile", has_admin, admin: null, members: [member] });
    page.touch(0);
    assert.deepEqual([page.byId("login-setpin").hidden, page.byId("setpin-code-field").hidden, page.byId("setpin-code").required, page.sent.length],
      [false, false, true, 0], `yönetici ${has_admin}`);
    assert.equal(page.byId("login-intro").textContent.includes("Yöneticiden aldığınız"), has_admin);
  }
  // Yöneticisi ve PIN'i olmayan kurulumda üye sorulmadan girer.
  const open = loginPage({ family: "Aile", has_admin: false, admin: null, members: [{ ...member, needs_code: false }] });
  open.touch(0);
  assert.equal(JSON.stringify(open.sent), '[{"member_id":1}]');
});

test("İngilizcede her cümle kalıbı bütünüyle çevrilir", () => {
  const { window, shown } = englishPage();
  const fill = (text) => text.replace(/\{(\d+)\}/g, (_, key) => ["₺1,234.50", "17", "2027"][key % 3]);
  for (const [turkish, english] of Object.entries(window.EN_TEXT)) {
    // Kaydetme hatası bir cümle taşır; üstteki testte gerçek iletiyle denenir. Harfi olmayan kalıp kullanılmaz.
    if (!/\{\d+\}/.test(turkish) || turkish.startsWith("Kaydedilemedi") || turkish.replace(/\{\d+\}|[^\p{L}]/gu, "").length < 2) continue;
    window.confirm(fill(turkish));
    assert.equal(shown.at(-1), fill(english).replace(/%(\d+(?:[.,]\d+)?)/g, "$1%"), turkish);
  }
});

test("İngilizcede birleşik yazılarda Türkçe kalmaz", () => {
  const { window, shown, context } = englishPage();
  for (const [turkish, english] of [
    ["Son fiyat 05/01/2026, 2 varlığın fiyatı ya da kuru eski", "Latest price 05/01/2026, price or rate of 2 asset(s) is old"],
    ["Bu ay harcanan ₺5,00, sınır aşıldı", "Spent this month ₺5,00, over the limit"],
    ["Kişisel harcamadır: Ada için ayrılan sınırdan düşer. Birikmiş paydan ₺5,00 kaldı.",
      "Personal spending: comes out of the limit set aside for Ada. ₺5,00 left of the accumulated share."],
    ["Kasadan alınan ₺5,00 dahil; Aileden alınan ₺7,00 dahil; kişisel harcama ve aile katkısı düşülünce",
      "Includes ₺5,00 taken from the fund and ₺7,00 received from family; after personal spending and family contribution"],
    ["2027 yılı plana eklenmedi. Kategorilerin başlangıç oranları geçici olarak kullanılıyor.",
      "2027 has not been added to the plan. The starting rates of the categories are used for now."],
    ["Bu kategori kapatılan 2025 yılında kullanıldı; türü değiştirilemez. Yeni bir kategori ekleyip bunu pasifleştirin.",
      "This category was used in the closed year 2025; its type cannot change. Add a new category and deactivate this one."],
    ["Ada (pasif)", "Ada (inactive)"],
    ["3 kayıt, harcama ₺5,00, gelen transfer ₺7,00, giden transfer ₺9,00", "3 records, spending ₺5,00, transfer in ₺7,00, transfer out ₺9,00"],
    ["Kaydedilemedi: Üye bulunamadı. Bilgiler formda korundu.", "Could not save: Member not found. Your entries are kept in the form."],
    ["Dönem: 02/01/2027 – 08/01/2027 | Brüt: ₺657,53 | Stopaj: ₺98,63 | Net: ₺558,90 | Kayıt tarihi: 11/01/2027",
      "Period: 02/01/2027 – 08/01/2027 | Gross: ₺657,53 | Withholding: ₺98,63 | Net: ₺558,90 | Posting date: 11/01/2027"],
    ["Şu anki kayıtların tamamı bunlarla değiştirilecek. Paylaşım tercihleri de o günkü haline döner. Bu dosyada şifre ve PIN yoktur: bu cihazda aynı adla giriş yapanların girişi sürer, ötekilere yöneticinin giriş kodu vermesi gerekir. Önce şu anki verinin yedeği alınır. Devam edilsin mi?",
      "All current records will be replaced. Sharing choices also return to that day. This file has no passwords or PINs: members who sign in on this device under the same name keep their login, the others need a login code from the administrator. A backup of the current data is taken first. Continue?"],
    ["Sınırlı üye rolünün yetkileri değişti.", "The permissions of the role Limited member were changed."],
  ]) {
    window.confirm(turkish);
    assert.equal(shown.at(-1), english);
  }
  // Bütün kayıtları değiştiren geri yükleme sorusu: sayılar ve iki uyarı da çevrilir. data.js uygulamayı başlattığı için parçası okunur.
  const code = readFileSync(new URL("../src/web/js/data.js", import.meta.url), "utf8").replaceAll("\r\n", "\n");
  vm.runInContext(/const RESTORE_COUNTS[\s\S]*?\nfunction countsText[\s\S]*?\n}\n/.exec(code)[0], context);
  const current = Object.fromEntries(vm.runInContext("RESTORE_COUNTS.map(([key]) => key)", context).map((key) => [key, 2]));
  const [counts, missing, admins] = vm.runInContext("[countsText, missingText, newAdminsText]", context);
  window.confirm(`“a.json” dosyası içinde ${counts(current)} var.${missing({}, current)}${admins(["Ada"])}\n\nŞu anki kayıtların tamamı bunlarla değiştirilecek. Şifreler, PIN'ler ve paylaşım tercihleri de o günkü haline döner. Önce şu anki verinin yedeği alınır. Devam edilsin mi?`);
  assert.equal(current.year_closings, 2);
  assert.doesNotMatch(shown.at(-1), /[çğışÇĞİŞ]|Dikkat|hesap|senaryo|kategori|hedef|yönetici/);
});

test("Tarayıcı saklamayı engellerse betikler yine çalışır", () => {
  const window = { fetch: stub() };
  const context = vm.createContext({ document: emptyDocument, navigator: { language: "tr" }, window });
  // Çerezler kapalıyken bu iki ada erişmek bile hata verir.
  vm.runInContext(`for (const name of ["localStorage", "sessionStorage"]) Object.defineProperty(globalThis, name, { get() { throw new Error("SecurityError"); } });`, context);
  vm.runInContext(readFileSync(new URL("../src/web/i18n.js", import.meta.url), "utf8"), context, { filename: "i18n.js" });
  assert.equal(vm.runInContext('tabStore.setItem("a", 1); LANG + tabStore.getItem("a") + tabStore.getItem("yok") + (tabStore.removeItem("a"), tabStore.getItem("a"))', context), "tr1nullnull");
  for (const file of ["session.js", ...order, "i18n.js"]) {
    const code = readFileSync(new URL(`../src/web/${file}`, import.meta.url), "utf8");
    code.split("\n").forEach((line, index, lines) => {
      if (/\b(local|session)Storage\./.test(line)) assert.match(lines.slice(Math.max(0, index - 2), index).join("\n"), /try \{/, `${file}:${index + 1} korumasız`);
    });
  }
});

test("aylık paylarda kuruş kaybolmaz, bütçe dışı gelir ve pasif kategori eklenmez", () => {
  run(`selectedMonth = "2026-12"; members = []; regularIncome = new Set();
    settings = { today: "2026-12-01", member_incomes: [] };
    categories = ["expense", "donation", "reserve", "expense"].map((behavior, i) =>
      ({ id: i + 1, behavior, active: i < 3, rate: [33.33, 33.33, 33.34, 50][i] }));
    transactions = [{ type: "income", amount: 100.01, date: "2026-12-02" },
      { type: "income", amount: 500, date: "2026-12-03", outsideBudget: true }];`);
  const plan = () => JSON.parse(run(`(() => {
    const { targets, spendable, reserved } = monthlyAllocation();
    return JSON.stringify([[1,2,3,4].map(id => targets.get(id)), spendable, reserved]);
  })()`));
  assert.deepEqual(plan(), [[3333,3333,3335,0], 66.66, 33.35]);
  run('transactions[0].amount = 0.01; settings.plan_rates = { 2026: { 1: 5000, 3: 5000 } }');
  assert.deepEqual(plan(), [[1,0,0,0], 0.01, 0]);
  run('transactions[0].amount = 20; settings.plan_rates = { 2026: { 2: 2500 } }');
  assert.deepEqual(plan(), [[0,500,0,0], 5, 0]);
});

test("yıllık plan ile aylık bütçede kalan kuruş aynı kategoriye gider", () => {
  run(`selectedMonth = "2026-01"; members = []; regularIncome = new Set();
    settings = { today: "2026-01-01", member_incomes: [], year_rates: { 2026: { 8: 5000, 3: 5000 } } };
    categories = [{ id: 8, active: true, behavior: "expense" }, { id: 3, active: true, behavior: "reserve" }];
    transactions = [{ type: "income", amount: 0.01, date: "2026-01-01" }];`);
  const targets = () => JSON.parse(run(`JSON.stringify([[...categoryAllocation(0.01, 2026).targets], [...monthlyAllocation().targets]])`));
  assert.deepEqual(targets(), [[[8, 1], [3, 0]], [[8, 1], [3, 0]]]);
  run("categories.reverse()");
  assert.deepEqual(targets(), [[[3, 1], [8, 0]], [[3, 1], [8, 0]]]);
});

test("oranlara dağıtılan kuruşlar büyük tutarlarda ve eksik oranlarda da toplamı korur", () => {
  for (const income of [0, 1, 5, 9999, 10001, 999999999999, 8000000000000005]) {
    for (const rates of [[], [0], [5000], [3333, 3333, 3334], [2100, 3401, 4498], [1, 9999]]) {
      const { amounts, total } = JSON.parse(run(`JSON.stringify(shareOut(${income}, ${JSON.stringify(rates)}))`));
      const sum = rates.reduce((a, b) => a + b, 0);
      const expected = Number((BigInt(income) * BigInt(sum) + 5000n) / 10000n);
      assert.equal(total, expected);
      assert.equal(amounts.reduce((a, b) => a + b, 0), expected);
      rates.forEach((rate, i) => {
        const floor = Number(BigInt(income) * BigInt(rate) / 10000n);
        assert.ok(amounts[i] === floor || amounts[i] === floor + 1);
      });
    }
  }
});

test("tekrar uyarısı yalnız görünür ve aynı tekil işlemle eşleşir", () => {
  const body = { title: "  İkindi  Çayı ", transaction_type: "expense", transaction_date: "2026-12-30", amount_minor: 1209,
    member_id: 2, account_id: 3, category_id: 4, target_account_id: null };
  const row = { title: "ikindi çayı", type: "expense", date: "2026-12-30", amount: 12.09, memberId: 2, accountId: 3, categoryId: 4 };
  const match = (saved = {}, input = {}) => run(`matchingTransaction(${JSON.stringify({ ...body, ...input })}, ${JSON.stringify([{ ...row, ...saved }])})`);
  assert.equal(match(), true);
  for (const different of [{ private: true }, { amount: 12.10 }, { date: "2026-12-29" }, { type: "income" },
    { title: "Başka" }, { accountId: 5 }, { categoryId: 6 }, { memberId: 7 }, { splitGroup: 8 }, { installmentGroup: 9 }, { recurringId: 10 }]) {
    assert.equal(match(different), false, JSON.stringify(different));
  }
  for (const extra of [{ repeat: "monthly" }, { splits: [{}] }, { installments: 2 }]) assert.equal(match({}, extra), false);
  const refund = { transaction_type: "refund", refund_of: 8 };
  assert.equal(match({ amount: -12.09, refundOf: 8 }, refund), true);
  assert.equal(match({ amount: -12.09, refundOf: 7 }, refund), false);
  const transfer = { transaction_type: "transfer", category_id: null, target_account_id: 12 };
  const saved = { type: "transfer", categoryId: null, targetAccountId: 12 };
  assert.equal(match(saved, transfer), true);
  assert.equal(match({ ...saved, targetAccountId: 13 }, transfer), false);
});

test("gecikmiş eski kart borcu yeni ekstrenin vadesini beklemez", () => {
  run(`controlsOwner = controlsAccount = () => true;
    const oldDebtCard = { id: 90, name: "Kart", kind: "kredi_karti", active: true, track_balance: true,
      statement_day: 28, payment_day: 8, owner_member_id: 1, balance_minor: -15003,
      card: { statement_date: "2026-12-28", due_date: "2027-01-08", remaining_minor: 15003,
        overdue_minor: 10001, overdue_due_date: "2026-12-08" } };
    settings = { today: "2026-12-31", accounts: [oldDebtCard], recurring: [] };
    transactions = [];`);
  const shown = (month) => JSON.parse(run(`JSON.stringify(calendarEntries("${month}").map((row) => [row.date, row.amount, row.state, row.payable]))`));
  assert.deepEqual(shown("2026-12"), [["2026-12-08", 100.01, "late", true]]);
  assert.deepEqual(shown("2027-01"), [["2027-01-08", 50.02, "wait", true]]);
  // Vadesi geçen iki kalem, Ocak'ın güncel listesinde de bir kez ve ayrı görünür.
  run('settings.today = "2027-01-09"');
  assert.deepEqual(shown("2027-01"), [["2026-12-08", 100.01, "late", true], ["2027-01-08", 50.02, "late", true]]);
  assert.equal(run('Math.round(calendarTotals(calendarEntries("2027-01")).left * 100)'), 15003);
  // Planlı ödeme aynı ay listesinde ayrı durur; önce eski borcu karşılar.
  run('settings.today = "2026-12-05"; settings.accounts[0].statement_day = 1; settings.accounts[0].payment_day = 15; settings.accounts[0].card.statement_date = "2026-12-01"; settings.accounts[0].card.due_date = "2026-12-15"; settings.accounts[0].card.overdue_due_date = "2026-11-15"; transactions = [{date:"2026-12-08", title:"Planlı ödeme",type:"transfer",targetAccountId:90,accountId:1,amount:125.01}];');
  assert.deepEqual(shown("2026-12"), [["2026-11-15", 0, "late", false], ["2026-12-08", 125.01, "planned", null], ["2026-12-15", 25.02, "wait", true]]);
  assert.equal(run('Math.round(calendarTotals(calendarEntries("2026-12")).left * 100)'), 15003);
  run('settings.today = "2027-01-09"; settings.accounts[0].statement_day = 28; settings.accounts[0].payment_day = 8; settings.accounts[0].card.statement_date = "2026-12-28"; settings.accounts[0].card.due_date = "2027-01-08"; transactions = [];');
  // Önceki borcun tamamı ödenmişse yalnız yeni ekstre görünür.
  run('settings.accounts[0].card.overdue_minor = 0; settings.accounts[0].card.remaining_minor = 5002; settings.accounts[0].card.overdue_due_date = null;');
  assert.deepEqual(shown("2027-01"), [["2027-01-08", 50.02, "late", true]]);
});

test("hedef ve yatırım hesapları seçili sahibin kapsamına uyar", () => {
  const doc = page.document, option = page.Option, may = page.mayRecordFrom;
  const selectors = new Map();
  const get = (id) => selectors.get(id) || selectors.set(id, {
    value: "", options: [], replaceChildren(...items) { this.options = items; }, add(item) { this.options.push(item); }
  }).get(id);
  try {
    page.Option = class { constructor(text, value) { Object.assign(this, { text, value, disabled: false }); } };
    page.document = { getElementById: get };
    page.mayRecordFrom = (id) => id !== 6;
    run('settings = {accounts:[{id:1,name:"Özel 1",owner_member_id:1,kind:"banka",track_balance:true,active:true},{id:2,name:"Özel 2",owner_member_id:2,kind:"banka",track_balance:true,active:true},{id:3,name:"Ortak",owner_member_id:null,kind:"banka",track_balance:true,active:true},{id:4,name:"Kart",owner_member_id:1,kind:"kredi_karti",track_balance:true,active:true},{id:5,name:"Pasif",owner_member_id:1,kind:"banka",track_balance:true,active:false},{id:6,name:"Yetkisiz",owner_member_id:1,kind:"banka",track_balance:true,active:true},{id:7,name:"İzlenmeyen",owner_member_id:1,kind:"banka",track_balance:false,active:true}],goals:[{id:8,account_id:1,active:true}]};');
    const values=(id)=>get(id).options.map(o=>o.value);
    get("settings-goal-member").value="";
    run('fillGoalAccountOptions(null, "1")');
    assert.deepEqual(values("settings-goal-account"),["","3"]);
    assert.equal(get("settings-goal-account").value,"");
    get("settings-goal-member").value="1";
    run('fillGoalAccountOptions(null, "3")');
    assert.deepEqual(values("settings-goal-account"),["","1"]);
    assert.equal(get("settings-goal-account").options[1].disabled,true);
    run('fillGoalAccountOptions({id:8,member_id:1,account_id:1}, "1")');
    assert.equal(get("settings-goal-account").value,"1");
    get("settings-goal-member").value="2";
    run('fillGoalAccountOptions({id:8,member_id:1,account_id:1}, "1")');
    assert.deepEqual(values("settings-goal-account"),["","2"]);
    assert.equal(get("settings-goal-account").value,"");
    get("asset-owner").value="";
    run('fillAssetAccountOptions(null, "1")');
    assert.deepEqual(values("asset-account"),["","3"]);
    assert.equal(get("asset-account").value,"");
    get("asset-owner").value="1";
    run('fillAssetAccountOptions(null, "3")');
    assert.deepEqual(values("asset-account"),["","1","3","7"]);
    assert.equal(get("asset-account").value,"3");
    assert.match(get("asset-account").options.find(o=>o.value==="3").text,/ortak hesap/);
    get("asset-owner").value="2";
    run('fillAssetAccountOptions(null, "1")');
    assert.deepEqual(values("asset-account"),["","2","3"]);
    assert.equal(get("asset-account").value,"");
  } finally { page.document=doc;page.Option=option;page.mayRecordFrom=may; }
});

test("hedefte nakit ve yatırım değerleri ayrı gösterilir", () => {
  page.formatMoneySigned = (n) => String(n);
  run('settings = {accounts:[{id:1,name:"Banka"}],goal_entries:[]};');
  const result=run('goalSource({account_id:1,saved_minor:110000,linked_balance_minor:80000,linked_assets_minor:30000})');
  assert.match(result,/nakit bakiyesi/);
  assert.match(result,/bağlı varlıklar/);
  assert.match(result,/800/);
  assert.match(result,/300/);
  assert.match(run('goalSource({account_id:1,saved_minor:80000,linked_balance_minor:80000,linked_assets_minor:0})'),/bakiyesi\./);
  assert.match(run('goalSource({account_id:1,saved_minor:null})'),/izlenmiyor/);
});
test("pasif banka güncel kişisel varlık listesine girmez", () => {
  page.formatMoneySigned = (n) => String(n);
  const doc=page.document, oldValueRow=page.valueRow, oldMake=page.makeElement;
  const rows=[];
  const list={children:[],replaceChildren(){this.children=[];rows.length=0},appendChild(item){this.children.push(item)}};
  try {
    page.document={getElementById:()=>list};
    // Sadece DOM üretimini yakala, gerçek hesaplama ve filtreleme renderMyWealth'e aittir.
    run('valueRow = (label,note,value) => ({label,note,value})');
    run('settings={accounts:[{id:1,name:"Etkin",kind:"banka",owner_member_id:1,active:true,track_balance:true,balance_minor:100000},{id:2,name:"Pasif",kind:"banka",owner_member_id:1,active:false,track_balance:true,balance_minor:150000},{id:3,name:"Kart",kind:"kredi_karti",owner_member_id:1,active:false,track_balance:true,balance_minor:-10000}]}; portfolioData={assets:[]};');
    run('renderMyWealth({id:1})');
    assert.equal(list.children.some(r=>r.label==="Pasif"),false);
    assert.equal(list.children.some(r=>r.label==="Etkin"),true);
    assert.match(list.children.find(r=>r.label==="Net toplam").value,/900/);
  } finally {page.document=doc;page.valueRow=oldValueRow;page.makeElement=oldMake;}
});


test("FX exact native conversion", () => {
  assert.equal(run('exactFxMicro("0,03125")'), 31250);
  assert.equal(run('exactFxMinor(320000,31250)'),10000);
  assert.equal(run('exactFxMinor(3,500000)'),2);
  assert.equal(run('exactFxMinor(1,500000)'),1);
  assert.throws(()=>run('exactFxMicro("0.0000001")'));
  assert.throws(()=>run('exactFxMinor(1,1)'));
});

test("kurun altıncı ondalıkta yuvarlanması gerçek döviz alımını engellemez", () => {
  for (const [source, target, rate, same] of [[4230000, 100000, 23641, true], [2115000, 50000, 23641, true], [423000, 10000, 23641, true],
    [4230000, 100000, 23640, false], [4230000, 100010, 23641, false], [5000, 160000, 32000000, true], [5000, 159999, 32000000, false]]) {
    assert.equal(run(`fxPairMatches(${source},${target},${rate})`), same, `${source} ${target} ${rate}`);
  }
});

test("yazılmış pencere art arda Escape ile sormadan kapanmaz", () => {
  const code = readFileSync(new URL("../src/web/js/forms.js", import.meta.url), "utf8");
  const listeners = [];
  const dialog = (id, dirty) => ({ id, open: true, dataset: dirty ? { dirty: "1" } : {}, asked: 0, closest: () => null, dispatchEvent() { this.asked += 1; } });
  let open = [];
  const context = vm.createContext({ Event: class {}, confirmationDialog: { open: false }, dialogDirty: (item) => Boolean(item.dataset.dirty),
    document: { querySelectorAll: () => open, addEventListener: (name, action) => listeners.push(action) } });
  const from = code.indexOf('document.addEventListener("keydown", (event) => {\r\n  if (event.key !== "Escape"');
  assert.ok(from > 0);
  vm.runInContext(code.slice(from, code.indexOf("}, true);", from) + 9), context);
  const press = (dialogs, extra = {}) => {
    open = dialogs;
    const event = { key: "Escape", target: {}, stopped: false, preventDefault() { event.stopped = true; }, ...extra };
    listeners[0](event);
    return event.stopped;
  };
  const [clean, written, idle] = [dialog("a", false), dialog("b", true), dialog("idle-screen", false)];
  assert.deepEqual([press([clean]), clean.asked], [false, 0]); // boş pencere tarayıcıya kalır
  for (let count = 1; count <= 3; count += 1) assert.deepEqual([press([written]), written.asked], [true, count]);
  assert.deepEqual([press([written], { repeat: true }), written.asked], [true, 3]); // basılı tutulan tuş soruyu tekrarlamaz
  assert.deepEqual([press([written, idle]), written.asked], [true, 3]); // süresi dolan oturumun ekranı önce gelir
  const closed = [];
  Object.assign(context.confirmationDialog, { open: true, close: (value) => closed.push(value) });
  assert.deepEqual([press([written]), written.asked, closed], [true, 3, ["cancel"]]); // yalnız soru kapanır, form durur
});

test("FX transfer options respect server eligibility", () => {
  run('settings.account_currency_candidate=true; familyCurrency="TRY"');
  assert.equal(run('fxPairAllowed({id:1,currency:"USD",owner_member_id:1,fx_transfer_eligible:true},{id:2,currency:"TRY",owner_member_id:1,fx_transfer_eligible:false})'),false);
  assert.equal(run('fxPairAllowed({id:1,currency:"USD",owner_member_id:1,fx_transfer_eligible:true},{id:2,currency:"TRY",owner_member_id:1,fx_transfer_eligible:true})'),true);
  assert.equal(run('fxPairAllowed({id:1,currency:"USD",owner_member_id:1,fx_transfer_eligible:true},{id:2,currency:"TRY",owner_member_id:2,fx_transfer_eligible:true})'),false);
  run('settings.account_currency_candidate=false;');
});


test("geciken eski yil kapanis hatasi yeni paneli gizlemez", async () => {
  const source = readFileSync(new URL("../src/web/js/data.js", import.meta.url), "utf8");
  const start = source.indexOf("let yearCloseRequest = 0;");
  const end = source.indexOf("function renderYearClose(summary)");
  assert.ok(start >= 0 && end > start);
  const panel = { hidden: true, year: null };
  const pending = [];
  let year = 2024;
  const context = vm.createContext({
    settings: { household: {}, today: "2026-12-31" },
    sees: () => true,
    byId: () => panel,
    planYear: () => year,
    fetch: () => new Promise(resolve => pending.push(resolve)),
    renderYearClose: (summary) => { panel.year = summary.year; }
  });
  vm.runInContext(source.slice(start, end), context);
  const load = () => vm.runInContext("loadYearClose()", context);
  const old = load();
  year = 2025;
  const current = load();
  pending[1]({ ok: true, json: async () => ({ year: 2025 }) });
  await current;
  assert.deepEqual(panel, { hidden: false, year: 2025 });
  pending[0]({ ok: false });
  await old;
  assert.deepEqual(panel, { hidden: false, year: 2025 });
  // A failure of the current, not obsolete, request must still hide the panel.
  const latest = load();
  pending[2]({ ok: false });
  await latest;
  assert.equal(panel.hidden, true);
});


test("rapor istegi basarisizsa secim ve CSV son goruntulenen yilla uyumlu kalir", async () => {
  const source = readFileSync(new URL("../src/web/js/reports.js", import.meta.url), "utf8");
  const start = source.indexOf("let reportRequest = 0;");
  const end = source.indexOf("function renderReport()");
  assert.ok(start >= 0 && end > start);
  const select = { value: "2025" }, csv = { hidden: false, href: "api/reports/2025.csv" };
  const pending = [], messages = [];
  const context = vm.createContext({
    reportYear: 2025, reportData: { year: 2025 }, settings: { today: "2026-12-31" },
    canManage: () => true, reportPageActive: () => true,
    byId: (id) => id === "report-year" ? select : csv,
    fetch: () => new Promise(resolve => pending.push(resolve)),
    showToast: (text) => messages.push(text), console: { error() {} },
    renderReport: () => {
      select.value = String(context.reportData.year);
      csv.hidden = false; csv.href = "api/reports/" + context.reportData.year + ".csv";
    }
  });
  vm.runInContext(source.slice(start, end), context);
  const load = (year) => { context.reportYear = year; select.value = String(year); return vm.runInContext("loadReport()", context); };
  const failed = load(2024);
  assert.equal(csv.hidden, true);
  pending[0]({ ok: false });
  await failed;
  assert.equal(select.value, "2025");
  assert.equal(context.reportYear, 2025);
  assert.equal(csv.href, "api/reports/2025.csv");
  assert.equal(csv.hidden, false);
  assert.equal(messages.length, 1);
  // Selecting the failed year again now retries it.
  const retry = load(2024);
  pending[1]({ ok: true, json: async () => ({ year: 2024 }) });
  await retry;
  assert.equal(select.value, "2024");
  assert.equal(csv.href, "api/reports/2024.csv");
  // Delayed obsolete error must not roll back the newer success.
  const oldError = load(2025), newer = load(2026);
  pending[3]({ ok: true, json: async () => ({ year: 2026 }) });
  await newer;
  pending[2]({ ok: false });
  await oldError;
  assert.equal(select.value, "2026");
  assert.equal(csv.href, "api/reports/2026.csv");
  assert.equal(messages.length, 1);
  // Delayed obsolete success must not replace an already rendered newer year.
  const oldSuccess = load(2024), latest = load(2025);
  pending[5]({ ok: true, json: async () => ({ year: 2025 }) });
  await latest;
  pending[4]({ ok: true, json: async () => ({ year: 2024 }) });
  await oldSuccess;
  assert.equal(select.value, "2025");
  assert.equal(csv.href, "api/reports/2025.csv");
  // Initial failure has no previously rendered report to export.
  context.reportData = null;
  const empty = load(2026);
  pending[6]({ ok: false });
  await empty;
  assert.equal(csv.hidden, true);
});


test("bekleyen rapor yili sirasinda enflasyon eski yila yazilmaz", async () => {
  const source = readFileSync(new URL("../src/web/js/reports.js", import.meta.url), "utf8");
  const cut = (a, b) => source.slice(source.indexOf(a), source.indexOf(b, source.indexOf(a)));
  const fields = {
    "report-year": { value: "2025" },
    "report-csv": { hidden: false },
    "report-inflation": { value: "12,34", disabled: false },
    "report-inflation-save": { disabled: false },
    "report-inflation-fetch": { disabled: false }
  };
  const pending = [], writes = [];
  let active = true, manage = true;
  const ctx = vm.createContext({
    reportYear: 2025, reportData: { year: 2025 }, settings: { today: "2026-12-31" },
    byId: id => fields[id], localNumber: v => v, canManage: () => manage,
    reportPageActive: () => active, fetch: () => new Promise(resolve => pending.push(resolve)),
    showToast: () => {}, console: { error() {} },
    holdButtons: () => () => {},
    sessionRequest: async (method, path, data) => { writes.push({method, path, data}); return {through: "2024-12"}; },
    MONTH_NAMES: ["Jan"],
    renderReport: () => { fields["report-year"].value = String(ctx.reportData.year); }
  });
  vm.runInContext(cut("let reportRequest = 0;", "function renderReport()"), ctx);
  vm.runInContext(cut("async function saveInflation(", 'document.getElementById("report-inflation-form")'), ctx);
  vm.runInContext(cut("async function fetchInflation(", 'document.getElementById("report-inflation-fetch")'), ctx);
  const select = year => { ctx.reportYear = year; fields["report-year"].value = String(year); return vm.runInContext("loadReport()", ctx); };
  const save = () => vm.runInContext("saveInflation({preventDefault(){}})", ctx);
  const fetchInflation = () => vm.runInContext("fetchInflation()", ctx);
  const waiting = select(2024);
  assert.equal(fields["report-inflation"].disabled, true);
  assert.equal(fields["report-inflation-save"].disabled, true);
  assert.equal(fields["report-inflation-fetch"].disabled, true);
  await save();
  await fetchInflation();
  assert.equal(writes.length, 0);
  pending[0]({ok:true,json:async()=>({year:2024})});
  await waiting;
  assert.equal(fields["report-inflation"].disabled, false);
  assert.equal(fields["report-inflation-save"].disabled, false);
  // The data for the current selection is loaded; the handler may now write it.
  const saved = save();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(JSON.parse(JSON.stringify(writes[0])), {method:"PUT",path:"api/inflation",data:{year:2024,rate_bp:1234}});
  pending[1]({ok:true,json:async()=>({year:2024})});
  await saved;
  // Hidden report page or removed management permission must not start writes.
  active = false;
  await save(); await fetchInflation();
  active = true; manage = false;
  await save(); await fetchInflation();
  assert.equal(writes.length, 1);
});

test("family editor sends only changed fields with persisted preconditions", () => {
  const initial = {name:"Our Family",owner_name:"",currency:"TRY"};
  const original = {name:"Bizim Aile",owner_name:"",currency:"TRY"};
  const calc = current => JSON.parse(run(`JSON.stringify(householdEditChanges(${JSON.stringify(initial)}, ${JSON.stringify(current)}, ${JSON.stringify(original)}))`));
  assert.equal(calc(initial), null);
  assert.deepEqual(calc({...initial,owner_name:"Tab B"}), {owner_name:"Tab B",expected:{owner_name:""}});
  assert.deepEqual(calc({...initial,name:"New"}), {name:"New",expected:{name:"Bizim Aile"}});
  const clear = run('JSON.stringify(householdEditChanges({name:"A",owner_name:"Old",currency:"TRY"},{name:"A",owner_name:"",currency:"TRY"},{name:"A",owner_name:"Old",currency:"TRY"}))');
  assert.deepEqual(JSON.parse(clear), {owner_name:"",expected:{owner_name:"Old"}});
});

test("50 MB'tan buyuk ya da bos yedek dosyasi gonderilmeden nedeni soylenir", async () => {
  const source = readFileSync(new URL("../src/web/js/data.js", import.meta.url), "utf8").replaceAll("\r\n", "\n");
  const start = source.indexOf("async function restoreData(");
  const sent = [], shown = [];
  const context = vm.createContext({
    fetch: async url => { sent.push(url); return { ok: false, status: 400, json: async () => ({ error: "Dosya okunamadı" }) }; },
    sentence: text => `${text}.`, showToast: text => shown.push(text),
  });
  vm.runInContext(source.slice(start, source.indexOf("\n}\n", start) + 3), context);
  const restore = size => { context.file = { size }; return vm.runInContext('restoreData("api/restore", file, "application/json", "x")', context); };
  await restore(50 * 1024 * 1024 + 1);
  await restore(0);
  assert.equal(sent.length, 0);
  assert.deepEqual(shown, Array(2).fill("Geri yüklenmedi: Dosya boş ya da 50 MB'tan büyük. Mevcut veriler değişmedi."));
  await restore(50 * 1024 * 1024);
  assert.deepEqual(sent, ["api/restore?dry_run=1"]);
});

test("FX valuation range has a distinct unavailable label", () => {
  assert.equal(run('fxUnavailableLabel([{valuation_problem:"out_of_range"}])'),"Değerleme sınır dışında");
  assert.equal(run('fxUnavailableLabel([{valuation_missing:true}])'),"Kur eksik");
  assert.equal(run('fxUnavailableLabel([{valuation_problem:"out_of_range"}],true)'),"değerleme sınır dışında");
});

test("FX minor aggregation and formatting never lose a cent", () => {
  assert.equal(run('fxSafeSumMinor([9007199254740991,1])'),null);
  assert.equal(run('fxSafeSumMinor([9007199254740991,1,-1])'),9007199254740991);
  assert.equal(run('fxSafeSumMinor([-9007199254740991,-1])'),null);
  assert.match(run('fxMoney(9000000000000001,"USD")'),/,01$/);
});


test("tekrar kaydet ve atla gorulen kural surumunu gonderir", async () => {
  const source = readFileSync(new URL("../src/web/js/overview.js", import.meta.url), "utf8");
  const start = source.indexOf("async function postRecurring("), end = source.indexOf("function renderBalances()", start);
  assert.ok(start >= 0 && end > start);
  const requests = [], toasts = [];
  let refreshed = 0;
  const context = vm.createContext({
    parseAmount: value => Number(value.replace(",", ".")), dueAmount: rule => rule.amount_minor,
    fetch: async (path, options) => { requests.push([path, JSON.parse(options.body)]); return {status:409,ok:false,json:async()=>({error:"Yenileyin"})}; },
    refreshAfterSettingsChange: async () => { refreshed++; }, showToast: text => toasts.push(text)
  });
  vm.runInContext(source.slice(start,end), context);
  const rule = {id:7,version:3,next_date:"2027-01-15",amount_minor:1500,title:"QA"};
  await context.postRecurring(rule,false,{value:"17,00"});
  await context.postRecurring(rule,true);
  assert.deepEqual(JSON.parse(JSON.stringify(requests)), [
    ["api/recurring/7/post",{occurrence:"2027-01-15",version:3,amount_minor:1700}],
    ["api/recurring/7/skip",{occurrence:"2027-01-15",version:3}]
  ]);
  assert.equal(refreshed,2);
  assert.ok(toasts.every(text=>text.includes("Yenileyin")));
});
