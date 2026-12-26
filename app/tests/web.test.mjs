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
    fetch: async () => ({ ok: true, status: 200, clone: () => ({ json: async () => ({ transactions: [{ title: "Maaş" }, { title: "Ortak" }, { title: "Market" }, { title: "Mutfak birikimi" }] }) }) }) },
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
  assert.deepEqual(shown, ['The bank account receiving salary and paying bills. An account owned by "Shared" belongs to the family.', "Delete the Maaş entry", "Refund: Market", "Groceries savings"]);
  assert.equal(vm.runInContext('inLanguage("{0} iadesi", "Market")', english), "Refund: Market");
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
  for (const file of ["en.js", "i18n.js", "js/core.js", "js/budget.js", "js/entry.js", "js/transactions.js"]) {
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
  return { window, shown };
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
