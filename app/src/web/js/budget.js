// Ortak yardımcılar ve bütçe satırları.

const byId = (id) => document.getElementById(id);
const monthYear = () => Number(selectedMonth.slice(0, 4));
let planChoice = null;  // Yıllık Plan'da seçilen yıl; boşsa seçili ayın yılı
const planYears = () => settings.plan_years || [];
const yearPlanned = (year) => !planYears().length || planYears().includes(year);
// Plan yalnız eklenmiş yılları gösterir; seçili ayın yılı ekli değilse ondan önceki son yıl açılır.
function planYear() {
  if (planChoice && yearPlanned(planChoice)) return planChoice;
  if (yearPlanned(monthYear())) return monthYear();
  return planYears().filter((year) => year < monthYear()).pop() || planYears()[0];
}
const frozenRates = (year = monthYear()) => (settings.plan_rates || {})[String(year)];
const yearClosed = (year = monthYear()) => Boolean(frozenRates(year));
// O yıl ya da daha önceki bir yıl için en son girilen oran; hiç girilmediyse kategorinin genel oranı.
function yearRate(category, year) {
  const rows = settings.year_rates || {};
  const years = Object.keys(rows).map(Number).filter((y) => y <= year && rows[y][category.id] !== undefined);
  return years.length ? rows[Math.max(...years)][category.id] / 100 : category.rate;
}
// Kapatılan yılda dondurulmuş oranlar, açık yılda o yılın oranları kullanılır.
function rateFor(category, year = monthYear()) {
  const frozen = frozenRates(year);
  if (frozen) return (frozen[String(category.id)] || 0) / 100;
  // Sonradan pasifleştirilen kategorinin önceki yıllardaki payı değişmez.
  return category.active || (category.inactive_from && year < category.inactive_from) ? yearRate(category, year) : 0;
}
// Kategorinin aylık planı: o ayın geliri × oran, yatırımda geçen yıldan devredenin on ikide biri de eklenir.
function monthTarget(category, month = selectedMonth, base = budgetBase(month).amount) {
  const year = Number(month.slice(0, 4));
  return Math.round(base * rateFor(category, year) + carriedInFor(category, year) * 100 / 12) / 100;
}
const spendableAllocated = () => categories.filter(isSpending).reduce((sum, category) => sum + budgetBase().amount * rateFor(category) / 100, 0);
// Satırlarla aynı hesap: geçen yıldan devreden pay da katılır.
const reservedAllocated = () => categories.filter((category) => !isSpending(category)).reduce((sum, category) => sum + monthTarget(category), 0);
const totalSpent = () => transactionsForSelectedMonth()
  .filter((transaction) => transaction.type === "expense")
  .reduce((sum, transaction) => sum + transaction.amount, 0);
const categorySpent = (name) => transactionsForSelectedMonth()
  .filter((transaction) => transaction.type === "expense" && transaction.category === name)
  .reduce((sum, transaction) => sum + transaction.amount, 0);
const totalInvestments = () => portfolioData.value_minor / 100;
const totalCost = () => portfolioData.cost_minor / 100;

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
  const base = budgetBase().amount;
  const groups = new Map();
  budgetCategories().forEach((category) => {
    if (!groups.has(category.group)) groups.set(category.group, []);
    groups.get(category.group).push(category);
  });
  groups.forEach((items, group) => {
    const head = makeElement("div", "budget-head", group);
    head.appendChild(makeElement("span", "", formatMoney(items.reduce((sum, item) => sum + monthTarget(item, selectedMonth, base), 0))));
    list.appendChild(head);
    items.forEach((category) => list.appendChild(budgetRow(category, monthTarget(category, selectedMonth, base))));
  });
  // Kategorisiz ya da sonradan birikime çevrilmiş kategorideki harcamalar; satırların toplamı harcanana eşit kalır.
  const other = transactionsForSelectedMonth().filter((t) => t.type === "expense" && !categories.some((c) => isSpending(c) && c.name === t.category))
    .reduce((sum, t) => sum + t.amount, 0);
  if (Math.abs(other) >= 0.005) list.append(makeElement("div", "budget-head", "Diğer"), budgetRow({ name: "Diğer / kategorisiz", behavior: "expense" }, 0, other));
}

function budgetRow(category, target, known = null) {
  const row = makeElement("div", "budget-row");
  const name = makeElement("div", "budget-name", category.name);
  const track = makeElement("div", "bar-track");
  const amount = makeElement("div", "budget-amount");
  if (isSpending(category)) {
    const spent = known === null ? categorySpent(category.name) : known;
    const over = Math.round(spent * 100) > Math.round(target * 100);
    const ratio = Math.max(0, target ? Math.min(100, spent / target * 100) : (spent > 0 ? 100 : 0));
    const fill = makeElement("div", `bar-fill${over ? " over" : ratio > 80 ? " warn" : ""}`);
    fill.style.width = `${ratio}%`;
    track.appendChild(fill);
    track.setAttribute("role", "img");
    track.setAttribute("aria-label", !budgetBase().amount ? `${formatMoney(spent)} harcandı` : over ? `Bütçe ${formatMoney(spent - target)} aşıldı` : `Bütçenin %${Math.round(ratio)} kadarı kullanıldı`);
    // Gelirsiz ayda sınır yoktur; "₺0,00 sınırı aşıldı" yazılmaz.
    const noBudget = !target && !budgetBase().amount;
    if (noBudget) fill.className = "bar-fill reserved";
    amount.appendChild(makeElement("strong", over && !noBudget ? "over-text" : "", formatMoney(spent)));
    if (!noBudget) amount.appendChild(document.createTextNode(` / ${formatMoney(target)}`));
  } else {
    // Sağlık ve yatırım: bu ay kutusuna aktarılan tutar, planlanan payla karşılaştırılır.
    if (carriedInFor(category)) name.appendChild(makeElement("small", "price-meta", "geçen yıldan devreden dahil"));
    const visible = sees("kasa");
    const saved = visible ? savedIn(category, selectedMonth) : 0;
    const fill = makeElement("div", "bar-fill reserved");
    const share = target ? Math.max(0, Math.min(100, saved / target * 100)) : saved > 0 ? 100 : 0;
    fill.style.width = `${visible ? share : 0}%`;
    track.appendChild(fill);
    if (visible) {
      track.setAttribute("role", "img");
      track.setAttribute("aria-label", `Bu ayki payın %${Math.round(share)} kadarı ayrıldı`);
      amount.appendChild(makeElement("strong", "", formatMoney(saved)));
      amount.appendChild(document.createTextNode(` / ${formatMoney(target)} ayrıldı`));
    } else {
      amount.appendChild(makeElement("strong", "", formatMoney(target)));
      amount.appendChild(document.createTextNode(" ayrılacak"));
    }
  }
  row.append(categoryBadge(category.name), name, track, amount);
  return row;
}
