// İşlem listesi, arama ve filtre.

// Günlere ayrılmış hareket listesi; gün başlığında o günün gelir eksi gider farkı durur.
// ---- İşlem arama ve filtre ----
const PAGE_SIZE = 200;
const emptyFilter = () => ({ text: "", scope: "month", account: "", member: "", category: "", type: "", from: "", to: "", min: "", max: "" });
const FILTER_FIELDS = Object.keys(emptyFilter());
let txFilter = emptyFilter();
let txShown = PAGE_SIZE;

// Türkçe harfler sade yazılsa da bulunur: "dogalgaz", "Doğalgaz" ile eşleşir.
const searchFold = (text) => String(text).toLocaleLowerCase("tr-TR").normalize("NFD").replace(/\p{Mn}/gu, "").replace(/ı/g, "i");

const filterActive = () => FILTER_FIELDS.some((key) => (key === "scope" ? txFilter.scope !== "month" : txFilter[key] !== ""));

function filteredTransactions() {
  const words = searchFold(txFilter.text).split(/\s+/).filter(Boolean);
  const min = parseAmount(txFilter.min);
  const max = parseAmount(txFilter.max);
  const { scope, from, to, type } = txFilter;
  const account = Number(txFilter.account);
  return transactions.filter((t) => {
    if (scope === "month" && t.date.slice(0, 7) !== selectedMonth) return false;
    // Toplam satırı ayın tamamını kapsar; aralığa ay olarak bakılır ve tutar aramasına girmez.
    const precision = t.private ? 7 : 10;
    if (scope === "range" && ((from && t.date.slice(0, precision) < from.slice(0, precision)) || (to && t.date.slice(0, precision) > to.slice(0, precision)))) return false;
    if (t.private && (!Number.isNaN(min) || !Number.isNaN(max))) return false;
    if (type === "refund" ? !isRefund(t) : type && t.type !== type) return false;
    if (account && t.accountId !== account && t.targetAccountId !== account) return false;
    if (txFilter.member && t.memberId !== Number(txFilter.member)) return false;
    if (txFilter.category && t.categoryId !== Number(txFilter.category) && savingMove(t)?.category.id !== Number(txFilter.category)) return false;
    const amount = Math.abs(t.fx?.targetReport!=null && account && t.targetAccountId===account ? t.fx.targetReport/100 : t.amount);
    if (amount < min || amount > max) return false;
    if (!words.length) return true;
    const haystack = searchFold([t.title, t.category, savingMove(t)?.category.name || "", t.member, t.account, t.targetAccount, formatMoney(amount), localNumber(amount.toFixed(2).replace(".", ","))].join(" "));
    return words.every((word) => haystack.includes(word));
  }).sort(compareNewestFirst);
}

// Listenin üstündeki toplamlar. Hesap seçiliyse transferler giren ve çıkan diye ayrılır.
function filterSummary(rows) {
  if ([txFilter.min, txFilter.max].some((value) => value && Number.isNaN(parseAmount(value)))) return "Tutar okunamadı; 1.234,56 biçiminde yazın";
  if (txFilter.scope === "range" && txFilter.from && txFilter.to && txFilter.from > txFilter.to) return "Başlangıç tarihi bitişten sonra";
  if (!rows.length) return filterActive() ? "0 kayıt" : "";
  const account = Number(txFilter.account);
  const total = (test) => rows.filter(test).reduce((sum, t) => sum + t.amount, 0);
  const parts = [`${rows.length} kayıt`];
  const add = (label, value) => { if (Math.abs(value) >= 0.005) parts.push(`${label} ${formatMoney(value)}`); };
  add("harcama", total((t) => t.type === "expense"));
  add("gelir", total((t) => t.type === "income"));
  if (account) {
    add("gelen transfer", rows.filter(t=>t.type==="transfer"&&t.targetAccountId===account)
        .reduce((sum,t)=>sum+(t.fx?.targetReport!=null ? t.fx.targetReport/100 : t.amount),0));
    add("giden transfer", total((t) => t.type === "transfer" && t.accountId === account));
  } else {
    add("transfer", total((t) => t.type === "transfer"));
  }
  return parts.join(", ");
}

function filterHeading() {
  if (txFilter.scope === "month") return formatMonth(selectedMonth);
  if (txFilter.scope === "all") return "Bütün aylar";
  const { from, to } = txFilter;
  if (from && to) return `${formatDate(from)} – ${formatDate(to)}`;
  return from ? `${formatDate(from)} sonrası` : to ? `${formatDate(to)} öncesi` : "Tarih aralığı";
}

function fillFilterSelect(id, groups, value) {
  const select = byId(id);
  select.replaceChildren(select.options[0]);
  groups.forEach(([label, rows]) => {
    if (!rows.length) return;
    const parent = label ? select.appendChild(Object.assign(document.createElement("optgroup"), { label })) : select;
    rows.forEach((row) => parent.appendChild(new Option(row.name, String(row.id))));
  });
  select.value = value;
}

// Filtre seçenekleri pasif kayıtları da içerir; eski işlemler onlarla bulunur.
function fillFilterOptions() {
  fillFilterSelect("filter-account", Object.entries(ACCOUNT_KIND_LABELS).map(([kind, label]) => [label, settings.accounts.filter((a) => a.kind === kind)]), txFilter.account);
  fillFilterSelect("filter-member", [["", settings.members]], txFilter.member);
  const groups = new Map();
  settings.categories.forEach((category) => {
    if (!groups.has(category.group_name)) groups.set(category.group_name, []);
    groups.get(category.group_name).push(category);
  });
  fillFilterSelect("filter-category", [...groups], txFilter.category);
}

function renderFiltered() {
  const amounts = byId("filter-amount-toggle").getAttribute("aria-expanded") === "true";
  byId("filter-range").hidden = txFilter.scope !== "range";
  byId("filter-amounts").hidden = !amounts;
  byId("filter-extra").hidden = !amounts && txFilter.scope !== "range";
  byId("filter-clear").hidden = !filterActive();
  renderTransactions("all-transactions", undefined, true);
}

function setFilter(values) {
  txFilter = { ...emptyFilter(), ...values };
  FILTER_FIELDS.forEach((key) => { byId(`filter-${key}`).value = txFilter[key]; });
  byId("filter-amount-toggle").setAttribute("aria-expanded", String(Boolean(txFilter.min || txFilter.max)));
  txShown = PAGE_SIZE;
  renderFiltered();
}

// Başka sayfalardan "bu hesabın işlemleri" gibi bağlantılar için.
function showTransactions(values) {
  setFilter(values);
  showPage("transactions");
}

FILTER_FIELDS.forEach((key) => byId(`filter-${key}`).addEventListener("input", (event) => {
  txFilter[key] = event.target.value;
  txShown = PAGE_SIZE;
  renderFiltered();
}));
byId("filter-clear").addEventListener("click", () => setFilter({}));
byId("filter-toggle").addEventListener("click", (event) => {
  const open = byId("filter-fields").classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
byId("filter-amount-toggle").addEventListener("click", (event) => {
  const open = event.currentTarget.getAttribute("aria-expanded") !== "true";
  event.currentTarget.setAttribute("aria-expanded", String(open));
  // Kapanan alan gizli bir filtre bırakmaz.
  if (!open) {
    txFilter.min = txFilter.max = byId("filter-min").value = byId("filter-max").value = "";
  }
  renderFiltered();
});
byId("tx-more").addEventListener("click", () => {
  txShown += PAGE_SIZE;
  renderFiltered();
});

function renderTransactions(targetId, limit, allowDelete = false) {
  const body = byId(targetId);
  body.replaceChildren();
  const full = targetId === "all-transactions";
  // "Son işlemler" bu ay için henüz günü gelmemiş taksitleri göstermez.
  const today = settings.today || currentDateValue();
  let rows = full ? filteredTransactions()
    : transactionsForSelectedMonth().filter((t) => !t.private && (selectedMonth !== today.slice(0, 7) || t.date <= today));
  const columns = allowDelete ? 5 : 4;
  if (full) {
    byId("transactions-heading").textContent = filterHeading();
    if (transactionsLoaded) byId("transaction-data-source").textContent = filterSummary(rows);
    byId("tx-more-row").hidden = rows.length <= txShown;
  }
  const totalsOnly = rows.filter((t) => t.private);
  rows = rows.filter((t) => !t.private);
  if (!rows.length && !totalsOnly.length) {
    const row = document.createElement("tr");
    const message = full && filterActive()
      ? "Bu filtreye uyan kayıt yok."
      : `${formatMonth(selectedMonth)} için işlem yok. "İşlem ekle" ile ilk kaydı girin.`;
    const cell = addCell(row, message, "empty-transactions");
    cell.colSpan = columns;
    if (full && filterActive() && txFilter.scope !== "all") {
      cell.append(makeElement("br"), actionButton("Bütün aylarda ara", "Bütün aylarda ara", () => setFilter({ ...txFilter, scope: "all", from: "", to: "" }), "btn btn-sm"));
    }
    body.appendChild(row);
    return;
  }
  const dayNet = new Map();
  rows.forEach((t) => {
    const value = t.type === "income" ? t.amount : t.type === "expense" ? -t.amount : 0;
    dayNet.set(normalizeDate(t.date), (dayNet.get(normalizeDate(t.date)) || 0) + value);
  });
  if (limit !== undefined) rows.splice(limit);
  if (full) rows.splice(txShown);
  let day = null;
  rows.forEach((transaction) => {
    const date = normalizeDate(transaction.date);
    if (date !== day) {
      day = date;
      body.appendChild(dayRow(date, dayNet.get(date), allowDelete));
    }
    body.appendChild(transactionRow(transaction, allowDelete));
  });
  if (totalsOnly.length) {
    const head = makeElement("tr", "day-row");
    const label = makeElement("th", "", "Satırları paylaşılmayan harcamalar, ay toplamı");
    label.colSpan = allowDelete ? 5 : 4;
    label.scope = "rowgroup";
    head.appendChild(label);
    body.append(head, ...totalsOnly.map((t) => transactionRow(t, allowDelete)));
  }
}

const weekday = new Intl.DateTimeFormat(DATE_LOCALE, { weekday: "long" });

function dayRow(date, net, allowDelete) {
  const [year, month, day] = date.split("-").map(Number);
  const row = makeElement("tr", "day-row");
  const label = makeElement("th", "", `${formatDate(date)} ${weekday.format(new Date(year, month - 1, day))}`);
  label.colSpan = 3;
  label.scope = "rowgroup";
  const flat = Math.abs(net) < 0.005;
  row.append(label, makeElement(flat ? "td" : "th", "day-total", flat ? "" : `${net > 0 ? "+" : "−"}${formatMoney(Math.abs(net))}`));
  if (allowDelete) row.appendChild(document.createElement("td"));
  return row;
}

// Birikim kutusuna giden ya da kutudan çıkan aktarma: bütçede o kategorinin kalemi olarak görünür.
function savingMove(transaction) {
  if (transaction.type !== "transfer") return null;
  const box = (id) => settings.accounts.find((account) => account.id === id && account.saving_category_id);
  const target = box(transaction.targetAccountId), source = box(transaction.accountId);
  if (Boolean(target) === Boolean(source)) return null;
  const category = categories.find((c) => c.id === (target || source).saving_category_id);
  return category ? { category, saved: Boolean(target) } : null;
}

function transactionRow(transaction, allowDelete) {
  const row = makeElement("tr", "tx-row");
  const refund = isRefund(transaction);
  const transfer = transaction.type === "transfer";
  const main = makeElement("td", "tx-main");
  const cell = makeElement("div", "tx-cell");
  const textBox = makeElement("span", "tx-text");
  const title = makeElement("span", "tx-title");
  title.appendChild(makeElement("span", "", transaction.private ? `${transaction.member}, ${formatMonth(transaction.date.slice(0, 7))}` : transaction.title));
  if (transaction.recurringId) {
    const mark = makeElement("span", "repeat-tag");
    mark.setAttribute("role", "img");
    mark.appendChild(icon("repeat"));
    mark.title = "Tekrar eden işlemden";
    mark.setAttribute("aria-label", "Tekrar eden işlemden");
    title.appendChild(mark);
  }
  if (refund) title.appendChild(makeElement("span", "kind-tag", "İade"));
  if (transaction.outsideBudget) title.appendChild(makeElement("span", "kind-tag", "Bütçe dışı"));
  if (transaction.splitGroup) {
    const parts = transactions.filter((item) => item.splitGroup === transaction.splitGroup).sort((a, b) => a.id - b.id);
    const tag = makeElement("span", "kind-tag", `Bölünmüş ${parts.indexOf(transaction) + 1}/${parts.length}`);
    tag.title = `Toplam ${formatMoney(parts.reduce((sum, item) => sum + item.amount, 0))}`;
    title.appendChild(tag);
  }
  if (transaction.installmentGroup) {
    const tag = makeElement("span", "kind-tag", `Taksit ${transaction.installmentNo}/${transaction.installmentCount}`);
    tag.title = `Toplam ${formatMoney(purchaseTotal(transaction))}`;
    title.appendChild(tag);
  }
  const account = transfer && transaction.targetAccount ? `${transaction.account} → ${transaction.targetAccount}` : transaction.account;
  const move = savingMove(transaction);
  const sub = makeElement("span", "tx-sub", move ? `${move.category.name}: ${move.saved ? "ayrılan" : "geri alınan"}` : transfer ? "Transfer" : transaction.category);
  if (!transaction.private) sub.appendChild(makeElement("span", "tx-who", `, ${transaction.member}, ${account}`));
  if (transaction.fx) {
    const fx=transaction.fx;
    const legs=fxMoney(fx.sourceMinor,fx.source)+(fx.target ? " → "+fxMoney(fx.targetMinor,fx.target) : "");
    const difference=fx.targetReport==null?0:fx.targetReport/100-transaction.amount;
    sub.appendChild(makeElement("span","tx-who"," · "+legs+(fx.targetReport!=null ? " · Hedef rapor: "+formatMoney(fx.targetReport/100) : "")
      +(Math.abs(difference)>=0.005 ? " · Kur farkı: "+formatMoneySigned(difference) : "")));
  }
  textBox.append(title, sub);
  cell.append(move ? categoryBadge(move.category.name) : categoryBadge(transaction.category, transaction.type, refund), textBox);
  main.appendChild(cell);
  row.appendChild(main);
  addCell(row, transaction.member, "tx-member");
  addCell(row, account, "tx-account");
  const incoming = transaction.type === "income" || refund;
  const sign = incoming ? "+" : transaction.type === "expense" ? "−" : "";
  const reportAmount=transaction.fx?.targetReport!=null && Number(txFilter.account)===transaction.targetAccountId ? transaction.fx.targetReport/100 : transaction.amount;
  addCell(row, `${sign}${formatMoney(Math.abs(reportAmount))}`, `tx-amount ${incoming ? "amount-in" : transfer ? "amount-transfer" : "amount-out"}`);
  if (allowDelete) {
    const actionCell = makeElement("td", "tx-actions");
    const closed = yearClosed(Number(transaction.date.slice(0, 4)));
    if (closed && transaction.id && !transaction.private) {
      const lock = makeElement("span", "year-lock", "Kapalı yıl");
      lock.title = "Düzeltmek için yılı Yıllık Plan sayfasından yeniden açın";
      actionCell.appendChild(lock);
    } else if (transaction.id && !transaction.private && canChangeRecord(transaction.memberId, transaction.accountId, transaction.type)) {
      const actions = makeElement("div", "row-actions");
      if (!transaction.fx) actions.appendChild(actionButton("Düzenle", `${transaction.title} işlemini düzenle`, () => openDialog(transaction)));
      actions.appendChild(actionButton("Sil", `${transaction.title} işlemini sil`, () => deleteTransaction(transaction)));
      actionCell.appendChild(actions);
    }
    row.appendChild(actionCell);
  }
  return row;
}

const installmentsOf = (transaction) => transactions.filter((t) => t.installmentGroup === transaction.installmentGroup)
  .sort((a, b) => a.installmentNo - b.installmentNo);
// Taksitli alışverişte tutar, bütün taksitlerin toplamıdır.
const purchaseTotal = (transaction) => Math.round((transaction.installmentGroup
  ? installmentsOf(transaction).reduce((sum, t) => sum + t.amount, 0) : transaction.amount) * 100) / 100;
