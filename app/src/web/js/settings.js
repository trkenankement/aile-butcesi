// Üye, hesap ve kategori düzenleme; yönetici işleri.

// ---- Üye, hesap ve kategori düzenleme penceresi ----
let settingsEditing = null;
const SETTINGS_TITLES = {
  members: ["Üye ekle", "Üyeyi düzenle"],
  accounts: ["Hesap ekle", "Hesabı düzenle"],
  categories: ["Kategori ekle", "Kategoriyi düzenle"],
  recurring: ["Tekrar eden işlem", "Tekrar eden işlemi düzenle"],
  goals: ["Hedef ekle", "Hedefi düzenle"],
  roles: ["Rol ekle", "Rolü düzenle"]
};
const ROLE_FIELDS = { see_budget: "settings-see-budget", see_kasa: "settings-see-kasa", see_investments: "settings-see-investments", manage_settings: "settings-manage" };

// Ayarları yöneten rol her şeyi görür: diğer kutular işaretlenir ve kilitlenir.
function syncRoleFields() {
  const manage = byId("settings-manage").checked;
  ["settings-see-budget", "settings-see-kasa", "settings-see-investments"].forEach((id) => {
    if (manage) byId(id).checked = true;
    byId(id).disabled = manage;
  });
}

function describeRoleChoice() {
  const role = roleOf(Number(byId("settings-role").value));
  byId("settings-role-help").textContent = roleSummary(role);
  // Yönetici rolü verirken o kişiye şifre belirlenir; kendi şifresini herkes "Benim Sayfam"dan değiştirir.
  const row = settingsEditing?.kind === "members" ? settings.members.find((m) => m.id === settingsEditing.id) : null;
  const field = byId("settings-password-field");
  const input = byId("settings-password");
  field.hidden = !role?.is_admin || Boolean(row && row.id === viewerId()) || byId("settings-role-field").hidden;
  const granting = !field.hidden && !(row && isAdminMember(row));
  input.disabled = field.hidden;
  input.required = granting;
  byId("settings-password-label").textContent = granting ? "Bu kişinin yönetici şifresi (en az 6 karakter)" : "Yeni şifre (boşsa değişmez)";
  byId("settings-password-help").textContent = granting
    ? "Yöneticiler paylaşım seçiminden bağımsız olarak bütün kayıtları görür. Şifreyi kendisine söyleyin; sonra Benim Sayfam'dan değiştirebilir." : "";
}
byId("settings-manage").addEventListener("change", syncRoleFields);
byId("settings-role").addEventListener("change", describeRoleChoice);

function parseRate(raw) {
  const text = localNumber(raw).trim().replace("%", "").replace(",", ".");
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(text)) return NaN;
  const value = Number(text);
  return value <= 100 ? Math.round(value * 100) : NaN;
}

function fillGoalAccountOptions(row, selected = "") {
  const owner = byId("settings-goal-member").value;
  const account = byId("settings-goal-account");
  account.replaceChildren(new Option("Ben elle gireceğim", ""));
  settings.accounts.filter((a) => {
    const sameOwner = String(a.owner_member_id || "") === owner;
    const original = row && a.id === row.account_id && String(row.member_id || "") === owner;
    return original || (sameOwner && !fxRestrictedLink(a) && a.active && a.track_balance && a.kind && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer"));
  }).forEach((a) => {
    const taken = settings.goals.some((g) => g.active && g.account_id === a.id && (!row || g.id !== row.id));
    const option = new Option(a.name + " bakiyesi" + (taken ? " (başka hedefte)" : ""), String(a.id));
    option.disabled = taken;
    account.add(option);
  });
  const originalSelected = row && String(row.member_id || "") === owner && String(row.account_id || "") === selected;
  account.value = [...account.options].some((option) => option.value === selected && (!option.disabled || originalSelected)) ? selected : "";
}

function openSettingsDialog(kind, row, defaults = {}) {
  settingsEditing = { kind, id: row ? row.id : null };
  const form = byId("settings-form");
  form.reset();
  form.querySelectorAll("[data-kind]").forEach((section) => {
    const show = section.dataset.kind === kind;
    section.hidden = !show;
    section.querySelectorAll("input, select").forEach((field) => { field.disabled = !show; });
  });
  byId("settings-title").textContent = row && kind === "accounts" && row.kind === "kredi_karti" ? "Kartı düzenle" : SETTINGS_TITLES[kind][row ? 1 : 0];
  byId("settings-name").value = row ? (kind === "recurring" ? row.title : row.name) : "";
  byId("settings-name").maxLength = kind === "recurring" ? 80 : 40;
  byId("settings-active").checked = row ? Boolean(row.active) : true;
  byId("settings-active-field").hidden = !row;
  const remove = byId("settings-delete");
  // Rol pasifleştirilmez: kullanılmıyorsa ve varsayılan değilse silinir.
  remove.hidden = kind === "roles" ? !row || row.used || row.id === DEFAULT_ROLE_ID || row.is_admin
    : !row || !row.active || (kind === "members" && !isAdmin());
  remove.textContent = kind !== "roles" && row && row.used ? "Pasifleştir" : "Sil";
  if (kind === "roles") {
    byId("settings-active-field").hidden = true;
    Object.entries(ROLE_FIELDS).forEach(([key, id]) => { byId(id).checked = row ? Boolean(row[key]) : false; });
    syncRoleFields();
  }
  if (kind === "members") {
    byId("settings-active-field").hidden = !row || !isAdmin();
    ["settings-income", "settings-income-from", "settings-kasa-expected"].forEach((id) => { byId(id).disabled = !canManage(); });
    byId("settings-income-field").hidden = !sees("budget");
    byId("settings-role-field").hidden = !isAdmin();
    fillRoleSelect(byId("settings-role"), row ? row.role_id : DEFAULT_ROLE_ID,
      (settings.has_admin && seesAll()) || isAdminMember(row));
    describeRoleChoice();
    byId("settings-incomes").hidden = !row || !row.active || !canManage();
    byId("settings-income").value = row ? formatRate(row.monthly_income_minor / 100) : "";
    writeMonth(byId("settings-income-from"), defaultIncomeMonth(row));
    byId("settings-income-from").setCustomValidity("");
    renderIncomeHistory(row);
    renderLimitFields(row);
    byId("settings-kasa-expected").value = row && row.kasa_expected_minor ? formatSigned(row.kasa_expected_minor / 100) : "";
    byId("settings-kasa-expected").setCustomValidity("");
  }
  if (kind === "accounts") {
    const owner = byId("settings-owner");
    owner.replaceChildren();
    if (canManage()) owner.add(new Option("Ortak (kişiye ait değil)", ""));
    settings.members.filter((m) => (m.active && !hasOwnLogin(m.id) && (canManage() || m.id === viewerId())) || (row && m.id === row.owner_member_id))
      .forEach((m) => owner.add(new Option(m.name, String(m.id))));
    byId("settings-kind").value = row ? row.kind : defaults.kind || "banka";
    byId("settings-account-currency-field").hidden = !settings.account_currency_candidate;
    byId("settings-account-currency").value = row?.currency || familyCurrency;
    byId("settings-account-currency").disabled = Boolean(row);
    byId("settings-is-kasa").checked = row ? Boolean(row.is_kasa) : byId("settings-kind").value === "ortak";
    owner.value = row && row.owner_member_id ? String(row.owner_member_id) : canManage() && !(viewerId() && !row && defaults.kind === "kredi_karti") ? "" : String(viewerId());
    const saving = byId("settings-saving");
    saving.replaceChildren(new Option("Yok", ""), ...savingCategories().map((c) => new Option(c.name, String(c.id))));
    saving.value = String((row ? row.saving_category_id : defaults.saving) || "");
    byId("settings-payment-day").value = row && row.payment_day ? String(row.payment_day) : "";
    byId("settings-statement-day").value = row && row.statement_day ? String(row.statement_day) : "";
    byId("settings-limit").value = row && row.credit_limit_minor !== null && row.credit_limit_minor !== undefined ? formatSigned(row.credit_limit_minor / 100) : "";
    byId("settings-limit").setCustomValidity("");
    byId("settings-track").checked = row ? Boolean(row.track_balance) : false;
    byId("settings-opening").value = row && row.opening_date ? formatSigned(row.opening_balance_minor / 100) : "";
    byId("settings-opening-date").value = row && row.opening_date ? row.opening_date : currentDateValue();
    const shown = row && !fxForeignAccount(row) && row.track_balance && typeof row.balance_minor === "number";
    const fixed=Boolean(row && fxRestrictedLink(row));
    ["settings-owner","settings-kind","settings-track","settings-opening","settings-opening-date","settings-is-kasa","settings-saving"]
      .forEach(id=>{byId(id).disabled=fixed;});
    byId("settings-fx-locked").hidden = !fixed;
    byId("settings-fx-locked").textContent = !fixed ? "" : fxForeignAccount(row)
      ? "Döviz hesabının sahibi, türü, açılış bakiyesi ve tarihi değiştirilemez. Bakiye tutmuyorsa farkı gelir ya da gider olarak girin."
      : "Bu hesapta döviz transferi var; sahibi, türü, açılış bakiyesi ve tarihi değiştirilemez. Bakiye tutmuyorsa aşağıya bugünkü tutarı yazın.";
    byId("settings-real-field").hidden = !shown;
    byId("settings-real").setCustomValidity("");
    byId("settings-real-help").textContent = shown ? `Uygulamada ${formatMoneySigned(row.balance_minor / 100)} görünüyor. Gerçek tutarı yazarsanız açılış bakiyesi aradaki fark kadar düzeltilir; işlemleriniz değişmez.` : "";
    const rule = row?.interest;
    byId("settings-interest-enabled").checked = Boolean(rule);
    byId("settings-interest-principal").value = rule ? formatSigned(rule.principal_minor / 100) : "";
    byId("settings-interest-rate").value = rule ? formatSigned(rule.annual_rate_bp / 100) : "";
    byId("settings-interest-start").value = rule?.start_date || "";
    byId("settings-interest-end").value = rule?.end_date || "";
    byId("settings-interest-basis").value = rule ? String(rule.day_basis) : "";
    byId("settings-interest-tax").value = rule ? formatSigned(rule.withholding_bp / 100) : "";
    toggleBalanceFields();
    togglePaymentDay();
  }
  if (kind === "recurring") {
    byId("settings-amount").value = formatSigned(row.amount_minor / 100);
    byId("settings-frequency").value = row.frequency;
    byId("settings-next-date").value = row.next_date;
    byId("settings-end-date").value = row.end_date || "";
    const allowed = (id) => mayRecordFrom(id, row.transaction_type);
    [["settings-recurring-account", row.account_id, allowed], ["settings-recurring-target", row.target_account_id, () => true]].forEach(([id, current, may]) => {
      byId(id).replaceChildren();
      addAccountOptions(byId(id), current, may);
      byId(id).value = String(current || "");
    });
    byId("settings-recurring-target-field").hidden = row.transaction_type !== "transfer";
    byId("settings-recurring-target").disabled = row.transaction_type !== "transfer";
    byId("settings-recurring-what").textContent = `${TYPE_LABELS[row.transaction_type]}, ${recurringDescription(row).what}`;
  }
  if (kind === "goals") {
    const member = byId("settings-goal-member");
    member.replaceChildren();
    if (canManage() || (row && !row.member_id)) member.add(new Option("Aile (ortak hedef)", ""));
    settings.members.filter((m) => (m.active && controlsOwner(m.id)) || (row && m.id === row.member_id)).forEach((m) => member.add(new Option(m.name, String(m.id))));
    member.value = row ? String(row.member_id || "") : String(defaults.member || (canManage() ? "" : viewerId()));
    fillGoalAccountOptions(row, row && row.account_id ? String(row.account_id) : "");
    byId("settings-goal-target").value = row ? formatSigned(row.target_minor / 100) : "";
    byId("settings-goal-target").setCustomValidity("");
    byId("settings-goal-date").value = row && row.target_date ? row.target_date : "";
  }
  if (kind === "categories") {
    const groups = [...new Set(settings.categories.map((c) => c.group_name))];
    byId("settings-groups").replaceChildren(...groups.map((g) => new Option(g)));
    byId("settings-group").value = row ? row.group_name : defaults.group || "";
    byId("settings-behavior").value = row ? row.behavior : defaults.behavior || "expense";
    const year = planYear();
    const current = categories.find((c) => row && c.id === row.id);
    byId("settings-rate").value = current ? formatRate(yearClosed(year) ? rateFor(current, year) : yearRate(current, year)) : "0";
    byId("settings-rate").disabled = yearClosed(year);
    byId("settings-rate-label").textContent = `${year} yılı oranı (%)`;
    byId("settings-rate-note").textContent = yearClosed(year)
      ? `${year} yılı kapatıldı; oranları değiştirmek için yılı yeniden açın.`
      : `Yalnız ${year} planını değiştirir ve o yılın geçmiş aylarına da uygulanır; diğer yıllar aynı kalır. Dağıtılan toplam şu an %${formatRate(ratesTotal(year))}; toplam %100 olmalıdır.`;
    byId("settings-is-family").value = !row || row.is_family ? "family" : "personal";
    byId("settings-is-regular").checked = Boolean(row && row.is_regular);
    byId("settings-is-family").disabled = Boolean(row) && !isAdmin();
    toggleRate();
  }
  const dialog = byId("settings-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

// Sabit sınırlar kategorinin aylık bütçesini aşarsa öteki üyelere pay kalmaz; kaydetmeden önce söylenir.
function limitWarning(memberId, limits) {
  const month = (settings.today || currentDateValue()).slice(0, 7);
  const { targets } = monthlyAllocation(month);
  const lines = Object.entries(limits).filter(([, amount]) => amount !== null).map(([key, amount]) => {
    const category = categories.find((c) => c.id === Number(key));
    const budget = targets.get(category.id);
    const total = amount + settings.members.filter((m) => m.active && m.id !== memberId).reduce((sum, m) => sum + (fixedLimit(m.id, month, category.id) || 0), 0);
    return total > budget ? `${category.name}: aylık bütçe ${formatMoney(budget / 100)}, sabit sınırların toplamı ${formatMoney(total / 100)}` : "";
  }).filter(Boolean);
  return lines.length ? `Sabit sınırlar bütçeyi aşıyor; bu kategorilerde öteki üyelere pay kalmaz:\n\n${lines.join("\n")}\n\nYine de kaydedilsin mi?` : "";
}

// Kişisel kategorilerde üyeye özel sabit aylık sınır; boş alan eşit pay demektir.
function renderLimitFields(member) {
  const month = (settings.today || currentDateValue()).slice(0, 7);
  const rows = canManage() ? categories.filter((c) => c.active && !c.is_family) : [];
  byId("settings-limits-field").hidden = !rows.length;
  byId("settings-limits-field").open = Boolean(member) && rows.some((c) => fixedLimit(member.id, month, c.id) !== undefined);
  byId("settings-limits").replaceChildren(...rows.map((category) => {
    const fixed = member ? fixedLimit(member.id, month, category.id) : undefined;
    const share = settings.limits?.[month]?.[category.id];
    const input = Object.assign(document.createElement("input"), { type: "text", inputMode: "decimal", autocomplete: "off",
      value: fixed === undefined ? "" : formatSigned(fixed / 100), placeholder: share === undefined ? "Eşit pay" : `Eşit pay: ${formatSigned(share / 100)}` });
    input.dataset.limit = String(category.id);
    const label = makeElement("label", "", `${category.name} sınırı`);
    label.appendChild(input);
    return label;
  }));
}

function closeSettingsDialog() {
  const dialog = byId("settings-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  settingsEditing = null;
}

function formatSigned(value) {
  return new Intl.NumberFormat(NUM_LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);
}

// Formlardaki seçimin altında ne anlama geldiğini yazan açıklamalar.
const ACCOUNT_KIND_HELP = {
  banka: "Maaşın yattığı, faturaların ödendiği banka hesabı.",
  ortak: "Birden çok kişinin kullandığı hesap.",
  kredi_karti: "Harcamalar kart borcunda birikir. Ekstreyi ödediğinizde bankadan karta \"Hesap transferi\" girin.",
  nakit: "Cüzdandaki ya da evdeki nakit.",
  birikim: "Vadeli ya da para biriktirilen hesap. Buraya aktarmak harcama sayılmaz.",
  yatirim: "Aracı kurum hesabı. Fon, hisse ve altın alışları bu hesaptan düşülür."
};
const OWNER_HELP = {
  shared: " Sahibi \"Ortak\" olan hesap ailenindir.",
  member: " Sahibi kendi girişini yapıyorsa hesabı yalnız o değiştirir; onun sayfasında görünür."
};
const BEHAVIOR_HELP = {
  expense: "Gelirin bir oranı bu kaleme aylık bütçe olur; girdiğiniz harcamalar bu bütçeden düşer.",
  donation: "Harcama gibi bütçeden düşer; bağış ve zekât ayrı görünür.",
  reserve: "Sağlık ve acil durum için kenara ayrılan aile payı. Aile Kasası'nda birikir, harcama sayılmaz.",
  investment_allocation: "Yatırıma ayrılan aile payı. Aile Kasası'nda birikir; nereye yatırıldığını Yatırımlar sayfasında işlersiniz.",
  personal_goal: "Kişinin kendisi için yaptığı harcama (kurs, hobi, alışveriş). Pay üyelere eşit bölünür ve yıl içinde birikir.",
  income: "Gelir girerken seçilen tür (maaş, kira geliri). Oranı yoktur."
};
const FAMILY_HELP = {
  family: "Ortak harcama: bütçesi aileye aittir, bütçeyi görenler satırları görür. Örnek: kira, mutfak, faturalar.",
  personal: "Bütçesi üyelere eşit bölünür; herkes kendi sınırını Benim Sayfam'da görür. Örnek: harçlık, kişisel bakım."
};
const TRANSACTION_TYPE_HELP = {
  saving: "Aile bütçesindeki sağlık ya da yatırım payını kutusuna aktarır. Bütçede o kalemde görünür, harcama sayılmaz.",
  expense: "Seçtiğiniz hesaptan ya da karttan çıkan para.",
  income: "Hesaba giren para: maaş, kira, ek iş.",
  transfer: "Paranın hesaplar arasında yer değiştirmesi: kart borcu ödemek, birikime ya da kasaya aktarmak. Harcama sayılmaz.",
  refund: "Daha önceki bir harcamadan geri gelen para; o kategorinin harcamasını azaltır."
};

function describeAccountKind() {
  // Aile kasasını yalnız aile ayarlarını değiştirebilen açar; ötekinin ortak hesabı kendi adına kaydedilir.
  byId("settings-kind-help").textContent = ACCOUNT_KIND_HELP[byId("settings-kind").value]
    + (byId("settings-kind").value === "ortak" && canManage() ? " Yeni ortak hesap aile kasası sayılır." : "")
    + OWNER_HELP[byId("settings-owner").value ? "member" : "shared"];
}

function toggleBalanceFields() {
  byId("settings-balance-fields").hidden = !byId("settings-track").checked;
  byId("settings-opening-help").hidden = !byId("settings-track").checked;
  toggleInterestFields();
}

function toggleInterestFields() {
  const kind = byId("settings-kind").value;
  const allowed = (!settings.account_currency_candidate || byId("settings-account-currency").value===familyCurrency) && byId("settings-track").checked && Boolean(byId("settings-owner").value) && !(!byId("settings-kasa-field").hidden && byId("settings-is-kasa").checked) && ["banka", "birikim", "kredi_karti"].includes(kind);
  const enabled = byId("settings-interest-enabled");
  byId("settings-interest-field").hidden = !allowed;
  enabled.disabled = !allowed;
  const visible = allowed && enabled.checked;
  const fields = byId("settings-interest-fields");
  fields.hidden = !visible;
  fields.querySelectorAll("input, select").forEach((field) => { field.disabled = !visible; });
  byId("settings-interest-tax-field").hidden = kind === "kredi_karti";
  byId("settings-interest-tax").disabled = !visible || kind === "kredi_karti";
}

function togglePaymentDay() {
  byId("settings-card-fields").hidden = byId("settings-kind").value !== "kredi_karti";
  byId("settings-kasa-field").hidden = !canManage() || ["kredi_karti", "yatirim"].includes(byId("settings-kind").value);
  byId("settings-saving-field").hidden = !canManage() || byId("settings-kind").value === "kredi_karti" || Boolean(byId("settings-owner").value);
  describeAccountKind();
  toggleInterestFields();
}

function toggleRate() {
  const income = byId("settings-behavior").value === "income";
  byId("settings-rate-field").hidden = income;
  byId("settings-rate-note").hidden = income;
  if (income) byId("settings-rate").value = "0";
  byId("settings-family-field").hidden = !["expense", "donation"].includes(byId("settings-behavior").value);
  byId("settings-family-help").textContent = byId("settings-family-field").hidden ? "" : FAMILY_HELP[byId("settings-is-family").value];
  byId("settings-regular-field").hidden = !income;
  byId("settings-behavior-help").textContent = BEHAVIOR_HELP[byId("settings-behavior").value] || "";
}

// ---- Yönetici: katılma istekleri, PIN sıfırlama, yönetici şifresi ----
async function adminStep(action, done) {
  try {
    await action();
    await refreshAfterSettingsChange();
    showToast(done);
  } catch (error) {
    showToast(error.message);
  }
}

async function resetPin(member) {
  if (!await confirmAction(`${member.name} adlı üyenin PIN'i sıfırlansın mı? Üye, vereceğiniz giriş koduyla yeni PIN belirler.`)) return;
  adminStep(() => sessionRequest("DELETE", `api/members/${member.id}/pin`), `${member.name} adlı üyenin PIN'i sıfırlandı. "Giriş kodu ver" ile yeni kod verin.`);
}

// Kod yalnız bir kez gösterilir; yenisi istenirse eskisi geçersiz olur.
async function giveLoginCode(member) {
  try {
    const { code } = await sessionRequest("POST", `api/members/${member.id}/code`);
    showLoginCode(member, code);
  } catch (error) {
    showToast(error.message);
  }
}

// Bağlantı başka cihazda da açılıyorsa QR gösterilir. Kod adresin # sonrasında durur; sunucuya ve günlüğe gitmez.
function showLoginCode(member, code) {
  const word = isAdminMember(member) ? "şifresini" : "PIN'ini";
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
  const embedded = location.pathname.includes("/hassio_ingress/");  // bu adres yalnız Home Assistant oturumunda açılır
  const link = `${location.origin}${location.pathname}#giris/${member.id}/${code}`;
  const linked = !local && !embedded;
  byId("code-title").textContent = `${member.name} için giriş kodu`;
  byId("code-value").textContent = code;
  byId("code-help").textContent = `${member.name}, giriş ekranında adına dokunup bu kodu yazar ve kendi ${word} belirler. Kod bir kez kullanılır, 7 gün geçerlidir ve yeniden gösterilmez.`;
  byId("code-link").hidden = byId("code-copy-link").hidden = !linked;
  byId("code-local").hidden = !local;
  if (linked) {
    drawQr(byId("code-qr"), link);
    byId("code-qr-help").textContent = `Ya da ${member.name} telefonunun kamerasını buna tutar; kod kendiliğinden yazılır. Telefon aynı ev ağında olmalıdır. Bu kodu başkasına göstermeyin.`;
  }
  const copier = (id, text, label) => {
    byId(id).textContent = label;
    byId(id).onclick = async () => {
      const copied = await copyText(text);
      byId(id).textContent = copied ? "Kopyalandı" : label;
      byId("code-status").textContent = copied ? "Kopyalandı" : "Kopyalanamadı; elle seçip kopyalayın.";
    };
  };
  copier("code-copy", code, "Kodu kopyala");
  copier("code-copy-link", link, "Bağlantıyı kopyala");
  byId("code-dialog").showModal();
}
byId("code-close").addEventListener("click", () => byId("code-dialog").close());
byId("code-dialog").addEventListener("close", () => {
  byId("code-value").textContent = "";
  byId("code-qr").replaceChildren();
  byId("code-copy").onclick = byId("code-copy-link").onclick = null;
});

function renderJoinRequests() {
  const requests = settings.join_requests || [];
  byId("join-card").hidden = !requests.length;
  byId("join-rows").replaceChildren(...requests.map((request) => {
    const item = document.createElement("li");
    const who = document.createElement("div");
    who.appendChild(makeElement("strong", "", request.name));
    who.appendChild(makeElement("small", "card-muted", ` ${formatDate(stampDate(request.created_at))} tarihinde istek gönderdi`));
    const actions = makeElement("div", "card-actions");
    const role = document.createElement("select");
    role.className = "form-select form-select-sm join-role";
    role.setAttribute("aria-label", `${request.name} için rol`);
    fillRoleSelect(role, DEFAULT_ROLE_ID);
    actions.append(role, actionButton("Onayla", `${request.name} isteğini onayla`,
      () => adminStep(() => sessionRequest("POST", `api/join/${request.id}`, { role_id: Number(role.value) }), `${request.name} aileye eklendi. Gelirini ve hesaplarını girin.`), "btn btn-sm btn-primary"));
    actions.appendChild(actionButton("Reddet", `${request.name} isteğini reddet`,
      () => adminStep(() => sessionRequest("DELETE", `api/join/${request.id}`), "İstek reddedildi."), "btn btn-sm"));
    item.append(who, actions);
    return item;
  }));
}

byId("trades-more").addEventListener("click", () => {
  showAllTrades = !showAllTrades;
  renderTrades();
});
byId("join-alert").addEventListener("click", () => showPage("members"));
byId("admin-logout").addEventListener("click", () => leaveSession());
byId("admin-remove").addEventListener("click", async () => {
  if (!await confirmAction("Ayrı yönetici hesabı kaldırılsın mı? Yönetici üyeler kendi adları ve şifreleriyle girmeye devam eder.")) return;
  const account = isAdminAccount();
  try {
    await sessionRequest("DELETE", "api/admin");
    if (account) {
      reloadPage();
      return;
    }
    await refreshAfterSettingsChange();
    showToast("Ayrı yönetici hesabı kaldırıldı.");
  } catch (error) {
    showToast(error.message);
  }
});
byId("admin-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const password = byId("admin-edit-new").value;
  if (password && password.length < 6) {
    showToast("Yeni şifre en az 6 karakter olmalıdır.");
    return;
  }
  adminStep(async () => {
    await sessionRequest("PUT", "api/admin", { name: byId("admin-edit-name").value.trim(), current_password: byId("admin-edit-current").value, password });
    byId("admin-edit-current").value = "";
    byId("admin-edit-new").value = "";
  }, "Yönetici hesabı kaydedildi.");
});

// Gelirin geçerli olduğu ay: kayıtlar başladıysa bu ay (geçmiş aylar değişmez), henüz kayıt yoksa yılbaşı.
function defaultIncomeMonth(member) {
  const month = (settings.today || currentDateValue()).slice(0, 7);
  return transactions.length || (member && hasIncomeHistory(member.id)) ? month : `${month.slice(0, 4)}-01`;
}

// İçinde para görünen hesap pasifleşince toplamlardan düşer; önce sorulur.
function balanceWarning(id) {
  const account = settings.accounts.find((row) => row.id === id);
  if (!account || !account.active) return "";
  const rules = (settings.recurring || []).filter((rule) => rule.active && [rule.account_id, rule.target_account_id].includes(id));
  return [
    !account.track_balance || !account.balance_minor ? "" : owesOnCard(account)
      ? `“${account.name}” kartında ${formatMoney(-account.balance_minor / 100)} borç var. Pasifleştirilince yeni harcama yazılamaz; borç ödenene kadar toplamlarda kalır ve ödemesi girilebilir.`
      : `“${account.name}” hesabında ${formatMoneySigned(account.balance_minor / 100)} görünüyor. Pasifleştirilirse bu tutar toplamlardan çıkar.`,
    rules.length ? `Bu hesaba bağlı ${rules.length} tekrar eden kayıt var (${rules.slice(0, 3).map((rule) => rule.title).join(", ")}); İşlemler sayfasında hesaplarını değiştirene kadar kaydedilemezler.` : ""
  ].filter(Boolean).join(" ");
}

// Geçmiş aktarmalar hesabın bugünkü birikimine göre sayılır.
function savingWarning(id, body) {
  const before = settings.accounts.find((row) => row.id === id)?.saving_category_id || null;
  return before && body.saving_category_id !== undefined && (body.saving_category_id || null) !== before
    ? "Hesabın bağlı olduğu birikim değişiyor; geçmiş aylarda bu hesaba ayrılan para da yeni seçime göre sayılır." : "";
}

// Geçen yıl kaldırılan kategori geri açılınca, kapatılmamış yılın planında da yeniden yer alır.
function reopenWarning(id, body) {
  const category = settings.categories.find((row) => row.id === id);
  const year = currentYear() - 1;
  return category && !category.active && body.active && category.inactive_from && category.inactive_from <= year && !yearClosed(year)
    && transactions.some((t) => t.date.startsWith(`${year}-`))
    ? `${year} yılı henüz kapatılmadı; kategori geri açılınca ${year} planı ve yıl sonunda kalan tutar da değişir. Önce ${year} yılını kapatmanız önerilir.` : "";
}

async function refreshAfterSettingsChange() {
  // Kayıt bu noktada yapılmıştır; yalnız ekran tazelenemezse "kaydedilemedi" denmez.
  try {
    await Promise.all([loadSettings(), loadPortfolio()]);
    await loadPersistedTransactions(); // ekranı da çizer
  } catch (error) {
    console.error(error);
    refreshFailed = true;
  }
}

async function sendSettings(method, kind, id, body) {
  // Kaydın okunduğu andaki sürümü geri gider; arada başkası değiştirdiyse sunucu onun düzeltmesini ezmez.
  const row = method !== "POST" && id && Array.isArray(settings[kind]) ? settings[kind].find((item) => item.id === id) : null;
  if (row?.version) body = { ...body, version: row.version };
  const response = await fetch(id ? `api/${kind}/${id}` : `api/${kind}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Kaydedilemedi.");
  if (row && result.version) row.version = result.version;
  return result;
}

byId("settings-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!settingsEditing) return;
  const { kind, id } = settingsEditing;
  const body = { name: byId("settings-name").value.trim() };
  if (id) body.active = byId("settings-active").checked;
  if (kind === "members") {
    const raw = byId("settings-income").value.trim();
    const income = raw ? parseAmount(raw) : 0;
    if (Number.isNaN(income)) {
      byId("settings-income").setCustomValidity("Geliri 1.234,56 biçiminde girin.");
      byId("settings-income").reportValidity();
      return;
    }
    const newIncome = Math.round(income * 100);
    const incomeFrom = parseMonth(byId("settings-income-from").value);
    if (byId("settings-income-from").value && !incomeFrom) {
      byId("settings-income-from").setCustomValidity("Ayı 11/2026 ya da Kasım 2026 biçiminde yazın.");
      byId("settings-income-from").reportValidity();
      return;
    }
    const current = id ? settings.members.find((member) => member.id === id) : null;
    if (!current || current.monthly_income_minor !== newIncome || incomeFrom !== defaultIncomeMonth(current)) {
      body.monthly_income_minor = newIncome;
      if (incomeFrom) body.income_from = incomeFrom;
    }
    const rawExpected = byId("settings-kasa-expected").value.trim();
    const expected = rawExpected ? parseAmount(rawExpected) : 0;
    if (Number.isNaN(expected)) {
      byId("settings-kasa-expected").setCustomValidity("Tutarı 24.000 ya da 24.000,00 biçiminde girin.");
      byId("settings-kasa-expected").reportValidity();
      return;
    }
    body.kasa_expected_minor = expected ? Math.round(expected * 100) : null;
    if (!byId("settings-limits-field").hidden) {
      body.limits = {};
      for (const input of byId("settings-limits").querySelectorAll("input")) {
        const text = input.value.trim();
        const amount = text ? parseAmount(text) : null;
        input.setCustomValidity(Number.isNaN(amount) ? "Tutarı 1.000 ya da 1.000,00 biçiminde girin." : "");
        if (Number.isNaN(amount)) {
          byId("settings-limits-field").open = true;
          input.reportValidity();
          return;
        }
        body.limits[input.dataset.limit] = amount === null ? null : Math.round(amount * 100);
      }
      const excess = limitWarning(id, body.limits);
      if (excess && !await confirmAction(excess)) return;
    }
    if (!byId("settings-role-field").hidden) body.role_id = Number(byId("settings-role").value);
    if (!byId("settings-password-field").hidden && byId("settings-password").value) body.new_password = byId("settings-password").value;
  }
  if (kind === "roles") {
    Object.entries(ROLE_FIELDS).forEach(([key, id]) => { body[key] = byId(id).checked; });
  }
  if (kind === "accounts") {
    body.kind = byId("settings-kind").value;
    if (settings.account_currency_candidate) body.currency = byId("settings-account-currency").value;
    body.owner_member_id = byId("settings-owner").value ? Number(byId("settings-owner").value) : null;
    const isCard = body.kind === "kredi_karti";
    body.payment_day = isCard && byId("settings-payment-day").value ? Number(byId("settings-payment-day").value) : null;
    body.statement_day = isCard && byId("settings-statement-day").value ? Number(byId("settings-statement-day").value) : null;
    const rawLimit = isCard ? byId("settings-limit").value.trim() : "";
    const limit = rawLimit ? parseAmount(rawLimit) : null;
    if (Number.isNaN(limit)) {
      byId("settings-limit").setCustomValidity("Limiti 50.000 ya da 50.000,00 biçiminde girin.");
      byId("settings-limit").reportValidity();
      return;
    }
    body.credit_limit_minor = limit === null ? null : Math.round(limit * 100);
    body.is_kasa = !byId("settings-kasa-field").hidden && byId("settings-is-kasa").checked;
    body.saving_category_id = !byId("settings-saving-field").hidden && byId("settings-saving").value ? Number(byId("settings-saving").value) : null;
    body.track_balance = byId("settings-track").checked;
    if (body.track_balance) {
      const raw = byId("settings-opening").value.trim();
      const negative = /^[-−]/.test(raw);
      const opening = raw ? parseAmount(raw.replace(/^[-−]\s*/, "")) : 0;
      if (Number.isNaN(opening)) {
        byId("settings-opening").setCustomValidity("Bakiyeyi 1.234,56 ya da kart borcu için -1.234,56 biçiminde girin.");
        byId("settings-opening").reportValidity();
        return;
      }
      body.opening_balance_minor = Math.round(opening * 100) * (negative ? -1 : 1);
      body.opening_date = byId("settings-opening-date").value || currentDateValue();
      const real = byId("settings-real-field").hidden ? "" : byId("settings-real").value.trim();
      if (real) {
        const value = parseAmount(real.replace(/^[-−]\s*/, ""));
        if (Number.isNaN(value)) {
          byId("settings-real").setCustomValidity("Tutarı 1.234,56 ya da borç için -1.234,56 biçiminde girin.");
          byId("settings-real").reportValidity();
          return;
        }
        // Fark sunucuda bulunur: ekran açıkken başkasının girdiği işlem hesabı kaydırmasın.
        body.real_balance_minor = Math.round(value * 100) * (/^[-−]/.test(real) ? -1 : 1);
      }
    }
    body.interest = null;
    if (!byId("settings-interest-fields").hidden) {
      const principal = parseAmount(byId("settings-interest-principal").value);
      const rate = parseAmount(byId("settings-interest-rate").value);
      const rawTax = isCard ? "" : byId("settings-interest-tax").value.trim();
      const tax = rawTax ? parseAmount(rawTax) : 0;
      if (!(principal > 0) || !Number.isFinite(rate) || rate > 1000 || !Number.isFinite(tax) || tax > 100) {
        showToast("Faiz anaparası, oranı veya stopajı geçersiz.");
        return;
      }
      body.interest = {
        kind: isCard ? "card_late" : "term_deposit",
        principal_minor: Math.round(principal * 100),
        annual_rate_bp: Math.round(rate * 100),
        start_date: byId("settings-interest-start").value,
        end_date: byId("settings-interest-end").value,
        day_basis: Number(byId("settings-interest-basis").value),
        withholding_bp: Math.round(tax * 100),
      };
    }
  }
  if (kind === "recurring") {
    body.title = body.name;
    delete body.name;
    const amount = parseAmount(byId("settings-amount").value);
    if (!(amount > 0)) {
      byId("settings-amount").setCustomValidity("Tutarı 1.234,56 biçiminde, sıfırdan büyük girin.");
      byId("settings-amount").reportValidity();
      return;
    }
    body.amount_minor = Math.round(amount * 100);
    body.frequency = byId("settings-frequency").value;
    body.next_date = byId("settings-next-date").value;
    body.end_date = byId("settings-end-date").value || null;
    body.account_id = Number(byId("settings-recurring-account").value);
    if (!byId("settings-recurring-target").disabled) body.target_account_id = Number(byId("settings-recurring-target").value);
  }
  if (kind === "goals") {
    const target = parseAmount(byId("settings-goal-target").value);
    if (!(target > 0)) {
      byId("settings-goal-target").setCustomValidity("Tutarı 60.000 ya da 60.000,00 biçiminde, sıfırdan büyük girin.");
      byId("settings-goal-target").reportValidity();
      return;
    }
    body.target_minor = Math.round(target * 100);
    body.target_date = byId("settings-goal-date").value || null;
    body.member_id = byId("settings-goal-member").value ? Number(byId("settings-goal-member").value) : null;
    body.account_id = byId("settings-goal-account").value ? Number(byId("settings-goal-account").value) : null;
  }
  if (kind === "categories") {
    body.group_name = byId("settings-group").value.trim();
    body.behavior = byId("settings-behavior").value;
    const rate = body.behavior === "income" ? 0 : parseRate(byId("settings-rate").value);
    if (Number.isNaN(rate)) {
      byId("settings-rate").setCustomValidity("Oranı 0-100 arasında girin, örn. 12 ya da 2,5.");
      byId("settings-rate").reportValidity();
      return;
    }
    if (!byId("settings-rate").disabled) {
      body.rate_bp = rate;
      body.year = planYear();
    }
    if (!byId("settings-family-field").hidden) body.is_family = byId("settings-is-family").value === "family";
    if (body.behavior === "income") body.is_regular = byId("settings-is-regular").checked;
  }
  if (kind === "members" && id && !body.active && settings.members.find((m) => m.id === id)?.active
    && !await confirmAction(`${body.name} pasifleştirilsin mi?\n\nUygulamaya giremez, yeni kayıtlarda seçilemez; geliri ve kişi başına bölünen paydaki yeri gelecek aydan itibaren kalkar. Geçmiş kayıtları korunur, istediğiniz an yeniden etkinleştirebilirsiniz.`)) return;
  const warning = [kind === "accounts" && id && !body.active ? balanceWarning(id) : "", kind === "accounts" && id ? savingWarning(id, body) : "",
    kind === "categories" && id ? reopenWarning(id, body) : ""].filter(Boolean).join(" ");
  if (warning && !await confirmAction(`${warning} Devam edilsin mi?`)) return;
  try {
    await sendSettings(id ? "PUT" : "POST", kind, id, body);
    closeSettingsDialog();
    await refreshAfterSettingsChange();
    // Zam yalnız üyenin gelirine yazılırsa her ay onay bekleyen maaş kaydı eski tutarda kalır.
    const salary = kind === "members" && id && body.monthly_income_minor
      ? (settings.recurring || []).find((r) => r.active && r.transaction_type === "income" && r.member_id === id && r.amount_minor !== body.monthly_income_minor
        && settings.categories.find((c) => c.id === r.category_id)?.is_regular) : null;
    // Ayları tek tek yazılmış üyede yeni tutar yalnız bir sonraki kayda kadar geçerlidir.
    const later = kind === "members" && id && body.income_from
      ? (settings.member_incomes || []).find((row) => row.member_id === id && row.effective_month > body.income_from && row.monthly_income_minor !== body.monthly_income_minor) : null;
    showToast(later ? `Kaydedildi. ${formatMonth(later.effective_month)} ayından sonrası ayrıca yazılmış tutarla sürüyor; “Aylık gelirler”den değiştirebilirsiniz.`
      : salary ? `Kaydedildi. Tekrar eden “${salary.title}” kaydı hâlâ ${formatMoney(salary.amount_minor / 100)}; İşlemler sayfasından güncelleyebilirsiniz.`
      : id ? "Değişiklik kaydedildi." : "Kayıt eklendi.");
  } catch (error) {
    showToast(`Kaydedilemedi: ${error.message}`);
  }
});

byId("settings-delete").addEventListener("click", async () => {
  if (!settingsEditing || !settingsEditing.id) return;
  const { kind, id } = settingsEditing;
  const name = byId("settings-name").value.trim();
  const question = kind === "roles" ? `“${name}” rolü silinsin mi?` : `“${name}” silinsin mi? Kullanılmışsa pasifleştirilir, geçmiş kayıtlar korunur.${kind === "accounts" && balanceWarning(id) ? ` ${balanceWarning(id)}` : ""}`;
  if (!await confirmAction(question)) return;
  try {
    const result = await sendSettings("DELETE", kind, id);
    closeSettingsDialog();
    await refreshAfterSettingsChange();
    showToast(result.deactivated ? "Kayıtlarda kullanıldığı için pasifleştirildi; geçmiş korunuyor." : "Silindi.");
  } catch (error) {
    showToast(`İşlem yapılamadı: ${error.message}`);
  }
});

byId("settings-cancel").addEventListener("click", closeSettingsDialog);
byId("settings-close").addEventListener("click", closeSettingsDialog);
byId("settings-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeSettingsDialog();
});
byId("me-add-goal").addEventListener("click", () => openSettingsDialog("goals", null, { member: currentMember()?.id }));
byId("me-transactions").addEventListener("click", () => {
  const member = currentMember();
  if (member) showTransactions({ member: String(member.id) });
});
byId("add-goal").addEventListener("click", () => openSettingsDialog("goals", null));
byId("goal-entry-cancel").addEventListener("click", closeGoalEntry);
byId("goal-entry-close").addEventListener("click", closeGoalEntry);
byId("goal-entry-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeGoalEntry();
});
byId("goal-entry-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!goalEntryFor) return;
  const amount = parseAmount(byId("goal-entry-amount").value);
  if (!(amount > 0)) {
    byId("goal-entry-amount").setCustomValidity("Tutarı 1.234,56 biçiminde, sıfırdan büyük girin.");
    byId("goal-entry-amount").reportValidity();
    return;
  }
  const direction = Number(byId("goal-entry-direction").value);
  try {
    await sendSettings("POST", "goal_entries", null, { goal_id: goalEntryFor.id, amount_minor: Math.round(amount * 100) * direction,
      entry_date: byId("goal-entry-date").value, note: byId("goal-entry-note").value.trim() });
    closeGoalEntry();
    await refreshAfterSettingsChange();
    showToast(direction > 0 ? "Birikim hedefe eklendi." : "Birikim hedeften düşüldü.");
  } catch (error) {
    showToast(`Kaydedilemedi: ${error.message}`);
  }
});
byId("kasa-add-account").addEventListener("click", () => openSettingsDialog("accounts", null, { kind: "ortak" }));
byId("settings-kind").addEventListener("change", () => {
  // Yeni kart çoğunlukla ekleyenindir; "Ortak" isteyen değiştirir.
  const owner = byId("settings-owner");
  if (settingsEditing && !settingsEditing.id && byId("settings-kind").value === "kredi_karti" && !owner.value && viewerId()
    && [...owner.options].some((option) => option.value === String(viewerId()))) owner.value = String(viewerId());
  togglePaymentDay();
  if (settingsEditing && !settingsEditing.id) byId("settings-is-kasa").checked = byId("settings-kind").value === "ortak";
});
byId("settings-track").addEventListener("change", toggleBalanceFields);
byId("settings-owner").addEventListener("change", togglePaymentDay);
byId("settings-goal-member").addEventListener("change", () => {
  const row = settings.goals.find((goal) => goal.id === settingsEditing?.id);
  fillGoalAccountOptions(row, byId("settings-goal-account").value);
});
byId("settings-interest-enabled").addEventListener("change", toggleInterestFields);
byId("settings-is-kasa").addEventListener("change", toggleInterestFields);
byId("open-distribute").addEventListener("click", openDistribute);
byId("distribute-form").addEventListener("submit", submitDistribute);
byId("distribute-close").addEventListener("click", closeDistribute);
byId("distribute-cancel").addEventListener("click", closeDistribute);
byId("distribute-source").addEventListener("change", () => { fillDistributeAccounts(); updateDistributeSummary(); });
byId("distribute-date").addEventListener("change", renderDistributeRows);
byId("settings-limits").addEventListener("input", (event) => event.target.setCustomValidity(""));
byId("distribute-rows").addEventListener("input", (event) => { event.target.setCustomValidity(""); updateDistributeSummary(); });
["settings-behavior", "settings-is-family"].forEach((id) => byId(id).addEventListener("change", toggleRate));
["settings-income", "settings-income-from", "settings-rate", "settings-opening", "settings-real", "settings-amount", "settings-limit", "settings-kasa-expected", "settings-goal-target", "goal-entry-amount"].forEach((id) => byId(id).addEventListener("input", (event) => event.target.setCustomValidity("")));
