// Genel Bakış: vadesi gelenler, tekrar eden işlemler, bakiyeler.

// Genel Bakış: gecikmiş ve önümüzdeki 7 gün içinde vadesi gelen tekrar eden işlemler.
// Ayın belirli gününe (ay sonuna sıkıştırarak) denk gelen tarih.

// Ödenmemiş son ekstre, son ödeme günü 7 gün içindeyse ya da geçtiyse hatırlatılır.
// Karta her ay ödeme yapan etkin bir tekrar eden kural varsa hatırlatma o kurala bırakılır.
const owesOnCard = (account) => account.kind === "kredi_karti" && Boolean(account.track_balance) && account.balance_minor < 0;

function cardPaymentsDue(today) {
  const covered = new Set((settings.recurring || [])
    .filter((rule) => rule.active && rule.transaction_type === "transfer" && rule.frequency === "monthly" && rule.target_account_id)
    .map((rule) => rule.target_account_id));
  const limit = addDays(today, 7);
  return settings.accounts
    .filter((account) => (account.active || owesOnCard(account)) && account.card && !covered.has(account.id) && controlsOwner(account.owner_member_id))
    .filter((account) => account.card.remaining_minor > 0 && account.card.due_date && account.card.due_date <= limit)
    .map((card) => ({ card, dueDate: card.card.due_date, debt: card.card.remaining_minor / 100 }));
}

// Kart borcu ödemesi bankadan karta aktarmadır: harcama toplamı değişmez, bankadaki para ve kart borcu azalır.
let payingCard = null;
const cardDebt = (card) => (card.track_balance ? Math.max(0, -card.balance_minor) : card.card.remaining_minor) / 100;

function payCard(card, suggestedAmount = null) {
  if (!card.track_balance) {
    showToast("Kart borcu izlenmiyor; önce bakiyesini tanımlayın veya hesap transferi kullanın.");
    return;
  }
  const sources = settings.accounts.filter((a) => a.active && !fxForeignAccount(a) && a.kind !== "kredi_karti" && !a.saving_category_id && mayRecordFrom(a.id, "transfer")
    && (a.owner_member_id === card.owner_member_id || (!a.owner_member_id && canManage())));
  if (!sources.length) {
    showToast("Önce Aile ve Hesaplar'dan ödemenin çıkacağı banka hesabını ekleyin.");
    return;
  }
  payingCard = card;
  // En son hangi hesaptan ödendiyse o; ilk ödemede kart sahibinin hesabı.
  const last = transactions.filter((t) => t.type === "transfer" && t.targetAccountId === card.id).sort((a, b) => b.date.localeCompare(a.date))[0];
  const source = sources.find((a) => a.track_balance && a.owner_member_id && a.id === last?.accountId)
    || sources.find((a) => a.track_balance && a.owner_member_id && a.owner_member_id === card.owner_member_id);
  byId("pay-card-source").replaceChildren(new Option("Ödeme kaynağı seçin", ""), ...sources.map((a) =>
    new Option((a.owner_member_id ? a.name : a.name + " (ortak hesap)") + (a.track_balance ? "" : " (" + inLanguage("Bakiyesi izlenmiyor") + ")"), String(a.id))));
  byId("pay-card-source").value = source ? String(source.id) : "";
  const statement = card.card.remaining_minor / 100;
  const debt = cardDebt(card);
  byId("pay-card-title").textContent = `${card.name}: borcu ödedim`;
  byId("pay-card-amount").value = formatSigned(suggestedAmount ?? (statement || debt));
  byId("pay-card-date").value = currentDateValue();
  byId("pay-card-debt").textContent = statement && debt > statement ? `Son ekstreden kalan ${formatMoney(statement)}. Yeni harcamalarla toplam borç ${formatMoney(debt)}.` : `Kalan borç ${formatMoney(statement || debt)}.`;
  byId("pay-card-error").hidden = true;
  openDialogBox("pay-card-dialog");
}

async function submitCardPayment(event) {
  event.preventDefault();
  const amount = toMinor(byId("pay-card-amount").value);
  showProblem("pay-card-error", amount > 0 ? "" : "Ödediğiniz tutarı yazın.");
  if (!(amount > 0)) return;
  const source = settings.accounts.find((a) => a.id === Number(byId("pay-card-source").value));
  if (!source || !source.active || source.kind === "kredi_karti" || source.saving_category_id || !mayRecordFrom(source.id, "transfer") || (source.owner_member_id && source.owner_member_id !== payingCard.owner_member_id)) {
    showProblem("pay-card-error", "Kart sahibinin hesabını veya yetkili ortak hesabı seçin. Başka üyenin ödemesini hesap transferi olarak kaydedin.");
    return;
  }
  if (!source.track_balance) {
    showProblem("pay-card-error", "Kaynak hesabın bakiyesi izlenmiyor; önce bakiyeyi tanımlayın.");
    return;
  }
  // Yalnız bugünkü görünen tutarları önceden denetle. Geçmiş/gelecek tarihte ve eşzamanlı
  // değişikliklerde sunucu gerçek tarihli defteri yeniden okur; işlem orada atomik doğrulanır.
  const day = byId("pay-card-date").value;
  if (day === settings.today && amount > Math.max(0, -payingCard.balance_minor)) {
    showProblem("pay-card-error", "Ödeme kalan kart borcunu aşamaz; fazla kredi yüklemek için hesap transferi kullanın.");
    return;
  }
  if (day === settings.today && amount > source.balance_minor) {
    showProblem("pay-card-error", "Kaynak hesabın bakiyesi bu aktarım için yetersiz.");
    return;
  }
  const payer = settings.members.find((m) => m.active && m.id === payingCard.owner_member_id) || settings.members.find((m) => m.id === viewerId()) || settings.members.find((m) => m.active);
  const submit = byId("pay-card-form").querySelector('button[type="submit"]');
  if (submit.disabled) return;
  const release = holdButtons(submit);
  try {
    await sessionRequest("POST", "api/transactions", { title: `${payingCard.name} borç ödemesi`, transaction_type: "transfer", amount_minor: amount,
      card_payment: true, transaction_date: byId("pay-card-date").value, member_id: payer.id, account_id: Number(byId("pay-card-source").value), target_account_id: payingCard.id });
    delete byId("pay-card-dialog").dataset.dirty;
    byId("pay-card-dialog").close();
    showToast(`${payingCard.name}: ${formatMoney(amount / 100)} ödendi. Harcama toplamı değişmedi.`);
    await refreshAfterSettingsChange();
  } catch (problem) {
    showProblem("pay-card-error", sentence(problem.message));
  } finally {
    release();
  }
}
document.getElementById("pay-card-form").addEventListener("submit", submitCardPayment);
document.getElementById("pay-card-close").addEventListener("click", () => byId("pay-card-dialog").close());
document.getElementById("pay-card-cancel").addEventListener("click", () => byId("pay-card-dialog").close());

// Fatura her ay değişebilir: bu seferki tutar kaydetmeden önce düzeltilir, kuralın tutarı değişmez.
// Kaydetmeden yenilenen listede düzeltilen tutar kaybolmasın: kural ve ödeme gününe göre tutulur.
const typedDue = new Map();

function dueControls(rule) {
  const input = makeElement("input", "form-control due-amount");
  input.inputMode = "decimal";
  input.autocomplete = "off";
  const key = `${rule.id} ${rule.next_date}`;
  input.value = typedDue.get(key) ?? formatSigned(dueAmount(rule) / 100);
  input.addEventListener("input", () => typedDue.set(key, input.value));
  input.setAttribute("aria-label", `${rule.title}, bu seferki tutar (${curName()})`);
  return { input, buttons: [actionButton("Kaydet", `${rule.title} işlemini kaydet`, () => postRecurring(rule, false, input), "btn btn-primary btn-sm"),
    actionButton("Atla", `${rule.title} işlemini bu sefer atla`, () => postRecurring(rule, true), "btn btn-sm")] };
}

function renderDue() {
  const list = byId("due-list");
  list.replaceChildren();
  const today = settings.today || currentDateValue();
  const limit = addDays(today, 7);
  const due = (settings.recurring || []).filter((rule) => rule.active && rule.next_date <= limit && controlsAccount(rule.account_id));
  const cards = cardPaymentsDue(today);
  byId("due-empty").hidden = due.length + cards.length > 0;
  byId("due-count").textContent = due.length + cards.length ? `${due.length + cards.length} kayıt` : "";
  cards.forEach((item) => {
    const row = makeElement("div", "due-row card-due");
    const info = document.createElement("div");
    const title = makeElement("strong", "", `${item.card.name} ödemesi`);
    if (item.dueDate < today || item.card.card.overdue_minor) title.appendChild(makeElement("span", "status-tag", "Gecikti"));
    info.appendChild(title);
    info.appendChild(makeElement("small", "", `${formatDate(item.card.card.statement_date)} ekstresi, son ödeme ${formatDate(item.dueDate)}${item.card.card.overdue_minor ? `; ${formatMoney(item.card.card.overdue_minor / 100)} önceki ekstreden gecikmiş` : ""}`));
    const amount = makeElement("strong", "", formatMoney(item.debt));
    const actions = makeElement("div", "due-actions");
    actions.appendChild(actionButton("Borcu ödedim", item.card.name, () => payCard(item.card), "btn btn-primary btn-sm"));
    row.append(info, amount, actions);
    list.appendChild(row);
  });
  due.forEach((rule) => {
    const row = makeElement("div", "due-row");
    const info = document.createElement("div");
    const title = makeElement("strong", "", rule.title);
    if (rule.next_date < today) title.appendChild(makeElement("span", "status-tag", "Gecikti"));
    info.appendChild(title);
    const { what } = recurringDescription(rule);
    info.appendChild(makeElement("small", "", `${formatDate(rule.next_date)}, ${what}`));
    let amount = makeElement("strong", rule.transaction_type === "income" ? "amount-in" : "", formatMoney(rule.amount_minor / 100));
    const actions = makeElement("div", "due-actions");
    if (canChangeRecord(rule.member_id, rule.account_id)) {
      const controls = dueControls(rule);
      amount = controls.input;
      actions.append(...controls.buttons);
    }
    row.append(info, amount, actions);
    list.appendChild(row);
  });
}

function renderRecurring() {
  const body = byId("recurring-rows");
  body.replaceChildren();
  // Genel Bakış'ı görmeyen üye vadesi gelen kendi tekrarını bu tablodan onaylar.
  const confirmHere = !sees("budget");
  const limit = addDays(settings.today || currentDateValue(), 7);
  byId("recurring-meta").textContent = confirmHere ? "Vadesi gelince buradan onaylarsınız" : "Vadesi gelince Genel Bakış'tan onaylarsınız";
  const rules = settings.recurring || [];
  if (!rules.length) {
    const row = document.createElement("tr");
    addCell(row, "Henüz tekrar eden işlem yok. İşlem eklerken \"Tekrarla\" seçebilirsiniz.", "empty-transactions").colSpan = 6;
    body.appendChild(row);
  }
  rules.forEach((rule) => {
    const row = document.createElement("tr");
    if (!rule.active) row.classList.add("inactive-row");
    const nameCell = addCell(row, rule.title, "plan-category");
    if (!rule.active) nameCell.appendChild(makeElement("span", "status-tag", "Pasif"));
    const { what, when } = recurringDescription(rule);
    nameCell.appendChild(makeElement("span", "budget-group phone-only", `${when}, ${what}`));
    addCell(row, `${TYPE_LABELS[rule.transaction_type]}, ${what}`);
    addCell(row, when);
    addCell(row, rule.active ? formatDate(rule.next_date) : "—");
    addCell(row, formatMoney(rule.amount_minor / 100), "align-right");
    const actions = document.createElement("td");
    if (confirmHere && rule.active && rule.next_date <= limit && canChangeRecord(rule.member_id, rule.account_id)) {
      actions.append(actionButton("Kaydet", `${rule.title} işlemini kaydet`, () => postRecurring(rule, false), "btn btn-primary btn-sm"),
        actionButton("Atla", `${rule.title} işlemini bu sefer atla`, () => postRecurring(rule, true), "btn btn-sm"));
    }
    if (canChangeRecord(rule.member_id, rule.account_id)) actions.appendChild(actionButton("Düzenle", `${rule.title} tekrarını düzenle`, () => openSettingsDialog("recurring", rule)));
    row.appendChild(actions);
    body.appendChild(row);
  });
}

async function postRecurring(rule, skip, input) {
  const amount = input ? parseAmount(input.value) : dueAmount(rule) / 100;
  if (!skip && !(amount > 0)) {
    showToast("Tutarı 1.234,56 biçiminde, sıfırdan büyük girin.");
    input.focus();
    return;
  }
  try {
    const response = await fetch(`api/recurring/${rule.id}/${skip ? "skip" : "post"}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ occurrence: rule.next_date, version: rule.version, ...(!skip && { amount_minor: Math.round(amount * 100) }) })
    });
    const result = await response.json().catch(() => ({}));
    if (response.status === 409) await refreshAfterSettingsChange();
    if (!response.ok) throw new Error(result.error || "İşlem yapılamadı.");
    await refreshAfterSettingsChange();
    const next = result.active ? `Sonraki: ${formatDate(result.next_date)}.` : "Bitiş tarihine ulaşıldı.";
    showToast(skip ? `${rule.title} bu sefer atlandı. ${next}` : `${rule.title} kaydedildi. ${next}`);
  } catch (error) {
    showToast(`İşlem yapılamadı: ${error.message}`);
  }
}

function renderBalances() {
  const list = byId("balance-list");
  list.replaceChildren();
  // Kullanımdan kalkan kartın kalan borcu ödenene kadar toplamda durur.
  const tracked = settings.accounts.filter((account) => (account.active || owesOnCard(account)) && account.track_balance);
  byId("balance-empty").hidden = tracked.length > 0;
  byId("balance-total-row").hidden = tracked.length === 0;
  tracked.forEach((account) => {
    const row = makeElement("div", "balance-row");
    const label = makeElement("span", "", account.name);
    label.appendChild(makeElement("small", "balance-kind", ACCOUNT_KIND_LABELS[account.kind] || account.kind));
    const balance = balanceText(account);
    row.append(label, makeElement("strong", balance.className, balance.text));
    list.appendChild(row);
  });
  const total = fxSafeSumMinor(tracked.map(a=>a.balance_minor));
  byId("balance-total").textContent = total===null || tracked.some(a=>a.valuation_missing) ? fxUnavailableLabel(tracked,false,total===null) : fxMinorMoney(total);
  byId("balance-date").textContent = settings.today ? `${formatDate(settings.today)} itibarıyla` : "";
}
