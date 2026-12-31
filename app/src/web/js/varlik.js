// Net varlık grafiği: ay sonlarında hesaplar + yatırımlar - kart borcu.

let worthData = null;
let worthRequest = 0;
let worthWidth = 0;

async function loadNetWorth() {
  const request = ++worthRequest;
  try {
    const data = await sessionRequest("GET", "api/net-worth");
    if (request !== worthRequest) return;
    worthData = data;
    renderNetWorth();
  } catch (error) {
    if (request === worthRequest) showToast(error.message);
  }
}

// Eksiyi de gösteren kısa tutar.
const compactSigned = (minor) => `${minor < 0 ? "−" : ""}${compactMoney(Math.abs(minor))}`;

// Eksenin alt ve üst sınırı ile adımı; sıfır hep görünür.
function worthScale(values) {
  const low = Math.min(0, ...values), high = Math.max(0, ...values);
  const step = niceStep(Math.max(1, high - low) / 4);
  return { step, floor: Math.floor(low / step) * step, ceiling: Math.max(step, Math.ceil(high / step) * step) };
}

function renderNetWorth() {
  if (!worthData) return;
  // Girişsiz kullanımda ve aileden bağımsız yönetici hesabında "kendi hesabım" yoktur.
  byId("worth-scope").hidden = !viewerId();
  const points = worthData[viewerId() ? byId("worth-scope").value : "all"];
  const box = byId("worth-chart");
  const summary = byId("worth-summary");
  const money = (minor, point = null) => minor==null ? (point?.valuation_range ? "Değerleme sınır dışında" : "Kur eksik") : fxMinorMoney(minor);
  const monthName = (point) => formatMonth(point.date.slice(0, 7));
  byId("worth-tooltip").hidden = true;
  byId("worth-table").hidden = !points.length;
  byId("worth-note").textContent = "";
  if (!points.length) {
    summary.textContent = "Bakiyesi izlenen hesap ya da yatırım yok. Aile ve Hesaplar'da hesabı düzenleyip \"Bakiyeyi izle\"yi açın.";
    box.replaceChildren();
    return;
  }
  const last = points[points.length - 1], first = points[0];
  const unknown=points.some(point=>point.total_minor==null);
  const change = fxSafeSumMinor([last.total_minor,first.total_minor==null ? null : -first.total_minor]);
  summary.replaceChildren("Bugün ", makeElement("strong", "", money(last.total_minor,last)),
    points.length < 2 ? ". Grafik gelecek ay çizilmeye başlar." : change===null ? "; net varlık değişimi sınır dışında." : change ? `; ${monthName(first)} sonundan beri ${money(Math.abs(change))} ${change > 0 ? "arttı" : "azaldı"}.` : `; ${monthName(first)} sonuyla aynı.`);
  // Yeni izlenen hesabın parası o ay birden eklenir; artış sanılmasın.
  const joined = points.slice(1).filter((point) => point.started.length);
  byId("worth-note").textContent = joined.length ? `Sonradan izlenmeye başlayan hesaplar o ay eklenir: ${joined.map((point) => `${point.started.join(", ")} (${monthName(point)})`).join("; ")}.` : "";
  byId("worth-rows").replaceChildren(...points.slice().reverse().map((point) => {
    const row = document.createElement("tr");
    addCell(row, point.date === settings.today ? "Bugün" : monthName(point));
    [point.total_minor, point.total_minor==null ? null : point.cash_minor, point.savings_minor, point.cards_minor].forEach((value) => addCell(row, money(value,point), `align-right ${value < 0 ? "over-text" : ""}`));
    return row;
  }));
  if(unknown) {
    summary.textContent=points.some(point=>point.valuation_range) ? "Bazı dönemlerde değerleme sınır dışında; net varlık artışı hesaplanamıyor." : "Bazı dönemlerde kur eksik; net varlık artışı hesaplanamıyor.";
    box.replaceChildren();
    return;
  }
  if (points.length < 2) box.replaceChildren();
  else drawNetWorth(box, points, summary.textContent);
}

function drawNetWorth(box, points, label) {
  const ns = "http://www.w3.org/2000/svg";
  const width = Math.max(300, Math.min(1200, Math.round(box.clientWidth || 720)));
  worthWidth = width;
  const height = width < 500 ? 190 : 230, left = width < 500 ? 58 : 70, right = 12, top = 10, bottom = 24;
  const plotW = width - left - right, plotH = height - top - bottom;
  const totals = points.map((point) => point.total_minor);
  const { step, floor, ceiling } = worthScale(totals);
  const x = (index) => left + index / (points.length - 1) * plotW;
  const y = (value) => top + (ceiling - value) / (ceiling - floor) * plotH;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Net varlık grafiği. ${label} Rakamlar Aylık tablo bölümünde.`);
  const el = (tag, attrs, text) => {
    const node = document.createElementNS(ns, tag);
    Object.entries(attrs).forEach(([name, value]) => node.setAttribute(name, value));
    if (text !== undefined) node.textContent = text;
    svg.appendChild(node);
    return node;
  };
  for (let value = floor; value <= ceiling + step / 2; value += step) {
    el("line", { x1: left, x2: width - right, y1: y(value), y2: y(value), class: Math.abs(value) < step / 2 ? "chart-axis" : "chart-grid" });
    el("text", { x: left - 8, y: y(value) + 4, "text-anchor": "end", class: "chart-label" }, compactSigned(value));
  }
  const every = Math.ceil(points.length / Math.max(2, Math.floor(plotW / 74)));
  points.forEach((point, index) => {
    if ((points.length - 1 - index) % every) return;
    const [year, month] = point.date.split("-").map(Number);
    el("text", { x: x(index), y: height - 6, "text-anchor": index === points.length - 1 ? "end" : index ? "middle" : "start", class: "chart-label" }, `${MONTH_SHORT[month - 1]} ${String(year).slice(2)}`);
  });
  const line = totals.map((value, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(value).toFixed(1)}`).join("");
  el("path", { d: `${line}L${x(points.length - 1)},${y(0)}L${x(0)},${y(0)}Z`, class: "area-now" });
  el("path", { d: line, class: "line-now" });
  el("circle", { cx: x(points.length - 1), cy: y(totals[totals.length - 1]), r: 4, class: "dot-now" });
  const cross = el("line", { y1: top, y2: top + plotH, class: "crosshair", visibility: "hidden" });
  const dot = el("circle", { r: 4, class: "dot-now", visibility: "hidden" });
  const hit = el("rect", { x: left, y: top, width: plotW, height: plotH, class: "chart-hit" });
  const tip = byId("worth-tooltip");
  hit.addEventListener("pointerleave", () => {
    tip.hidden = true;
    [cross, dot].forEach((node) => node.setAttribute("visibility", "hidden"));
  });
  hit.addEventListener("pointermove", (event) => {
    const bounds = svg.getBoundingClientRect();
    const px = (event.clientX - bounds.left) * width / bounds.width;
    const index = Math.max(0, Math.min(points.length - 1, Math.round((px - left) / plotW * (points.length - 1))));
    const point = points[index];
    cross.setAttribute("x1", x(index));
    cross.setAttribute("x2", x(index));
    dot.setAttribute("cx", x(index));
    dot.setAttribute("cy", y(point.total_minor));
    [cross, dot].forEach((node) => node.setAttribute("visibility", "visible"));
    tip.replaceChildren(makeElement("span", "", index === points.length - 1 ? "Bugün" : `${formatMonth(point.date.slice(0, 7))} sonu`),
      makeElement("strong", "", formatMoneySigned(point.total_minor / 100)),
      ...[["Banka ve nakit", point.cash_minor], ["Birikim ve yatırım", point.savings_minor], ["Kredi kartları", point.cards_minor]]
        .filter(([, value]) => value).map(([name, value]) => makeElement("span", "", `${name}: ${formatMoneySigned(value / 100)}`)));
    tip.hidden = false;
    const panel = box.parentElement.getBoundingClientRect();
    const offset = event.clientX - panel.left;
    tip.style.left = `${offset + 14 + tip.offsetWidth > panel.width ? Math.max(0, offset - tip.offsetWidth - 14) : offset + 14}px`;
    tip.style.top = `${Math.max(0, event.clientY - panel.top - 20)}px`;
  });
  box.replaceChildren(svg);
}

document.getElementById("worth-scope").addEventListener("change", renderNetWorth);
new ResizeObserver((entries) => {
  const width = Math.round(entries[0].contentRect.width);
  if (width && worthData && Math.abs(width - worthWidth) >= 24) renderNetWorth();
}).observe(document.getElementById("worth-chart"));
