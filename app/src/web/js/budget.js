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
// Yıllık plandaki share_out gibi kalan kuruşları en büyük kesirlerden başlayarak dağıt.
// Eşitlikte kategori sırası korunur. Yüzde 100 ayrıldığında toplam gelire tam eşittir.
function shareOut(income, rates) {
  let totalRate = 0, assigned = 0;
  const shares = rates.map((rate, index) => {
    totalRate += rate;
    // Büyük tutarlarda gelir ile oranı doğrudan çarpmak güvenli tamsayı sınırını aşabilir.
    const fraction = (income % 10000) * rate;
    const minor = Math.floor(income / 10000) * rate + Math.floor(fraction / 10000);
    assigned += minor;
    return { index, minor, remainder: fraction % 10000 };
  });
  const total = Math.floor(income / 10000) * totalRate + Math.round((income % 10000) * totalRate / 10000);
  shares.sort((a, b) => b.remainder - a.remainder);
  const amounts = [];
  shares.forEach(({ index, minor }, rank) => {
    amounts[index] = minor + (rank < total - assigned ? 1 : 0);
  });
  return { amounts, total };
}

function categoryAllocation(income, year) {
  const rates = categories.map((category) => Math.round(rateFor(category, year) * 100));
  const { amounts, total } = shareOut(Math.round(income * 100), rates);
  const targets = new Map(categories.map((category, i) => [category.id, amounts[i]]));
  return { targets, total };
}

function monthlyAllocation(month = selectedMonth) {
  const basis = budgetBase(month);
  const { targets, total } = categoryAllocation(basis.amount, Number(month.slice(0, 4)));
  const spending = categories.reduce((sum, category) => sum + (isSpending(category) ? targets.get(category.id) : 0), 0);
  return { basis, targets, spendable: spending / 100, reserved: (total - spending) / 100 };
}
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

function renderBudget(targets) {
  const list = byId("budget-list");
  list.replaceChildren();
  const groups = new Map();
  budgetCategories().forEach((category) => {
    if (!groups.has(category.group)) groups.set(category.group, []);
    groups.get(category.group).push(category);
  });
  groups.forEach((items, group) => {
    const head = makeElement("div", "budget-head", group);
    head.appendChild(makeElement("span", "", formatMoney(items.reduce((sum, item) => sum + targets.get(item.id), 0) / 100)));
    list.appendChild(head);
    items.forEach((category) => list.appendChild(budgetRow(category, targets.get(category.id) / 100)));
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
