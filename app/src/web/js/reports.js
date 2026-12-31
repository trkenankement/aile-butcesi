// Yıllık rapor sayfası ve grafiği.

// --- Yıllık rapor ---
let reportYear = null;
let reportData = null;
const MONTH_SHORT = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
const reportPageActive = () => byId("page-reports").classList.contains("active");

// Enflasyon girildiyse önceki yıl bu yılın parasına çevrilip karşılaştırılır.
const realRate = () => reportData?.inflation_bp ?? null;
function realChange(current, previous) {
  const adjusted = previous * (1 + realRate() / 10000);
  return realRate() === null || !previous ? null : (current - adjusted) / Math.abs(adjusted) * 100;
}
function signedPercent(change, digits) {
  const rounded = Number(change.toFixed(digits));
  return `${rounded > 0 ? "+" : rounded < 0 ? "−" : ""}%${Math.abs(rounded).toLocaleString(NUM_LOCALE, { maximumFractionDigits: digits })}`;
}

async function saveInflation(event) {
  event.preventDefault();
  if (!reportInflationReady()) return;
  const raw = localNumber(byId("report-inflation").value).trim().replace("%", "").replace(",", ".");
  const rate = raw === "" ? null : Math.round(Number(raw) * 100);
  if (rate !== null && !(rate >= -5000 && rate <= 100000)) {
    showToast("Enflasyonu yüzde olarak yazın: 32,5 gibi.");
    return;
  }
  try {
    await sessionRequest("PUT", "api/inflation", { year: reportData.year, rate_bp: rate });
    await loadReport();
    showToast(rate === null ? "Enflasyon silindi." : "Enflasyon kaydedildi; karşılaştırma yenilendi.");
  } catch (error) {
    showToast(error.message);
  }
}
document.getElementById("report-inflation-form").addEventListener("submit", saveInflation);

const MONTH_NAMES = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
async function fetchInflation() {
  if (!reportInflationReady()) return;
  const release = holdButtons(byId("report-inflation-fetch"));
  try {
    const result = await sessionRequest("POST", "api/inflation/fetch", { year: reportData.year });
    await loadReport();
    const [year, month] = result.through.split("-").map(Number);
    showToast(month === 12 ? `${year} enflasyonu Merkez Bankası'ndan alındı.`
      : `${MONTH_NAMES[month - 1]} ${year} itibarıyla on iki aylık ortalama alındı; yıl bitince yeniden alın.`);
  } catch (error) {
    showToast(error.message);
  } finally {
    release();
    syncReportInflationControls();
  }
}
document.getElementById("report-inflation-fetch").addEventListener("click", fetchInflation);

function changeText(current, previous, hasPrevious) {
  if (!hasPrevious) return "Önceki yıl kaydı yok";
  if (!previous) return `Önceki yıl net ${formatMoney(0)}`;
  const change = (current - previous) / Math.abs(previous) * 100;
  const real = realChange(current, previous);
  return `Önceki yıla göre ${signedPercent(change, 1)}${real === null ? "" : `; enflasyondan arındırılmış ${signedPercent(real, 1)}`}`;
}

let reportRequest = 0;
let reportLoading = false;
function reportInflationReady() {
  return !reportLoading && reportData && (!reportYear || reportData.year === reportYear)
    && canManage() && reportPageActive();
}
function syncReportInflationControls() {
  const disabled = !reportInflationReady();
  for (const id of ["report-inflation", "report-inflation-save", "report-inflation-fetch"]) byId(id).disabled = disabled;
}
async function loadReport() {
  const year = reportYear || Number((settings.today || currentDateValue()).slice(0, 4));
  const request = ++reportRequest;
  reportLoading = true;
  syncReportInflationControls();
  const csv = byId("report-csv");
  // Bekleyen yıl seçimine önceki yılın indirme bağlantısı ait değildir.
  csv.hidden = true;
  try {
    const response = await fetch(`api/reports/${year}`);
    if (!response.ok) throw new Error("Rapor yüklenemedi");
    const data = await response.json();
    // Yıl hızlıca değiştirilirse yalnız en son isteğin yanıtı gösterilir.
    if (request !== reportRequest) return;
    reportData = data;
    renderReport();
  } catch (error) {
    console.error(error);
    if (request !== reportRequest) return;
    // Son başarıyla gösterilen raporun yılına dön; kullanıcı başarısız yılı tekrar seçebilir.
    if (reportData) {
      reportYear = reportData.year;
      byId("report-year").value = String(reportYear);
      csv.href = `api/reports/${reportYear}.csv`;
      csv.hidden = false;
    }
    showToast("Rapor yüklenemedi; sunucunun çalıştığını kontrol edin.");
  } finally {
    if (request === reportRequest) {
      reportLoading = false;
      syncReportInflationControls();
    }
  }
}

function renderReport() {
  const report = reportData;
  if (!report) return;
  const select = byId("report-year");
  select.replaceChildren(...report.years.slice().reverse().map((year) => new Option(String(year), String(year))));
  select.value = String(report.year);
  byId("report-title").textContent = `${report.year} yıllık raporu${report.closed ? " (kapalı yıl)" : ""}`;
  byId("report-csv").href = `api/reports/${report.year}.csv`;
  byId("report-csv").hidden = false;
  const money = (minor) => formatMoney(minor / 100);
  byId("report-income").textContent = money(report.income_minor);
  byId("report-income-foot").textContent = changeText(report.income_minor, report.previous_income_minor, report.previous_has_records);
  byId("report-expense").textContent = money(report.expense_minor);
  byId("report-expense-foot").textContent = changeText(report.expense_minor, report.previous_expense_minor, report.previous_has_records);
  byId("report-net").textContent = formatMoneySigned(report.net_minor / 100);
  byId("report-net").className = `stat-value ${report.net_minor < 0 ? "negative" : ""}`;
  const share = report.income_minor > 0 ? Math.abs(report.net_minor / report.income_minor * 100).toLocaleString(NUM_LOCALE, { maximumFractionDigits: 1 }) : "";
  byId("report-net-foot").textContent = !report.income_minor ? "Bu yıl gelir kaydı yok"
    : report.net_minor >= 0 ? `Gelirin %${share} kadarı harcanmadı` : `Gelirden %${share} fazla harcandı`;
  const inv = report.investments;
  byId("report-invested").closest(".stat").hidden = !sees("investments") && !(inv.buy_minor || inv.sell_minor || inv.income_minor);
  byId("report-invested").textContent = formatMoneySigned((inv.buy_minor - inv.sell_minor) / 100);
  byId("report-invested-foot").textContent = `Alım ${money(inv.buy_minor)}, satış ${money(inv.sell_minor)}, temettü ${money(inv.income_minor)}`;
  byId("report-inflation-label").textContent = `${report.year} yılının ortalama enflasyonu (%)`;
  byId("report-inflation").value = realRate() === null ? "" : localNumber(String(realRate() / 100).replace(".", ","));
  syncReportInflationControls();
  byId("report-inflation-save").hidden = !canManage();
  byId("report-inflation-fetch").hidden = settings.market_enabled === false || familyCurrency !== "TRY" || !canManage();
  byId("report-real-head").hidden = realRate() === null;
  renderReportChart(report);
  const monthsBody = byId("report-months");
  monthsBody.replaceChildren(...report.months.map((month, index) => {
    const row = document.createElement("tr");
    addCell(row, `${MONTH_SHORT[index]} ${report.year}`);
    addCell(row, money(month.income_minor), "align-right");
    addCell(row, money(month.expense_minor), "align-right");
    const net = month.income_minor - month.expense_minor;
    addCell(row, formatMoneySigned(net / 100), `align-right ${net < 0 ? "over-text" : ""}`);
    return row;
  }));
  const categoryBody = byId("report-categories");
  categoryBody.replaceChildren();
  if (!report.categories.length) {
    const row = document.createElement("tr");
    addCell(row, "Bu yıl gider kaydı yok.", "muted-cell").colSpan = 7;
    categoryBody.appendChild(row);
  }
  report.categories.forEach((category) => {
    const row = document.createElement("tr");
    const name = document.createElement("td");
    name.appendChild(makeElement("strong", "plan-category", category.name));
    name.appendChild(makeElement("span", "budget-group", category.group));
    row.appendChild(name);
    addCell(row, category.planned_minor ? money(category.planned_minor) : "—", "align-right");
    addCell(row, money(category.spent_minor), "align-right");
    const diff = category.planned_minor - category.spent_minor;
    addCell(row, category.planned_minor ? formatMoneySigned(diff / 100) : "—", `align-right ${category.planned_minor && diff < 0 ? "over-text" : ""}`);
    addCell(row, category.has_previous ? money(category.previous_minor) : "—", "align-right");
    const change = category.has_previous && category.previous_minor ? (category.spent_minor - category.previous_minor) / Math.abs(category.previous_minor) * 100 : null;
    addCell(row, change === null ? "—" : signedPercent(change, 0), "align-right");
    if (realRate() !== null) {
      const real = change === null ? null : realChange(category.spent_minor, category.previous_minor);
      addCell(row, real === null ? "—" : signedPercent(real, 0), "align-right");
    }
    categoryBody.appendChild(row);
  });
  const memberBody = byId("report-members");
  memberBody.replaceChildren();
  if (!report.members.length) {
    const row = document.createElement("tr");
    addCell(row, "Bu yıl kayıt yok.", "muted-cell").colSpan = 3;
    memberBody.appendChild(row);
  }
  report.members.forEach((member) => {
    const row = document.createElement("tr");
    addCell(row, member.name);
    addCell(row, money(member.income_minor), "align-right");
    addCell(row, money(member.expense_minor), "align-right");
    memberBody.appendChild(row);
  });
  const top = byId("report-top");
  top.replaceChildren(...report.top_expenses.map((item) => {
    const li = document.createElement("li");
    const label = makeElement("span", "", item.title);
    label.appendChild(makeElement("small", "", `${item.times > 1 ? `${item.times} kez` : formatDate(item.transaction_date)}, ${item.category}`));
    if (item.refund_minor) label.querySelector("small").textContent += `, iade sonrası (ilk tutar ${money(item.net_minor - item.refund_minor)})`;
    li.append(label, makeElement("strong", "", money(item.net_minor)));
    return li;
  }));
  if (!report.top_expenses.length) top.appendChild(makeElement("li", "muted-cell", "Bu yıl gider kaydı yok."));
}

// Gruplanmış aylık çubuklar: gelir ve gider yan yana, tek eksen, ızgara silik.
function renderReportChart(report) {
  const box = byId("report-chart");
  // Hizalama eski grafik genişliğinde kalmasın.
  byId("report-tooltip").hidden = true;
  const ns = "http://www.w3.org/2000/svg";
  // Genişlik kutuya göre seçilir ki dar ekranda yazılar küçülmesin.
  const width = Math.max(300, Math.min(1200, Math.round(box.clientWidth || 720)));
  const height = width < 500 ? 200 : 230, left = width < 500 ? 52 : 64, right = 6, top = 12, bottom = 28;
  const plotW = width - left - right, plotH = height - top - bottom;
  const max = Math.max(0, ...report.months.flatMap((m) => [m.income_minor, m.expense_minor]));
  if (!max) {
    box.replaceChildren(makeElement("p", "card-muted", `${report.year} yılında gelir ya da gider kaydı yok.`));
    return;
  }
  const step = niceStep(max / 4);
  const ceiling = Math.ceil(max / step) * step;
  const y = (value) => top + plotH - Math.max(0, value) / ceiling * plotH;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `${report.year} aylık gelir ve gider grafiği; rakamlar Aylık tablo bölümünde`);
  const el = (tag, attrs, text) => {
    const node = document.createElementNS(ns, tag);
    Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
    if (text !== undefined) node.textContent = text;
    svg.appendChild(node);
    return node;
  };
  for (let value = 0; value <= ceiling + step / 2; value += step) {
    el("line", { x1: left, x2: width - right, y1: y(value), y2: y(value), class: value === 0 ? "chart-axis" : "chart-grid" });
    el("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end", class: "chart-label" }, compactMoney(value));
  }
  const slot = plotW / 12, barW = Math.min(18, (slot - 10) / 2);
  const bar = (x, value, cls) => {
    const h = Math.max(0, y(0) - y(value));
    if (!h) return;
    const r = Math.min(4, h, barW / 2);
    const top = y(value);
    el("path", { class: cls, d: `M${x},${y(0)} V${top + r} Q${x},${top} ${x + r},${top} H${x + barW - r} Q${x + barW},${top} ${x + barW},${top + r} V${y(0)} Z` });
  };
  report.months.forEach((month, index) => {
    const center = left + slot * index + slot / 2;
    bar(center - barW - 1, month.income_minor, "bar-income");
    bar(center + 1, month.expense_minor, "bar-expense");
    el("text", { x: center, y: height - 8, "text-anchor": "middle", class: "chart-label" }, slot < 30 ? MONTH_SHORT[index].charAt(0) : MONTH_SHORT[index]);
    const hit = el("rect", { x: left + slot * index, y: top, width: slot, height: plotH, class: "chart-hit bar-hit" });
    hit.addEventListener("mouseenter", (event) => showReportTooltip(event, month, index));
    hit.addEventListener("mousemove", (event) => showReportTooltip(event, month, index));
    hit.addEventListener("mouseleave", () => { byId("report-tooltip").hidden = true; });
  });
  box.replaceChildren(svg);
}

// Pencere boyu değişince grafik yeni genişliğe göre yeniden çizilir.
let reportChartWidth = 0;
new ResizeObserver((entries) => {
  const width = Math.round(entries[0].contentRect.width);
  if (!reportData || !width || Math.abs(width - reportChartWidth) < 24) return;
  reportChartWidth = width;
  renderReportChart(reportData);
}).observe(document.getElementById("report-chart"));

function niceStep(raw) {
  const power = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 2.5, 5, 10].map((f) => f * power).find((candidate) => candidate >= raw) || power * 10;
}

function compactMoney(minor) {
  const value = minor / 100;
  if (value >= 1_000_000) return `${curSymbol()}${(value / 1_000_000).toLocaleString(NUM_LOCALE, { maximumFractionDigits: 1 })} mn`;
  if (value >= 1000) return `${curSymbol()}${(value / 1000).toLocaleString(NUM_LOCALE, { maximumFractionDigits: 1 })} bin`;
  return `${curSymbol()}${value.toLocaleString(NUM_LOCALE, { maximumFractionDigits: 0 })}`;
}

function showReportTooltip(event, month, index) {
  const tip = byId("report-tooltip");
  tip.replaceChildren(makeElement("strong", "", `${MONTH_SHORT[index]} ${reportData.year}`),
    makeElement("span", "", `Gelir ${formatMoney(month.income_minor / 100)}`),
    makeElement("span", "", `Gider ${formatMoney(month.expense_minor / 100)}`),
    makeElement("span", "", `Fark ${formatMoneySigned((month.income_minor - month.expense_minor) / 100)}`));
  tip.hidden = false;
  const panel = byId("report-chart").parentElement.getBoundingClientRect();
  // Kutunun kendisi geniş olsa bile görünen ekranın dışına taşma.
  const visibleLeft = Math.max(0, -panel.left);
  const visibleRight = Math.min(panel.width, document.documentElement.clientWidth - panel.left);
  const available = Math.max(1, visibleRight - visibleLeft);
  tip.style.minWidth = `${Math.min(150, available)}px`;
  tip.style.maxWidth = `${available}px`;
  tip.style.left = `${visibleLeft}px`;
  const x = Math.min(event.clientX - panel.left + 12, visibleRight - tip.getBoundingClientRect().width);
  tip.style.left = `${Math.max(visibleLeft, x)}px`;
  tip.style.top = `${event.clientY - panel.top + 12}px`;
}

document.addEventListener("pointerdown", (event) => {
  if (!event.target.closest?.("#report-chart")) byId("report-tooltip").hidden = true;
});
