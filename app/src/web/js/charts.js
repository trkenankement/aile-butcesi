// Yan menüdeki hesaplar, harcama akışı grafiği ve bildirim.

// ---- Yan menüdeki hesap defteri ----
const SIDE_GROUPS = [
  ["Banka ve nakit", ["ortak", "banka", "nakit"]],
  ["Kredi kartları", ["kredi_karti"]],
  ["Birikim ve yatırım", ["birikim", "yatirim"]]
];

const wholeSigned = (value) => `${value < 0 ? "−" : ""}${wholeMoney.format(Math.abs(value))}`;

function sideAccount(name, value, title, onClick) {
  const button = makeElement("button", "side-account");
  button.type = "button";
  button.title = title;
  button.append(makeElement("span", "", name), makeElement("span", value !== null && value < 0 ? "negative" : "", value === null ? "—" : wholeSigned(value)));
  button.addEventListener("click", onClick);
  return button;
}

// Giriş yapan kişinin kendi hesapları ve yatırımları (girişsiz kullanımda hepsi); alttaki toplam kart borcunu düşer.
function renderSideAccounts() {
  const box = byId("side-accounts");
  box.replaceChildren();
  const mine = (owner) => !viewerId() || owner === viewerId();
  const portfolioAmounts = (portfolioData.assets || []).filter(asset=>mine(assetOwner(asset))).map(asset=>asset.value_minor);
  const portfolioTotal = fxSafeSumMinor(portfolioAmounts);
  const netAmounts = [];
  let counted = false, missing = false, rangeProblem = false;
  SIDE_GROUPS.forEach(([title, kinds]) => {
    const rows = settings.accounts.filter((account) => account.active && !account.private && mine(account.owner_member_id) && kinds.includes(account.kind));
    const includePortfolio=kinds.includes("yatirim");
    const portfolio=includePortfolio ? portfolioTotal : 0;
    if (!rows.length && !portfolio && !(includePortfolio && portfolio===null)) return;
    const tracked=rows.filter(account=>account.track_balance);
    const amounts=[...tracked.map(a=>a.balance_minor), ...(includePortfolio ? portfolioAmounts : [])];
    const total=fxSafeSumMinor(amounts);
    const group = makeElement("div", "side-group");
    const head = makeElement("div", "side-group-head", title);
    if (tracked.length || portfolio || (includePortfolio && portfolio===null)) {
      const unknown=tracked.some(a=>a.valuation_missing);
      head.appendChild(makeElement("span", total < 0 ? "negative" : "", unknown || total===null ? fxUnavailableLabel(tracked,false,total===null) : wholeSigned(total/100)));
      missing=missing||unknown;
      rangeProblem=rangeProblem||total===null||tracked.some(a=>a.valuation_problem==="out_of_range");
      netAmounts.push(...amounts);
      counted = true;
    }
    group.appendChild(head);
    rows.forEach((account) => {
      const value = account.track_balance && account.balance_minor!=null ? account.balance_minor / 100 : null;
      const balance = account.valuation_missing ? fxUnavailableLabel([account],true) : value === null ? "bakiye izlenmiyor" : fxMinorMoney(account.balance_minor);
      const name=account.name+(fxForeignAccount(account) ? " ("+fxMoney(account.native_balance_minor,account.currency)+")" : "");
      group.appendChild(sideAccount(name, value, `${name}: ${balance}. İşlemlerini gösterir.`, () => showTransactions({ account: String(account.id) })));
    });
    if (portfolio) group.appendChild(sideAccount("Yatırım portföyü", portfolio/100, `Güncel değer ${fxMinorMoney(portfolio)}`, () => showPage("investments")));
    box.appendChild(group);
  });
  if (!counted) return;
  const total = makeElement("div", "side-total", viewerId() ? "Net varlığınız" : "Net varlık");
  if (viewerId()) total.title = "Yalnız kendi hesaplarınız; ortak hesaplar Aile Kasası sayfasındadır";
  const net=fxSafeSumMinor(netAmounts);
  total.appendChild(makeElement("span", net < 0 ? "negative" : "", net===null || rangeProblem ? "Değerleme sınır dışında" : missing ? "Kur eksik" : wholeSigned(net/100)));
  box.appendChild(total);
}

// ---- Harcama akışı grafiği: seçili ayın birikimli harcaması ve önceki ay ----
const monthShift = (month, step) => {
  const [year, number] = month.split("-").map(Number);
  return new Date(Date.UTC(year, number - 1 + step, 1)).toISOString().slice(0, 7);
};
const daysIn = (month) => {
  const [year, number] = month.split("-").map(Number);
  return new Date(Date.UTC(year, number, 0)).getUTCDate();
};
const monthWord = (month) => formatMonth(month).split(" ")[0];
const expensesIn = (month) => transactions.filter((t) => t.type === "expense" && t.date.slice(0, 7) === month);
// [tarih, tutar] çiftleri. Paylaşılmayan harcamalar günlere eşit dağıtılmış gelir (sunucu gerçek günleri göndermez).
const dailyExpenses = (month) => [
  ...expensesIn(month).filter((t) => !t.private).map((t) => [t.date, t.amount]),
  ...(settings.hidden_daily || []).filter((row) => row.date.slice(0, 7) === month).map((row) => [row.date, row.amount_minor / 100])
];

function cumulativeSpend(month, lastDay) {
  const days = new Array(lastDay).fill(0);
  dailyExpenses(month).forEach(([date, amount]) => {
    const day = Number(date.slice(8, 10));
    if (day <= lastDay) days[day - 1] += amount;
  });
  let total = 0;
  return days.map((value) => (total += value));
}

let spendChartWidth = 0;

function renderSpendChart() {
  const box = byId("spend-chart");
  const summary = byId("spend-summary");
  const legend = byId("spend-legend");
  const tip = byId("spend-tooltip");
  tip.hidden = true;
  const today = settings.today || currentDateValue();
  const month = selectedMonth;
  const before = monthShift(month, -1);
  const current = month === today.slice(0, 7);
  // İçinde bulunulan ayda çizgi bugüne kadar gelir; günü gelmemiş kayıtlar (taksitler) ayrıca belirtilir.
  const upto = current ? Number(today.slice(8, 10)) : month > today.slice(0, 7) && !expensesIn(month).length ? 0 : daysIn(month);
  const now = cumulativeSpend(month, upto);
  const previous = cumulativeSpend(before, daysIn(before));
  const hasNow = expensesIn(month).length > 0;
  const hasBefore = expensesIn(before).length > 0;
  if (!hasNow && !hasBefore) {
    summary.textContent = "Bu ay ve önceki ay için harcama kaydı yok.";
    legend.replaceChildren();
    box.replaceChildren();
    byId("spend-days").closest("details").hidden = true;
    return;
  }
  const total = now.length ? now[now.length - 1] : 0;
  const sameDay = previous.length ? previous[Math.min(upto, previous.length) - 1] || 0 : 0;
  const strong = makeElement("strong", "", formatMoney(total));
  if (current) {
    const later = dailyExpenses(month).filter(([date]) => date > today).reduce((sum, [, amount]) => sum + amount, 0);
    summary.replaceChildren(`${monthWord(month)} ayında şu ana kadar `, strong, hasBefore ? ` harcandı; ${monthWord(before)} ayının aynı gününde ${formatMoney(sameDay)} idi.` : " harcandı.",
      later > 0 ? ` Ayın kalanına yazılı ${formatMoney(later)} daha var.` : "");
  } else if (month > today.slice(0, 7)) {
    summary.replaceChildren(`${monthWord(month)} ayına şimdiden `, strong, " harcama yazılı.");
  } else {
    summary.replaceChildren(`${monthWord(month)} ayında `, strong, hasBefore ? ` harcandı; ${monthWord(before)} ayında ${formatMoney(previous[previous.length - 1])}.` : " harcandı.");
  }
  const budget = monthlyAllocation().spendable;
  const key = (cls, label) => {
    const item = makeElement("span");
    item.append(makeElement("i", `swatch line ${cls}`), label);
    return item;
  };
  legend.replaceChildren(key("", monthWord(month)), ...(hasBefore ? [key("context", monthWord(before))] : []), ...(budget > 0 ? [key("limit", "Harcama bütçesi")] : []));
  if ((settings.hidden_daily || []).some((row) => [month, before].includes(row.date.slice(0, 7)))) {
    legend.append(makeElement("span", "card-muted", "Paylaşılmayan harcamalar günlere eşit dağıtıldı."));
  }

  const ns = "http://www.w3.org/2000/svg";
  const width = Math.max(300, Math.min(960, Math.round(box.clientWidth || 720)));
  spendChartWidth = width;
  const height = width < 500 ? 180 : 220, left = width < 500 ? 52 : 62, right = 10, top = 8, bottom = 22;
  const plotW = width - left - right, plotH = height - top - bottom;
  const span = Math.max(daysIn(month), daysIn(before));
  const max = Math.max(1, budget, ...now, ...previous);
  const step = niceStep(max * 100 / 4) / 100;
  const ceiling = Math.ceil(max / step) * step;
  const x = (day) => left + (day - 1) / (span - 1) * plotW;
  const y = (value) => top + plotH - Math.max(0, value) / ceiling * plotH;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  // Ekrandaki cümleye bağlanır: kopyası alınsaydı çevrilmemiş (Türkçe) hâli etikete yapışırdı.
  svg.setAttribute("aria-labelledby", summary.id);
  const el = (tag, attrs, text) => {
    const node = document.createElementNS(ns, tag);
    Object.entries(attrs).forEach(([name, value]) => node.setAttribute(name, value));
    if (text !== undefined) node.textContent = text;
    svg.appendChild(node);
    return node;
  };
  for (let value = 0; value <= ceiling + step / 2; value += step) {
    el("line", { x1: left, x2: width - right, y1: y(value), y2: y(value), class: value === 0 ? "chart-axis" : "chart-grid" });
    el("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end", class: "chart-label" }, compactMoney(value * 100));
  }
  [1, 5, 10, 15, 20, 25, span].forEach((day) => {
    el("text", { x: x(day), y: height - 6, "text-anchor": day === span ? "end" : "middle", class: "chart-label" }, String(day));
  });
  const line = (values) => values.map((value, index) => `${index ? "L" : "M"}${x(index + 1).toFixed(1)},${y(value).toFixed(1)}`).join("");
  if (hasBefore) el("path", { d: line(previous), class: "line-before" });
  if (budget > 0) el("line", { x1: left, x2: width - right, y1: y(budget), y2: y(budget), class: "line-limit" });
  if (now.length) {
    el("path", { d: `${line(now)}L${x(now.length).toFixed(1)},${y(0)}L${x(1)},${y(0)}Z`, class: "area-now" });
    el("path", { d: line(now), class: "line-now" });
    el("circle", { cx: x(now.length), cy: y(total), r: 4, class: "dot-now" });
  }
  const cross = el("line", { y1: top, y2: top + plotH, class: "crosshair", visibility: "hidden" });
  const dotBefore = el("circle", { r: 4, class: "dot-before", visibility: "hidden" });
  const dotNow = el("circle", { r: 4, class: "dot-now", visibility: "hidden" });
  const hit = el("rect", { x: left, y: top, width: plotW, height: plotH, class: "chart-hit" });
  const hide = () => {
    tip.hidden = true;
    [cross, dotBefore, dotNow].forEach((node) => node.setAttribute("visibility", "hidden"));
  };
  hit.addEventListener("pointerleave", hide);
  hit.addEventListener("pointermove", (event) => {
    const bounds = svg.getBoundingClientRect();
    const px = (event.clientX - bounds.left) * width / bounds.width;
    const day = Math.max(1, Math.min(span, Math.round((px - left) / plotW * (span - 1)) + 1));
    const lines = [makeElement("strong", "", `${day}. gün`)];
    cross.setAttribute("x1", x(day));
    cross.setAttribute("x2", x(day));
    cross.setAttribute("visibility", "visible");
    [[dotNow, now, month], [dotBefore, hasBefore ? previous : [], before]].forEach(([dot, values, name]) => {
      const value = values[day - 1];
      dot.setAttribute("visibility", value === undefined ? "hidden" : "visible");
      if (value === undefined) return;
      dot.setAttribute("cx", x(day));
      dot.setAttribute("cy", y(value));
      lines.push(makeElement("span", "", `${monthWord(name)}: ${formatMoney(value)}`));
    });
    if (budget > 0) lines.push(makeElement("span", "", `Bütçe: ${formatMoney(budget)}`));
    tip.replaceChildren(...lines);
    tip.hidden = false;
    const panel = box.parentElement.getBoundingClientRect();
    const offset = event.clientX - panel.left;
    tip.style.left = `${offset + 14 + tip.offsetWidth > panel.width ? Math.max(0, offset - tip.offsetWidth - 14) : offset + 14}px`;
    tip.style.top = `${Math.max(0, event.clientY - panel.top - 20)}px`;
  });
  box.replaceChildren(svg);
  // Aynı rakamlar klavye ve ekran okuyucu için tabloda da durur.
  byId("spend-days").closest("details").hidden = false;
  byId("spend-days-head").replaceChildren(...["Gün", monthWord(month), monthWord(before)].map((label, index) => {
    const cell = makeElement("th", index ? "align-right" : "", label);
    cell.scope = "col";
    return cell;
  }));
  byId("spend-days").replaceChildren(...Array.from({ length: span }, (_, index) => {
    const row = document.createElement("tr");
    addCell(row, String(index + 1));
    [now, hasBefore ? previous : []].forEach((values) => addCell(row, values[index] === undefined ? "—" : formatMoney(values[index]), "align-right"));
    return row;
  }));
}

new ResizeObserver((entries) => {
  const width = Math.round(entries[0].contentRect.width);
  if (!width || Math.abs(width - spendChartWidth) < 24 || !settings.household) return;
  renderSpendChart();
}).observe(document.getElementById("spend-chart"));


