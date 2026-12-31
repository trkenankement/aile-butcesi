// Aile ve Hesaplar listesi.

const roleOf = (id) => (settings.roles || []).find((role) => role.id === id);
// Eklenen üyenin ve onaylanan katılma isteğinin rolü: "Üye" (sunucudakiyle aynı).
const DEFAULT_ROLE_ID = 2;

function roleSummary(role) {
  if (!role) return "";
  if (role.is_admin) return "Bütün kayıtları görür; kullanıcıları, rolleri ve yedekleri yönetir.";
  if (role.manage_settings) return "Aile bilgilerinin hepsini görür; ayarları ve ortak parayı yönetir.";
  const areas = [[role.see_budget, "bütçe ve gelirler"], [role.see_kasa, "aile kasası"], [role.see_investments, "aile yatırımları"]]
    .filter(([allowed]) => allowed).map(([, label]) => label);
  return areas.length ? `Kendi kayıtlarına ek olarak ${areas.join(", ")} açık; aile ayarlarını değiştiremez.` : "Yalnız kendi kayıtlarını görür.";
}

// Yönetici rolü yalnız bir yönetici tarafından verilebildiği yerde listelenir.
function fillRoleSelect(select, value, withAdmin = false) {
  select.replaceChildren(...(settings.roles || []).filter((role) => withAdmin || !role.is_admin)
    .map((role) => new Option(role.name, String(role.id))));
  select.value = String(value);
}

function renderRoles() {
  byId("role-rows").replaceChildren(...(settings.roles || []).map((role) => {
    const item = document.createElement("li");
    const who = makeElement("div", "kasa-who");
    const holders = settings.members.filter((m) => m.active && m.role_id === role.id).map((m) => m.name);
    who.append(makeElement("span", "", role.name), makeElement("small", "card-muted", `${roleSummary(role)} ${holders.length ? `Üyeler: ${holders.join(", ")}.` : "Bu rolde üye yok."}`));
    item.append(who);
    if (!role.is_admin) item.append(actionButton("Düzenle", `${role.name} rolünü düzenle`, () => openSettingsDialog("roles", role)));
    return item;
  }));
}

function renderMembers() {
  const list = byId("member-list");
  list.replaceChildren();
  if (!members.length) {
    list.appendChild(makeElement("p", "body-copy", "Henüz üye yok. \"Üye ekle\" ile aile üyelerini ve düzenli aylık gelirlerini tanımlayın."));
  }
  members.forEach((member, index) => {
    const card = makeElement("article", `member-card${member.active ? "" : " inactive-row"}`);
    const heading = makeElement("div", "member-heading");
    heading.appendChild(makeElement("span", `member-avatar${index % 2 ? " alt" : ""}`, member.name.slice(0, 1).toLocaleUpperCase("tr-TR")));
    const identity = document.createElement("div");
    identity.appendChild(makeElement("strong", "", member.name));
    const notes = [member.active ? roleOf(member.role_id)?.name || "Aile üyesi" : "Pasif üye"];
    if (member.active && settings.has_admin && !member.has_pin) {
      notes.push(isAdminMember(member) ? "henüz şifresi yok" : "henüz PIN belirlemedi");
    }
    identity.appendChild(makeElement("small", "", notes.join(", ")));
    heading.appendChild(identity);
    const income = makeElement("div", "member-income");
    income.hidden = !sees("budget");
    income.appendChild(makeElement("span", "", "Bu ay beklenen gelir"));
    income.appendChild(makeElement("strong", "", member.income_hidden ? "Gizli" : formatMoney(member.income)));
    const thisMonth = (settings.today || currentDateValue()).slice(0, 7);
    const upcoming = (settings.member_incomes || []).find((row) => row.member_id === member.id && row.effective_month > thisMonth);
    if (upcoming) income.appendChild(makeElement("small", "", `${formatMonth(upcoming.effective_month)} itibarıyla ${formatMoney(upcoming.monthly_income_minor / 100)}`));
    const owned = settings.accounts.filter((account) => account.owner_member_id === member.id && account.active);
    const accounts = makeElement("div", "account-tags");
    if (!owned.length) accounts.appendChild(makeElement("span", "account-tag", "Kişisel hesap yok"));
    else if (owned.some((account) => account.name_hidden)) accounts.appendChild(makeElement("span", "account-tag", "Hesapları gizli"));
    owned.filter((account) => !account.name_hidden).forEach((account) => accounts.appendChild(makeElement("span", "account-tag", account.name)));
    const actions = makeElement("div", "card-actions");
    if (settings.has_admin && isAdmin() && member.active && !member.has_pin) actions.appendChild(actionButton("Giriş kodu ver", `${member.name} için ilk giriş kodu ver`, () => giveLoginCode(member), "btn btn-sm"));
    if (settings.has_admin && seesAll() && member.active && member.has_pin && !isAdminMember(member)) actions.appendChild(actionButton("PIN'i sıfırla", `${member.name} için PIN'i sıfırla`, () => resetPin(member)));
    if (seesAll() && member.second_factor && member.id !== viewerId()) actions.appendChild(actionButton("İki adımlı girişi kaldır", `${member.name} için iki adımlı girişi kaldır`, () => resetSecondFactor(member)));
    if (canManage() && member.active) actions.appendChild(actionButton("Aylık gelirler", `${member.name}: aylık gelirler`, () => openIncomes(member.id), "btn btn-sm"));
    if (isAdmin() || member.id === viewerId()) actions.appendChild(actionButton("Düzenle", `${member.name} üyesini düzenle`, () => openSettingsDialog("members", member)));
    card.append(heading, income, accounts, actions);
    list.appendChild(card);
  });

  renderJoinRequests();
  renderRoles();

  const body = byId("account-rows");
  body.replaceChildren();
  if (!settings.accounts.length) {
    const row = document.createElement("tr");
    addCell(row, "Henüz hesap yok. \"Hesap ekle\" ile nakit, banka ve kart hesaplarını tanımlayın.", "empty-transactions").colSpan = 6;
    body.appendChild(row);
  }
  const addAccountRow = (account) => {
    const row = document.createElement("tr");
    if (!account.active) row.classList.add("inactive-row");
    const nameCell = addCell(row, account.name, "plan-category");
    if (account.is_kasa) nameCell.appendChild(makeElement("span", "kind-tag", "Kasa"));
    if (!account.active) nameCell.appendChild(makeElement("span", "status-tag", "Pasif"));
    addCell(row, ACCOUNT_KIND_LABELS[account.kind] || account.kind, "type-label");
    const owner = members.find((member) => member.id === account.owner_member_id);
    addCell(row, owner ? owner.name : "Ortak");
    const days = [];
    if (account.statement_day) days.push(`kesim ${account.statement_day}`);
    if (account.payment_day) days.push(`son ödeme ${account.payment_day}`);
    addCell(row, account.kind === "kredi_karti" && days.length ? days.join(", ") : "—");
    if (!account.private && account.interest) nameCell.appendChild(makeElement("div", "type-label", interestNote(account)));
    if (account.interest_auto) nameCell.appendChild(makeElement("div", "type-label", automaticInterestNote(account)));
    const balance = balanceText(account);
    addCell(row, balance.text, `align-right ${balance.className}`);
    const actions = document.createElement("td");
    if (editsAccount(account) && interestPostable(account)) actions.appendChild(actionButton("Faizi kaydet", account.name, () => openInterestPost(account)));
    if (automaticInterestVisible(account)) actions.appendChild(actionButton("Otomatik faiz", account.name, () => openInterestAuto(account)));
    if (editsAccount(account)) actions.appendChild(actionButton("Düzenle", `${account.name} hesabını düzenle`, () => openSettingsDialog("accounts", account)));
    row.appendChild(actions);
    body.appendChild(row);
  };
  // Hesaplar yan paneldeki gibi türe göre gruplanır; pasifler grubun sonunda, toplama girmez.
  SIDE_GROUPS.forEach(([title, kinds]) => {
    const rows = settings.accounts.filter((account) => kinds.includes(account.kind))
      .sort((a, b) => Boolean(b.active) - Boolean(a.active));
    if (!rows.length) return;
    const head = makeElement("tr", "group-row");
    const name = makeElement("th", "", title);
    name.scope = "rowgroup";
    head.appendChild(name);
    for (let i = 0; i < 3; i += 1) head.appendChild(document.createElement("td"));  // dar ekranda sütunlarla birlikte gizlenir
    const tracked = rows.filter((a) => a.active && !a.private && a.track_balance && typeof a.balance_minor === "number");
    const total = fxSafeSumMinor(tracked.map(a=>a.balance_minor));
    addCell(head, total===null || rows.some(a=>a.active && a.valuation_missing) ? fxUnavailableLabel(rows.filter(a=>a.active),false,total===null) : tracked.length ? fxMinorMoney(total) : "", `align-right ${total < 0 ? "over-text" : ""}`);
    head.appendChild(document.createElement("td"));
    body.appendChild(head);
    rows.forEach(addAccountRow);
  });
}

function interestNote(account) {
  const rule = account.interest;
  if (!rule || account.private) return "";
  if (rule.error) return rule.error;
  if (rule.posted) return "Faiz kaydedildi: " + formatMoney(rule.net_minor / 100);
  if (rule.kind === "card_late") return `Tahmini gecikme faizi: ${formatMoney(rule.net_minor / 100)} (${rule.elapsed_days} gün, kaydedilmemiş)`;
  return `Tahmini vadeli faiz: brüt ${formatMoney(rule.gross_minor / 100)}, stopaj ${formatMoney(rule.withholding_minor / 100)}, net ${formatMoney(rule.net_minor / 100)} (${rule.elapsed_days} gün, kaydedilmemiş)`;
}

function interestPostable(account) {
  return Boolean(account.interest?.eligible && !account.interest.posted && account.interest.net_minor > 0 && !account.private);
}

let interestPosting = null;
let interestQuote = null;
function resetInterestQuote() {
  interestQuote = null;
  byId("interest-post-summary").textContent = "";
  byId("interest-post-save").disabled = !interestQuote;
  byId("interest-post-error").hidden = true;
}
function openInterestPost(account) {
  interestPosting = account.id;
  resetInterestQuote();
  byId("interest-post-account").textContent = account.name;
  const expense = account.interest.kind === "card_late";
  const choices = settings.categories.filter((c) => c.active && c.behavior === (expense ? "expense" : "income") && (expense || !c.is_regular));
  byId("interest-post-category").replaceChildren(new Option("Seçin", ""), ...choices.map((c) => new Option(c.name, String(c.id))));
  byId("interest-post-dialog").showModal();
}
byId("interest-post-category").addEventListener("change", resetInterestQuote);
byId("interest-post-preview").addEventListener("click", async () => {
  resetInterestQuote();
  const account_id = interestPosting;
  const category_id = Number(byId("interest-post-category").value);
  if (!category_id) { byId("interest-post-category").reportValidity(); return; }
  const release = holdButtons(byId("interest-post-preview"));
  try {
    const quote = await sessionRequest("POST", "api/interest/quote", { account_id, category_id });
    if (interestPosting !== account_id || Number(byId("interest-post-category").value) !== category_id) return;
    interestQuote = quote;
    byId("interest-post-summary").textContent = "Dönem: " + formatDate(quote.start_date) + " – " + formatDate(quote.period_end)
      + " | Brüt: " + formatMoney(quote.gross_minor / 100) + " | Stopaj: " + formatMoney(quote.withholding_minor / 100)
      + " | Net: " + formatMoney(quote.net_minor / 100) + " | Kayıt tarihi: " + formatDate(quote.posted_date);
    byId("interest-post-save").disabled = false;
  } catch (error) { showProblem("interest-post-error", error.message); }
  finally { release(); }
});
byId("interest-post-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!interestQuote) return;
  const quote = interestQuote;
  const release = holdButtons(byId("interest-post-save"), byId("interest-post-preview"));
  try {
    await sessionRequest("POST", "api/interest/post", { account_id: quote.account_id, category_id: quote.category_id,
      fingerprint: quote.fingerprint, confirmed: true });
    byId("interest-post-dialog").close();
    await refreshAfterSettingsChange();
    showToast("Faiz kaydedildi.");
  } catch (error) {
    resetInterestQuote();
    showProblem("interest-post-error", error.message);
  } finally { release(); byId("interest-post-save").disabled = !interestQuote; }
});
["interest-post-cancel", "interest-post-close"].forEach((id) => byId(id).addEventListener("click", () => byId("interest-post-dialog").close()));
byId("interest-post-dialog").addEventListener("close", () => { interestPosting = null; resetInterestQuote(); });

// Bakiye metni: izlenmeyen hesapta rakam gösterilmez; kartta eksi bakiye borçtur.
function balanceText(account) {
  if (account.private) return { text: "Gizli", className: "type-label" };
  if (fxForeignAccount(account) && account.track_balance) {
    const native=fxMoney(account.native_balance_minor,account.currency);
    const report=account.valuation_missing ? fxUnavailableLabel([account],true) : fxMinorMoney(account.balance_minor);
    return {text:native+" ("+report+")",className:"amount-in"};
  }
  if (!account.track_balance || account.balance_minor === null || account.balance_minor === undefined) {
    return { text: "İzlenmiyor", className: "type-label" };
  }
  const value = account.balance_minor / 100;
  if (account.kind === "kredi_karti" && value < 0) return { text: `Borç ${formatMoney(-value)}`, className: "amount-out over-text" };
  return { text: formatMoneySigned(value), className: value < 0 ? "amount-out over-text" : value > 0 ? "amount-in" : "" };
}

const FREQUENCY_LABELS = { weekly: "Her hafta", monthly: "Her ay", yearly: "Her yıl" };
const TYPE_LABELS = { income: "Gelir", expense: "Gider", transfer: "Transfer" };

function recurringDescription(rule) {
  const category = settings.categories.find((c) => c.id === rule.category_id);
  const account = settings.accounts.find((a) => a.id === rule.account_id);
  const target = settings.accounts.find((a) => a.id === rule.target_account_id);
  const what = rule.transaction_type === "transfer" ? `${account ? account.name : "?"} → ${target ? target.name : "?"}` : `${category ? category.name : "?"}, ${account ? account.name : "?"}`;
  const when = rule.frequency === "monthly" ? `Her ayın ${rule.anchor_day}. günü` : FREQUENCY_LABELS[rule.frequency];
  return { what, when };
}

function addDays(isoDate, days) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const value = new Date(Date.UTC(y, m - 1, d + days));
  return value.toISOString().slice(0, 10);
}


// Per-period, local owner consent; manual interest continues independently.
let autoInterestAccount = null;
function automaticInterestVisible(account) {
  return Boolean(!settings.demo && account.interest_auto && account.interest && !account.private
    && account.owner_member_id === viewerId());
}
function automaticInterestNote(account) {
  const auto = account.interest_auto;
  if (!auto) return "";
  const labels = {
    off: "Otomatik faiz: kapalı", scheduled: "Otomatik faiz: açık",
    completed: "Otomatik faiz: dönem kaydedildi", expired: "Otomatik faiz: süre geçti",
    revoked: "Otomatik faiz: onay iptal edildi", blocked: "Otomatik faiz: kayıt yapılmadı"
  };
  const label = inLanguage(labels[auto.status] || labels.off);
  return auto.error ? label + " — " + inLanguage(auto.error) : label;
}
function syncAutomaticInterestForm() {
  const enabled = byId("interest-auto-enabled").checked;
  byId("interest-auto-category-field").hidden = !enabled;
  byId("interest-auto-category").disabled = !enabled;
  byId("interest-auto-category").required = enabled;
  byId("interest-auto-confirm-field").hidden = !enabled;
  byId("interest-auto-confirm").disabled = !enabled;
  byId("interest-auto-confirm").required = enabled;
  if (!enabled) byId("interest-auto-confirm").checked = false;
  byId("interest-auto-save").disabled = enabled && (!byId("interest-auto-category").value || !byId("interest-auto-confirm").checked);
}
function openInterestAuto(account) {
  if (!automaticInterestVisible(account)) return;
  autoInterestAccount = account;
  const auto = account.interest_auto, rule = account.interest;
  byId("interest-auto-form").reset();
  byId("interest-auto-account").textContent = account.name;
  byId("interest-auto-state").textContent = automaticInterestNote(account);
  byId("interest-auto-period").textContent = [
    inLanguage("Dönem: {0} - {1}", formatDate(rule.start_date), formatDate(rule.end_date)),
    inLanguage("Ana para: {0}", formatMoney(rule.principal_minor / 100)),
    inLanguage("Yıllık oran: {0}", new Intl.NumberFormat(NUM_LOCALE,{style:"percent",maximumFractionDigits:2}).format(rule.annual_rate_bp / 10000)),
    inLanguage("Gün esası: {0}", String(rule.day_basis)), inLanguage("Stopaj: {0}", new Intl.NumberFormat(NUM_LOCALE,{style:"percent",maximumFractionDigits:2}).format(rule.withholding_bp / 10000))].join(" | ");
  byId("interest-auto-enabled").checked = !!auto.enabled;
  byId("interest-auto-enabled").disabled = !auto.enabled && (!account.active || !account.track_balance || rule.posted || rule.end_date <= (settings.today || currentDateValue()));
  const expense = rule.kind === "card_late";
  const choices = settings.categories.filter(c => c.active && c.behavior === (expense ? "expense" : "income") && (expense || !c.is_regular));
  byId("interest-auto-category").replaceChildren(new Option(inLanguage("Seçin"), ""), ...choices.map(c => new Option(c.name,String(c.id))));
  if (auto.category_id != null) byId("interest-auto-category").value = String(auto.category_id);
  byId("interest-auto-confirm").checked = false;
  byId("interest-auto-error").hidden = true;
  syncAutomaticInterestForm();
  byId("interest-auto-dialog").showModal();
}
["interest-auto-enabled", "interest-auto-category", "interest-auto-confirm"].forEach(id =>
  byId(id).addEventListener("change", syncAutomaticInterestForm));
byId("interest-auto-form").addEventListener("submit", async event => {
  event.preventDefault();
  const account = autoInterestAccount;
  if (!account) return;
  const enabled = byId("interest-auto-enabled").checked;
  const category_id = Number(byId("interest-auto-category").value);
  const confirmed = byId("interest-auto-confirm").checked;
  if (enabled && (!confirmed || !category_id)) return;
  const release = holdButtons(byId("interest-auto-save"));
  try {
    await sessionRequest("POST", "api/interest/auto", {
      account_id: account.id, enabled,
      ...(enabled ? { category_id, confirmed, rule_fingerprint: account.interest_auto.rule_fingerprint } : {})
    });
    byId("interest-auto-dialog").close();
    await refreshAfterSettingsChange();
    showToast(inLanguage(enabled ? "Otomatik faiz açıldı." : "Otomatik faiz kapatıldı."));
  } catch (error) {
    showProblem("interest-auto-error", error.message);
  } finally {
    release();
    syncAutomaticInterestForm();
  }
});
["interest-auto-cancel", "interest-auto-close"].forEach(id =>
  byId(id).addEventListener("click", () => byId("interest-auto-dialog").close()));
