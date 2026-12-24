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
  return category.active ? yearRate(category, year) : 0;
}
const totalAllocated = () => categories.reduce((sum, category) => sum + budgetBase().amount * rateFor(category) / 100, 0);
const spendableAllocated = () => categories.filter(isSpending).reduce((sum, category) => sum + budgetBase().amount * rateFor(category) / 100, 0);
const reservedAllocated = () => totalAllocated() - spendableAllocated();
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
    head.appendChild(makeElement("span", "", formatMoney(items.reduce((sum, item) => sum + base * rateFor(item) / 100, 0))));
    list.appendChild(head);
    items.forEach((category) => list.appendChild(budgetRow(category, base * rateFor(category) / 100)));
  });
}

function budgetRow(category, target) {
  const row = makeElement("div", "budget-row");
  const name = makeElement("div", "budget-name", category.name);
  const track = makeElement("div", "bar-track");
  const amount = makeElement("div", "budget-amount");
  if (isSpending(category)) {
    const spent = categorySpent(category.name);
    const over = spent > target;
    const ratio = Math.max(0, target ? Math.min(100, spent / target * 100) : (spent > 0 ? 100 : 0));
    const fill = makeElement("div", `bar-fill${over ? " over" : ratio > 80 ? " warn" : ""}`);
    fill.style.width = `${ratio}%`;
    track.appendChild(fill);
    track.setAttribute("role", "img");
    track.setAttribute("aria-label", over ? `Bütçe ${formatMoney(spent - target)} aşıldı` : `Bütçenin %${Math.round(ratio)} kadarı kullanıldı`);
    amount.appendChild(makeElement("strong", over ? "over-text" : "", formatMoney(spent)));
    amount.appendChild(document.createTextNode(` / ${formatMoney(target)}`));
  } else {
    // Sağlık ve yatırım: bu ay kutusuna aktarılan tutar, planlanan payla karşılaştırılır.
    const known = sees("kasa");
    const saved = known ? savedIn(category, selectedMonth) : 0;
    const fill = makeElement("div", "bar-fill reserved");
    const share = target ? Math.max(0, Math.min(100, saved / target * 100)) : saved > 0 ? 100 : 0;
    fill.style.width = `${known ? share : 0}%`;
    track.appendChild(fill);
    if (known) {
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
