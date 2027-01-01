// Ödeme Takvimi: faturalar, kart ödemeleri, taksitler ve beklenen gelir tek ayda.

const isoDay = (month, day) => `${month}-${String(Math.min(day, daysIn(month))).padStart(2, "0")}`;

// Kuralın bir sonraki tarihi; sunucudaki shift_date ile aynıdır (ayın 31'i kısa ayda son güne kayar).
function nextOccurrence(date, frequency, anchorDay) {
  if (frequency === "weekly") return addDays(date, 7);
  return isoDay(monthShift(date.slice(0, 7), frequency === "monthly" ? 1 : 12), anchorDay);
}

// Kuralın sıradaki tarihinden `until` gününe kadarki tekrarları.
function occurrences(rule, until) {
  const dates = [];
  for (let date = rule.next_date; rule.active && date <= until && !(rule.end_date && date > rule.end_date); date = nextOccurrence(date, rule.frequency, rule.anchor_day)) dates.push(date);
  return dates;
}

// Son ödeme günü seçilen aya düşen ekstreler: { due, cut, from }. Kural sunucudaki due_after ile aynıdır:
// kesimden sonraki ilk ödeme günü. Kısa aylarda bir aya iki ekstre düşebilir ya da hiç düşmeyebilir.
function statementsDueIn(account, month) {
  if (!account.payment_day) return [];
  const cutIn = (name) => isoDay(name, account.statement_day || 31);
  return [monthShift(month, -1), month].map((cutMonth) => {
    const cut = cutIn(cutMonth);
    const same = isoDay(cutMonth, account.payment_day);
    const due = same > cut ? same : isoDay(monthShift(cutMonth, 1), account.payment_day);
    return { due, cut, from: cutIn(monthShift(cutMonth, -1)) };
  }).filter((statement) => statement.due.slice(0, 7) === month);
}

// Karttan harcama ayrıca ödeme sayılmaz; parası kart ödemesiyle çıkar.
const entryKind = (type, accountId) => (type === "income" ? "income" : type === "transfer" ? "move"
  : settings.accounts.find((a) => a.id === accountId)?.kind === "kredi_karti" ? "oncard" : "payment");

// Önceki ekstrelerden kalan gecikmiş borç, yeni ekstrenin ödeme gününe taşınmaz.
function cardStatementParts(account, today) {
  const card = account.card;
  const remaining = Math.max(0, card.remaining_minor);
  const overdue = Math.min(remaining, Math.max(0, card.overdue_minor || 0));
  const planned = transactions.filter((t) => t.type === "transfer" && t.targetAccountId === account.id && t.date > today && t.date <= card.due_date);
  const plannedMinor = planned.reduce((sum, t) => sum + Math.round(t.amount * 100), 0);
  // Planlanan ödeme önce eski borca ayrılır; aynı tutar yeni ekstreden de düşülmez.
  const current = Math.max(0, remaining - overdue - Math.max(0, plannedMinor - overdue));
  return { overdue, current, planned };
}

function cardOverdueEntry(account, month, today) {
  const due = account.card.overdue_due_date;
  if (!due || (due.slice(0, 7) !== month && !(month === today.slice(0, 7) && due < today))) return null;
  const { overdue, planned } = cardStatementParts(account, today);
  if (!overdue) return null;
  // Gelecek tarihli ödeme bu ay listede zaten varsa, kalan toplamda iki kere sayılmaz.
  // Gecikme bilgisi, planlı ödeme tümünü karşılasa bile satırda görünür.
  const plannedHere = Math.min(overdue, planned.filter((t) => t.date.slice(0, 7) === month).reduce((sum, t) => sum + Math.round(t.amount * 100), 0));
  const left = overdue - plannedHere;
  const note = "Önceki ekstrelerden gecikmiş" + (plannedHere ? "; " + formatMoney(overdue / 100) + " borcun " + formatMoney(plannedHere / 100) + " tutarı planlı ödeme" : "");
  return { date: due, title: account.name + " ödemesi", kind: "payment", account, amount: left / 100, state: "late", note, payable: left > 0 };
}

function cardPaymentEntry(account, statement, today) {
  if (statement.cut < account.card.statement_date) return null;
  const base = { date: statement.due, title: `${account.name} ödemesi`, kind: "payment", account };
  if (statement.cut === account.card.statement_date) {
    // Önceki gecikme ayrı satırdır; ileri tarihli ödeme de kendi satırıyla durur.
    const { current } = cardStatementParts(account, today);
    if (!current) return null;
    return { ...base, amount: current / 100, state: statement.due < today ? "late" : "wait", note: formatDate(statement.cut) + " ekstresi", payable: true };
  }
  // Henüz kesilmemiş ekstre: o döneme şimdiden yazılı harcama ve taksitler ile karttan tekrar eden ödemeler.
  const credit = (until) => spentUntil(account, until) + cardAdvance(account, today);
  const from = statement.from > account.card.statement_date ? Math.max(0, credit(statement.from)) : 0;
  const amount = Math.max(0, credit(statement.cut)) - from;
  return amount > 0 ? { ...base, amount: amount / 100, state: "estimate", note: `${formatDate(statement.cut)} kesimine kadar şimdiden belli olan` } : null;
}

// Son kesimden `until` gününe kadar karta yazılı ve tekrar edecek harcama (kuruş).
function spentUntil(account, until) {
  const inside = (date) => date > account.card.statement_date && date <= until;
  const written = transactions.filter((t) => t.accountId === account.id && t.type !== "income" && inside(t.date)).reduce((sum, t) => sum + Math.round(t.amount * 100), 0);
  return (settings.recurring || []).filter((rule) => rule.account_id === account.id && rule.transaction_type !== "income")
    .reduce((sum, rule) => sum + occurrences(rule, until).filter(inside).length * rule.amount_minor, written);
}

// Kesimden önce yapılan ödeme, son ekstreden artan kısmıyla sıradaki ekstreyi azaltır (kuruş, eksi). Sunucu ekstreyi
// kesim günündeki borçtan hesaplar: bugünkü borç, son ekstrenin kalanı ve bu dönemin harcamasından azsa fark ödenmiştir.
function cardAdvance(account, today) {
  if (!account.track_balance) return 0;
  const { card } = account;
  const remaining = Math.max(0, card.remaining_minor);
  const spent = transactions.filter((t) => t.accountId === account.id && t.type !== "income" && t.date > card.statement_date && t.date <= today)
    .reduce((sum, t) => sum + Math.round(t.amount * 100), 0);
  const planned = transactions.filter((t) => t.type === "transfer" && t.targetAccountId === account.id && t.date > today && card.period_end && t.date <= card.period_end)
    .reduce((sum, t) => sum + Math.round(t.amount * 100), 0);
  return Math.min(0, -account.balance_minor - remaining - spent) - Math.max(0, planned - remaining);
}

function calendarEntries(month) {
  const today = settings.today || currentDateValue();
  const end = isoDay(month, 31);
  const entries = [];
  const accountName = (id) => settings.accounts.find((a) => a.id === id)?.name || "";
  (settings.recurring || []).filter((rule) => controlsAccount(rule.account_id)).forEach((rule) => occurrences(rule, end).forEach((date, index) => {
    // Önceki aydan kalan, onaylanmamış ödeme içinde bulunulan ayda da görünür.
    if (date.slice(0, 7) !== month && !(month === today.slice(0, 7) && date < today)) return;
    const kind = rule.transaction_type === "transfer" && cardIds().has(rule.target_account_id) ? "payment" : entryKind(rule.transaction_type, rule.account_id);
    entries.push({ date, title: rule.title, kind, amount: dueAmount({ ...rule, next_date: date }) / 100, state: date < today ? "late" : "wait",
      note: recurringDescription(rule).what, rule: index ? null : rule, salary: regularIncome.has(rule.category_id) && rule.member_id });
  }));
  transactions.filter((t) => !t.private && t.date.slice(0, 7) === month && t.amount > 0 && (controlsAccount(t.accountId) || controlsAccount(t.targetAccountId))).forEach((t) => {
    const cardPayment = t.type === "transfer" && cardIds().has(t.targetAccountId);
    if (!(t.date > today || t.recurringId || t.installmentGroup || cardPayment)) return;
    entries.push({ date: t.date, title: t.title, kind: cardPayment ? "payment" : entryKind(t.type, t.accountId), amount: t.amount, state: t.date > today ? "planned" : "done", transaction: t,
      note: t.installmentGroup ? `${t.installmentNo}/${t.installmentCount} taksit, ${accountName(t.accountId)}` : t.type === "transfer" ? `${accountName(t.accountId)} → ${accountName(t.targetAccountId)}` : `${t.category}, ${accountName(t.accountId)}` });
  });
  // Her ay kendiliğinden ödenen kart, tekrar eden kuralıyla listededir.
  const covered = new Set((settings.recurring || []).filter((rule) => rule.active && rule.transaction_type === "transfer" && rule.frequency === "monthly").map((rule) => rule.target_account_id));
  settings.accounts.filter((a) => a.card && !covered.has(a.id) && (a.active || owesOnCard(a)) && controlsOwner(a.owner_member_id)).forEach((account) => {
    const found = statementsDueIn(account, month).map((statement) => cardPaymentEntry(account, statement, today)).filter(Boolean);
    entries.push(...found);
    const overdue = cardOverdueEntry(account, month, today);
    if (overdue) entries.push(overdue);
    // Son ödeme günü önceki ayda kalmış, ödenmemiş ekstre.
    if (!found.some((entry) => entry.payable) && month === today.slice(0, 7) && account.card.remaining_minor && account.card.due_date && account.card.due_date.slice(0, 7) < month) {
      const late = statementsDueIn(account, account.card.due_date.slice(0, 7)).find((statement) => statement.cut === account.card.statement_date);
      const entry = late && cardPaymentEntry(account, late, today);
      if (entry) entries.push(entry);
    }
  });
  return entries.sort((a, b) => a.date.localeCompare(b.date) || a.title.localeCompare(b.title, "tr"));
}
const cardIds = () => new Set(settings.accounts.filter((a) => a.kind === "kredi_karti").map((a) => a.id));

// Bu ayki ya da gelecek aydaki maaş girilmediyse beklenen tutar; ötekiler listedeki gelirlerdir.
function calendarIncome(month, entries) {
  if (month < (settings.today || currentDateValue()).slice(0, 7)) return 0;
  const waiting = members.filter((m) => controlsOwner(m.id)).map((m) => [m.id, expectedIncomeFor(m, month)])
    .filter(([id, amount]) => amount > 0 && !transactions.some((t) => t.type === "income" && t.memberId === id && isRegular(t) && t.date.slice(0, 7) === month));
  const salaried = new Set(waiting.map(([id]) => id));
  return waiting.reduce((sum, [, amount]) => sum + amount, 0)
    + entries.filter((e) => e.kind === "income" && e.state !== "done" && !salaried.has(e.salary)).reduce((sum, e) => sum + e.amount, 0);
}

function calendarTotals(entries) {
  const sum = (test) => entries.filter(test).reduce((total, entry) => total + entry.amount, 0);
  return { paid: sum((e) => e.kind === "payment" && e.state === "done"), left: sum((e) => e.kind === "payment" && e.state !== "done"),
    estimated: entries.some((e) => e.kind === "payment" && e.state === "estimate") };
}

const STATE_TAGS = { done: ["Girildi", "ok-tag"], late: ["Gecikti", ""], wait: ["Bekliyor", "muted-tag"], planned: ["Günü gelince", "muted-tag"], estimate: ["Tahmini", "muted-tag"] };

function calendarGrid(month, entries, today) {
  const body = byId("calendar-days");
  const first = (new Date(`${month}-01T00:00:00Z`).getUTCDay() + 6) % 7;  // hafta pazartesi başlar
  const cells = [...Array(first).fill(null), ...Array.from({ length: daysIn(month) }, (_, index) => isoDay(month, index + 1))];
  while (cells.length % 7) cells.push(null);
  body.replaceChildren(...Array.from({ length: cells.length / 7 }, (_, week) => {
    const row = document.createElement("tr");
    cells.slice(week * 7, week * 7 + 7).forEach((date) => {
      const cell = document.createElement("td");
      if (date) {
        if (date === today) cell.className = "today";
        cell.appendChild(makeElement("span", "calendar-day", String(Number(date.slice(8)))));
        const items = entries.filter((entry) => entry.date === date);
        const shown = items.length > 3 ? items.slice(0, 2) : items;
        shown.forEach((entry) => {
          const line = makeElement("span", `calendar-item ${entry.state} ${entry.kind}`);
          line.append(makeElement("span", "", entry.title), makeElement("strong", "", `${entry.kind === "income" ? "+" : ""}${wholeMoney.format(entry.amount)}`));
          line.title = `${entry.title}, ${formatMoney(entry.amount)}, ${STATE_TAGS[entry.state][0].toLocaleLowerCase("tr-TR")}`;
          cell.appendChild(line);
        });
        if (items.length > shown.length) cell.appendChild(makeElement("span", "calendar-more", `${items.length - shown.length} kayıt daha`));
      }
      row.appendChild(cell);
    });
    return row;
  }));
}

function renderCalendar() {
  const today = settings.today || currentDateValue();
  const month = selectedMonth;
  const entries = calendarEntries(month);
  const totals = calendarTotals(entries);
  const current = month === today.slice(0, 7);
  byId("calendar-left").textContent = formatMoney(totals.left);
  byId("calendar-left-note").textContent = totals.estimated ? "Kesilmemiş kart ekstresi tahminidir" : "Fatura, kira ve kart ödemeleri";
  byId("calendar-paid").textContent = formatMoney(totals.paid);
  byId("calendar-income").textContent = formatMoney(calendarIncome(month, entries));
  const cash = settings.accounts.filter((a) => a.active && ["banka", "nakit", "ortak"].includes(a.kind) && !a.saving_category_id && a.track_balance && !a.private && controlsOwner(a.owner_member_id));
  const availableMinor=fxSafeSumMinor(cash.map(a=>a.balance_minor));
  const available=availableMinor===null ? null : availableMinor/100;
  byId("calendar-cash").closest(".stat").hidden = !current || !cash.length;
  const missing=cash.some(a=>a.valuation_missing), foreign=cash.some(fxForeignAccount);
  byId("calendar-cash").textContent = missing || availableMinor===null ? fxUnavailableLabel(cash,false,availableMinor===null) : fxMinorMoney(availableMinor);
  byId("calendar-cash-note").textContent = availableMinor===null || cash.some(a=>a.valuation_problem==="out_of_range") ? "Değerleme sınır dışında; toplam bilinmiyor" : missing ? "Eksik kur nedeniyle toplam bilinmiyor" : foreign
    ? "Döviz dahil rapor karşılığı; ödeme öncesi kur kontrolü gerekir"
    : available < totals.left ? `Kalan ödemelere ${formatMoney(totals.left - available)} yetmiyor` : "Kalan ödemelere yetiyor";
  const undated = settings.accounts.filter((a) => a.active && a.card && !a.payment_day && controlsOwner(a.owner_member_id)).map((a) => a.name);
  byId("calendar-undated").hidden = !undated.length;
  byId("calendar-undated").textContent = `${undated.join(", ")}: son ödeme günü girilmediği için takvimde yok. Aile ve Hesaplar'dan ekleyin.`;
  calendarGrid(month, entries, today);
  byId("calendar-grid").hidden = !entries.length;
  const soon = addDays(today, 7);
  const rows = entries.map((entry) => {
    const row = document.createElement("tr");
    const [day, name] = [addCell(row, formatDate(entry.date)), addCell(row, "", "calendar-name")];
    if (entry.date === today) day.appendChild(makeElement("small", "price-meta", "Bugün"));
    const editable = entry.transaction && canChangeRecord(entry.transaction.memberId, entry.transaction.accountId, entry.transaction.type);
    const title = makeElement(editable ? "button" : "strong", editable ? "text-action" : "", entry.title);
    if (editable) {
      title.type = "button";
      title.addEventListener("click", () => openDialog(entry.transaction));
    }
    const [label, tone] = STATE_TAGS[entry.state];
    name.append(title, makeElement("span", `status-tag ${tone}`, label), makeElement("small", "price-meta", entry.kind === "oncard" ? `${entry.note}; kart ekstresiyle ödenir` : entry.note));
    const amount = addCell(row, "", `align-right ${entry.kind === "income" ? "amount-in" : entry.kind === "payment" ? "" : "amount-transfer"}`);
    const actions = document.createElement("td");
    if (entry.rule && entry.date <= soon && canChangeRecord(entry.rule.member_id, entry.rule.account_id)) {
      const controls = dueControls(entry.rule);
      amount.appendChild(controls.input);
      actions.append(...controls.buttons);
    } else {
      amount.textContent = formatMoney(entry.amount);
      if (entry.payable) actions.appendChild(actionButton("Borcu ödedim", entry.account.name, () => payCard(entry.account, entry.amount), "btn btn-primary btn-sm"));
    }
    row.appendChild(actions);
    return row;
  });
  if (!rows.length) {
    const row = document.createElement("tr");
    addCell(row, `${formatMonth(month)} için bekleyen ödeme yok. Fatura ve kira gibi ödemeleri İşlem ekle'de "Tekrarla" seçerek girerseniz burada görünür.`, "muted-cell").colSpan = 4;
    rows.push(row);
  }
  byId("calendar-rows").replaceChildren(...rows);
}
