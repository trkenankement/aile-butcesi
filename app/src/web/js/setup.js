// Aile bilgisi ve ilk kurulum sihirbazı.

// --- Aile bilgisi ve ilk kurulum ---
const initialOf = (text) => (Array.from((text || "").trim())[0] || "·").toLocaleUpperCase("tr-TR");

function renderHousehold() {
  const household = settings.household || { name: "Bizim Aile", owner_name: "", setup_completed: true };
  byId("household-name").textContent = household.name;
  byId("household-avatar").textContent = initialOf(household.name);
  const activeMembers = (settings.members || []).filter((member) => member.active).length;
  const activeAccounts = (settings.accounts || []).filter((account) => account.active).length;
  byId("household-meta").textContent = activeMembers || activeAccounts ? `${activeMembers} üye, ${activeAccounts} hesap` : "Aile bütçesi";
  const viewer = (settings.members || []).find((member) => member.id === viewerId());
  const userName = isAdminAccount() ? settings.admin?.name : viewer ? viewer.name : household.owner_name;
  byId("profile-name").textContent = userName || "Kurulum sahibi";
  byId("profile-avatar").textContent = initialOf(userName);
  byId("profile-note").textContent = isAdminAccount() ? "Ayrı yönetici hesabı" : isAdminMember(viewer) ? "Yönetici" : "Aile üyesi";
  byId("switch-user").hidden = !viewer && !isAdminAccount();
  byId("data-panel").hidden = !isAdmin();
  byId("member-note").hidden = !isAdmin();
  // Ayrı yönetici hesabı varsa: o hesapla giren adını ve şifresini değiştirir; her yönetici kaldırabilir.
  byId("admin-panel").hidden = !(settings.admin && seesAll());
  byId("admin-form").hidden = byId("admin-logout").hidden = !isAdminAccount();
  byId("admin-remove").disabled = !(settings.members || []).some((m) => m.active && m.has_pin && isAdminMember(m));
  byId("roles-card").hidden = !isAdmin() || !(settings.roles || []).length;
  applyPermissions();
  renderSettingsPage();
  if (isAdminAccount() && document.activeElement?.id !== "admin-edit-name") byId("admin-edit-name").value = settings.admin?.name || "";
  // Aile tanımlarını değiştiren düğmeler yalnız yetkisi olanda görünür.
  ["family-settings", "category-note", "plan-year-add", "open-distribute", "kasa-expected-link", "scenario-new", "scenario-save", "scenario-reset", "scenario-activate"]
    .forEach((id) => { byId(id).hidden = !canManage(); });
  document.querySelector('.nav-link[data-page="me"] .nav-label').textContent = isAdminAccount() ? "Üye Sayfaları" : "Benim Sayfam";
  const waiting = (settings.join_requests || []).length;
  byId("join-alert").hidden = !waiting;
  byId("join-alert").textContent = `${waiting} katılma isteği`;
  // Üye ve hesap tanımlandıysa kurulum sihirbazı gerekmez; düğme yalnız eksik kurulumda görünür.
  byId("setup-resume").hidden = household.setup_completed || (activeMembers > 0 && activeAccounts > 0);
  showTitle();
  if (settings.app_version) byId("app-version").textContent = `Aile Bütçesi ${settings.app_version}, yerel sürüm`;
}

// Sekmede hangi sayfada olduğunuz da yazar.
function showTitle() {
  document.title = `${byId("page-title").textContent} · ${settings.household?.name || "Aile Bütçesi"}`;
}

let setupStep = 1;
let setupMode = "wizard";
let setupInitialFields = null;
let setupOriginalFields = null;

// Compare with the displayed form (the default family name can be translated),
// but send the original persisted value as the conflict precondition.
function householdEditChanges(initial, current, original) {
  const changes = {}, expected = {};
  for (const key of ["name", "owner_name", "currency"]) {
    if (current[key] !== initial[key]) {
      changes[key] = current[key];
      expected[key] = original[key];
    }
  }
  return Object.keys(changes).length ? { ...changes, expected } : null;
}

const setupError = (message) => showProblem("setup-error", message);

function setupRow(container, fields) {
  const row = makeElement("div", "setup-row");
  const inputs = makeElement("div", "setup-fields");
  inputs.append(...fields);
  row.appendChild(inputs);
  const remove = makeElement("button", "row-action danger");
  remove.appendChild(icon("x"));
  remove.type = "button";
  remove.setAttribute("aria-label", "Satırı kaldır");
  remove.addEventListener("click", () => row.remove());
  row.appendChild(remove);
  byId(container).appendChild(row);
  return row;
}

function labelled(text, control) {
  const label = makeElement("label", "", text);
  label.appendChild(control);
  return label;
}

// `id` verilirse satır var olan üyenindir (kurulumu yapan yönetici); yalnız geliri girilir.
function addSetupMember(name = "", id = null) {
  const nameInput = document.createElement("input");
  nameInput.className = "setup-member-name";
  nameInput.maxLength = 40;
  nameInput.value = name;
  nameInput.readOnly = Boolean(id);
  const income = document.createElement("input");
  income.className = "setup-member-income";
  income.inputMode = "decimal";
  income.autocomplete = "off";
  income.placeholder = "Örn. 45.000";
  const row = setupRow("setup-members", [labelled("Ad", nameInput), labelled(`Aylık gelir (${curName()})`, income)]);
  if (id) {
    row.dataset.id = String(id);
    row.querySelector(".row-action").hidden = true;
  }
}

function setupMemberOptions(select) {
  select.replaceChildren(new Option("Ortak", ""));
  (settings.members || []).filter((member) => member.active).forEach((member) => select.add(new Option(member.name, String(member.id))));
}

function addSetupAccount(name = "", kind = "banka") {
  const nameInput = document.createElement("input");
  nameInput.className = "setup-account-name";
  nameInput.maxLength = 40;
  nameInput.value = name;
  const kindSelect = document.createElement("select");
  kindSelect.className = "setup-account-kind";
  Object.entries(ACCOUNT_KIND_LABELS).forEach(([value, label]) => kindSelect.add(new Option(label, value)));
  kindSelect.value = kind;
  const owner = document.createElement("select");
  owner.className = "setup-account-owner";
  setupMemberOptions(owner);
  const balance = document.createElement("input");
  balance.className = "setup-account-balance";
  balance.inputMode = "decimal";
  balance.autocomplete = "off";
  const day = document.createElement("input");
  day.className = "setup-account-day";
  day.type = "number";
  day.min = "1";
  day.max = "31";
  const balanceLabel = labelled(`Bugünkü bakiye (${curName()})`, balance);
  const dayLabel = labelled("Son ödeme günü", day);
  const statement = document.createElement("input");
  statement.className = "setup-account-statement";
  statement.type = "number";
  statement.min = "1";
  statement.max = "31";
  const statementLabel = labelled("Hesap kesim günü", statement);
  const limit = document.createElement("input");
  limit.className = "setup-account-limit";
  limit.inputMode = "decimal";
  limit.autocomplete = "off";
  limit.placeholder = "Boş bırakılabilir";
  const limitLabel = labelled(`Kart limiti (${curName()})`, limit);
  const applyKind = () => {
    const card = kindSelect.value === "kredi_karti";
    dayLabel.hidden = statementLabel.hidden = limitLabel.hidden = !card;
    balanceLabel.firstChild.textContent = card ? `Güncel kart borcu (${curName()})` : `Bugünkü bakiye (${curName()})`;
    balance.placeholder = card ? "Borç yoksa boş" : "Boş bırakılabilir";
  };
  kindSelect.addEventListener("change", applyKind);
  applyKind();
  setupRow("setup-accounts", [labelled("Hesap adı", nameInput), labelled("Tür", kindSelect), labelled("Sahibi", owner), balanceLabel, statementLabel, dayLabel, limitLabel]);
}

function fillExisting(listId, rows, text) {
  const list = byId(listId);
  list.replaceChildren(...rows.map((row) => makeElement("li", "", text(row))));
  list.hidden = !rows.length;
}

// Kayıtlı üyeler listelenir; geliri henüz formda girilen üye listede yinelenmez.
function fillSetupMembers() {
  const editing = [...byId("setup-members").children].map((row) => Number(row.dataset.id));
  fillExisting("setup-members-existing", (settings.members || []).filter((m) => m.active && !editing.includes(m.id)),
    (m) => `${m.name}, ${formatMoney(m.monthly_income_minor / 100)}`);
}

function refreshSetupCurrencyLabels() {
  byId("setup-members").querySelectorAll(".setup-member-income").forEach((input) => {
    input.closest("label").firstChild.textContent = inLanguage(`Aylık gelir (${curName()})`);
  });
  byId("setup-accounts").querySelectorAll(".setup-account-balance").forEach((input) => {
    const card = input.closest(".setup-row").querySelector(".setup-account-kind").value === "kredi_karti";
    input.closest("label").firstChild.textContent = inLanguage(card ? `Güncel kart borcu (${curName()})` : `Bugünkü bakiye (${curName()})`);
  });
  byId("setup-accounts").querySelectorAll(".setup-account-limit").forEach((input) => {
    input.closest("label").firstChild.textContent = inLanguage(`Kart limiti (${curName()})`);
  });
}

function showSetupStep(step) {
  refreshSetupCurrencyLabels();
  setupStep = step;
  const wizard = setupMode === "wizard";
  document.querySelectorAll("#setup-form [data-step]").forEach((section) => { section.hidden = Number(section.dataset.step) !== step; });
  byId("setup-step-label").textContent = wizard ? `${step} / 4` : "";
  byId("setup-title").textContent = !wizard ? "Aile ayarları"
    : ["Hoş geldiniz", "Aile üyeleri", "Hesaplar ve kartlar", "Bütçe oranları"][step - 1];
  byId("setup-back").hidden = !wizard || step === 1;
  byId("setup-skip").hidden = !wizard;
  byId("setup-next").textContent = !wizard ? "Kaydet" : step === 4 ? "Kurulumu bitir" : "İleri";
  setupError("");
  const activeMembers = (settings.members || []).filter((member) => member.active);
  const activeAccounts = (settings.accounts || []).filter((account) => account.active);
  if (step === 2) {
    const me = activeMembers.find((member) => member.id === viewerId() && !member.monthly_income_minor);
    if (!byId("setup-members").children.length && activeMembers.length <= 1) {
      if (me) addSetupMember(me.name, me.id);
      else if (!activeMembers.length) addSetupMember(byId("setup-owner").value.trim());
      addSetupMember();
    }
    fillSetupMembers();
  }
  if (step === 3) {
    fillExisting("setup-accounts-existing", activeAccounts, (account) => `${account.name}, ${ACCOUNT_KIND_LABELS[account.kind] || account.kind}`);
    byId("setup-accounts").querySelectorAll(".setup-account-owner").forEach((select) => {
      const value = select.value;
      setupMemberOptions(select);
      select.value = value;
    });
    if (!byId("setup-accounts").children.length && !activeAccounts.length) {
      addSetupAccount(inLanguage("Ortak banka hesabı"), "ortak");
      addSetupAccount(inLanguage("Nakit"), "nakit");
    }
  }
  if (step === 4) {
    const groups = new Map();
    categories.filter((category) => category.active).forEach((category) => groups.set(category.group, (groups.get(category.group) || 0) + rateFor(category)));
    const total = [...groups.values()].reduce((sum, rate) => sum + rate, 0);
    const lines = [...groups.entries()].map(([group, rate]) => makeElement("li", "", `${group}: %${Number(rate.toFixed(2))}`));
    if (total < 100) lines.push(makeElement("li", "", `Dağıtılmayan: %${Number((100 - total).toFixed(2))}`));
    byId("setup-categories").replaceChildren(...lines);
  }
  const focus = document.querySelector(`#setup-form [data-step="${step}"] input`);
  (focus || byId("setup-next")).focus();
  // Önceki adımda yazılanlar kaydedildi; yeni adımda henüz bir şey yazılmadı.
  delete byId("setup-dialog").dataset.dirty;
}

function renderCurrencyChoice(id) {
  const input = byId(id);
  const allowed = settings.currency_change_allowed === true;
  input.value = familyCurrency;
  input.disabled = !allowed;
  byId(id + "-note").textContent = allowed
    ? "Yalnız parasal kayıt yokken değiştirilebilir."
    : "Parasal kayıtlar bulunduğu için kilitli. Mevcut tutarlar ve kurlar korunur.";
}

function openSetup(mode) {
  setupMode = mode;
  const household = settings.household || {};
  // Hazır gelen aile adı seçili dilde gösterilir; kullanıcının yazdığı ad olduğu gibi kalır.
  byId("setup-family").value = household.name === "Bizim Aile" ? inLanguage("Bizim Aile") : household.name || "";
  renderCurrencyChoice("setup-currency");
  const session = byId("setup-session");
  session.closest("label").hidden = mode !== "wizard" || !isAdmin();
  byId("setup-demo").closest("p").hidden = !isAdmin() || Boolean(household.setup_completed); // yalnız ilk kurulumda; sonra Ayarlar'dan açılır
  session.replaceChildren(...Array.from(byId("session-minutes").options, (option) => option.cloneNode(true)));
  const fresh = !household.setup_completed && !settings.accounts.length && settings.members.length <= 1 && !transactions.length;
  session.value = String(fresh && household.session_minutes === 720 ? 60 : household.session_minutes);
  byId("setup-owner").value = mode === "wizard"
    ? household.owner_name || (settings.members || []).find((member) => member.id === viewerId())?.name || ""
    : household.owner_name || "";
  setupOriginalFields = { name: household.name || "Bizim Aile", owner_name: household.owner_name || "", currency: household.currency || familyCurrency };
  setupInitialFields = { name: byId("setup-family").value.trim(), owner_name: byId("setup-owner").value.trim(), currency: byId("setup-currency").value };
  byId("setup-members").replaceChildren();
  byId("setup-accounts").replaceChildren();
  const dialog = byId("setup-dialog");
  if (!dialog.open) dialog.showModal();
  showSetupStep(1);
}

const hasIncomeHistory = (memberId) => (settings.member_incomes || []).some((row) => row.member_id === memberId && row.monthly_income_minor > 0);

async function saveSetupMembers() {
  const rows = [...byId("setup-members").children];
  const pending = [];
  for (const row of rows) {
    const name = row.querySelector(".setup-member-name").value.trim();
    const raw = row.querySelector(".setup-member-income").value.trim();
    if (!name && !raw) {
      row.remove();
      continue;
    }
    if (!name) throw new Error("Geliri girilen satıra ad yazın.");
    const income = raw ? parseAmount(raw) : 0;
    if (Number.isNaN(income)) throw new Error(`${name} için geliri 1.234,56 biçiminde girin.`);
    const id = Number(row.dataset.id) || null;
    if (id && !raw) {
      row.remove();
      continue;
    }
    const body = { name, monthly_income_minor: Math.round(income * 100) };
    // Geliri ilk kez yazılan üyede tutar bütün yıl için geçerlidir; yoksa yıllık plan yalnız bu aydan sayardı.
    // Kapatılmış yıl varsa geçmiş aylar değişmez; gelir bu aydan yazılır.
    if (id && !hasIncomeHistory(id) && !(settings.closings || []).length) body.income_from = "2000-01";
    pending.push({ row, id, body });
  }
  if (!pending.length && !(settings.members || []).some((member) => member.active)) throw new Error("En az bir üye ekleyin.");
  for (const { row, id, body } of pending) {
    await sendSettings(id ? "PUT" : "POST", "members", id, body);
    row.remove();
  }
}

async function saveSetupAccounts() {
  const rows = [...byId("setup-accounts").children];
  const pending = [];
  for (const row of rows) {
    const name = row.querySelector(".setup-account-name").value.trim();
    const raw = row.querySelector(".setup-account-balance").value.trim();
    if (!name && !raw) {
      row.remove();
      continue;
    }
    if (!name) throw new Error("Bakiyesi girilen satıra hesap adı yazın.");
    const negative = raw.startsWith("-") || raw.startsWith("−");
    const positive = raw.startsWith("+");
    const typed = raw ? parseAmount(raw.replace(/^[-−+]/, "")) : null;
    if (Number.isNaN(typed)) throw new Error(`${name} için bakiyeyi 1.234,56 biçiminde girin.`);
    const kind = row.querySelector(".setup-account-kind").value;
    // Borcu boş bırakılan kart borçsuzdur ve bugünden izlenir; yoksa kart borcu net varlığa hiç girmez.
    const amount = typed === null && kind === "kredi_karti" ? 0 : typed;
    const owner = row.querySelector(".setup-account-owner").value;
    const body = { name, kind, owner_member_id: owner ? Number(owner) : null, track_balance: amount !== null };
    if (kind === "kredi_karti") {
      const dayOf = (field, label) => {
        const text = row.querySelector(field).value.trim();
        const day = Number(text);
        if (text && (!Number.isInteger(day) || day < 1 || day > 31)) throw new Error(`${name} için ${label} 1 ile 31 arasında olmalıdır.`);
        return text ? day : null;
      };
      body.payment_day = dayOf(".setup-account-day", "ödeme günü");
      body.statement_day = dayOf(".setup-account-statement", "kesim günü");
      const limitRaw = row.querySelector(".setup-account-limit").value.trim();
      const limit = limitRaw ? parseAmount(limitRaw) : null;
      if (Number.isNaN(limit)) throw new Error(`${name} için limiti 50.000 biçiminde girin.`);
      body.credit_limit_minor = limit === null ? null : Math.round(limit * 100);
    }
    if (amount !== null) {
      // Kartta işaretsiz tutar borçtur; fazla ödeme "+" ile girilir.
      const minor = Math.round(amount * 100);
      body.opening_balance_minor = (kind === "kredi_karti" && !positive) || negative ? -minor : minor;
      body.opening_date = settings.today || currentDateValue();
    }
    pending.push({ row, body });
  }
  if (!pending.length && !(settings.accounts || []).some((account) => account.active)) throw new Error("En az bir hesap ekleyin.");
  for (const { row, body } of pending) {
    await sendSettings("POST", "accounts", null, body);
    row.remove();
  }
}

async function submitSetup(event) {
  event.preventDefault();
  const release = holdButtons(byId("setup-next"));
  try {
    if (setupStep === 1) {
      const name = byId("setup-family").value.trim();
      if (!name) throw new Error("Aile adını yazın.");
      const values = { name, owner_name: byId("setup-owner").value.trim(), currency: byId("setup-currency").value };
      if (setupMode === "wizard") {
        if (isAdmin()) values.session_minutes = Number(byId("setup-session").value);
        await saveHousehold(values);
      } else {
        const changes = householdEditChanges(setupInitialFields, values, setupOriginalFields);
        if (changes) await saveHousehold(changes);
        else {
          await loadSettings();
          renderHousehold();
        }
      }
      if (setupMode !== "wizard") {
        byId("setup-dialog").close();
        showToast("Aile bilgisi güncellendi.");
        return;
      }
    } else if (setupStep === 2) {
      await saveSetupMembers();
      await loadSettings();
    } else if (setupStep === 3) {
      await saveSetupAccounts();
      await loadSettings();
    } else {
      await saveHousehold({ setup_completed: true });
      byId("setup-dialog").close();
      // Üyeler tanımlandı; giriş ekranı açılır.
      reloadPage();
      return;
    }
    release();  // giriş kutusu olmayan son adımda odak bu düğmeye verilir
    showSetupStep(setupStep + 1);
  } catch (error) {
    await loadSettings().catch(() => {});
    renderSummary();
    // Kaydedilenler formdan çıkar; "mevcut" listesi yeniden çizilir ki kaybolmuş gibi görünmesin.
    if (setupStep === 2) fillSetupMembers();
    if (setupStep === 3) fillExisting("setup-accounts-existing", (settings.accounts || []).filter((a) => a.active), (a) => `${a.name}, ${ACCOUNT_KIND_LABELS[a.kind] || a.kind}`);
    setupError(error.message);
  } finally {
    release();
  }
}

// Sayfa açık kaldıkça saatte bir denenir; sunucu gereksiz istekleri kendisi atlar (başarıda 3 saat, hatada 15 dakika).
window.setInterval(() => {
  if (settings.household && settings.household.auto_fx !== false) fetchMarket(true);
}, 60 * 60 * 1000);

async function saveHousehold(body) {
  const response = await fetch("api/household", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 409 && result.code !== "household_conflict" && body.currency && body.currency !== familyCurrency) {
      settings.currency_change_allowed = false;
      renderCurrencyChoice("settings-currency");
      renderCurrencyChoice("setup-currency");
    }
    throw new Error(result.error || "Kaydedilemedi.");
  }
  settings.household = result;
  setCurrency(result.currency);
  renderHousehold();
}

// Kurulum yalnız hiç kayıt yokken kendiliğinden açılır; kayıt varsa üst çubuktaki "Kurulumu tamamla" ile açılır.
function maybeStartSetup() {
  // Kurulumda yalnız yönetici üye eklenmiş olabilir; o da "boş" sayılır.
  const empty = (settings.members || []).length <= 1 && !(settings.accounts || []).length && !transactions.length && isAdmin();
  if (settings.household && !settings.household.setup_completed && empty && !tabStore.getItem("setup-later")) openSetup("wizard");
}
