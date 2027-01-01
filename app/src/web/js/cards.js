// Kredi kartları sayfası.

// ---- Kartlar ----
// Her kartta grafikten seçilen dönem (kesim tarihi); seçilmemişse açık dönem.
const selectedCardPeriod = new Map();
const shortMonth = new Intl.DateTimeFormat(DATE_LOCALE, { month: "short" });
const asDate = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); };
const periodLabel = (period) => `${formatDate(period.start)} – ${formatDate(period.end)}`;

function cardFigure(label, value, note, extra) {
  const box = makeElement("div", "card-figure");
  box.append(makeElement("div", "stat-label", label), makeElement("div", "stat-value", value), makeElement("div", "stat-note", note));
  if (extra) box.appendChild(extra);
  return box;
}

function statementFigure(account) {
  const card = account.card;
  const amount = card.statement_minor / 100;
  let tag;
  if (!card.statement_minor) tag = ["Borç yok", "status-tag muted-tag"];
  else if (!card.remaining_minor) tag = ["Ödendi", "status-tag ok-tag"];
  else if (card.due_date && (card.overdue_minor || card.due_date < (settings.today || currentDateValue()))) tag = ["Gecikti", "status-tag"];
  else tag = [card.paid_minor > 0 ? "Kısmen ödendi" : "Ödenmedi", "status-tag muted-tag"];
  const parts = [`Kesim ${formatDate(card.statement_date)}`];
  if (card.remaining_minor && card.due_date) parts.push(`son ödeme ${formatDate(card.due_date)}`);
  if (card.overdue_minor) parts.push(`${formatMoney(card.overdue_minor / 100)} önceki ekstreden gecikmiş`);
  if (card.paid_minor && card.remaining_minor) parts.push(`${formatMoney(card.paid_minor / 100)} ödendi`);
  const actions = makeElement("div", "card-figure-actions");
  const owing = card.remaining_minor || cardDebt(account) > 0;
  if (owing) actions.appendChild(actionButton("Borcu ödedim", account.name, () => payCard(account), "btn btn-primary btn-sm"));
  const box = cardFigure("Son ekstre", formatMoney(amount), parts.join(", "), owing ? actions : null);
  box.querySelector(".stat-label").appendChild(makeElement("span", tag[1], tag[0]));
  if (account.interest && !account.private) box.appendChild(makeElement("small", "stat-note", interestNote(account)));
  if (editsAccount(account) && interestPostable(account)) box.appendChild(actionButton("Faizi kaydet", account.name, () => openInterestPost(account)));
  if (account.interest_auto) box.appendChild(makeElement("small", "stat-note", automaticInterestNote(account)));
  if (automaticInterestVisible(account)) box.appendChild(actionButton("Otomatik faiz", account.name, () => openInterestAuto(account)));
  return box;
}

function limitFigure(account) {
  const card = account.card;
  if (card.available_minor === null) {
    const actions = makeElement("div", "card-figure-actions");
    if (editsAccount(account)) actions.appendChild(actionButton("Limit ekle", account.name, () => openSettingsDialog("accounts", account)));
    return cardFigure("Kullanılan", formatMoney(card.used_minor / 100), "Limit girilmemiş", actions);
  }
  const share = account.credit_limit_minor ? Math.min(100, card.used_minor / account.credit_limit_minor * 100) : 100;
  const track = makeElement("div", "bar-track");
  const fill = makeElement("div", `bar-fill${card.available_minor < 0 ? " over" : share >= 80 ? " warn" : ""}`);
  fill.style.width = `${Math.max(0, share)}%`;
  track.appendChild(fill);
  return cardFigure("Kullanılabilir limit", formatMoney(card.available_minor / 100),
    `${formatMoney(account.credit_limit_minor / 100)} limitin ${formatMoney(card.used_minor / 100)} tutarı dolu`, track);
}

// Son altı dönemin harcaması; sütuna tıklayınca yandaki dağılım o döneme geçer.
function periodChart(account, selected) {
  const periods = account.card.periods;
  const max = Math.max(1, ...periods.map((p) => p.spent_minor));
  const chart = makeElement("div", "period-chart");
  periods.forEach((period, index) => {
    const open = index === periods.length - 1;
    const button = makeElement("button", `period-bar${period.end === selected.end ? " selected" : ""}`);
    button.type = "button";
    const label = `${periodLabel(period)}${open ? " (açık dönem)" : ""}: ${formatMoney(period.spent_minor / 100)}`;
    button.title = label;
    const month = shortMonth.format(asDate(period.end));
    button.setAttribute("aria-pressed", String(period.end === selected.end));
    button.dataset.period = period.end;
    const column = makeElement("span", "period-column");
    const value = makeElement("span", "period-value", period.end === selected.end ? wholeMoney.format(period.spent_minor / 100) : "");
    const bar = makeElement("span", "period-fill");
    bar.style.height = `${Math.max(0, period.spent_minor) / max * 100}%`;
    column.append(value, bar);
    button.append(column, " ", makeElement("span", "period-name", month));
    // Okunan ad, sütunda yazanla başlar; sesle komut böylece sütunu bulur.
    button.setAttribute("aria-label", `${button.textContent.trim()}, ${label}`);
    button.addEventListener("click", () => {
      selectedCardPeriod.set(account.id, period.end);
      renderCards();
    });
    chart.appendChild(button);
  });
  return chart;
}

// En büyük beş kalem; birden fazla kalem artıyorsa kalanı tek satırda toplanır.
function topCategories(rows) {
  if (rows.length <= 6) return rows;
  return [...rows.slice(0, 5), [`Diğer ${rows.length - 5} kategori`, rows.slice(5).reduce((sum, [, amount]) => sum + amount, 0)]];
}

// [ad, tutar (TL)] satırlarını en büyüğe göre oranlı çubuklarla listeler.
function splitList(rows) {
  const largest = Math.max(1, ...rows.map(([, amount]) => amount));
  const list = makeElement("ul", "split-list");
  rows.forEach(([name, amount]) => {
    const item = document.createElement("li");
    const track = makeElement("span", "bar-track");
    const fill = makeElement("span", "bar-fill");
    fill.style.width = `${Math.max(0, Math.min(100, amount / largest * 100))}%`;
    track.appendChild(fill);
    item.append(makeElement("span", "", name), track, makeElement("strong", "", formatMoney(amount)));
    list.appendChild(item);
  });
  return list;
}

function periodBreakdown(account, period) {
  const rows = transactions.filter((t) => t.accountId === account.id && (t.type === "expense" || t.type === "transfer")
    && t.date >= period.start && t.date <= period.end);
  const box = makeElement("div", "period-breakdown");
  const open = period.end === account.card.period_end;
  box.appendChild(makeElement("h3", "", `${periodLabel(period)}${open ? ", açık dönem" : ""}`));
  if (!rows.length) {
    box.appendChild(makeElement("p", "card-muted", "Bu dönemde karttan harcama yok."));
    return box;
  }
  const sumBy = (key) => {
    const totals = new Map();
    rows.forEach((t) => totals.set(key(t), (totals.get(key(t)) || 0) + t.amount));
    return [...totals].sort((a, b) => b[1] - a[1]);
  };
  const categoriesUsed = sumBy((t) => (t.type === "transfer" ? "Karttan aktarma" : t.category));
  box.appendChild(splitList(topCategories(categoriesUsed)));
  const people = sumBy((t) => t.member).map(([name, amount]) => `${name} ${formatMoney(amount)}`).join(", ");
  box.appendChild(makeElement("p", "card-muted", `Harcayan: ${people}`));
  return box;
}

const longMonth = new Intl.DateTimeFormat(DATE_LOCALE, { month: "long", year: "numeric" });

// Günü henüz gelmemiş taksitler: alışveriş bazında ve önümüzdeki ayların toplamı.
function installmentPlans(account) {
  const today = settings.today || currentDateValue();
  const coming = transactions.filter((t) => t.accountId === account.id && t.installmentGroup && t.date > today);
  if (!coming.length) return null;
  const box = makeElement("div", "card-plans");
  box.appendChild(makeElement("h3", "", "Süren taksitler"));
  const groups = [...new Set(coming.map((t) => t.installmentGroup))];
  const list = makeElement("ul", "plan-list");
  groups.forEach((group) => {
    const left = coming.filter((t) => t.installmentGroup === group).sort((a, b) => a.date.localeCompare(b.date));
    const rest = left.reduce((sum, t) => sum + t.amount, 0);
    const item = document.createElement("li");
    const name = makeElement("button", "text-action", left[0].title);
    name.type = "button";
    name.addEventListener("click", () => openDialog(left[0]));
    item.append(name, makeElement("span", "card-muted", `${left.length} taksit kaldı, sıradaki ${formatDate(left[0].date)}`),
      makeElement("strong", "", formatMoney(rest)));
    list.appendChild(item);
  });
  box.appendChild(list);
  const months = new Map();
  coming.forEach((t) => months.set(t.date.slice(0, 7), (months.get(t.date.slice(0, 7)) || 0) + t.amount));
  const ahead = [...months].sort().slice(0, 6).map(([month, amount]) => `${longMonth.format(asDate(`${month}-01`))} ${formatMoney(amount)}`);
  box.appendChild(makeElement("p", "card-muted", `Aylara düşen taksit: ${ahead.join(", ")}`));
  return box;
}

function cardPanel(account) {
  const card = account.card;
  const panel = makeElement("section", "card card-account");
  panel.setAttribute("aria-label", account.name);
  const header = makeElement("div", "card-header");
  const title = makeElement("div", "card-account-name");
  title.appendChild(makeElement("h2", "card-title", account.name));
  const owner = settings.members.find((m) => m.id === account.owner_member_id);
  const about = [owner ? owner.name : "Ortak"];
  about.push(account.statement_day ? `hesap kesimi ayın ${account.statement_day}. günü` : "kesim günü girilmemiş, ay sonu alındı");
  if (account.payment_day) about.push(`son ödeme ayın ${account.payment_day}. günü`);
  title.appendChild(makeElement("span", "card-meta", about.join(", ")));
  const actions = makeElement("div", "card-actions");
  actions.appendChild(actionButton("İşlemleri gör", account.name, () => showTransactions({ account: String(account.id), scope: "all" })));
  if (editsAccount(account)) actions.appendChild(actionButton("Kartı düzenle", account.name, () => openSettingsDialog("accounts", account), "btn btn-sm"));
  header.append(title, actions);

  const figures = makeElement("div", "card-figures");
  figures.append(
    cardFigure("Açık dönem harcaması", formatMoney(card.period_spent_minor / 100),
      `Kesim ${formatDate(card.period_end)}${card.period_due_date ? `, son ödeme ${formatDate(card.period_due_date)}` : ""}`),
    statementFigure(account),
    limitFigure(account));

  const chosen = selectedCardPeriod.get(account.id) || card.period_end;
  const period = card.periods.find((p) => p.end === chosen) || card.periods[card.periods.length - 1];
  const detail = makeElement("div", "card-detail");
  const history = makeElement("div", "period-history");
  history.append(makeElement("h3", "", "Dönem harcamaları"), periodChart(account, period));
  detail.append(history, periodBreakdown(account, period));
  panel.append(header, figures, detail);
  const plans = installmentPlans(account);
  if (plans) panel.appendChild(plans);
  return panel;
}

let selectedCardId = null;

function renderCards() {
  const list = byId("card-list");
  const focused = document.activeElement && document.activeElement.closest(".period-bar") ? document.activeElement.closest(".period-bar").dataset.period : null;
  list.replaceChildren();
  const cards = settings.accounts.filter((account) => account.active && account.card && controlsOwner(account.owner_member_id));
  const picker = byId("card-picker");
  const shown = cards.find((account) => account.id === selectedCardId) || cards[0];
  picker.hidden = cards.length < 2;
  const pickerFocused = picker.contains(document.activeElement);
  picker.replaceChildren(...cards.map((account) => {
    const selected = account === shown;
    const button = makeElement("button", `btn${selected ? " active" : ""}`, account.name);
    button.type = "button";
    button.setAttribute("aria-pressed", String(selected));
    button.addEventListener("click", () => {
      selectedCardId = account.id;
      renderCards();
    });
    return button;
  }));
  if (pickerFocused) picker.querySelector('[aria-pressed="true"]')?.focus();
  byId("card-totals").hidden = !cards.length;
  if (!cards.length) {
    const empty = makeElement("section", "card card-empty", "Henüz kredi kartı yok. ");
    empty.appendChild(actionButton("Kart ekle", "Kart ekle", () => openSettingsDialog("accounts", null, { kind: "kredi_karti" })));
    list.appendChild(empty);
    return;
  }
  const total = (read) => cards.reduce((sum, account) => sum + read(account), 0) / 100;
  const tracked = cards.filter((account) => account.track_balance);
  byId("cards-debt").textContent = tracked.length ? formatMoney(total((a) => (a.track_balance ? Math.max(0, -a.balance_minor) : 0))) : "—";
  byId("cards-debt-note").textContent = tracked.length === cards.length ? `${cards.length} kart` : `Bakiyesi izlenen ${tracked.length} kart`;
  byId("cards-statement").textContent = formatMoney(total((a) => a.card.remaining_minor));
  const next = cards.filter((a) => a.card.remaining_minor > 0 && a.card.due_date).map((a) => a.card.due_date).sort()[0];
  byId("cards-statement-note").textContent = next ? `En yakın son ödeme ${formatDate(next)}`
    : cards.some((a) => a.card.remaining_minor > 0) ? "Son ödeme günü girilmemiş" : "Ödenmemiş ekstre yok";
  byId("cards-period").textContent = formatMoney(total((a) => a.card.period_spent_minor));
  const limited = cards.filter((account) => account.card.available_minor !== null);
  byId("cards-available").textContent = limited.length ? formatMoney(total((a) => (a.card.available_minor === null ? 0 : a.card.available_minor))) : "—";
  byId("cards-available-note").textContent = limited.length === cards.length ? "Bütün kartlar" : limited.length ? `Limiti girilen ${limited.length} kart` : "Limit girilmemiş";
  list.appendChild(cardPanel(shown));
  if (focused) {
    const again = [...list.querySelectorAll(".period-bar")].find((b) => b.dataset.period === focused);
    if (again) again.focus();
  }
}
