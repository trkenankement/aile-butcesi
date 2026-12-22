const money = new Intl.NumberFormat("tr-TR", {
  style: "currency",
  currency: "TRY",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2
});

const members = [
  { name: "Elif", role: "Örnek aile üyesi", income: 47500, accounts: ["Ortak banka hesabı", "Kredi kartı", "Nakit"] },
  { name: "Mert", role: "Örnek aile üyesi", income: 53000, accounts: ["Ortak banka hesabı", "Kredi kartı", "Nakit"] }
];

const categories = [
  { name: "Kira ve Aidat", group: "Temel İhtiyaçlar", type: "Harcama", rate: 20, color: "green" },
  { name: "Mutfak", group: "Temel İhtiyaçlar", type: "Harcama", rate: 12, color: "green" },
  { name: "Ev İçi Diğer Giderler", group: "Temel İhtiyaçlar", type: "Harcama", rate: 5, color: "green" },
  { name: "Faturalar", group: "Temel İhtiyaçlar", type: "Harcama", rate: 8, color: "green" },
  { name: "Ulaşım ve Araç", group: "Temel İhtiyaçlar", type: "Harcama", rate: 6, color: "green" },
  { name: "Eğitim", group: "Temel İhtiyaçlar", type: "Harcama", rate: 2, color: "green" },
  { name: "Kedi", group: "Temel İhtiyaçlar", type: "Harcama", rate: 2, color: "green" },
  { name: "Harçlık", group: "Temel İhtiyaçlar", type: "Harcama", rate: 3, color: "green" },
  { name: "Kişisel Bakım", group: "İstekler", type: "Harcama", rate: 3, color: "orange" },
  { name: "Tatil ve Eğlence", group: "İstekler", type: "Harcama", rate: 5, color: "orange" },
  { name: "Dışarda Yemek", group: "İstekler", type: "Harcama", rate: 3, color: "orange" },
  { name: "Hobi/Spor Aktiviteleri", group: "İstekler", type: "Harcama", rate: 3, color: "orange" },
  { name: "Burs", group: "İstekler", type: "Bağış / gider", rate: 2, color: "green" },
  { name: "Sağlık ve Acil Durum", group: "Yatırım", type: "Tasarruf rezervi", rate: 8, color: "green" },
  { name: "Yatırım", group: "Yatırım", type: "Yatırım tahsisi", rate: 12, color: "orange" },
  { name: "Özel Hedefler", group: "Yatırım", type: "Kişisel hedef", rate: 6, color: "orange" }
];

const holdings = [
  { name: "BIST 30 Fon Sepeti", symbol: "BIST · Fon", owner: "Aile portföyü", units: "120,00", cost: 80000, value: 92500 },
  { name: "Altın", symbol: "XAU · Gram", owner: "Elif", units: "42,50", cost: 118000, value: 132000 },
  { name: "Dünya Hisse ETF", symbol: "ETF · Global", owner: "Mert", units: "18,00", cost: 52000, value: 61100 }
];

// Harcama ve bağış kategorileri "harcanabilir" bütçeyi oluşturur; rezerv, yatırım ve
// kişisel hedef tahsisleri ayrılır ve kalan bütçeye dahil edilmez.
const SPENDING_TYPES = new Set(["Harcama", "Bağış / gider"]);
const INCOME_CATEGORIES = ["Düzenli gelir", "Ek gelir"];
const isSpending = (category) => SPENDING_TYPES.has(category.type);
const demoMonthlyIncome = members.reduce((sum, member) => sum + member.income, 0);
const monthNames = { oca: 1, şub: 2, mar: 3, nis: 4, may: 5, haz: 6, tem: 7, ağu: 8, eyl: 9, eki: 10, kas: 11, ara: 12 };
const currentDate = new Date();
let selectedMonth = `${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, "0")}`;
let transactions = [];
let editingId = null;

function normalizeDate(value) {
  const date = String(value);
  if (/^\d{4}-\d{2}-\d{2}$/.test(date)) return date;
  const legacyDate = date.match(/^(\d{1,2})\s+([\p{L}.]+)\s+(\d{4})$/u);
  if (!legacyDate) return "";
  const month = monthNames[legacyDate[2].replace(".", "").toLocaleLowerCase("tr-TR")];
  if (!month) return "";
  return `${legacyDate[3]}-${String(month).padStart(2, "0")}-${legacyDate[1].padStart(2, "0")}`;
}

function formatDate(value) {
  const normalized = normalizeDate(value);
  if (!normalized) return String(value);
  const [year, month, day] = normalized.split("-").map(Number);
  return new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "short", year: "numeric" }).format(new Date(year, month - 1, day));
}

function formatMonth(value) {
  const [year, month] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("tr-TR", { month: "long", year: "numeric" }).format(new Date(year, month - 1, 1));
}

function compareNewestFirst(a, b) {
  const byDate = normalizeDate(b.date).localeCompare(normalizeDate(a.date));
  return byDate || (b.id || 0) - (a.id || 0);
}

function transactionsForSelectedMonth() {
  return transactions
    .filter((transaction) => normalizeDate(transaction.date).slice(0, 7) === selectedMonth)
    .sort(compareNewestFirst);
}

// Plan ve senaryo için düzenli aylık gelir: seçili ayda "Düzenli gelir" kaydı varsa
// gerçek kayıtlar, yoksa örnek üyelerin düzenli gelirleri kullanılır.
function regularIncomeBase() {
  const recorded = transactionsForSelectedMonth()
    .filter((transaction) => transaction.type === "income" && transaction.category === "Düzenli gelir")
    .reduce((sum, transaction) => sum + transaction.amount, 0);
  return recorded > 0 ? { amount: recorded, source: "Seçili aydaki düzenli gelir kayıtları" } : { amount: demoMonthlyIncome, source: "Örnek üye gelirleri" };
}

function monthlyIncome() {
  return transactionsForSelectedMonth()
    .filter((transaction) => transaction.type === "income")
    .reduce((sum, transaction) => sum + transaction.amount, 0);
}

async function loadPersistedTransactions() {
  try {
    const response = await fetch("/api/transactions");
    if (!response.ok) throw new Error("Kayıtlar yüklenemedi");
    const saved = await response.json();
    transactions = saved.map((transaction) => ({
      id: transaction.id,
      title: transaction.title,
      category: transaction.category,
      member: transaction.member_name,
      account: transaction.account_name,
      targetAccount: transaction.target_account_name || "",
      date: normalizeDate(transaction.transaction_date),
      amount: transaction.amount_minor / 100,
      type: transaction.transaction_type
    }));
    byId("transaction-data-source").textContent = transactions.length ? "SQLite kayıtları" : "Henüz kayıt yok";
    renderSummary();
  } catch (error) {
    byId("transaction-data-source").textContent = "Sunucuya bağlanılamadı";
    console.error("Kalıcı işlem kayıtları yüklenemedi.", error);
  }
}

const byId = (id) => document.getElementById(id);
const categoryByName = (name) => categories.find((category) => category.name === name);
const totalAllocated = () => categories.reduce((sum, category) => sum + monthlyIncome() * category.rate / 100, 0);
const spendableAllocated = () => categories.filter(isSpending).reduce((sum, category) => sum + monthlyIncome() * category.rate / 100, 0);
const reservedAllocated = () => totalAllocated() - spendableAllocated();
const totalSpent = () => transactionsForSelectedMonth()
  .filter((transaction) => transaction.type === "expense")
  .reduce((sum, transaction) => sum + transaction.amount, 0);
const categorySpent = (name) => transactionsForSelectedMonth()
  .filter((transaction) => transaction.type === "expense" && transaction.category === name)
  .reduce((sum, transaction) => sum + transaction.amount, 0);
const totalInvestments = () => holdings.reduce((sum, holding) => sum + holding.value, 0);
const totalCost = () => holdings.reduce((sum, holding) => sum + holding.cost, 0);

function formatMoney(value) {
  return money.format(value);
}

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function addCell(row, text, className) {
  const cell = document.createElement("td");
  if (className) cell.className = className;
  cell.textContent = text;
  row.appendChild(cell);
  return cell;
}

function renderBudget() {
  const list = byId("budget-list");
  list.replaceChildren();
  categories.forEach((category) => {
    const target = monthlyIncome() * category.rate / 100;
    const row = makeElement("div", "budget-row");
    const name = makeElement("div", "budget-name", category.name);
    name.appendChild(makeElement("span", "budget-group", category.group));
    const track = makeElement("div", "bar-track");
    const amount = makeElement("div", "budget-amount");
    if (isSpending(category)) {
      const spent = categorySpent(category.name);
      const over = spent > target;
      const ratio = target ? Math.min(100, spent / target * 100) : (spent > 0 ? 100 : 0);
      const fill = makeElement("div", `bar-fill${over ? " over" : ratio > 80 ? " warn" : ""}`);
      fill.style.width = `${ratio}%`;
      track.appendChild(fill);
      track.setAttribute("role", "img");
      track.setAttribute("aria-label", over ? `Bütçe ${formatMoney(spent - target)} aşıldı` : `Bütçenin %${Math.round(ratio)} kadarı kullanıldı`);
      if (over) row.classList.add("is-over");
      amount.appendChild(makeElement("strong", over ? "over-text" : "", formatMoney(spent)));
      amount.appendChild(document.createTextNode(` / ${formatMoney(target)}`));
    } else {
      const fill = makeElement("div", "bar-fill reserved");
      fill.style.width = target ? "100%" : "0%";
      track.appendChild(fill);
      amount.appendChild(makeElement("strong", "", formatMoney(target)));
      amount.appendChild(document.createTextNode(" ayrıldı"));
    }
    row.append(name, track, amount);
    list.appendChild(row);
  });
}

function renderTransactions(targetId, limit, allowDelete = false) {
  const body = byId(targetId);
  body.replaceChildren();
  const rows = transactionsForSelectedMonth();
  if (limit !== undefined) rows.splice(limit);
  if (!rows.length) {
    const row = document.createElement("tr");
    addCell(row, "Bu ay için işlem yok", "empty-transactions");
    row.firstChild.colSpan = allowDelete ? 6 : 5;
    body.appendChild(row);
    return;
  }
  rows.forEach((transaction) => {
    const row = document.createElement("tr");
    const titleCell = document.createElement("td");
    const titleWrap = makeElement("div", "transaction-cell");
    const icon = makeElement("span", `transaction-icon${transaction.type === "expense" ? " outgoing" : transaction.type === "transfer" ? " transfer" : ""}`, transaction.type === "income" ? "↙" : transaction.type === "transfer" ? "↔" : "↗");
    const title = makeElement("span", "", transaction.title);
    titleWrap.append(icon, title);
    titleCell.appendChild(titleWrap);
    row.appendChild(titleCell);
    addCell(row, transaction.category);
    addCell(row, transaction.type === "transfer" && transaction.targetAccount
      ? `${transaction.member} · ${transaction.account} → ${transaction.targetAccount}`
      : `${transaction.member} · ${transaction.account}`);
    addCell(row, formatDate(transaction.date));
    const amountClass = transaction.type === "income" ? "align-right amount-in" : transaction.type === "expense" ? "align-right amount-out" : "align-right amount-transfer";
    const sign = transaction.type === "income" ? "+" : transaction.type === "expense" ? "−" : "";
    addCell(row, `${sign}${formatMoney(transaction.amount)}`, amountClass);
    if (allowDelete) {
      const actionCell = document.createElement("td");
      if (transaction.id) {
        const editButton = makeElement("button", "edit-transaction", "Düzenle");
        editButton.type = "button";
        editButton.setAttribute("aria-label", `${transaction.title} işlemini düzenle`);
        editButton.addEventListener("click", () => openDialog(transaction));
        actionCell.appendChild(editButton);
        const deleteButton = makeElement("button", "delete-transaction", "Sil");
        deleteButton.type = "button";
        deleteButton.setAttribute("aria-label", `${transaction.title} işlemini sil`);
        deleteButton.addEventListener("click", () => deleteTransaction(transaction));
        actionCell.appendChild(deleteButton);
      }
      row.appendChild(actionCell);
    }
    body.appendChild(row);
  });
}

function renderPlan() {
  const body = byId("plan-categories");
  body.replaceChildren();
  const base = regularIncomeBase().amount;
  categories.forEach((category) => {
    const annual = base * 12 * category.rate / 100;
    const row = document.createElement("tr");
    const nameCell = document.createElement("td");
    nameCell.appendChild(makeElement("span", "group-label", category.group));
    nameCell.appendChild(document.createTextNode(" "));
    nameCell.appendChild(makeElement("span", "plan-category", category.name));
    row.appendChild(nameCell);
    addCell(row, category.type, "type-label");
    addCell(row, `${category.rate}%`, "align-right");
    addCell(row, formatMoney(annual), "align-right");
    addCell(row, formatMoney(annual / 12), "align-right");
    body.appendChild(row);
  });
}

function renderHoldings() {
  const body = byId("investment-rows");
  body.replaceChildren();
  holdings.forEach((holding) => {
    const row = document.createElement("tr");
    const assetCell = document.createElement("td");
    assetCell.appendChild(makeElement("strong", "plan-category", holding.name));
    assetCell.appendChild(makeElement("span", "budget-group", holding.symbol));
    row.appendChild(assetCell);
    addCell(row, holding.owner);
    addCell(row, holding.units, "align-right");
    addCell(row, formatMoney(holding.cost), "align-right");
    addCell(row, formatMoney(holding.value), "align-right");
    const difference = holding.value - holding.cost;
    addCell(row, `${difference >= 0 ? "+" : ""}${formatMoney(difference)}`, `align-right ${difference >= 0 ? "amount-in" : "amount-out"}`);
    body.appendChild(row);
  });
}

function renderMembers() {
  const list = byId("member-list");
  list.replaceChildren();
  members.forEach((member, index) => {
    const card = makeElement("article", "member-card");
    const heading = makeElement("div", "member-heading");
    heading.appendChild(makeElement("span", `member-avatar${index ? " alt" : ""}`, member.name));
    const identity = document.createElement("div");
    identity.appendChild(makeElement("strong", "", `Üye ${member.name}`));
    identity.appendChild(makeElement("small", "", member.role));
    heading.appendChild(identity);
    const income = makeElement("div", "member-income");
    income.appendChild(makeElement("span", "", "Düzenli aylık gelir"));
    income.appendChild(makeElement("strong", "", formatMoney(member.income)));
    const accounts = makeElement("div", "account-tags");
    member.accounts.forEach((account) => accounts.appendChild(makeElement("span", "account-tag", account)));
    card.append(heading, income, accounts);
    list.appendChild(card);
  });
}

function renderScenario() {
  const list = byId("scenario-list");
  list.replaceChildren();
  let newAllocation = 0;
  const base = regularIncomeBase().amount;
  categories.forEach((category) => {
    let reduction = 0;
    let color = "green";
    if (category.name === "Tatil ve Eğlence") { reduction = 100; color = "red"; }
    else if (category.name === "Dışarda Yemek" || category.name === "Hobi/Spor Aktiviteleri") { reduction = 50; color = "orange"; }
    else if (category.name === "Yatırım" || category.name === "Özel Hedefler") { reduction = 50; color = "orange"; }
    const monthly = base * 0.5 * category.rate / 100;
    newAllocation += monthly * (1 - reduction / 100);
    const row = makeElement("div", "scenario-row");
    const label = document.createElement("div");
    label.appendChild(makeElement("strong", "", category.name));
    label.appendChild(makeElement("small", "", category.group));
    row.append(label, makeElement("span", `scenario-color ${color}`, `${color === "green" ? "● Korunur" : color === "red" ? "● Durdur" : "● Kısılır"}`));
    row.appendChild(makeElement("span", "scenario-cut", reduction ? `−%${reduction}` : "−%0"));
    list.appendChild(row);
  });
  const scenarioIncome = base * 0.5;
  const scenarioDifference = scenarioIncome - newAllocation;
  byId("scenario-income").textContent = formatMoney(scenarioIncome);
  byId("scenario-allocation").textContent = formatMoney(newAllocation);
  byId("scenario-saved").textContent = `${scenarioDifference < 0 ? "Açık " : "Fazla "}${formatMoney(Math.abs(scenarioDifference))}`;
}

function renderSummary() {
  const monthTransactions = transactionsForSelectedMonth();
  const spent = totalSpent();
  const allocated = spendableAllocated();
  const remaining = allocated - spent;
  const base = regularIncomeBase();
  const year = selectedMonth.slice(0, 4);
  byId("income-value").textContent = formatMoney(monthlyIncome());
  const incomeTransactions = monthTransactions.filter((transaction) => transaction.type === "income");
  const incomeMembers = new Set(incomeTransactions.map((transaction) => transaction.member));
  byId("income-detail").textContent = `${incomeTransactions.length} kayıt · ${incomeMembers.size} üye`;
  byId("expense-value").textContent = formatMoney(spent);
  byId("spent-percent").textContent = `%${allocated ? Math.round(spent / allocated * 100) : 0}`;
  byId("remaining-value").textContent = formatMoney(remaining);
  byId("investment-value").textContent = formatMoney(totalInvestments());
  byId("pool-allocated").textContent = formatMoney(allocated);
  byId("pool-reserved").textContent = formatMoney(reservedAllocated());
  byId("remaining-value").classList.toggle("negative", remaining < 0);
  byId("pool-remaining").textContent = formatMoney(remaining);
  byId("pool-progress").style.width = `${allocated ? Math.min(100, spent / allocated * 100) : 0}%`;
  byId("month-select").value = selectedMonth;
  byId("transactions-heading").textContent = formatMonth(selectedMonth);
  byId("today-label").textContent = new Intl.DateTimeFormat("tr-TR", { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(new Date()).toLocaleUpperCase("tr-TR");
  byId("plan-title").textContent = `${year} planı`;
  byId("plan-source").textContent = base.source;
  byId("annual-income").textContent = formatMoney(base.amount * 12);
  byId("rate-total").textContent = `${categories.reduce((sum, category) => sum + category.rate, 0)}%`;
  byId("monthly-allocation").textContent = formatMoney(categories.reduce((sum, category) => sum + base.amount * category.rate / 100, 0));
  byId("portfolio-total").textContent = formatMoney(totalInvestments());
  byId("cost-total").textContent = formatMoney(totalCost());
  renderBudget();
  renderTransactions("recent-transactions", 5);
  renderTransactions("all-transactions", undefined, true);
  renderPlan();
  renderHoldings();
  renderMembers();
  renderScenario();
}

function showToast(message) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 2600);
}

function resetForm() {
  const formElement = byId("transaction-form");
  formElement.reset();
  editingId = null;
  byId("transaction-date").value = currentDateValue();
  byId("dialog-title").textContent = "İşlem ekle";
  byId("dialog-eyebrow").textContent = "YENİ KAYIT";
  byId("transaction-amount").setCustomValidity("");
  applyTypeToForm("expense");
}

function openDialog(transaction) {
  resetForm();
  if (transaction && transaction.id) {
    editingId = transaction.id;
    byId("dialog-title").textContent = "İşlemi düzenle";
    byId("dialog-eyebrow").textContent = "KAYIT DÜZENLEME";
    byId("transaction-type").value = transaction.type;
    applyTypeToForm(transaction.type, transaction.category);
    byId("transaction-amount").value = String(transaction.amount.toFixed(2)).replace(".", ",");
    byId("transaction-date").value = normalizeDate(transaction.date);
    byId("transaction-member").value = transaction.member;
    byId("transaction-account").value = transaction.account;
    byId("transaction-target").value = transaction.targetAccount || "";
    byId("transaction-description").value = transaction.title;
  }
  const dialog = byId("transaction-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function closeDialog() {
  const dialog = byId("transaction-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  resetForm();
}

// Türkçe tutar girişi: "1.234,56", "1234,56", "1234.56" ve "12,5" kabul edilir.
function parseAmount(raw) {
  let text = String(raw).trim().replace(/\s|₺|TL/gi, "");
  if (!text) return NaN;
  if (text.includes(",")) text = text.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return NaN;
  return Number(text);
}

function applyTypeToForm(type, selectedCategory) {
  const categorySelect = byId("transaction-category");
  categorySelect.replaceChildren();
  if (type === "expense") {
    categories.filter(isSpending)
      .forEach((category) => categorySelect.add(new Option(`${category.name} · ${category.group}`, category.name)));
  } else if (type === "income") {
    INCOME_CATEGORIES.forEach((name) => categorySelect.add(new Option(name, name)));
  } else {
    categorySelect.add(new Option("Transfer (bütçeyi etkilemez)", "Transfer"));
  }
  if (selectedCategory && [...categorySelect.options].some((option) => option.value === selectedCategory)) {
    categorySelect.value = selectedCategory;
  }
  categorySelect.disabled = type === "transfer";
  byId("category-label-text").textContent = type === "income" ? "Gelir türü" : "Kategori";
  const target = byId("transaction-target");
  byId("target-field").hidden = type !== "transfer";
  target.required = type === "transfer";
  if (type !== "transfer") target.value = "";
  byId("account-label-text").textContent = type === "income" ? "Gelirin girdiği hesap" : type === "transfer" ? "Kaynak hesap" : "Ödeme hesabı";
}

function currentDateValue() {
  const today = new Date();
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
}

async function deleteTransaction(transaction) {
  if (!window.confirm(`“${transaction.title}” işlemi silinsin mi?`)) return;
  try {
    const response = await fetch(`/api/transactions/${transaction.id}`, { method: "DELETE" });
    if (response.status === 404) {
      transactions = transactions.filter((item) => item.id !== transaction.id);
      renderSummary();
      showToast("Kayıt zaten silinmiş; liste güncellendi.");
      return;
    }
    if (!response.ok) throw new Error("İşlem silinemedi.");
    transactions = transactions.filter((item) => item.id !== transaction.id);
    byId("transaction-data-source").textContent = transactions.length ? "SQLite kayıtları" : "Henüz kayıt yok";
    renderSummary();
    showToast("İşlem silindi.");
  } catch (error) {
    console.error(error);
    showToast("İşlem silinemedi; kayıt listede korundu.");
  }
}

function populateFormOptions() {
  applyTypeToForm("expense");
  const memberSelect = byId("transaction-member");
  memberSelect.replaceChildren();
  members.forEach((member) => memberSelect.add(new Option(`Üye ${member.name}`, member.name)));
}

document.querySelectorAll(".nav-link").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".nav-link").forEach((item) => {
      item.classList.toggle("active", item === button);
      if (item === button) item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    });
    document.querySelectorAll(".page").forEach((page) => page.classList.toggle("active", page.id === `page-${button.dataset.page}`));
    byId("breadcrumb-current").textContent = button.querySelector(".nav-label").textContent.trim();
  });
});

document.querySelectorAll("[data-go]").forEach((button) => {
  button.addEventListener("click", () => {
    const pageName = button.dataset.go;
    document.querySelector(`.nav-link[data-page="${pageName}"]`).click();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
});

byId("open-transaction").addEventListener("click", () => openDialog());
byId("open-transaction-secondary").addEventListener("click", () => openDialog());
byId("close-dialog").addEventListener("click", closeDialog);
byId("cancel-dialog").addEventListener("click", closeDialog);
byId("transaction-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeDialog();
});
byId("transaction-type").addEventListener("change", (event) => applyTypeToForm(event.target.value));
byId("transaction-amount").addEventListener("input", (event) => event.target.setCustomValidity(""));

byId("transaction-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formElement = event.currentTarget;
  const form = new FormData(formElement);
  const type = form.get("type");
  const amountInput = byId("transaction-amount");
  const amount = parseAmount(form.get("amount"));
  if (!(amount > 0)) {
    amountInput.setCustomValidity("Tutarı 1.234,56 biçiminde, sıfırdan büyük girin.");
    amountInput.reportValidity();
    return;
  }
  const amountMinor = Math.round(amount * 100);
  const member = String(form.get("member"));
  const dateInput = String(form.get("date"));
  const category = type === "transfer" ? "Transfer" : String(form.get("category") || (type === "income" ? "Ek gelir" : ""));
  const targetAccount = type === "transfer" ? String(form.get("target_account") || "").trim() : "";
  const description = String(form.get("description")).trim();
  const account = String(form.get("account")).trim() || "Hesap belirtilmedi";
  const transaction = {
    title: description || (type === "transfer" ? "Hesap transferi" : category),
    category,
    member,
    account,
    targetAccount,
    date: dateInput,
    amount,
    type
  };

  const saveButton = formElement.querySelector('button[type="submit"]');
  saveButton.disabled = true;
  try {
    const editing = editingId;
    const response = await fetch(editing ? `/api/transactions/${editing}` : "/api/transactions", {
      method: editing ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: transaction.title,
        category: transaction.category,
        member_name: transaction.member,
        account_name: transaction.account,
        target_account_name: targetAccount || null,
        transaction_date: transaction.date,
        amount_minor: amountMinor,
        transaction_type: transaction.type
      })
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.error || "İşlem kaydedilemedi.");
    }
    const saved = await response.json();
    transaction.id = saved.id;
    transactions = transactions.filter((item) => item.id !== transaction.id);
    transactions.push(transaction);
    byId("transaction-data-source").textContent = "SQLite kayıtları";
    selectedMonth = normalizeDate(transaction.date).slice(0, 7) || selectedMonth;
    renderSummary();
    closeDialog();
    showToast(editing ? "İşlem güncellendi." : type === "income" ? "Gelir kaydedildi." : type === "transfer" ? "Transfer kaydedildi; bütçe toplamı değişmedi." : "Harcama kaydedildi.");
  } catch (error) {
    console.error(error);
    showToast(`Kaydedilemedi: ${error.message} Bilgiler formda korundu.`);
  } finally {
    saveButton.disabled = false;
  }
});

byId("manual-price-note").addEventListener("click", () => showToast("Fiyat girişi prototipte henüz etkin değil."));
byId("member-note").addEventListener("click", () => showToast("Üye ekleme prototipte henüz etkin değil."));
byId("month-select").addEventListener("change", (event) => {
  if (!event.target.value) {
    event.target.value = selectedMonth;
    return;
  }
  selectedMonth = event.target.value;
  renderSummary();
});

byId("transaction-date").value = currentDateValue();
byId("month-select").value = selectedMonth;
populateFormOptions();
resetForm();
renderSummary();
loadPersistedTransactions();
