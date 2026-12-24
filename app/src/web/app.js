const money = new Intl.NumberFormat("tr-TR", {
  style: "currency",
  currency: "TRY",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2
});

// Üyeler, hesaplar ve kategoriler sunucudaki tablolardan yüklenir (/api/settings).
let settings = { members: [], accounts: [], categories: [] };
let members = [];
let categories = [];

const BEHAVIOR_LABELS = {
  expense: "Harcama",
  donation: "Bağış / gider",
  reserve: "Tasarruf rezervi",
  investment_allocation: "Yatırım tahsisi",
  personal_goal: "Kişisel hedef",
  income: "Gelir"
};
const ACCOUNT_KIND_LABELS = {
  nakit: "Nakit",
  banka: "Banka hesabı",
  ortak: "Ortak hesap",
  kredi_karti: "Kredi kartı",
  birikim: "Birikim / vadeli",
  yatirim: "Yatırım hesabı"
};

let portfolioData = { assets: [], value_minor: 0, cost_minor: 0, unrealized_minor: 0, realized_minor: 0, income_minor: 0, fees_minor: 0, missing_price: [], latest_price_date: null };

// Harcama ve bağış kategorileri "harcanabilir" bütçeyi oluşturur; rezerv, yatırım ve
// kişisel hedef tahsisleri ayrılır ve kalan bütçeye dahil edilmez.
const SPENDING_BEHAVIORS = new Set(["expense", "donation"]);
const isSpending = (category) => SPENDING_BEHAVIORS.has(category.behavior);

function applySettings(data) {
  settings = data;
  renderHousehold();
  members = data.members.map((member) => ({ ...member, income: member.monthly_income_minor / 100 }));
  categories = data.categories
    .filter((category) => category.behavior !== "income")
    .map((category) => ({ ...category, group: category.group_name, type: BEHAVIOR_LABELS[category.behavior], rate: category.rate_bp / 100 }));
}

// Bütçede gösterilen kategoriler: etkin olanlar ve bu ay harcaması olan pasifler.
function budgetCategories() {
  return categories.filter((category) => category.active || categorySpent(category.name) > 0);
}
// Kategori adından simge; yeni kategoriler de anahtar kelimeyle eşleşir.
const CATEGORY_ICONS = [
  [/kira|aidat|konut|ev içi|tamirat/, "home"],
  [/mutfak|market|gıda/, "shopping-cart"],
  [/fatura|elektrik|doğalgaz|internet|telefon/, "bolt"],
  [/ulaşım|araç|akaryakıt|yakıt|otobüs/, "car"],
  [/eğitim|okul|kurs|kitap/, "school"],
  [/kedi|köpek|evcil/, "cat"],
  [/harçlık|çocuk/, "mood-smile"],
  [/bakım|kuaför|giyim/, "user-circle"],
  [/tatil|eğlence|sinema|seyahat/, "beach"],
  [/yemek|restoran|kahve/, "tools-kitchen-2"],
  [/spor|hobi/, "barbell"],
  [/burs|bağış|zekat|zekât|yardım/, "heart-handshake"],
  [/sağlık|acil/, "heart-plus"],
  [/yatırım/, "chart-line"],
  [/hedef/, "target-arrow"],
  [/birikim/, "pig-money"],
  [/hediye/, "gift"],
  [/sigorta|vergi/, "shield-check"],
  [/abonelik/, "repeat"],
  [/maaş|düzenli gelir/, "briefcase"],
  [/gelir/, "coin"]
];
const categoryIconName = (name) => {
  const lower = (name || "").toLocaleLowerCase("tr-TR");
  const match = CATEGORY_ICONS.find(([pattern]) => pattern.test(lower));
  return match ? match[1] : "tag";
};
function categoryBadge(name, type = "expense", refund = false) {
  const badge = makeElement("span", `cat-icon${type === "income" || refund ? " in" : ""}`);
  badge.appendChild(icon(type === "transfer" ? "arrows-exchange" : refund ? "arrow-back-up" : categoryIconName(name)));
  return badge;
}

const monthNames = { oca: 1, şub: 2, mar: 3, nis: 4, may: 5, haz: 6, tem: 7, ağu: 8, eyl: 9, eki: 10, kas: 11, ara: 12 };
const currentDate = new Date();
let selectedMonth = `${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, "0")}`;
let transactions = [];
let transactionsLoaded = false;
let editingId = null;
let editingTransaction = null;

function normalizeDate(value) {
  const date = String(value);
  if (/^\d{4}-\d{2}-\d{2}$/.test(date)) return date;
  const legacyDate = date.match(/^(\d{1,2})\s+([\p{L}.]+)\s+(\d{4})$/u);
  if (!legacyDate) return "";
  const month = monthNames[legacyDate[2].replace(".", "").toLocaleLowerCase("tr-TR")];
  if (!month) return "";
  return `${legacyDate[3]}-${String(month).padStart(2, "0")}-${legacyDate[1].padStart(2, "0")}`;
}

function formatDate(value) {
  const normalized = normalizeDate(value);
  if (!normalized) return String(value);
  const [year, month, day] = normalized.split("-").map(Number);
  return new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "short", year: "numeric" }).format(new Date(year, month - 1, day));
}

function formatMonth(value) {
  const [year, month] = value.split("-").map(Number);
  return new Intl.DateTimeFormat("tr-TR", { month: "long", year: "numeric" }).format(new Date(year, month - 1, 1));
}

function compareNewestFirst(a, b) {
  const byDate = normalizeDate(b.date).localeCompare(normalizeDate(a.date));
  return byDate || (b.id || 0) - (a.id || 0);
}

function transactionsForSelectedMonth() {
  return transactions
    .filter((transaction) => normalizeDate(transaction.date).slice(0, 7) === selectedMonth)
    .sort(compareNewestFirst);
}

// Üyenin o ay geçerli düzenli geliri (TL): gelir geçmişindeki o aya kadarki son kayıt.
function expectedIncomeFor(member, month) {
  const history = (settings.member_incomes || []).filter((row) => row.member_id === member.id);
  if (!history.length) return member.active ? member.monthly_income_minor / 100 : 0;
  const valid = history.filter((row) => row.effective_month <= month);
  return valid.length ? valid[valid.length - 1].monthly_income_minor / 100 : 0;
}
// Pasif üyenin geliri ayrıldığı ayın sonrasında 0'dır (geçmişte kayıtlı); geçmiş aylar değişmez.
const expectedIncome = (month = selectedMonth) => members.reduce((sum, member) => sum + expectedIncomeFor(member, month), 0);
// İade, eksi tutarlı gider olarak saklanır; kategori harcamasından düşer.
const isRefund = (transaction) => transaction.type === "expense" && transaction.amount < 0;
const isRegular = (transaction) => transaction.category === "Düzenli gelir";
const recordedRegular = () => transactionsForSelectedMonth().filter((t) => t.type === "income" && isRegular(t)).reduce((sum, t) => sum + t.amount, 0);
const yearMonths = (year) => Array.from({ length: 12 }, (_, index) => `${year}-${String(index + 1).padStart(2, "0")}`);
const expectedAnnualIncome = (year = monthYear()) => yearMonths(year).reduce((sum, month) => sum + expectedIncome(month), 0);


// Aylık tahsis gerçekleşen gelire göre yapılır; ay içinde hiç gelir girilmediyse beklenen gelir kullanılır.
// İçinde bulunulan ve gelecek aylarda her üye için: maaşı girildiyse girilen, girilmediyse beklenen tutar.
// Geçmiş aylarda gelir girildiyse yalnız girilenler sayılır; hiç girilmediyse beklenen gelir kullanılır.
// Ek gelirler her durumda üstüne eklenir.
function budgetBase(month = selectedMonth) {
  const income = transactions.filter((t) => t.type === "income" && normalizeDate(t.date).slice(0, 7) === month);
  const pastMonth = month < (settings.today || currentDateValue()).slice(0, 7);
  if (pastMonth) {
    const actual = income.reduce((sum, t) => sum + t.amount, 0);
    return actual > 0 ? { amount: actual, planned: false } : { amount: expectedIncome(month), planned: true };
  }
  let amount = income.filter((t) => !isRegular(t)).reduce((sum, t) => sum + t.amount, 0);
  let planned = false;
  const counted = new Set();
  members.forEach((member) => {
    counted.add(member.id);
    const regular = income.filter((t) => isRegular(t) && t.memberId === member.id).reduce((sum, t) => sum + t.amount, 0);
    const expected = expectedIncomeFor(member, month);
    if (regular > 0) amount += regular;
    else if (expected > 0) { amount += expected; planned = true; }
  });
  amount += income.filter((t) => isRegular(t) && !counted.has(t.memberId)).reduce((sum, t) => sum + t.amount, 0);
  return { amount, planned };
}

function monthlyIncome() {
  return transactionsForSelectedMonth()
    .filter((transaction) => transaction.type === "income")
    .reduce((sum, transaction) => sum + transaction.amount, 0);
}

async function loadSettings() {
  const response = await fetch("/api/settings");
  if (response.status === 401) location.reload();
  if (!response.ok) throw new Error("Ayarlar yüklenemedi");
  const data = await response.json();
  // Sunucu yeniden başladıysa oturum düşmüştür; giriş ekranı yeniden açılır.
  if (session.member_id !== null && session.member_id !== undefined && data.viewer_id !== session.member_id) location.reload();
  applySettings(data);
  populateFormOptions();
}

async function loadPersistedTransactions() {
  try {
    const response = await fetch("/api/transactions");
    if (!response.ok) throw new Error("Kayıtlar yüklenemedi");
    const saved = await response.json();
    transactions = saved.map((transaction) => ({
      id: transaction.id,
      title: transaction.title,
      category: transaction.category,
      categoryId: transaction.category_id,
      member: transaction.member_name,
      memberId: transaction.member_id,
      account: transaction.account_name,
      accountId: transaction.account_id,
      targetAccount: transaction.target_account_name || "",
      targetAccountId: transaction.target_account_id,
      recurringId: transaction.recurring_id,
      splitGroup: transaction.split_group,
      refundOf: transaction.refund_of,
      installmentGroup: transaction.installment_group,
      installmentNo: transaction.installment_no,
      installmentCount: transaction.installment_count,
      family: Boolean(transaction.is_family),
      // Başkasının paylaşmadığı harcamalar: yalnız ay, üye ve kategori toplamı gelir.
      private: Boolean(transaction.private),
      date: normalizeDate(transaction.transaction_date),
      amount: transaction.amount_minor / 100,
      type: transaction.transaction_type
    }));
    transactionsLoaded = true;
    renderSummary();
  } catch (error) {
    transactionsLoaded = false;
    byId("transaction-data-source").textContent = "Sunucuya bağlanılamadı";
    console.error("Kalıcı işlem kayıtları yüklenemedi.", error);
  }
}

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
  byId("profile-note").textContent = isAdminAccount() ? "Yönetici hesabı" : "Kayıtlar bu bilgisayarda";
  byId("switch-user").hidden = !viewer && !isAdminAccount();
  byId("data-panel").hidden = !isAdmin();
  byId("member-note").hidden = !isAdmin();
  byId("admin-panel").hidden = !isAdminAccount();
  if (isAdminAccount() && document.activeElement?.id !== "admin-edit-name") byId("admin-edit-name").value = settings.admin?.name || "";
  // Aile tanımlarını değiştiren düğmeler yalnız yetkisi olanda görünür.
  ["family-settings", "category-note", "open-distribute", "kasa-expected-link", "scenario-new", "scenario-save", "scenario-reset", "scenario-activate"]
    .forEach((id) => { byId(id).hidden = !canManage(); });
  document.querySelector('.nav-link[data-page="me"] .nav-label').textContent = isAdminAccount() ? "Üye Sayfaları" : "Benim Sayfam";
  const waiting = (settings.join_requests || []).length;
  byId("join-alert").hidden = !waiting;
  byId("join-alert").textContent = `${waiting} katılma isteği`;
  // Üye ve hesap tanımlandıysa kurulum sihirbazı gerekmez; düğme yalnız eksik kurulumda görünür.
  byId("setup-resume").hidden = household.setup_completed || (activeMembers > 0 && activeAccounts > 0);
  document.title = `${household.name} · Aile Bütçesi`;
  if (settings.app_version) byId("app-version").textContent = `Aile Bütçesi ${settings.app_version}, yerel sürüm`;
}

let setupStep = 1;
let setupMode = "wizard";

function setupError(message) {
  byId("setup-error").textContent = message;
  byId("setup-error").hidden = !message;
}

function setupRow(container, fields) {
  const row = makeElement("div", "setup-row");
  fields.forEach((field) => row.appendChild(field));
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

function addSetupMember(name = "") {
  const nameInput = document.createElement("input");
  nameInput.className = "setup-member-name";
  nameInput.maxLength = 40;
  nameInput.value = name;
  const income = document.createElement("input");
  income.className = "setup-member-income";
  income.inputMode = "decimal";
  income.autocomplete = "off";
  income.placeholder = "Örn. 45.000";
  setupRow("setup-members", [labelled("Ad", nameInput), labelled("Aylık gelir (TL)", income)]);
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
  const balanceLabel = labelled("Bugünkü bakiye (TL)", balance);
  const dayLabel = labelled("Kart ödeme günü", day);
  const applyKind = () => {
    const card = kindSelect.value === "kredi_karti";
    dayLabel.hidden = !card;
    balanceLabel.firstChild.textContent = card ? "Güncel kart borcu (TL)" : "Bugünkü bakiye (TL)";
    balance.placeholder = card ? "Borç yoksa boş" : "Boş bırakılabilir";
  };
  kindSelect.addEventListener("change", applyKind);
  applyKind();
  setupRow("setup-accounts", [labelled("Hesap adı", nameInput), labelled("Tür", kindSelect), labelled("Sahibi", owner), balanceLabel, dayLabel]);
}

function fillExisting(listId, rows, text) {
  const list = byId(listId);
  list.replaceChildren(...rows.map((row) => makeElement("li", "", text(row))));
  list.hidden = !rows.length;
}

function showSetupStep(step) {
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
    fillExisting("setup-members-existing", activeMembers, (member) => `${member.name}, ${formatMoney(member.monthly_income_minor / 100)}`);
    if (!byId("setup-members").children.length && !activeMembers.length) addSetupMember(byId("setup-owner").value.trim());
  }
  if (step === 3) {
    fillExisting("setup-accounts-existing", activeAccounts, (account) => `${account.name}, ${ACCOUNT_KIND_LABELS[account.kind] || account.kind}`);
    byId("setup-accounts").querySelectorAll(".setup-account-owner").forEach((select) => {
      const value = select.value;
      setupMemberOptions(select);
      select.value = value;
    });
    if (!byId("setup-accounts").children.length && !activeAccounts.length) {
      addSetupAccount("Ortak banka hesabı", "ortak");
      addSetupAccount("Nakit", "nakit");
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
  if (focus) focus.focus();
}

function openSetup(mode) {
  setupMode = mode;
  const household = settings.household || {};
  byId("setup-family").value = household.name || "";
  byId("setup-owner").value = household.owner_name || "";
  byId("setup-members").replaceChildren();
  byId("setup-accounts").replaceChildren();
  const dialog = byId("setup-dialog");
  if (!dialog.open) dialog.showModal();
  showSetupStep(1);
}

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
    pending.push({ row, body: { name, monthly_income_minor: Math.round(income * 100) } });
  }
  if (!pending.length && !(settings.members || []).some((member) => member.active)) throw new Error("En az bir üye ekleyin.");
  for (const { row, body } of pending) {
    await sendSettings("POST", "members", null, body);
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
    const amount = raw ? parseAmount(raw.replace(/^[-−+]/, "")) : null;
    if (Number.isNaN(amount)) throw new Error(`${name} için bakiyeyi 1.234,56 biçiminde girin.`);
    const kind = row.querySelector(".setup-account-kind").value;
    const owner = row.querySelector(".setup-account-owner").value;
    const body = { name, kind, owner_member_id: owner ? Number(owner) : null, track_balance: amount !== null };
    if (kind === "kredi_karti") {
      const dayRaw = row.querySelector(".setup-account-day").value.trim();
      const day = Number(dayRaw);
      if (dayRaw && (!Number.isInteger(day) || day < 1 || day > 31)) throw new Error(`${name} için ödeme günü 1 ile 31 arasında olmalıdır.`);
      if (dayRaw) body.payment_day = day;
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
  const button = byId("setup-next");
  button.disabled = true;
  try {
    if (setupStep === 1) {
      const name = byId("setup-family").value.trim();
      if (!name) throw new Error("Aile adını yazın.");
      await saveHousehold({ name, owner_name: byId("setup-owner").value.trim() });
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
      location.reload();
      return;
    }
    showSetupStep(setupStep + 1);
  } catch (error) {
    await loadSettings().catch(() => {});
    renderSummary();
    // Kaydedilenler formdan çıkar; "mevcut" listesi yeniden çizilir ki kaybolmuş gibi görünmesin.
    if (setupStep === 2) fillExisting("setup-members-existing", (settings.members || []).filter((m) => m.active), (m) => `${m.name}, ${formatMoney(m.monthly_income_minor / 100)}`);
    if (setupStep === 3) fillExisting("setup-accounts-existing", (settings.accounts || []).filter((a) => a.active), (a) => `${a.name}, ${ACCOUNT_KIND_LABELS[a.kind] || a.kind}`);
    setupError(error.message);
  } finally {
    button.disabled = false;
  }
}

// Sayfa açık kaldıkça saatte bir denenir; sunucu gereksiz istekleri kendisi atlar (başarıda 3 saat, hatada 15 dakika).
window.setInterval(() => {
  if (settings.household && settings.household.auto_fx !== false) fetchMarket(true);
}, 60 * 60 * 1000);

async function saveHousehold(body) {
  const response = await fetch("/api/household", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Kaydedilemedi.");
  settings.household = result;
  renderHousehold();
}

// Kurulum yalnız hiç kayıt yokken kendiliğinden açılır; kayıt varsa üst çubuktaki "Kurulumu tamamla" ile açılır.
function maybeStartSetup() {
  const empty = !(settings.members || []).length && !(settings.accounts || []).length && !transactions.length;
  if (settings.household && !settings.household.setup_completed && empty && !sessionStorage.getItem("setup-later")) openSetup("wizard");
}

// --- Yıllık rapor ---
let reportYear = null;
let reportData = null;
const MONTH_SHORT = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];
const reportPageActive = () => byId("page-reports").classList.contains("active");

function changeText(current, previous, hasPrevious) {
  if (!hasPrevious) return "Önceki yıl kaydı yok";
  if (!previous) return `Önceki yıl net ${formatMoney(0)}`;
  const change = (current - previous) / Math.abs(previous) * 100;
  return `Önceki yıla göre ${change >= 0 ? "+" : "−"}%${Math.abs(change).toLocaleString("tr-TR", { maximumFractionDigits: 1 })}`;
}

let reportRequest = 0;
async function loadReport() {
  const year = reportYear || Number((settings.today || currentDateValue()).slice(0, 4));
  const request = ++reportRequest;
  try {
    const response = await fetch(`/api/reports/${year}`);
    if (!response.ok) throw new Error("Rapor yüklenemedi");
    const data = await response.json();
    // Yıl hızlıca değiştirilirse yalnız en son isteğin yanıtı gösterilir.
    if (request !== reportRequest) return;
    reportData = data;
    renderReport();
  } catch (error) {
    console.error(error);
    if (request === reportRequest) showToast("Rapor yüklenemedi; sunucunun çalıştığını kontrol edin.");
  }
}

function renderReport() {
  const report = reportData;
  if (!report) return;
  const select = byId("report-year");
  select.replaceChildren(...report.years.slice().reverse().map((year) => new Option(String(year), String(year))));
  select.value = String(report.year);
  byId("report-title").textContent = `${report.year} yıllık raporu${report.closed ? " (kapalı yıl)" : ""}`;
  byId("report-csv").href = `/api/reports/${report.year}.csv`;
  byId("report-csv").hidden = false;
  const money = (minor) => formatMoney(minor / 100);
  byId("report-income").textContent = money(report.income_minor);
  byId("report-income-foot").textContent = changeText(report.income_minor, report.previous_income_minor, report.previous_has_records);
  byId("report-expense").textContent = money(report.expense_minor);
  byId("report-expense-foot").textContent = changeText(report.expense_minor, report.previous_expense_minor, report.previous_has_records);
  byId("report-net").textContent = formatMoneySigned(report.net_minor / 100);
  byId("report-net").className = `stat-value ${report.net_minor < 0 ? "negative" : ""}`;
  const share = report.income_minor > 0 ? Math.abs(report.net_minor / report.income_minor * 100).toLocaleString("tr-TR", { maximumFractionDigits: 1 }) : "";
  byId("report-net-foot").textContent = !report.income_minor ? "Bu yıl gelir kaydı yok"
    : report.net_minor >= 0 ? `Gelirin %${share} kadarı harcanmadı` : `Gelirden %${share} fazla harcandı`;
  const inv = report.investments;
  byId("report-invested").textContent = formatMoneySigned((inv.buy_minor - inv.sell_minor) / 100);
  byId("report-invested-foot").textContent = `Alım ${money(inv.buy_minor)}, satış ${money(inv.sell_minor)}, temettü ${money(inv.income_minor)}`;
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
    addCell(row, "Bu yıl gider kaydı yok.", "muted-cell").colSpan = 6;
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
    addCell(row, change === null ? "—" : `${change >= 0 ? "+" : "−"}%${Math.abs(change).toLocaleString("tr-TR", { maximumFractionDigits: 0 })}`, "align-right");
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
    label.appendChild(makeElement("small", "", `${formatDate(item.transaction_date)}, ${item.category}`));
    if (item.net_minor !== item.amount_minor) label.querySelector("small").textContent += `, iade sonrası (ilk tutar ${money(item.amount_minor)})`;
    li.append(label, makeElement("strong", "", money(item.net_minor)));
    return li;
  }));
  if (!report.top_expenses.length) top.appendChild(makeElement("li", "muted-cell", "Bu yıl gider kaydı yok."));
}

// Gruplanmış aylık çubuklar: gelir ve gider yan yana, tek eksen, ızgara silik.
function renderReportChart(report) {
  const box = byId("report-chart");
  const ns = "http://www.w3.org/2000/svg";
  // Genişlik kutuya göre seçilir ki dar ekranda yazılar küçülmesin.
  const width = Math.max(300, Math.min(1200, Math.round(box.clientWidth || 720)));
  const height = width < 500 ? 200 : 230, left = width < 500 ? 52 : 64, right = 6, top = 12, bottom = 28;
  const plotW = width - left - right, plotH = height - top - bottom;
  const max = Math.max(1, ...report.months.flatMap((m) => [m.income_minor, Math.max(0, m.expense_minor)]));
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
  for (let value = 0; value <= ceiling + 1; value += step) {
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
  if (value >= 1_000_000) return `₺${(value / 1_000_000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} mn`;
  if (value >= 1000) return `₺${(value / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} bin`;
  return `₺${value.toLocaleString("tr-TR", { maximumFractionDigits: 0 })}`;
}

function showReportTooltip(event, month, index) {
  const tip = byId("report-tooltip");
  tip.replaceChildren(makeElement("strong", "", `${MONTH_SHORT[index]} ${reportData.year}`),
    makeElement("span", "", `Gelir ${formatMoney(month.income_minor / 100)}`),
    makeElement("span", "", `Gider ${formatMoney(month.expense_minor / 100)}`),
    makeElement("span", "", `Fark ${formatMoneySigned((month.income_minor - month.expense_minor) / 100)}`));
  tip.hidden = false;
  const panel = byId("report-chart").parentElement.getBoundingClientRect();
  const x = Math.min(event.clientX - panel.left + 12, panel.width - 170);
  tip.style.left = `${Math.max(0, x)}px`;
  tip.style.top = `${event.clientY - panel.top + 12}px`;
}

const byId = (id) => document.getElementById(id);
const monthYear = () => Number(selectedMonth.slice(0, 4));
let planChoice = null;  // Yıllık Plan'da seçilen yıl; boşsa seçili ayın yılı
const planYear = () => planChoice || monthYear();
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
  return category.active ? yearRate(category, year) : 0;
}
const totalAllocated = () => categories.reduce((sum, category) => sum + budgetBase().amount * rateFor(category) / 100, 0);
const spendableAllocated = () => categories.filter(isSpending).reduce((sum, category) => sum + budgetBase().amount * rateFor(category) / 100, 0);
const reservedAllocated = () => totalAllocated() - spendableAllocated();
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

function renderBudget() {
  const list = byId("budget-list");
  list.replaceChildren();
  const base = budgetBase().amount;
  const groups = new Map();
  budgetCategories().forEach((category) => {
    if (!groups.has(category.group)) groups.set(category.group, []);
    groups.get(category.group).push(category);
  });
  groups.forEach((items, group) => {
    const head = makeElement("div", "budget-head", group);
    head.appendChild(makeElement("span", "", formatMoney(items.reduce((sum, item) => sum + base * rateFor(item) / 100, 0))));
    list.appendChild(head);
    items.forEach((category) => list.appendChild(budgetRow(category, base * rateFor(category) / 100)));
  });
}

function budgetRow(category, target) {
  const row = makeElement("div", "budget-row");
  const name = makeElement("div", "budget-name", category.name);
  const track = makeElement("div", "bar-track");
  const amount = makeElement("div", "budget-amount");
  if (isSpending(category)) {
    const spent = categorySpent(category.name);
    const over = spent > target;
    const ratio = Math.max(0, target ? Math.min(100, spent / target * 100) : (spent > 0 ? 100 : 0));
    const fill = makeElement("div", `bar-fill${over ? " over" : ratio > 80 ? " warn" : ""}`);
    fill.style.width = `${ratio}%`;
    track.appendChild(fill);
    track.setAttribute("role", "img");
    track.setAttribute("aria-label", over ? `Bütçe ${formatMoney(spent - target)} aşıldı` : `Bütçenin %${Math.round(ratio)} kadarı kullanıldı`);
    amount.appendChild(makeElement("strong", over ? "over-text" : "", formatMoney(spent)));
    amount.appendChild(document.createTextNode(` / ${formatMoney(target)}`));
  } else {
    const fill = makeElement("div", "bar-fill reserved");
    fill.style.width = target ? "100%" : "0%";
    track.appendChild(fill);
    amount.appendChild(makeElement("strong", "", formatMoney(target)));
    amount.appendChild(document.createTextNode(" ayrıldı"));
  }
  row.append(categoryBadge(category.name), name, track, amount);
  return row;
}

// Günlere ayrılmış hareket listesi; gün başlığında o günün gelir eksi gider farkı durur.
// ---- İşlem arama ve filtre ----
const PAGE_SIZE = 200;
const emptyFilter = () => ({ text: "", scope: "month", account: "", member: "", category: "", type: "", from: "", to: "", min: "", max: "" });
const FILTER_FIELDS = Object.keys(emptyFilter());
let txFilter = emptyFilter();
let txShown = PAGE_SIZE;

// Türkçe harfler sade yazılsa da bulunur: "dogalgaz", "Doğalgaz" ile eşleşir.
const searchFold = (text) => String(text).toLocaleLowerCase("tr-TR").normalize("NFD").replace(/\p{Mn}/gu, "").replace(/ı/g, "i");

const filterActive = () => FILTER_FIELDS.some((key) => (key === "scope" ? txFilter.scope !== "month" : txFilter[key] !== ""));

function filteredTransactions() {
  const words = searchFold(txFilter.text).split(/\s+/).filter(Boolean);
  const min = parseAmount(txFilter.min);
  const max = parseAmount(txFilter.max);
  const { scope, from, to, type } = txFilter;
  const account = Number(txFilter.account);
  return transactions.filter((t) => {
    if (scope === "month" && t.date.slice(0, 7) !== selectedMonth) return false;
    // Toplam satırı ayın tamamını kapsar; aralığa ay olarak bakılır ve tutar aramasına girmez.
    const precision = t.private ? 7 : 10;
    if (scope === "range" && ((from && t.date.slice(0, precision) < from.slice(0, precision)) || (to && t.date.slice(0, precision) > to.slice(0, precision)))) return false;
    if (t.private && (!Number.isNaN(min) || !Number.isNaN(max))) return false;
    if (type === "refund" ? !isRefund(t) : type && t.type !== type) return false;
    if (account && t.accountId !== account && t.targetAccountId !== account) return false;
    if (txFilter.member && t.memberId !== Number(txFilter.member)) return false;
    if (txFilter.category && t.categoryId !== Number(txFilter.category)) return false;
    const amount = Math.abs(t.amount);
    if (amount < min || amount > max) return false;
    if (!words.length) return true;
    const haystack = searchFold([t.title, t.category, t.member, t.account, t.targetAccount, formatMoney(amount), amount.toFixed(2).replace(".", ",")].join(" "));
    return words.every((word) => haystack.includes(word));
  }).sort(compareNewestFirst);
}

// Listenin üstündeki toplamlar. Hesap seçiliyse transferler giren ve çıkan diye ayrılır.
function filterSummary(rows) {
  if (!rows.length) return filterActive() ? "0 kayıt" : "";
  const account = Number(txFilter.account);
  const total = (test) => rows.filter(test).reduce((sum, t) => sum + t.amount, 0);
  const parts = [`${rows.length} kayıt`];
  const add = (label, value) => { if (Math.abs(value) >= 0.005) parts.push(`${label} ${formatMoney(value)}`); };
  add("harcama", total((t) => t.type === "expense"));
  add("gelir", total((t) => t.type === "income"));
  if (account) {
    add("gelen transfer", total((t) => t.type === "transfer" && t.targetAccountId === account));
    add("giden transfer", total((t) => t.type === "transfer" && t.accountId === account));
  } else {
    add("transfer", total((t) => t.type === "transfer"));
  }
  return parts.join(", ");
}

function filterHeading() {
  if (txFilter.scope === "month") return formatMonth(selectedMonth);
  if (txFilter.scope === "all") return "Bütün aylar";
  const { from, to } = txFilter;
  if (from && to) return `${formatDate(from)} – ${formatDate(to)}`;
  return from ? `${formatDate(from)} sonrası` : to ? `${formatDate(to)} öncesi` : "Tarih aralığı";
}

function fillFilterSelect(id, groups, value) {
  const select = byId(id);
  select.replaceChildren(select.options[0]);
  groups.forEach(([label, rows]) => {
    if (!rows.length) return;
    const parent = label ? select.appendChild(Object.assign(document.createElement("optgroup"), { label })) : select;
    rows.forEach((row) => parent.appendChild(new Option(row.name, String(row.id))));
  });
  select.value = value;
}

// Filtre seçenekleri pasif kayıtları da içerir; eski işlemler onlarla bulunur.
function fillFilterOptions() {
  fillFilterSelect("filter-account", Object.entries(ACCOUNT_KIND_LABELS).map(([kind, label]) => [label, settings.accounts.filter((a) => a.kind === kind)]), txFilter.account);
  fillFilterSelect("filter-member", [["", settings.members]], txFilter.member);
  const groups = new Map();
  settings.categories.forEach((category) => {
    if (!groups.has(category.group_name)) groups.set(category.group_name, []);
    groups.get(category.group_name).push(category);
  });
  fillFilterSelect("filter-category", [...groups], txFilter.category);
}

function renderFiltered() {
  const amounts = byId("filter-amount-toggle").getAttribute("aria-expanded") === "true";
  byId("filter-range").hidden = txFilter.scope !== "range";
  byId("filter-amounts").hidden = !amounts;
  byId("filter-extra").hidden = !amounts && txFilter.scope !== "range";
  byId("filter-clear").hidden = !filterActive();
  renderTransactions("all-transactions", undefined, true);
}

function setFilter(values) {
  txFilter = { ...emptyFilter(), ...values };
  FILTER_FIELDS.forEach((key) => { byId(`filter-${key}`).value = txFilter[key]; });
  byId("filter-amount-toggle").setAttribute("aria-expanded", String(Boolean(txFilter.min || txFilter.max)));
  txShown = PAGE_SIZE;
  renderFiltered();
}

// Başka sayfalardan "bu hesabın işlemleri" gibi bağlantılar için.
function showTransactions(values) {
  setFilter(values);
  showPage("transactions");
}

FILTER_FIELDS.forEach((key) => byId(`filter-${key}`).addEventListener("input", (event) => {
  txFilter[key] = event.target.value;
  txShown = PAGE_SIZE;
  renderFiltered();
}));
byId("filter-clear").addEventListener("click", () => setFilter({}));
byId("filter-toggle").addEventListener("click", (event) => {
  const open = byId("filter-fields").classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
byId("filter-amount-toggle").addEventListener("click", (event) => {
  const open = event.currentTarget.getAttribute("aria-expanded") !== "true";
  event.currentTarget.setAttribute("aria-expanded", String(open));
  // Kapanan alan gizli bir filtre bırakmaz.
  if (!open) {
    txFilter.min = txFilter.max = byId("filter-min").value = byId("filter-max").value = "";
  }
  renderFiltered();
});
byId("tx-more").addEventListener("click", () => {
  txShown += PAGE_SIZE;
  renderFiltered();
});

function renderTransactions(targetId, limit, allowDelete = false) {
  const body = byId(targetId);
  body.replaceChildren();
  const full = targetId === "all-transactions";
  // "Son işlemler" bu ay için henüz günü gelmemiş taksitleri göstermez.
  const today = settings.today || currentDateValue();
  let rows = full ? filteredTransactions()
    : transactionsForSelectedMonth().filter((t) => !t.private && (selectedMonth !== today.slice(0, 7) || t.date <= today));
  const columns = allowDelete ? 5 : 4;
  if (full) {
    byId("transactions-heading").textContent = filterHeading();
    if (transactionsLoaded) byId("transaction-data-source").textContent = filterSummary(rows);
    byId("tx-more-row").hidden = rows.length <= txShown;
  }
  const totalsOnly = rows.filter((t) => t.private);
  rows = rows.filter((t) => !t.private);
  if (!rows.length && !totalsOnly.length) {
    const row = document.createElement("tr");
    const message = full && filterActive()
      ? "Bu filtreye uyan kayıt yok."
      : `${formatMonth(selectedMonth)} için işlem yok. "İşlem ekle" ile ilk kaydı girin.`;
    addCell(row, message, "empty-transactions").colSpan = columns;
    body.appendChild(row);
    return;
  }
  const dayNet = new Map();
  rows.forEach((t) => {
    const value = t.type === "income" ? t.amount : t.type === "expense" ? -t.amount : 0;
    dayNet.set(normalizeDate(t.date), (dayNet.get(normalizeDate(t.date)) || 0) + value);
  });
  if (limit !== undefined) rows.splice(limit);
  if (full) rows.splice(txShown);
  const withYear = full && txFilter.scope !== "month";
  let day = null;
  rows.forEach((transaction) => {
    const date = normalizeDate(transaction.date);
    if (date !== day) {
      day = date;
      body.appendChild(dayRow(date, dayNet.get(date), allowDelete, withYear));
    }
    body.appendChild(transactionRow(transaction, allowDelete));
  });
  if (totalsOnly.length) {
    const head = makeElement("tr", "day-row");
    const label = makeElement("th", "", "Satırları paylaşılmayan harcamalar, ay toplamı");
    label.colSpan = allowDelete ? 5 : 4;
    label.scope = "rowgroup";
    head.appendChild(label);
    body.append(head, ...totalsOnly.map((t) => transactionRow(t, allowDelete)));
  }
}

const dayLabel = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", weekday: "long" });
const dayLabelWithYear = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", year: "numeric", weekday: "long" });

function dayRow(date, net, allowDelete, withYear) {
  const [year, month, day] = date.split("-").map(Number);
  const row = makeElement("tr", "day-row");
  const label = makeElement("th", "", (withYear ? dayLabelWithYear : dayLabel).format(new Date(year, month - 1, day)));
  label.colSpan = 3;
  label.scope = "rowgroup";
  const total = makeElement("th", "day-total", Math.abs(net) < 0.005 ? "" : `${net > 0 ? "+" : "−"}${formatMoney(Math.abs(net))}`);
  row.append(label, total);
  if (allowDelete) row.appendChild(document.createElement("th"));
  return row;
}

function transactionRow(transaction, allowDelete) {
  const row = makeElement("tr", "tx-row");
  const refund = isRefund(transaction);
  const transfer = transaction.type === "transfer";
  const main = makeElement("td", "tx-main");
  const cell = makeElement("div", "tx-cell");
  const textBox = makeElement("span", "tx-text");
  const title = makeElement("span", "tx-title");
  title.appendChild(makeElement("span", "", transaction.private ? `${transaction.member}, ${formatMonth(transaction.date.slice(0, 7))}` : transaction.title));
  if (transaction.recurringId) {
    const mark = makeElement("span", "repeat-tag");
    mark.appendChild(icon("repeat"));
    mark.title = "Tekrar eden işlemden";
    mark.setAttribute("aria-label", "Tekrar eden işlemden");
    title.appendChild(mark);
  }
  if (refund) title.appendChild(makeElement("span", "kind-tag", "İade"));
  if (transaction.splitGroup) {
    const parts = transactions.filter((item) => item.splitGroup === transaction.splitGroup).sort((a, b) => a.id - b.id);
    const tag = makeElement("span", "kind-tag", `Bölünmüş ${parts.indexOf(transaction) + 1}/${parts.length}`);
    tag.title = `Toplam ${formatMoney(parts.reduce((sum, item) => sum + item.amount, 0))}`;
    title.appendChild(tag);
  }
  if (transaction.installmentGroup) {
    const tag = makeElement("span", "kind-tag", `Taksit ${transaction.installmentNo}/${transaction.installmentCount}`);
    tag.title = `Toplam ${formatMoney(purchaseTotal(transaction))}`;
    title.appendChild(tag);
  }
  const account = transfer && transaction.targetAccount ? `${transaction.account} → ${transaction.targetAccount}` : transaction.account;
  const sub = makeElement("span", "tx-sub", transfer ? "Transfer" : transaction.category);
  if (!transaction.private) sub.appendChild(makeElement("span", "tx-who", `, ${transaction.member}, ${account}`));
  textBox.append(title, sub);
  cell.append(categoryBadge(transaction.category, transaction.type, refund), textBox);
  main.appendChild(cell);
  row.appendChild(main);
  addCell(row, transaction.member, "tx-member");
  addCell(row, account, "tx-account");
  const incoming = transaction.type === "income" || refund;
  const sign = incoming ? "+" : transaction.type === "expense" ? "−" : "";
  addCell(row, `${sign}${formatMoney(Math.abs(transaction.amount))}`, `tx-amount ${incoming ? "amount-in" : transfer ? "amount-transfer" : "amount-out"}`);
  if (allowDelete) {
    const actionCell = makeElement("td", "tx-actions");
    if (transaction.id && !transaction.private && canChangeRecord(transaction.memberId, transaction.accountId)) {
      const actions = makeElement("div", "row-actions");
      actions.appendChild(actionButton("Düzenle", `${transaction.title} işlemini düzenle`, () => openDialog(transaction)));
      actions.appendChild(actionButton("Sil", `${transaction.title} işlemini sil`, () => deleteTransaction(transaction)));
      actionCell.appendChild(actions);
    }
    row.appendChild(actionCell);
  }
  return row;
}

const installmentsOf = (transaction) => transactions.filter((t) => t.installmentGroup === transaction.installmentGroup)
  .sort((a, b) => a.installmentNo - b.installmentNo);
// Taksitli alışverişte tutar, bütün taksitlerin toplamıdır.
const purchaseTotal = (transaction) => Math.round((transaction.installmentGroup
  ? installmentsOf(transaction).reduce((sum, t) => sum + t.amount, 0) : transaction.amount) * 100) / 100;

// Önceki yılın kapanışından bu yılın yatırım tahsisine devreden tutar (TL).
function carriedInFor(category, year = monthYear()) {
  const previous = (settings.closings || []).find((closing) => closing.year === year - 1);
  return previous && previous.target_category_id === category.id ? previous.transfer_minor / 100 : 0;
}

// Yıl listesi: ilk kaydın yılından üç yıl sonrasına kadar.
function planYears() {
  const current = Number((settings.today || currentDateValue()).slice(0, 4));
  const known = [current, planYear(), ...Object.keys(settings.year_rates || {}).map(Number), ...(settings.closings || []).map((c) => c.year),
    ...transactions.map((t) => Number(normalizeDate(t.date).slice(0, 4))).filter(Boolean)];
  const first = Math.min(...known), last = Math.max(current + 3, ...known);
  return Array.from({ length: last - first + 1 }, (_, index) => first + index);
}

function renderPlanStats(year) {
  byId("plan-year").replaceChildren(...planYears().map((y) => new Option(String(y), String(y))));
  byId("plan-year").value = String(year);
  byId("plan-title").textContent = `${year} planı${yearClosed(year) ? " (kapatıldı)" : ""}`;
  const income = expectedAnnualIncome(year);
  byId("annual-income").textContent = formatMoney(income);
  byId("plan-source").textContent = income > 0 ? "üyelerin ay ay geçerli düzenli gelirleri" : "üye geliri tanımlı değil";
  const rateTotal = categories.reduce((sum, category) => sum + rateFor(category, year), 0);
  byId("rate-total").textContent = `%${formatRate(rateTotal)}`;
  byId("rate-note").textContent = rateTotal < 100 ? `%${formatRate(100 - rateTotal)} dağıtılmamış` : "Oran toplamı";
  byId("monthly-allocation").textContent = formatMoney(categories.reduce((sum, category) => sum + income / 12 * rateFor(category, year) / 100 + carriedInFor(category, year) / 12, 0));
  const carried = categories.reduce((sum, category) => sum + carriedInFor(category, year), 0);
  byId("monthly-note").textContent = carried > 0 ? "Ek gelir hariç, geçen yıldan devreden dahil" : "Ek gelir hariç";
}

function renderPlan() {
  const year = planYear();
  renderPlanStats(year);
  const body = byId("plan-categories");
  body.replaceChildren();
  const annualBase = expectedAnnualIncome(year);
  categories.forEach((category) => {
    const rate = rateFor(category, year);
    const carried = carriedInFor(category, year);
    const annual = annualBase * rate / 100 + carried;
    const row = document.createElement("tr");
    if (!category.active) row.classList.add("inactive-row");
    const nameCell = document.createElement("td");
    nameCell.appendChild(makeElement("span", "group-label", category.group));
    nameCell.appendChild(document.createTextNode(" "));
    nameCell.appendChild(makeElement("span", "plan-category", category.name));
    if (!category.active) nameCell.appendChild(makeElement("span", "status-tag", "Pasif"));
    if (carried) nameCell.appendChild(makeElement("span", "carry-tag", `+${formatMoney(carried)} ${year - 1}'den devreden`));
    row.appendChild(nameCell);
    addCell(row, category.type, "type-label");
    const rateCell = addCell(row, `%${formatRate(rate)}`, "align-right");
    const before = rateFor(category, year - 1);
    if (before !== rate) rateCell.appendChild(makeElement("small", "price-meta", `${year - 1}: %${formatRate(before)}`));
    addCell(row, formatMoney(annual), "align-right");
    addCell(row, formatMoney(annual / 12), "align-right");
    const actions = document.createElement("td");
    if (canManage()) actions.appendChild(actionButton("Düzenle", `${category.name} kategorisini düzenle`, () => openSettingsDialog("categories", category)));
    row.appendChild(actions);
    body.appendChild(row);
  });
  // Gelir türleri de aynı yerden yönetilir; oranları yoktur.
  settings.categories.filter((category) => category.behavior === "income").forEach((category) => {
    const row = document.createElement("tr");
    if (!category.active) row.classList.add("inactive-row");
    const nameCell = document.createElement("td");
    nameCell.appendChild(makeElement("span", "group-label", category.group_name));
    nameCell.appendChild(document.createTextNode(" "));
    nameCell.appendChild(makeElement("span", "plan-category", category.name));
    if (!category.active) nameCell.appendChild(makeElement("span", "status-tag", "Pasif"));
    row.appendChild(nameCell);
    addCell(row, BEHAVIOR_LABELS.income, "type-label");
    addCell(row, "—", "align-right");
    addCell(row, "—", "align-right");
    addCell(row, "—", "align-right");
    const actions = document.createElement("td");
    if (canManage()) actions.appendChild(actionButton("Düzenle", `${category.name} gelir türünü düzenle`, () => openSettingsDialog("categories", category)));
    row.appendChild(actions);
    body.appendChild(row);
  });
}

function formatRate(value) {
  return new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 }).format(value);
}

const ACTION_ICONS = { "Düzenle": ["pencil", "row-action"], "Sil": ["trash", "row-action danger"] };

function actionButton(label, ariaLabel, onClick, className = "text-action") {
  const iconAction = ACTION_ICONS[label];
  const button = makeElement("button", iconAction ? iconAction[1] : className, iconAction ? undefined : label);
  if (iconAction) {
    button.appendChild(icon(iconAction[0]));
    button.title = label;
  }
  button.type = "button";
  button.setAttribute("aria-label", ariaLabel);
  button.addEventListener("click", onClick);
  return button;
}

const ASSET_TYPE_LABELS = { hisse: "Hisse", fon: "Fon", etf: "ETF", altin: "Altın", doviz: "Döviz", kripto: "Kripto", tahvil: "Tahvil / bono", diger: "Diğer" };
const TRADE_LABELS = { buy: "Alım", sell: "Satış", dividend: "Temettü / faiz", fee: "Masraf" };
const formatQuantity = (micro) => new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 6 }).format(micro / 1e6);
const formatNative = (minor, currency) => new Intl.NumberFormat("tr-TR", { style: "currency", currency, minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(minor / 100);
// Birim fiyat × 10^10 olarak gelir. Kuruşa denk gelen 2, fon fiyatı 6, çok ucuz kripto 6 anlamlı basamağa kadar ondalıkla gösterilir.
function formatUnitPrice(scaled, currency) {
  const value = scaled / 1e10;
  let digits = 2;
  if (scaled % 1e8) digits = value >= 1 ? 6 : Math.min(10, Math.max(6, 5 - Math.floor(Math.log10(value))));
  return new Intl.NumberFormat("tr-TR", { style: "currency", currency, minimumFractionDigits: 2, maximumFractionDigits: digits }).format(value);
}
const PRICE_SOURCE_HINTS = {
  elle: "Fiyatı \"Fiyat / kur gir\" ile siz girersiniz.",
  tefas: "TEFAS'taki fon kodu, örneğin AFT. Fiyat her iş günü akşamı yayımlanır.",
  yahoo: "Yahoo Finance sembolü: Borsa İstanbul için sonuna .IS ekleyin (THYAO.IS; Altın S1 sertifikası ALTINS1.IS), yurt dışı için VOO gibi. Para birimi varlıkla aynı olmalı. \"Fiyatı dene\" sonuç vermezse fiyatı elle girin.",
  coingecko: "CoinGecko'daki kimlik, örneğin bitcoin, ethereum. Fiyat varlığın para biriminde alınır."
};
const COINGECKO_IDS = { BTC: "bitcoin", ETH: "ethereum", USDT: "tether", BNB: "binancecoin", SOL: "solana", XRP: "ripple", ADA: "cardano", DOGE: "dogecoin", AVAX: "avalanche-2", USDC: "usd-coin" };
const DEFAULT_PRICE_SOURCE = { fon: "tefas", hisse: "yahoo", etf: "yahoo", kripto: "coingecko" };

function suggestedPriceCode(source) {
  const symbol = byId("asset-symbol").value.trim().toUpperCase();
  if (!symbol) return "";
  if (source === "tefas") return symbol;
  if (source === "yahoo" && symbol.replace(/[\s.]/g, "") === "ALTINS1") return "ALTINS1.IS";  // "Altın S1" diye de yazılır
  if (source === "yahoo") return byId("asset-currency").value === "TRY" && !symbol.includes(".") ? `${symbol}.IS` : symbol;
  if (source === "coingecko") return COINGECKO_IDS[symbol] || symbol.toLowerCase();
  return "";
}

function applyPriceSource(fillCode) {
  const source = byId("asset-price-source").value;
  const code = byId("asset-price-code");
  byId("asset-code-field").hidden = source === "elle";
  code.disabled = source === "elle";
  code.required = source !== "elle";
  code.placeholder = { tefas: "Örn. AFT", yahoo: "Örn. THYAO.IS", coingecko: "Örn. bitcoin" }[source] || "";
  // Kod boşsa ya da hâlâ önceki öneriyse sembol, para birimi ya da kaynak değişince yeniden önerilir.
  if (fillCode && source !== "elle" && (!code.value.trim() || code.value === code.dataset.suggested)) {
    code.value = suggestedPriceCode(source);
    code.dataset.suggested = code.value;
  }
  byId("asset-source-note").textContent = PRICE_SOURCE_HINTS[source];
  byId("asset-price-check").hidden = source === "elle";
  byId("asset-check-result").textContent = "";
}

async function checkAssetPrice() {
  const button = byId("asset-check-button");
  const result = byId("asset-check-result");
  const currency = byId("asset-currency").value;
  button.disabled = true;
  result.className = "";
  result.textContent = "Deneniyor…";
  try {
    const response = await fetch("/api/prices/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ price_source: byId("asset-price-source").value, price_code: byId("asset-price-code").value, currency })
    });
    const found = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(found.error || "Denenemedi.");
    result.textContent = `Bulundu: ${formatUnitPrice(found.price_e10, currency)} (${formatDate(found.price_date)}, ${found.source}).`;
  } catch (error) {
    result.className = "over-text";
    result.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

// İlk alımın parası hangi hesaptan düşer; bağlanmazsa aynı para iki kez sayılabilir.
function updateAssetNotes() {
  const account = settings.accounts.find((a) => String(a.id) === byId("asset-account").value);
  byId("asset-account-note").textContent = account
    ? "Alımda bu hesaptan para düşer, satışta bu hesaba girer; aynı para hem hesapta hem portföyde sayılmaz."
    : "Hiçbir hesap bakiyesi değişmez. Alım parası bir hesapta hâlâ görünüyorsa net varlıkta iki kez sayılır.";
  const currency = byId("asset-currency").value;
  byId("first-fx-field").hidden = currency === "TRY";
  const q = toMicro(byId("first-quantity").value), p = toMinor(byId("first-price").value);
  const fee = byId("first-fee").value ? toMinor(byId("first-fee").value) : 0;
  const summary = byId("first-summary");
  if (Number.isNaN(q) || Number.isNaN(p) || Number.isNaN(fee)) {
    summary.textContent = "";
    return;
  }
  const total = Math.round(q * p / 1e6) + fee;
  const parts = [`Toplam ${formatNative(total, currency)}.`];
  const rate = currency === "TRY" ? 1e6 : toMicro(byId("first-fx").value);
  if (account && account.track_balance && typeof account.balance_minor === "number" && !Number.isNaN(rate)) {
    if (account.opening_date && byId("first-date").value < account.opening_date) {
      parts.push("Alış tarihi hesabın açılışından önce; bakiye değişmez.");
    } else {
      const after = account.balance_minor - Math.round(total * rate / 1e6);
      parts.push(`“${account.name}” bakiyesi ${formatMoneySigned(account.balance_minor / 100)} iken ${formatMoneySigned(after / 100)} olur.`);
      if (after < 0) parts.push("Hesapta bu kadar para görünmüyor: alım eskiyse gerçek alış tarihini girin ya da hesaba bağlamayın.");
    }
  }
  summary.textContent = parts.join(" ");
}

async function loadPortfolio() {
  try {
    const response = await fetch("/api/portfolio");
    if (!response.ok) throw new Error();
    portfolioData = await response.json();
  } catch {
    portfolioData = { ...portfolioData, assets: [] };
  }
}

// --- Merkez Bankası kurları ve varlık fiyatları ---
const FX_CODES = ["USD", "EUR", "GBP"];

function renderFx() {
  const latest = portfolioData.fx_latest || {};
  const list = byId("fx-list");
  list.replaceChildren(...FX_CODES.map((code) => {
    const item = makeElement("div", "fx-item");
    const rate = latest[code];
    item.appendChild(makeElement("span", "fx-code", code));
    item.appendChild(makeElement("strong", "", rate ? `₺${(rate.rate_micro / 1e6).toLocaleString("tr-TR", { minimumFractionDigits: 4, maximumFractionDigits: 4 })}` : "—"));
    item.appendChild(makeElement("small", "", rate ? `${formatDate(rate.rate_date)}, ${rate.source === "TCMB" ? "Merkez Bankası" : "elle"}` : "henüz kur yok"));
    return item;
  }));
  byId("fx-auto").checked = !settings.household || settings.household.auto_fx !== false;
  const status = portfolioData.fx_auto || {};
  const prices = portfolioData.prices_auto || {};
  const messages = [];
  if (status.last_error) messages.push(`${status.last_error}. İnternet bağlantısını kontrol edip yeniden deneyin ya da kuru elle girin.`);
  (prices.failed || []).forEach((item) => messages.push(`${item.name}: fiyat alınamadı (${item.error}).`));
  byId("fx-error").hidden = !messages.length;
  byId("fx-error").textContent = messages.join(" ");
}

async function postMarket(path, automatic) {
  const response = await fetch(`${path}${automatic ? "?auto=1" : ""}`, { method: "POST" });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Alınamadı.");
  return result;
}

let marketFetches = 0;

async function fetchMarket(automatic) {
  const button = byId("fx-refresh");
  marketFetches += 1;
  button.disabled = true;  // kendiliğinden alım sürerken ikinci istek gönderilmez
  const messages = [];
  let changed = false;
  try {
    try {
      const rates = await postMarket("/api/fx/tcmb", automatic);
      if (rates.rate_date) {
        changed = true;
        const kept = (rates.kept_manual || []).length ? ` Elle girdiğiniz ${rates.kept_manual.join(", ")} kuru korundu.` : "";
        messages.push(`Merkez Bankası kurları alındı (${formatDate(rates.rate_date)}).${kept}`);
      }
    } catch (error) {
      changed = true;
      messages.push(error.message);
    }
    try {
      const prices = await postMarket("/api/prices/fetch", automatic);
      if (!prices.skipped) {
        changed = true;
        if (prices.updated.length) messages.push(`${prices.updated.length} varlığın fiyatı güncellendi.`);
        if (prices.kept_manual.length) messages.push(`Elle girdiğiniz ${prices.kept_manual.join(", ")} fiyatı korundu.`);
        if (prices.failed.length) messages.push(`${prices.failed.map((item) => item.name).join(", ")} için fiyat alınamadı.`);
      }
    } catch (error) {
      changed = true;
      messages.push(error.message);
    }
    if (changed) {
      await loadPortfolio().catch(() => {});
      renderSummary();
    }
    if (!automatic && messages.length) showToast(messages.join(" "));
  } finally {
    marketFetches -= 1;
    if (!marketFetches) button.disabled = false;
  }
}

function renderHoldings() {
  renderFx();
  const body = byId("investment-rows");
  body.replaceChildren();
  const shown = portfolioData.assets.filter((asset) => asset.active || asset.quantity_micro);
  if (!shown.length) {
    const row = document.createElement("tr");
    addCell(row, "Henüz varlık yok. \"Varlık ekle\" ile fon, hisse, altın ya da döviz tanımlayıp ilk alımı aynı pencerede girin.", "muted-cell").colSpan = 7;
    body.appendChild(row);
  }
  shown.forEach((asset) => {
    const row = document.createElement("tr");
    if (!asset.active) row.classList.add("inactive-row");
    const assetCell = document.createElement("td");
    assetCell.appendChild(makeElement("strong", "plan-category", asset.name));
    if (!asset.active) assetCell.appendChild(makeElement("span", "status-tag", "Pasif"));
    assetCell.appendChild(makeElement("span", "budget-group", [asset.symbol, ASSET_TYPE_LABELS[asset.asset_type], asset.currency].filter(Boolean).join(", ")));
    row.appendChild(assetCell);
    const owner = settings.members.find((member) => member.id === asset.owner_member_id);
    const account = settings.accounts.find((item) => item.id === asset.account_id);
    addCell(row, [account ? account.name : null, owner ? owner.name : "Aile"].filter(Boolean).join(", "));
    addCell(row, formatQuantity(asset.quantity_micro), "align-right");
    addCell(row, formatMoney(asset.cost_minor / 100), "align-right");
    const valueCell = addCell(row, asset.value_minor === null ? "Fiyat yok" : formatMoney(asset.value_minor / 100), "align-right");
    if (asset.price_date) {
      const origin = asset.price_source === "son işlem" ? " (son işlem)" : asset.price_source && asset.price_source !== "elle" ? `, ${asset.price_source}` : "";
      const note = `${formatUnitPrice(asset.price_e10, asset.currency)}, ${formatDate(asset.price_date)}${origin}`;
      valueCell.appendChild(makeElement("small", "price-meta", note));
    }
    if (asset.stale) valueCell.appendChild(makeElement("span", "status-tag", "fiyat eski"));
    const difference = asset.unrealized_minor;
    addCell(row, difference === null ? "—" : `${difference >= 0 ? "+" : "−"}${formatMoney(Math.abs(difference) / 100)}`, `align-right ${difference === null ? "" : difference >= 0 ? "amount-in" : "over-text"}`);
    const actions = document.createElement("td");
    if (editsOwner(assetOwner(asset))) actions.appendChild(actionButton("Düzenle", `${asset.name} varlığını düzenle`, () => openInvestDialog("asset", asset)));
    row.appendChild(actions);
    body.appendChild(row);
  });
  renderTrades();
  renderInvestWaiting();
  const p = portfolioData;
  byId("unrealized-total").textContent = `${p.unrealized_minor < 0 ? "−" : ""}${formatMoney(Math.abs(p.unrealized_minor) / 100)}`;
  byId("unrealized-total").classList.toggle("negative", p.unrealized_minor < 0);
  byId("realized-foot").textContent = `Gerçekleşen ${formatMoney(p.realized_minor / 100)}, temettü ${formatMoney(p.income_minor / 100)}, masraf ${formatMoney(p.fees_minor / 100)}`;
  byId("portfolio-foot").textContent = p.missing_price.length
    ? `Fiyatı girilmemiş: ${p.missing_price.join(", ")}`
    : "Son fiyat ve kurlara göre";
  const stale = p.assets.filter((asset) => asset.stale).length;
  byId("investment-foot").textContent = !p.assets.some((asset) => asset.quantity_micro)
    ? "Henüz varlık yok"
    : `Son fiyat ${p.latest_price_date ? formatDate(p.latest_price_date) : "yok"}${stale ? `, ${stale} varlığın fiyatı eski` : ""}`;
}

// Yatırım payı olarak ayrılıp henüz bir varlığa dönmemiş para: o hesapların bakiyesi.
function renderInvestWaiting() {
  const investment = savingCategories().find((c) => c.behavior === "investment_allocation");
  const tracked = investment ? boxAccounts(investment).filter((a) => a.active && a.track_balance && typeof a.balance_minor === "number") : [];
  byId("invest-waiting").textContent = tracked.length ? formatMoneySigned(tracked.reduce((sum, a) => sum + a.balance_minor, 0) / 100) : "—";
  byId("invest-waiting-note").textContent = tracked.length
    ? `${tracked.map((a) => a.name).join(", ")} bakiyesi; alım girince buradan düşer`
    : "Aile Kasası'nda yatırım birikimine bir hesap bağlayın";
}

// Liste yıllar içinde uzar; başta yalnız son kayıtlar gösterilir.
const TRADE_PAGE = 12;
let showAllTrades = false;

function renderTrades() {
  const body = byId("trade-rows");
  body.replaceChildren();
  const trades = settings.trades || [];
  if (!trades.length) {
    const row = document.createElement("tr");
    addCell(row, "Henüz yatırım işlemi yok.", "muted-cell").colSpan = 6;
    body.appendChild(row);
  }
  byId("trades-footer").hidden = trades.length <= TRADE_PAGE;
  byId("trades-more").textContent = showAllTrades ? `Yalnız son ${TRADE_PAGE} kaydı göster` : `Tümünü göster (${trades.length} kayıt)`;
  (showAllTrades ? trades : trades.slice(0, TRADE_PAGE)).forEach((trade) => {
    const asset = (settings.assets || []).find((item) => item.id === trade.asset_id);
    if (!asset) return;
    const row = document.createElement("tr");
    addCell(row, formatDate(trade.trade_date));
    addCell(row, asset.name, "plan-category");
    addCell(row, TRADE_LABELS[trade.trade_type], "type-label");
    addCell(row, trade.quantity_micro ? `${formatQuantity(trade.quantity_micro)} × ${formatNative(trade.price_minor, asset.currency)}` : formatNative(trade.amount_minor, asset.currency), "align-right");
    addCell(row, formatMoneySigned(trade.cash_try_minor / 100), `align-right ${trade.cash_try_minor >= 0 ? "amount-in" : "amount-out"}`);
    const actions = document.createElement("td");
    if (editsOwner(assetOwner(asset))) actions.appendChild(actionButton("Sil", `${formatDate(trade.trade_date)} ${asset.name} ${TRADE_LABELS[trade.trade_type]} kaydını sil`, () => deleteTrade(trade, asset)));
    row.appendChild(actions);
    body.appendChild(row);
  });
}


async function deleteTrade(trade, asset) {
  if (!window.confirm(`${formatDate(trade.trade_date)} tarihli ${asset.name} ${TRADE_LABELS[trade.trade_type].toLocaleLowerCase("tr-TR")} kaydı silinsin mi?`)) return;
  try {
    await sendSettings("DELETE", "trades", trade.id);
    await refreshAfterSettingsChange();
    showToast("Yatırım işlemi silindi.");
  } catch (error) {
    showToast(error.message);
  }
}

// ---- Yatırım pencereleri ----
let investEditing = null;
function parseDecimal(raw, digits) {
  let text = String(raw).trim().replace(/\s|₺|TL|\$|€|£/gi, "");
  if (!text) return NaN;
  if (text.includes(",")) text = text.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, "");
  if (!new RegExp(`^\\d+(\\.\\d{1,${digits}})?$`).test(text)) return NaN;
  return Number(text);
}
const toMinor = (raw) => { const v = parseDecimal(raw, 2); return Number.isNaN(v) ? NaN : Math.round(v * 100); };
const toMicro = (raw) => { const v = parseDecimal(raw, 6); return Number.isNaN(v) ? NaN : Math.round(v * 1e6); };

function fillSelect(select, rows, label, empty) {
  select.replaceChildren();
  if (empty) select.add(new Option(empty, ""));
  rows.forEach((row) => select.add(new Option(label(row), String(row.id))));
}

function openInvestDialog(mode, row) {
  investEditing = { mode, id: row ? (row.asset_id || row.id) : null };
  const form = byId("invest-form");
  form.reset();
  byId("invest-error").hidden = true;
  form.querySelectorAll("[data-mode]").forEach((section) => {
    const show = section.dataset.mode === mode;
    section.hidden = !show;
    section.querySelectorAll("input, select").forEach((field) => { field.disabled = !show; });
  });
  const assets = (settings.assets || []).filter((asset) => asset.active && editsOwner(assetOwner(asset)));
  byId("invest-delete").hidden = true;
  if (mode === "asset") {
    byId("invest-title").textContent = row ? "Varlığı düzenle" : "Varlık ekle";
    fillSelect(byId("asset-owner"), settings.members.filter((m) => m.active && controlsOwner(m.id)), (m) => m.name, canManage() ? "Aile (ortak)" : "");
    fillSelect(byId("asset-account"), settings.accounts.filter((a) => a.active && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer")), (a) => a.name, "Hesaba bağlı değil");
    const asset = row ? (settings.assets || []).find((item) => item.id === investEditing.id) : null;
    byId("asset-name").value = asset ? asset.name : "";
    byId("asset-symbol").value = asset && asset.symbol ? asset.symbol : "";
    byId("asset-type").value = asset ? asset.asset_type : "fon";
    byId("asset-currency").value = asset ? asset.currency : "TRY";
    byId("asset-currency").disabled = Boolean(asset && asset.used);
    byId("asset-owner").value = asset && asset.owner_member_id ? String(asset.owner_member_id) : "";
    byId("asset-account").value = asset && asset.account_id ? String(asset.account_id) : "";
    byId("asset-active").checked = asset ? Boolean(asset.active) : true;
    byId("asset-price-source").value = asset ? asset.price_source || "elle" : DEFAULT_PRICE_SOURCE[byId("asset-type").value] || "elle";
    byId("asset-price-code").value = asset && asset.price_code ? asset.price_code : "";
    byId("asset-price-code").dataset.suggested = "";
    byId("asset-price-source").dataset.touched = asset ? "1" : "";
    applyPriceSource(false);
    byId("asset-active-field").hidden = !asset;
    byId("asset-first").hidden = Boolean(asset);
    byId("asset-first").querySelectorAll("input").forEach((field) => { field.disabled = Boolean(asset); });
    byId("first-date").value = currentDateValue();
    byId("first-date").max = currentDateValue();
    if (!asset) {
      // Yeni varlık, yatırım payının tutulduğu hesaba bağlı gelir.
      const investment = savingCategories().find((c) => c.behavior === "investment_allocation");
      const box = investment && boxAccounts(investment).find((a) => a.active && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer"));
      if (box) byId("asset-account").value = String(box.id);
    }
    updateAssetNotes();
    if (asset) {
      byId("invest-delete").hidden = !asset.active;
      byId("invest-delete").textContent = asset.used ? "Pasifleştir" : "Sil";
    }
  }
  if (mode === "trade") {
    byId("invest-title").textContent = "Alım / satım gir";
    fillSelect(byId("trade-asset"), assets, (a) => `${a.name} (${a.currency})`);
    byId("trade-date").value = currentDateValue();
    applyTradeType();
  }
  if (mode === "price") {
    byId("invest-title").textContent = "Fiyat ya da kur gir";
    byId("price-kind").querySelector('option[value="asset"]').disabled = !assets.length;
    byId("price-kind").querySelector('option[value="fx"]').disabled = !canManage();
    byId("price-date").max = currentDateValue();
    fillSelect(byId("price-asset"), assets, (a) => `${a.name} (${a.currency})`);
    byId("price-date").value = currentDateValue();
    applyPriceKind();
  }
  const dialog = byId("invest-dialog");
  if (!assets.length && mode === "price" && !canManage()) {
    showToast("Fiyatını girebileceğiniz bir varlık yok.");
    return;
  } else if (!assets.length && mode === "price") {
    byId("price-kind").value = "fx";
    applyPriceKind();
  } else if (!assets.length && mode !== "asset") {
    showToast("Önce \"Varlık ekle\" ile bir varlık tanımlayın.");
    return;
  }
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function selectedTradeAsset() {
  return (settings.assets || []).find((asset) => String(asset.id) === byId("trade-asset").value);
}

function applyTradeType() {
  const type = byId("trade-type").value;
  const asset = selectedTradeAsset();
  const priced = type === "buy" || type === "sell";
  byId("trade-qty-row").hidden = !priced;
  byId("trade-quantity").required = priced;
  byId("trade-price").required = priced;
  byId("trade-amount-field").hidden = priced;
  byId("trade-amount").required = !priced;
  byId("trade-fee-field").hidden = type === "fee";
  const foreign = asset && asset.currency !== "TRY";
  byId("trade-fx-field").hidden = !foreign;
  byId("trade-fx").required = Boolean(foreign);
  byId("trade-amount").placeholder = asset ? `Tutar (${asset.currency})` : "";
  updateTradeSummary();
}

function updateTradeSummary() {
  const asset = selectedTradeAsset();
  const type = byId("trade-type").value;
  if (!asset) return;
  const q = toMicro(byId("trade-quantity").value), p = toMinor(byId("trade-price").value);
  const fee = byId("trade-fee").value ? toMinor(byId("trade-fee").value) : 0;
  if ((type === "buy" || type === "sell") && !Number.isNaN(q) && !Number.isNaN(p) && !Number.isNaN(fee)) {
    const gross = Math.round(q * p / 1e6);
    const account = settings.accounts.find((a) => a.id === asset.account_id);
    const effect = account ? ` Para “${account.name}” hesabı${type === "buy" ? "ndan düşer" : "na girer"}.` : "";
    byId("trade-summary").textContent = `Toplam ${formatNative(gross, asset.currency)}${fee ? `, masraf ${formatNative(fee, asset.currency)}` : ""}.${effect}`;
  } else {
    byId("trade-summary").textContent = "";
  }
}

function applyPriceKind() {
  const fx = byId("price-kind").value === "fx";
  byId("price-asset-field").hidden = fx;
  byId("price-asset").disabled = fx;
  byId("price-currency-field").hidden = !fx;
  byId("price-currency").disabled = !fx;
  const asset = (settings.assets || []).find((a) => String(a.id) === byId("price-asset").value);
  byId("price-value-label").textContent = fx ? "1 birim kaç TL" : `Birim fiyat${asset ? ` (${asset.currency})` : ""}`;
}

function investError(message) {
  const box = byId("invest-error");
  box.textContent = message;
  box.hidden = false;
}

async function submitInvest(event) {
  event.preventDefault();
  const { mode, id } = investEditing;
  try {
    if (mode === "asset") {
      const body = {
        name: byId("asset-name").value.trim(),
        symbol: byId("asset-symbol").value.trim() || null,
        asset_type: byId("asset-type").value,
        owner_member_id: byId("asset-owner").value ? Number(byId("asset-owner").value) : null,
        account_id: byId("asset-account").value ? Number(byId("asset-account").value) : null,
        price_source: byId("asset-price-source").value,
        price_code: byId("asset-price-source").value === "elle" ? null : byId("asset-price-code").value.trim()
      };
      if (!byId("asset-currency").disabled) body.currency = byId("asset-currency").value;
      if (id) body.active = byId("asset-active").checked;
      if (!id && (byId("first-quantity").value.trim() || byId("first-price").value.trim())) {
        const first = {
          trade_date: byId("first-date").value,
          quantity_micro: toMicro(byId("first-quantity").value),
          price_minor: toMinor(byId("first-price").value),
          fee_minor: byId("first-fee").value ? toMinor(byId("first-fee").value) : 0
        };
        if (byId("asset-currency").value !== "TRY") first.fx_rate_micro = toMicro(byId("first-fx").value);
        if (!first.trade_date || Object.values(first).some((value) => Number.isNaN(value))) {
          investError("İlk alım için adet, birim fiyat ve tarihi (yabancı parada kuru da) girin, ya da adet ile fiyatı boş bırakın.");
          return;
        }
        body.first_trade = first;
      }
      await sendSettings(id ? "PUT" : "POST", "assets", id, body);
    } else if (mode === "trade") {
      const asset = selectedTradeAsset();
      const type = byId("trade-type").value;
      const body = { asset_id: asset.id, trade_type: type, trade_date: byId("trade-date").value, note: byId("trade-note").value.trim() || null };
      if (type === "buy" || type === "sell") {
        body.quantity_micro = toMicro(byId("trade-quantity").value);
        body.price_minor = toMinor(byId("trade-price").value);
      } else {
        body.amount_minor = toMinor(byId("trade-amount").value);
      }
      body.fee_minor = type !== "fee" && byId("trade-fee").value ? toMinor(byId("trade-fee").value) : 0;
      if (asset.currency !== "TRY") body.fx_rate_micro = toMicro(byId("trade-fx").value);
      if (Object.values(body).some((value) => Number.isNaN(value))) {
        investError("Sayıları 1.234,56 biçiminde girin; adette en çok 6, tutarda 2 ondalık olabilir.");
        return;
      }
      await sendSettings("POST", "trades", null, body);
    } else {
      const fx = byId("price-kind").value === "fx";
      const value = fx ? toMicro(byId("price-value").value) : toMinor(byId("price-value").value);
      if (Number.isNaN(value) || value <= 0) {
        investError("Değeri 1.234,56 biçiminde, sıfırdan büyük girin.");
        return;
      }
      const response = await fetch(fx ? "/api/fx" : "/api/prices", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(fx
          ? { currency: byId("price-currency").value, rate_date: byId("price-date").value, rate_micro: value }
          : { asset_id: Number(byId("price-asset").value), price_date: byId("price-date").value, price_minor: value })
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || "Kaydedilemedi.");
    }
    byId("invest-dialog").close();
    await refreshAfterSettingsChange();
    showToast({ asset: "Varlık kaydedildi.", trade: "Yatırım işlemi kaydedildi.", price: "Fiyat kaydedildi." }[mode]);
  } catch (error) {
    investError(error.message);
  }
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
    const notes = [member.active ? "Aile üyesi" : "Pasif üye"];
    if (member.active && settings.admin && !member.has_pin) notes.push("PIN'ini ilk girişte belirler");
    if (member.active && !member.can_manage) notes.push("aile ayarlarını değiştiremez");
    identity.appendChild(makeElement("small", "", notes.join(", ")));
    heading.appendChild(identity);
    const income = makeElement("div", "member-income");
    income.appendChild(makeElement("span", "", "Düzenli aylık gelir"));
    income.appendChild(makeElement("strong", "", formatMoney(member.income)));
    const thisMonth = (settings.today || currentDateValue()).slice(0, 7);
    const upcoming = (settings.member_incomes || []).find((row) => row.member_id === member.id && row.effective_month > thisMonth);
    if (upcoming) income.appendChild(makeElement("small", "", `${formatMonth(upcoming.effective_month)} itibarıyla ${formatMoney(upcoming.monthly_income_minor / 100)}`));
    const owned = settings.accounts.filter((account) => account.owner_member_id === member.id && account.active);
    const accounts = makeElement("div", "account-tags");
    if (!owned.length) accounts.appendChild(makeElement("span", "account-tag", "Kişisel hesap yok"));
    owned.forEach((account) => accounts.appendChild(makeElement("span", "account-tag", account.name)));
    const actions = makeElement("div", "card-actions");
    if (isAdminAccount() && member.active && member.has_pin) actions.appendChild(actionButton("PIN'i sıfırla", `${member.name} için PIN'i sıfırla`, () => resetPin(member)));
    if (isAdmin() || member.id === viewerId()) actions.appendChild(actionButton("Düzenle", `${member.name} üyesini düzenle`, () => openSettingsDialog("members", member)));
    card.append(heading, income, accounts, actions);
    list.appendChild(card);
  });

  renderJoinRequests();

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
    const balance = balanceText(account);
    addCell(row, balance.text, `align-right ${balance.className}`);
    const actions = document.createElement("td");
    if (editsOwner(account.owner_member_id)) actions.appendChild(actionButton("Düzenle", `${account.name} hesabını düzenle`, () => openSettingsDialog("accounts", account)));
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
    const total = tracked.reduce((sum, a) => sum + a.balance_minor, 0);
    addCell(head, tracked.length ? formatMoneySigned(total / 100) : "", `align-right ${total < 0 ? "over-text" : ""}`);
    head.appendChild(document.createElement("td"));
    body.appendChild(head);
    rows.forEach(addAccountRow);
  });
}

// Bakiye metni: izlenmeyen hesapta rakam gösterilmez; kartta eksi bakiye borçtur.
function balanceText(account) {
  if (account.private) return { text: "Gizli", className: "type-label" };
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
  const when = rule.frequency === "monthly" ? `Her ay ${rule.anchor_day}'inde` : FREQUENCY_LABELS[rule.frequency];
  return { what, when };
}

function addDays(isoDate, days) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const value = new Date(Date.UTC(y, m - 1, d + days));
  return value.toISOString().slice(0, 10);
}

// Genel Bakış: gecikmiş ve önümüzdeki 7 gün içinde vadesi gelen tekrar eden işlemler.
// Ayın belirli gününe (ay sonuna sıkıştırarak) denk gelen tarih.

// Ödenmemiş son ekstre, son ödeme günü 7 gün içindeyse ya da geçtiyse hatırlatılır.
// Karta her ay ödeme yapan etkin bir tekrar eden kural varsa hatırlatma o kurala bırakılır.
function cardPaymentsDue(today) {
  const covered = new Set((settings.recurring || [])
    .filter((rule) => rule.active && rule.transaction_type === "transfer" && rule.frequency === "monthly" && rule.target_account_id)
    .map((rule) => rule.target_account_id));
  const limit = addDays(today, 7);
  return settings.accounts
    .filter((account) => account.active && account.card && !covered.has(account.id) && controlsOwner(account.owner_member_id))
    .filter((account) => account.card.remaining_minor > 0 && account.card.due_date && account.card.due_date <= limit)
    .map((card) => ({ card, dueDate: card.card.due_date, debt: card.card.remaining_minor / 100 }));
}

function payCard(item) {
  const card = item.card;
  const sources = settings.accounts.filter((a) => a.active && a.kind !== "kredi_karti" && a.id !== card.id && mayRecordFrom(a.id, "transfer"));
  const source = sources.find((a) => a.owner_member_id && a.owner_member_id === card.owner_member_id) || sources.find((a) => a.kind === "ortak") || sources[0];
  const payer = settings.members.find((m) => m.active && m.id === card.owner_member_id) || settings.members.find((m) => m.active);
  openDialog({
    type: "transfer",
    amount: item.debt,
    date: currentDateValue(),
    memberId: payer ? payer.id : null,
    accountId: source ? source.id : null,
    targetAccountId: card.id,
    title: `${card.name} ekstre ödemesi`
  });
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
    if (item.dueDate < today) title.appendChild(makeElement("span", "status-tag", "Gecikti"));
    info.appendChild(title);
    info.appendChild(makeElement("small", "", `${formatDate(item.card.card.statement_date)} ekstresi, son ödeme ${formatDate(item.dueDate)}`));
    const amount = makeElement("strong", "", formatMoney(item.debt));
    const actions = makeElement("div", "due-actions");
    actions.appendChild(actionButton("Ödemeyi gir", `${item.card.name} ekstre ödemesini gir`, () => payCard(item), "btn btn-primary btn-sm"));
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
    const amount = makeElement("strong", rule.transaction_type === "income" ? "amount-in" : "", formatMoney(rule.amount_minor / 100));
    const actions = makeElement("div", "due-actions");
    if (canChangeRecord(rule.member_id, rule.account_id)) {
      actions.appendChild(actionButton("Kaydet", `${rule.title} işlemini kaydet`, () => postRecurring(rule, false), "btn btn-primary btn-sm"));
      actions.appendChild(actionButton("Atla", `${rule.title} işlemini bu sefer atla`, () => postRecurring(rule, true), "btn btn-sm"));
    }
    row.append(info, amount, actions);
    list.appendChild(row);
  });
}

function renderRecurring() {
  const body = byId("recurring-rows");
  body.replaceChildren();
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
    addCell(row, `${TYPE_LABELS[rule.transaction_type]}, ${what}`);
    addCell(row, when);
    addCell(row, rule.active ? formatDate(rule.next_date) : "—");
    addCell(row, formatMoney(rule.amount_minor / 100), "align-right");
    const actions = document.createElement("td");
    if (canChangeRecord(rule.member_id, rule.account_id)) actions.appendChild(actionButton("Düzenle", `${rule.title} tekrarını düzenle`, () => openSettingsDialog("recurring", rule)));
    row.appendChild(actions);
    body.appendChild(row);
  });
}

async function postRecurring(rule, skip) {
  try {
    const response = await fetch(`/api/recurring/${rule.id}/${skip ? "skip" : "post"}`, { method: "POST" });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "İşlem yapılamadı.");
    await loadSettings();
    await loadPersistedTransactions();
    renderSummary();
    const next = result.active ? `Sonraki: ${formatDate(result.next_date)}.` : "Bitiş tarihine ulaşıldı.";
    showToast(skip ? `${rule.title} bu sefer atlandı. ${next}` : `${rule.title} kaydedildi. ${next}`);
  } catch (error) {
    showToast(`İşlem yapılamadı: ${error.message}`);
  }
}

function renderBalances() {
  const list = byId("balance-list");
  list.replaceChildren();
  const tracked = settings.accounts.filter((account) => account.active && account.track_balance);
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
  const total = tracked.reduce((sum, account) => sum + account.balance_minor, 0) / 100;
  byId("balance-total").textContent = formatMoney(total);
  byId("balance-date").textContent = settings.today ? `${formatDate(settings.today)} itibarıyla` : "";
}

// --- Gelir düşüşü senaryoları ---
// Normal aylık harcama = düzenli gelir × kategori oranı. Senaryoda gelir düşer (varsa ek gelir eklenir),
// her kategori korunur, yüzde olarak kısılır ya da durdurulur. Taslak kararlar "Kararları kaydet" ile yazılır.
let selectedScenarioId = null;
let scenarioDraft = null;
let scenarioEditing = null;

const scenarioRows = () => settings.scenarios || [];
const activeScenario = () => scenarioRows().find((scenario) => scenario.active_since) || null;
function currentScenario() {
  return scenarioRows().find((scenario) => scenario.id === selectedScenarioId) || activeScenario() || scenarioRows()[0] || null;
}
const scenarioMember = (scenario) => members.find((member) => member.id === scenario.member_id) || null;
const scenarioMonth = () => (settings.today || currentDateValue()).slice(0, 7);
const scenarioDropText = (scenario) => {
  const member = scenarioMember(scenario);
  return member ? `${member.name} gelirinin %${scenario.income_drop_bp / 100} kadarı gider` : `aile geliri %${scenario.income_drop_bp / 100} düşer`;
};
const spentThisMonth = (category) => expensesIn(scenarioMonth()).filter((t) => !category || t.category === category.name)
  .reduce((sum, t) => sum + t.amount, 0);
const sameRules = (a, b) => {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  return [...keys].every((key) => (a[key] || 0) === (b[key] || 0));
};
const scenarioDirty = () => Boolean(scenarioDraft && currentScenario() && scenarioDraft.id === currentScenario().id
  && !sameRules(scenarioDraft.rules, currentScenario().rules));

function syncScenarioDraft() {
  const scenario = currentScenario();
  selectedScenarioId = scenario ? scenario.id : null;
  if (!scenario) scenarioDraft = null;
  // Kayıtlı kurallar başka yerden değiştiyse (geri yükleme, başka sekme) eski taslak atılır.
  else if (!scenarioDraft || scenarioDraft.id !== scenario.id || !sameRules(scenarioDraft.saved, scenario.rules)) {
    scenarioDraft = { id: scenario.id, rules: { ...scenario.rules }, saved: { ...scenario.rules } };
  }
}

// Senaryo seçili aydan bağımsızdır: bu ayın beklenen geliri ve güncel oranlarla hesaplanır.
function scenarioBase() {
  const thisMonth = scenarioMonth();
  const expected = expectedIncome(thisMonth);
  if (expected > 0) return expected;
  return transactions.filter((t) => t.type === "income" && isRegular(t) && t.date.slice(0, 7) === thisMonth)
    .reduce((sum, t) => sum + t.amount, 0);
}

function scenarioOutcome(scenario, rules) {
  const base = scenarioBase();
  const rows = categories.filter((category) => category.active && rateFor(category) > 0).map((category) => {
    const normal = base * rateFor(category) / 100;
    const cut = rules[String(category.id)] || 0;
    return { category, normal, cut, kept: normal * (10000 - cut) / 10000 };
  });
  const member = scenarioMember(scenario);
  // Tek üyenin senaryosunda yalnız onun bu ayki geliri düşer.
  const affected = !member ? base : expectedIncome(scenarioMonth()) > 0 ? expectedIncomeFor(member, scenarioMonth())
    : transactions.filter((t) => t.type === "income" && isRegular(t) && t.memberId === member.id && t.date.slice(0, 7) === scenarioMonth())
      .reduce((sum, t) => sum + t.amount, 0);
  const income = base - affected * scenario.income_drop_bp / 10000 + scenario.extra_income_minor / 100;
  const spending = rows.reduce((sum, row) => sum + row.kept, 0);
  return { base, rows, income, spending, gap: income - spending };
}

// Bakiyesi izlenen nakit, banka, ortak ve birikim hesapları; kart borcu düşülür, yatırımlar sayılmaz.
function liquidSavings() {
  const tracked = (settings.accounts || []).filter((account) => account.active && account.track_balance
    && account.kind !== "yatirim" && account.balance_minor !== null);
  return tracked.length ? tracked.reduce((sum, account) => sum + account.balance_minor, 0) / 100 : null;
}

function runwayText(gap) {
  if (gap >= 0) return `Senaryo geliri harcamayı karşılıyor; her ay ${formatMoney(gap)} artar.`;
  const deficit = formatMoney(-gap);
  const liquid = liquidSavings();
  if (liquid === null) return `Her ay ${deficit} açık var. Bakiyesi izlenen hesap olmadığı için birikimin kaç ay yeteceği hesaplanamıyor.`;
  if (liquid <= 0) return `Her ay ${deficit} açık var ve izlenen hesaplarda kullanılabilir birikim yok.`;
  const months = Math.floor(liquid / -gap);
  const span = months >= 120 ? "10 yıldan uzun" : months < 1 ? "bir aydan kısa" : `yaklaşık ${months} ay`;
  return `Her ay ${deficit} açık var. İzlenen hesaplardaki ${formatMoney(liquid)} (kart borcu düşülmüş, yatırımlar hariç) ${span} yeter.`;
}

const cutLabel = (cut) => (cut === 0 ? "keep" : cut === 10000 ? "stop" : "cut");

function renderScenario() {
  syncScenarioDraft();
  const scenario = currentScenario();
  renderScenarioOverview();
  const select = byId("scenario-select");
  select.replaceChildren(...scenarioRows().map((row) => new Option(row.active_since ? `${row.name} (devrede)` : row.name, String(row.id))));
  select.hidden = !scenario;
  byId("scenario-settings").hidden = !scenario || !canManage();
  byId("scenario-panel").hidden = !scenario;
  byId("scenario-empty").hidden = Boolean(scenario);
  if (!scenario) return;
  select.value = String(scenario.id);
  byId("scenario-title").textContent = scenario.name;
  const extra = scenario.extra_income_minor ? `, ek gelir ${formatMoney(scenario.extra_income_minor / 100)}` : "";
  const dropText = scenarioDropText(scenario);
  byId("scenario-meta").textContent = `${dropText.charAt(0).toLocaleUpperCase("tr-TR")}${dropText.slice(1)}${extra}${scenario.note ? `. ${scenario.note}` : ""}`;
  const tag = byId("scenario-active-tag");
  tag.hidden = !scenario.active_since;
  tag.textContent = scenario.active_since ? `Devrede, ${formatDate(scenario.active_since)} tarihinden beri` : "";
  byId("scenario-activate").textContent = scenario.active_since ? "Devreden çıkar" : "Devreye al";
  const list = byId("scenario-list");
  list.replaceChildren();
  const outcome = scenarioOutcome(scenario, scenarioDraft.rules);
  if (!outcome.rows.length) list.appendChild(makeElement("p", "empty-transactions", "Oranı olan kategori yok. Yıllık Plan'da kategorilere oran verin."));
  outcome.rows.forEach(({ category, normal, cut }) => {
    const row = makeElement("div", "scenario-row");
    row.dataset.categoryId = String(category.id);
    const label = document.createElement("div");
    label.appendChild(makeElement("strong", "", category.name));
    label.appendChild(makeElement("small", "", `${category.group}, normalde ${formatMoney(normal)}`));
    if (scenario.active_since && isSpending(category)) label.appendChild(makeElement("small", "scenario-spent", ""));
    const decision = document.createElement("select");
    decision.className = "scenario-decision";
    decision.setAttribute("aria-label", `${category.name} kararı`);
    [["keep", "Korunur"], ["cut", "Kısılır"], ["stop", "Durdurulur"]].forEach(([value, text]) => decision.add(new Option(text, value)));
    decision.value = cutLabel(cut);
    decision.disabled = !canManage();
    const percent = document.createElement("input");
    percent.type = "number";
    percent.min = "1";
    percent.max = "99";
    percent.step = "1";
    percent.className = "scenario-percent";
    percent.setAttribute("aria-label", `${category.name} kesinti yüzdesi`);
    decision.addEventListener("change", () => {
      const previous = scenarioDraft.rules[String(category.id)] || 0;
      const next = decision.value === "keep" ? 0 : decision.value === "stop" ? 10000 : (previous > 0 && previous < 10000 ? previous : 5000);
      setScenarioCut(category.id, next);
    });
    percent.addEventListener("change", () => {
      const value = Math.round(Number(percent.value));
      if (!Number.isFinite(value) || value < 1 || value > 99) {
        percent.setCustomValidity("Kesinti 1 ile 99 arasında olmalıdır.");
        percent.reportValidity();
        return;
      }
      percent.setCustomValidity("");
      setScenarioCut(category.id, value * 100);
    });
    const amount = makeElement("strong", "scenario-amount", "");
    row.append(label, decision, percent, amount);
    list.appendChild(row);
  });
  refreshScenarioNumbers();
}

function setScenarioCut(categoryId, cut) {
  if (cut) scenarioDraft.rules[String(categoryId)] = cut;
  else delete scenarioDraft.rules[String(categoryId)];
  refreshScenarioNumbers();
}

function refreshScenarioNumbers() {
  const scenario = currentScenario();
  if (!scenario || !scenarioDraft) return;
  const outcome = scenarioOutcome(scenario, scenarioDraft.rules);
  outcome.rows.forEach(({ category, cut, kept }) => {
    const row = byId("scenario-list").querySelector(`[data-category-id="${category.id}"]`);
    if (!row) return;
    const decision = row.querySelector(".scenario-decision");
    const percent = row.querySelector(".scenario-percent");
    decision.value = cutLabel(cut);
    row.dataset.decision = decision.value;
    percent.disabled = decision.value !== "cut";
    percent.value = decision.value === "cut" ? String(cut / 100) : decision.value === "stop" ? "100" : "0";
    row.querySelector(".scenario-amount").textContent = formatMoney(kept);
    const spentNote = row.querySelector(".scenario-spent");
    if (spentNote) {
      const spent = spentThisMonth(category);
      spentNote.textContent = `Bu ay harcanan ${formatMoney(spent)}${spent > kept + 0.005 ? ", sınır aşıldı" : ""}`;
      spentNote.classList.toggle("over-text", spent > kept + 0.005);
    }
  });
  byId("scenario-base").textContent = formatMoney(outcome.base);
  byId("scenario-income").textContent = formatMoney(outcome.income);
  byId("scenario-allocation").textContent = formatMoney(outcome.spending);
  const gap = byId("scenario-saved");
  gap.textContent = `${outcome.gap < 0 ? "Açık " : "Fazla "}${formatMoney(Math.abs(outcome.gap))}`;
  gap.className = outcome.gap < 0 ? "over-text" : "amount-in";
  byId("scenario-runway").textContent = runwayText(outcome.gap);
  const dirty = scenarioDirty();
  byId("scenario-dirty").hidden = !dirty;
  byId("scenario-save").disabled = !dirty;
  byId("scenario-reset").disabled = !dirty;
}

function renderScenarioOverview() {
  const active = activeScenario();
  const scenario = active || currentScenario();
  byId("overview-scenario-title").textContent = active ? "Devredeki senaryo" : "Gelir düşerse";
  if (!scenario) {
    byId("overview-scenario-name").textContent = "Senaryo yok";
    byId("overview-scenario-result").textContent = "Henüz senaryo yok";
    byId("overview-scenario-detail").textContent = "Gelir düşerse hangi kategorilerin kısılacağını planlayın";
    return;
  }
  const outcome = scenarioOutcome(scenario, scenario.rules);
  byId("overview-scenario-name").textContent = `${scenario.name}: ${scenarioDropText(scenario)}`;
  const limit = outcome.rows.filter((row) => isSpending(row.category)).reduce((sum, row) => sum + row.kept, 0);
  byId("overview-scenario-result").textContent = active
    ? `Bu ay ${formatMoney(spentThisMonth())} harcandı, sınır ${formatMoney(limit)}`
    : outcome.gap < 0 ? `Aylık ${formatMoney(-outcome.gap)} açık` : "Senaryo geliri harcamayı karşılıyor";
  const stopped = outcome.rows.filter((row) => row.cut === 10000).length;
  const cut = outcome.rows.filter((row) => row.cut > 0 && row.cut < 10000).length;
  const decisions = [stopped ? `${stopped} kategori durdurulur` : "", cut ? `${cut} kategori kısılır` : ""].filter(Boolean).join(", ");
  byId("overview-scenario-detail").textContent = decisions || "Henüz kesinti kararı yok";
}

function confirmDiscardScenario() {
  return !scenarioDirty() || window.confirm("Kaydedilmemiş kategori kararları silinsin mi?");
}

async function saveScenarioRules() {
  const scenario = currentScenario();
  if (!scenario || !scenarioDraft) return;
  // Yalnız harcama kategorilerinin kuralları gönderilir (gelire çevrilmiş kategori listede yoktur).
  const known = new Set(categories.map((category) => String(category.id)));
  const rules = Object.entries(scenarioDraft.rules).filter(([categoryId]) => known.has(categoryId))
    .map(([categoryId, cut]) => ({ category_id: Number(categoryId), cut_bp: cut }));
  try {
    await sendSettings("PUT", "scenarios", scenario.id, { rules });
    scenarioDraft = null;
    await loadSettings();
    renderScenario();
    showToast("Senaryo kararları kaydedildi.");
  } catch (error) {
    showToast(error.message);
  }
}

function openScenarioDialog(scenario) {
  scenarioEditing = scenario ? scenario.id : null;
  byId("scenario-form").reset();
  byId("scenario-error").hidden = true;
  byId("scenario-dialog-title").textContent = scenario ? "Senaryo ayarları" : "Yeni senaryo";
  byId("scenario-delete").hidden = !scenario;
  byId("scenario-name").value = scenario ? scenario.name : "";
  const who = byId("scenario-member");
  who.replaceChildren(new Option("Aile geliri (herkes)", ""));
  members.filter((m) => m.active || (scenario && scenario.member_id === m.id)).forEach((m) => who.add(new Option(`${m.name}: yalnız bu üyenin geliri`, String(m.id))));
  who.value = scenario && scenario.member_id ? String(scenario.member_id) : "";
  byId("scenario-drop").value = String(scenario ? scenario.income_drop_bp / 100 : 50);
  byId("scenario-extra").value = scenario && scenario.extra_income_minor ? formatSigned(scenario.extra_income_minor / 100) : "";
  byId("scenario-note").value = scenario ? scenario.note : "";
  byId("scenario-dialog").showModal();
}

function scenarioError(message) {
  byId("scenario-error").textContent = message;
  byId("scenario-error").hidden = false;
}

async function submitScenario(event) {
  event.preventDefault();
  const drop = Number(byId("scenario-drop").value);
  const extraRaw = byId("scenario-extra").value.trim();
  const extra = extraRaw ? parseAmount(extraRaw) : 0;
  if (!Number.isInteger(drop) || drop < 0 || drop > 100) {
    scenarioError("Gelir düşüşü 0 ile 100 arasında tam sayı olmalıdır.");
    return;
  }
  if (Number.isNaN(extra)) {
    scenarioError("Ek geliri 1.234,56 biçiminde girin.");
    return;
  }
  const body = {
    name: byId("scenario-name").value.trim(),
    member_id: byId("scenario-member").value ? Number(byId("scenario-member").value) : null,
    income_drop_bp: drop * 100,
    extra_income_minor: Math.round(extra * 100),
    note: byId("scenario-note").value.trim()
  };
  try {
    if (scenarioEditing) {
      await sendSettings("PUT", "scenarios", scenarioEditing, body);
    } else {
      const created = await sendSettings("POST", "scenarios", null, { ...body, rules: [] });
      selectedScenarioId = created.id;
      scenarioDraft = null;
    }
    byId("scenario-dialog").close();
    await loadSettings();
    renderScenario();
    showToast(scenarioEditing ? "Senaryo güncellendi." : "Senaryo eklendi.");
  } catch (error) {
    scenarioError(error.message);
  }
}

async function deleteScenario() {
  const scenario = currentScenario();
  if (!scenario || !window.confirm(`“${scenario.name}” senaryosu silinsin mi?`)) return;
  try {
    await sendSettings("DELETE", "scenarios", scenario.id);
    byId("scenario-dialog").close();
    selectedScenarioId = null;
    scenarioDraft = null;
    await loadSettings();
    renderScenario();
    showToast("Senaryo silindi.");
  } catch (error) {
    scenarioError(error.message);
  }
}

function renderSummary() {
  const monthTransactions = transactionsForSelectedMonth();
  const spent = totalSpent();
  const allocated = spendableAllocated();
  const remaining = allocated - spent;
  byId("income-value").textContent = formatMoney(monthlyIncome());
  const incomeTransactions = monthTransactions.filter((transaction) => transaction.type === "income");
  const incomeMembers = new Set(incomeTransactions.map((transaction) => transaction.member));
  const expected = expectedIncome();
  const difference = recordedRegular() - expected;
  const futureMonth = selectedMonth > (settings.today || currentDateValue()).slice(0, 7);
  byId("income-detail").textContent = !expected
    ? `${incomeTransactions.length} kayıt, ${incomeMembers.size} üye`
    : futureMonth || Math.abs(difference) < 0.005
      ? `Beklenen düzenli gelir ${formatMoney(expected)}`
      : `Düzenli gelir beklenenden ${formatMoney(Math.abs(difference))} ${difference > 0 ? "fazla" : "eksik"}`;
  const basis = budgetBase();
  byId("budget-note").textContent = basis.planned
    ? (monthlyIncome() > 0
      ? `Bazı maaşlar henüz girilmedi; hedefler girilenler ve beklenenlerle ${formatMoney(basis.amount)} gelire göre planlandı.`
      : `Bu ay henüz gelir girilmedi; hedefler beklenen ${formatMoney(basis.amount)} gelire göre planlandı.`)
    : "Bu ay girilen gelire göre tahsis; ek gelir de aynı oranlarla dağıtılır.";
  byId("budget-list").classList.toggle("is-planned", basis.planned);
  renderIncomeCheck();
  byId("expense-value").textContent = formatMoney(spent);
  byId("spent-percent").textContent = `%${allocated ? Math.round(spent / allocated * 100) : 0}`;
  byId("remaining-value").textContent = formatMoney(remaining);
  byId("investment-value").textContent = formatMoney(totalInvestments());
  byId("pool-allocated").textContent = formatMoney(allocated);
  byId("pool-reserved").textContent = formatMoney(reservedAllocated());
  byId("remaining-value").classList.toggle("negative", remaining < 0);
  byId("pool-remaining").textContent = formatMoney(remaining);
  byId("pool-progress").style.width = `${allocated ? Math.max(0, Math.min(100, spent / allocated * 100)) : 0}%`;
  byId("month-select").value = selectedMonth;
  byId("portfolio-total").textContent = formatMoney(totalInvestments());
  byId("cost-total").textContent = formatMoney(totalCost());
  renderWhoSpent();
  renderBudget();
  renderTransactions("recent-transactions", 5);
  fillFilterOptions();
  renderFiltered();
  renderPlan();
  loadYearClose();
  renderHoldings();
  renderMembers();
  renderBalances();
  renderDue();
  renderRecurring();
  renderCards();
  renderKasa();
  renderGoals();
  renderMe();
  renderScenario();
  renderSideAccounts();
  renderSpendChart();
  if (reportPageActive()) loadReport();
}

// ---- Kartlar ----
// Her kartta grafikten seçilen dönem (kesim tarihi); seçilmemişse açık dönem.
const selectedCardPeriod = new Map();
const shortDay = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short" });
const shortMonth = new Intl.DateTimeFormat("tr-TR", { month: "short" });
const asDate = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); };
const periodLabel = (period) => `${shortDay.format(asDate(period.start))} – ${shortDay.format(asDate(period.end))}`;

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
  else if (card.due_date && card.due_date < (settings.today || currentDateValue())) tag = ["Gecikti", "status-tag"];
  else tag = ["Ödenmedi", "status-tag muted-tag"];
  const parts = [`Kesim ${formatDate(card.statement_date)}`];
  if (card.remaining_minor && card.due_date) parts.push(`son ödeme ${formatDate(card.due_date)}`);
  if (card.paid_minor && card.remaining_minor) parts.push(`${formatMoney(card.paid_minor / 100)} ödendi`);
  const actions = makeElement("div", "card-figure-actions");
  if (card.remaining_minor) actions.appendChild(actionButton("Ödemeyi gir", `${account.name} ekstre ödemesini gir`, () => payCard({ card: account, debt: card.remaining_minor / 100 }), "btn btn-primary btn-sm"));
  const box = cardFigure("Son ekstre", formatMoney(amount), parts.join(", "), card.remaining_minor ? actions : null);
  box.querySelector(".stat-label").appendChild(makeElement("span", tag[1], tag[0]));
  return box;
}

function limitFigure(account) {
  const card = account.card;
  if (card.available_minor === null) {
    const actions = makeElement("div", "card-figure-actions");
    actions.appendChild(actionButton("Limit ekle", `${account.name} için limit ekle`, () => openSettingsDialog("accounts", account)));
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
    button.setAttribute("aria-label", label);
    button.setAttribute("aria-pressed", String(period.end === selected.end));
    const column = makeElement("span", "period-column");
    const value = makeElement("span", "period-value", period.end === selected.end ? wholeMoney.format(period.spent_minor / 100) : "");
    const bar = makeElement("span", "period-fill");
    bar.style.height = `${Math.max(0, period.spent_minor) / max * 100}%`;
    column.append(value, bar);
    button.append(column, makeElement("span", "period-name", shortMonth.format(asDate(period.end))));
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

const longMonth = new Intl.DateTimeFormat("tr-TR", { month: "long", year: "numeric" });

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
  actions.appendChild(actionButton("İşlemleri gör", `${account.name} işlemlerini gör`, () => showTransactions({ account: String(account.id), scope: "all" })));
  actions.appendChild(actionButton("Kartı düzenle", `${account.name} kartını düzenle`, () => openSettingsDialog("accounts", account), "btn btn-sm"));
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
  const focused = document.activeElement && document.activeElement.closest(".period-bar") ? document.activeElement.getAttribute("aria-label") : null;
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
  byId("cards-statement-note").textContent = next ? `En yakın son ödeme ${formatDate(next)}` : "Ödenmemiş ekstre yok";
  byId("cards-period").textContent = formatMoney(total((a) => a.card.period_spent_minor));
  const limited = cards.filter((account) => account.card.available_minor !== null);
  byId("cards-available").textContent = limited.length ? formatMoney(total((a) => (a.card.available_minor === null ? 0 : a.card.available_minor))) : "—";
  byId("cards-available-note").textContent = limited.length === cards.length ? "Bütün kartlar" : limited.length ? `Limiti girilen ${limited.length} kart` : "Limit girilmemiş";
  list.appendChild(cardPanel(shown));
  if (focused) {
    const again = [...list.querySelectorAll(".period-bar")].find((b) => b.getAttribute("aria-label") === focused);
    if (again) again.focus();
  }
}

// ---- Aile kasası ----
const sumValues = (totals) => Object.values(totals).reduce((sum, value) => sum + value, 0);
const kasaOut = (entry) => entry.spent_minor + entry.card_paid_minor + entry.moved_minor + sumValues(entry.withdrawals) + sumValues(entry.saved || {});
const kasaMonth = (month) => (settings.kasa || []).find((entry) => entry.month === month)
  || { month, contributions: {}, withdrawals: {}, spent_minor: 0, card_paid_minor: 0, moved_minor: 0, categories: {}, balance_minor: null, saved: {}, from_savings_minor: 0 };

// Beklenen katkı, girildiği aydan öncesini yargılamaz.
const expectedKasa = (member, month) => (member && (!member.kasa_expected_from || month >= member.kasa_expected_from)
  ? member.kasa_expected_minor || 0 : 0);

function kasaStatus(member, given, month) {
  const expected = expectedKasa(member, month);
  if (!expected) return null;
  const current = (settings.today || currentDateValue()).slice(0, 7);
  if (given >= expected) return makeElement("span", "status-tag ok-tag", "Tam");
  if (month > current) return null;
  const missing = formatMoney((expected - given) / 100);
  return month < current ? makeElement("span", "status-tag", `${missing} eksik`) : makeElement("span", "status-tag muted-tag", `${missing} bekleniyor`);
}

// Kasaya katkı formunu kişinin kendi hesabından kasaya transfer olarak doldurur.
function addContribution(member, given) {
  const today = settings.today || currentDateValue();
  const accounts = settings.accounts.filter((a) => a.active);
  const target = accounts.find((a) => a.is_kasa && a.kind === "ortak") || accounts.find((a) => a.is_kasa);
  const own = accounts.filter((a) => !a.is_kasa && a.owner_member_id === member.id && a.kind !== "kredi_karti");
  const source = own.find((a) => a.kind === "banka") || own[0];
  const missing = expectedKasa(member, selectedMonth) - given;
  openDialog({ type: "transfer", memberId: member.id, accountId: source && source.id, targetAccountId: target && target.id,
    amount: missing > 0 ? missing / 100 : 0, title: "Kasaya katkı", date: selectedMonth === today.slice(0, 7) ? today : `${selectedMonth}-01` });
}

function renderKasaMembers(ids, entry, yearEntries) {
  const list = byId("kasa-members");
  list.replaceChildren();
  ids.forEach((id) => {
    const member = settings.members.find((m) => String(m.id) === id);
    const given = entry.contributions[id] || 0;
    const taken = entry.withdrawals[id] || 0;
    const item = document.createElement("li");
    const who = makeElement("div", "kasa-who");
    const name = makeElement("strong", "", member ? member.name : "Diğer girişler");
    const tag = kasaStatus(member, given, entry.month);
    if (tag) name.appendChild(tag);
    const notes = [];
    if (expectedKasa(member, entry.month)) notes.push(`Beklenen ${formatMoney(expectedKasa(member, entry.month) / 100)}`);
    notes.push(`${entry.month.slice(0, 4)} toplamı ${formatMoney(yearEntries.reduce((sum, e) => sum + (e.contributions[id] || 0), 0) / 100)}`);
    if (taken) notes.push(`bu ay kasadan ${formatMoney(taken / 100)} aldı`);
    const pocket = (entry.family_paid || {})[id] || 0;
    if (pocket) notes.push(`cebinden aile harcaması ${formatMoney(pocket / 100)}`);
    who.append(name, makeElement("small", "card-muted", notes.join(", ")));
    item.append(who, makeElement("strong", "kasa-amount", formatMoney(given / 100)));
    if (member && member.active && controlsOwner(member.id)) item.appendChild(actionButton("Katkı ekle", `${member.name} için kasaya katkı ekle`, () => addContribution(member, given), "btn btn-sm"));
    else item.appendChild(makeElement("span"));
    list.appendChild(item);
  });
}

function renderKasaHistory(ids) {
  const table = byId("kasa-history");
  const first = (settings.kasa || []).length ? settings.kasa[0].month : selectedMonth;
  const months = Array.from({ length: 6 }, (_, index) => monthShift(selectedMonth, -index)).filter((m) => m >= first);
  const columns = ids.filter((id) => months.some((m) => kasaMonth(m).contributions[id]));
  const head = document.createElement("tr");
  ["Ay", ...columns.map((id) => (settings.members.find((m) => String(m.id) === id) || { name: "Diğer" }).name), "Çıkan", "Ay sonu kasa"]
    .forEach((label, index) => head.appendChild(makeElement("th", index ? "align-right" : "", label)));
  const thead = document.createElement("thead");
  thead.appendChild(head);
  const body = document.createElement("tbody");
  const money = (minor) => (minor ? wholeMoney.format(minor / 100) : "—");
  months.forEach((month) => {
    const entry = kasaMonth(month);
    const row = document.createElement("tr");
    addCell(row, `${shortMonth.format(asDate(`${month}-01`))} ${month.slice(0, 4)}`, "plan-category");
    columns.forEach((id) => addCell(row, money(entry.contributions[id]), "align-right"));
    addCell(row, money(kasaOut(entry)), "align-right");
    addCell(row, entry.balance_minor === null ? "—" : `${entry.balance_minor < 0 ? "−" : ""}${wholeMoney.format(Math.abs(entry.balance_minor) / 100)}`, "align-right");
    body.appendChild(row);
  });
  if (!months.length) {
    const row = document.createElement("tr");
    addCell(row, "Bu aydan önce kasa hareketi yok.", "empty-transactions").colSpan = columns.length + 3;
    body.appendChild(row);
  }
  table.replaceChildren(thead, body);
}

function renderKasaOutflows(entry) {
  const box = byId("kasa-outflows");
  const rows = topCategories(Object.entries(entry.categories).sort((a, b) => b[1] - a[1]));
  if (entry.card_paid_minor) rows.push(["Kart ödemeleri", entry.card_paid_minor]);
  if (sumValues(entry.withdrawals)) rows.push(["Üyelere verilen", sumValues(entry.withdrawals)]);
  Object.entries(entry.saved || {}).forEach(([id, minor]) => {
    const category = categories.find((c) => String(c.id) === id);
    rows.push([`${category ? category.name : "Diğer"} birikimine`, minor]);
  });
  if (entry.moved_minor) rows.push(["Diğer hesaplara", entry.moved_minor]);
  box.replaceChildren(rows.length ? splitList(rows.map(([name, minor]) => [name, minor / 100]))
    : makeElement("p", "card-muted", "Bu ay kasadan para çıkmadı."));
}

function renderKasa() {
  const accounts = settings.accounts.filter((account) => account.is_kasa);
  byId("kasa-empty").hidden = accounts.length > 0;
  byId("kasa-content").hidden = !accounts.length;
  if (!accounts.length) return;
  const month = selectedMonth;
  const year = month.slice(0, 4);
  const entry = kasaMonth(month);
  const yearEntries = (settings.kasa || []).filter((e) => e.month.startsWith(year));

  const tracked = accounts.filter((a) => a.track_balance);
  byId("kasa-balance").textContent = tracked.length ? formatMoneySigned(tracked.reduce((sum, a) => sum + a.balance_minor, 0) / 100) : "—";
  byId("kasa-balance-note").textContent = !tracked.length ? "Kasa hesaplarında bakiye izlenmiyor"
    : tracked.length === accounts.length ? `${accounts.length} hesapta, bugün itibarıyla` : `Bakiyesi izlenen ${tracked.length} hesapta`;
  const expected = settings.members.filter((m) => m.active).reduce((sum, m) => sum + expectedKasa(m, month), 0);
  byId("kasa-in-label").textContent = `${monthWord(month)} ayında yatırılan`;
  byId("kasa-in").textContent = formatMoney(sumValues(entry.contributions) / 100);
  byId("kasa-in-note").textContent = (expected ? `Beklenen ${formatMoney(expected / 100)}` : "Katkılar serbest")
    + (entry.from_savings_minor ? `, birikimden dönen ${formatMoney(entry.from_savings_minor / 100)}` : "");
  byId("kasa-out-label").textContent = `${monthWord(month)} ayında çıkan`;
  byId("kasa-out").textContent = formatMoney(kasaOut(entry) / 100);
  byId("kasa-out-note").textContent = `${formatMoney(entry.spent_minor / 100)} harcama`;
  byId("kasa-year-label").textContent = `${year} yılında yatırılan`;
  byId("kasa-year").textContent = formatMoney(yearEntries.reduce((sum, e) => sum + sumValues(e.contributions), 0) / 100);
  byId("kasa-year-note").textContent = `Aynı yıl çıkan ${formatMoney(yearEntries.reduce((sum, e) => sum + kasaOut(e), 0) / 100)}`;

  // Etkin üyeler, ardından o yıl hareketi olan diğerleri ("0": üyesi bilinmeyen girişler).
  const ids = settings.members.filter((m) => m.active).map((m) => String(m.id));
  yearEntries.forEach((e) => [...Object.keys(e.contributions), ...Object.keys(e.withdrawals)].forEach((id) => { if (!ids.includes(id)) ids.push(id); }));
  Object.keys(entry.family_paid || {}).forEach((id) => { if (!ids.includes(id)) ids.push(id); });
  byId("kasa-members-title").textContent = `${monthWord(month)} katkıları`;
  renderKasaMembers(ids, entry, yearEntries);
  renderKasaHistory(ids);
  renderKasaOutflows(entry);
  renderSavings();

  const list = byId("kasa-accounts");
  list.replaceChildren();
  accounts.forEach((account) => {
    const item = document.createElement("li");
    const name = makeElement("div", "kasa-who");
    name.append(makeElement("strong", "", account.name), makeElement("small", "card-muted", `${ACCOUNT_KIND_LABELS[account.kind]}${account.active ? "" : ", pasif"}`));
    const balance = balanceText(account);
    item.append(name, makeElement("span", `kasa-amount ${balance.className}`, balance.text));
    if (editsOwner(account.owner_member_id)) item.appendChild(actionButton("Düzenle", `${account.name} hesabını düzenle`, () => openSettingsDialog("accounts", account)));
    list.appendChild(item);
  });
}

// ---- Birikim kutuları: sağlık, yatırım ve hedef payları ----
const SAVING_BEHAVIORS = ["reserve", "investment_allocation", "personal_goal"];
const savingCategories = () => categories.filter((category) => category.active && SAVING_BEHAVIORS.includes(category.behavior));
const boxAccounts = (category) => settings.accounts.filter((account) => account.saving_category_id === category.id);
const savedIn = (category, month) => (((settings.savings || {})[month] || {})[category.id] || 0) / 100;
const monthPlan = (category) => budgetBase().amount * rateFor(category) / 100;

// Aileye ait yatırımlar: kutunun hesabındakiler; bir kutuda olmayanlar yatırım kutusunda görünür.
function boxAssets(category) {
  const investment = savingCategories().find((c) => c.behavior === "investment_allocation");
  return portfolioData.assets.filter((asset) => {
    if (asset.owner_member_id || !asset.value_minor) return false;
    const account = settings.accounts.find((a) => a.id === asset.account_id);
    if (account && account.owner_member_id) return false;
    if (account && account.saving_category_id) return account.saving_category_id === category.id;
    return Boolean(investment) && investment.id === category.id;
  });
}

function savingBox(category) {
  const month = selectedMonth;
  const year = month.slice(0, 4);
  const accounts = boxAccounts(category);
  const tracked = accounts.filter((account) => account.track_balance);
  const assets = boxAssets(category);
  const assetTotal = assets.reduce((sum, asset) => sum + asset.value_minor, 0);
  const saved = savedIn(category, month);
  const plan = monthPlan(category);

  const box = makeElement("div", "saving-box");
  const head = makeElement("div", "saving-head");
  head.append(categoryBadge(category.name), makeElement("h3", "", category.name));
  const total = tracked.reduce((sum, account) => sum + account.balance_minor, 0) + assetTotal;
  box.append(head, makeElement("strong", "saving-value", tracked.length || assets.length ? formatMoneySigned(total / 100) : "—"));

  const lines = makeElement("ul", "saving-lines");
  const line = (name, value) => {
    const item = document.createElement("li");
    item.append(makeElement("span", "", name), makeElement("span", "", value));
    lines.appendChild(item);
  };
  accounts.forEach((account) => line(account.name, account.track_balance ? formatMoneySigned(account.balance_minor / 100) : "izlenmiyor"));
  if (assets.length) line(`Yatırımlar (${assets.length})`, formatMoney(assetTotal / 100));
  box.appendChild(lines);
  if (!accounts.length) {
    box.appendChild(makeElement("p", "card-muted", "Bu birikimin tutulduğu hesap seçilmemiş."));
    const add = actionButton("Hesap ekle", `${category.name} için hesap ekle`, () => openSettingsDialog("accounts", null,
      { kind: category.behavior === "investment_allocation" ? "yatirim" : "birikim", saving: category.id }), "btn btn-sm");
    box.appendChild(add);
  }

  const progress = makeElement("div", "saving-month");
  progress.append(makeElement("span", "", `${monthWord(month)}: ${formatMoney(saved)} ayrıldı`), makeElement("span", "card-muted", `plan ${formatMoney(plan)}`));
  const share = plan > 0 ? Math.max(0, Math.min(100, saved / plan * 100)) : saved > 0 ? 100 : 0;
  const track = makeElement("div", "bar-track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", `${category.name}, bu ay ayrılan`);
  track.setAttribute("aria-valuenow", String(Math.floor(share)));
  const fill = makeElement("div", `bar-fill${plan > 0 && saved >= plan - 0.005 ? " done" : ""}`);
  fill.style.width = `${share}%`;
  track.appendChild(fill);

  const yearSaved = yearMonths(year).reduce((sum, m) => sum + savedIn(category, m), 0);
  const yearPlan = expectedAnnualIncome(Number(year)) * rateFor(category) / 100 + carriedInFor(category);
  box.append(progress, track, makeElement("small", "card-muted", `${year}: ${formatMoney(yearSaved)} ayrıldı, yıllık plan ${formatMoney(yearPlan)}`));
  return box;
}

function renderSavings() {
  const boxes = savingCategories();
  byId("savings-card").hidden = !boxes.length;
  byId("savings-boxes").replaceChildren(...boxes.map(savingBox));
}

// Dağıtım seçili aya yazılır: içinde bulunulan ayda bugün, geçmiş ayda ayın son günü.
function distributeDate() {
  const today = settings.today || currentDateValue();
  if (selectedMonth >= today.slice(0, 7)) return today;
  const [year, month] = selectedMonth.split("-").map(Number);
  return `${selectedMonth}-${String(new Date(year, month, 0).getDate()).padStart(2, "0")}`;
}

const distributeRows = () => [...byId("distribute-rows").children];

// Kutunun hesapları; kutuda hesap yoksa henüz bir kutuya bağlı olmayan aile hesapları.
function fillDistributeAccounts() {
  const sourceId = Number(byId("distribute-source").value);
  distributeRows().forEach((row) => {
    const category = categories.find((c) => c.id === Number(row.dataset.category));
    const select = row.querySelector("select");
    const input = row.querySelector("input");
    const previous = select.value;
    const usable = (a) => a.active && a.id !== sourceId && !a.owner_member_id && a.kind !== "kredi_karti";
    const linked = boxAccounts(category).filter(usable);
    const free = settings.accounts.filter((a) => usable(a) && !a.saving_category_id);
    const options = linked.length ? linked : free;
    select.replaceChildren(...(linked.length ? [] : [new Option(free.length ? "Hesap seçin" : "Uygun hesap yok", "")]),
      ...options.map((a) => new Option(a.name, String(a.id))));
    if (options.some((a) => String(a.id) === previous)) select.value = previous;
    select.disabled = input.disabled = !options.length;
  });
}

function updateDistributeSummary() {
  const source = settings.accounts.find((a) => a.id === Number(byId("distribute-source").value));
  const total = distributeRows().reduce((sum, row) => {
    const input = row.querySelector("input");
    return sum + (input.disabled ? 0 : parseAmount(input.value) || 0);
  }, 0);
  const summary = byId("distribute-summary");
  const known = source && source.track_balance;
  const left = known ? source.balance_minor / 100 - total : 0;
  summary.textContent = `Dağıtılacak ${formatMoney(total)}.` + (known ? ` Seçili hesapta ${formatMoneySigned(source.balance_minor / 100)} var, sonrasında ${formatMoneySigned(left)} kalır.` : "");
  summary.classList.toggle("negative", known && left < 0);
}

function openDistribute() {
  const sources = settings.accounts.filter((a) => a.active && a.is_kasa && a.kind !== "kredi_karti");
  if (!sources.length) return;
  const preferred = sources.find((a) => a.kind === "ortak" && !a.saving_category_id) || sources.find((a) => !a.saving_category_id) || sources[0];
  byId("distribute-source").replaceChildren(...sources.map((a) => new Option(a.name, String(a.id))));
  byId("distribute-source").value = String(preferred.id);
  byId("distribute-date").value = distributeDate();
  byId("distribute-rows").replaceChildren(...savingCategories().map((category) => {
    const plan = monthPlan(category);
    const saved = savedIn(category, selectedMonth);
    const rest = Math.max(0, Math.round((plan - saved) * 100) / 100);
    const row = makeElement("fieldset", "distribute-row");
    row.dataset.category = String(category.id);
    const legend = makeElement("legend", "", category.name);
    const note = makeElement("p", "card-muted", `${monthWord(selectedMonth)} planı ${formatMoney(plan)}, ayrılan ${formatMoney(saved)}`);
    const select = document.createElement("select");
    select.setAttribute("aria-label", `${category.name} hesabı`);
    const input = document.createElement("input");
    input.type = "text";
    input.inputMode = "decimal";
    input.autocomplete = "off";
    input.placeholder = "0";
    input.value = rest ? formatSigned(rest) : "";
    input.setAttribute("aria-label", `${category.name} tutarı (TL)`);
    const fields = makeElement("div", "form-row");
    fields.append(select, input);
    row.append(legend, note, fields);
    return row;
  }));
  fillDistributeAccounts();
  updateDistributeSummary();
  const dialog = byId("distribute-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function closeDistribute() {
  const dialog = byId("distribute-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
}

async function submitDistribute(event) {
  event.preventDefault();
  const items = [];
  for (const row of distributeRows()) {
    const input = row.querySelector("input");
    const select = row.querySelector("select");
    input.setCustomValidity("");
    select.setCustomValidity("");
    if (input.disabled || !input.value.trim()) continue;
    const amount = parseAmount(input.value);
    if (amount === 0) continue;
    const problem = !(amount > 0) ? [input, "Tutarı 1.234,56 biçiminde girin."] : !select.value ? [select, "Paranın gideceği hesabı seçin."] : null;
    if (problem) {
      problem[0].setCustomValidity(problem[1]);
      problem[0].reportValidity();
      return;
    }
    items.push({ category_id: Number(row.dataset.category), account_id: Number(select.value), amount_minor: Math.round(amount * 100) });
  }
  if (!items.length) {
    showToast("Dağıtılacak bir tutar girin.");
    return;
  }
  const button = byId("distribute-save");
  button.disabled = true;
  try {
    const response = await fetch("/api/kasa/distribute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_account_id: Number(byId("distribute-source").value), date: byId("distribute-date").value, items })
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.error || "Dağıtım kaydedilemedi.");
    }
    closeDistribute();
    await refreshAfterSettingsChange();
    showToast(`${items.length} birikime para ayrıldı.`);
  } catch (error) {
    showToast(`Kaydedilemedi: ${error.message}`);
  } finally {
    button.disabled = false;
  }
}

// ---- Birikim hedefleri ----
const openGoalHistory = new Set();
let goalEntryFor = null;

function openGoalEntry(goal) {
  goalEntryFor = goal;
  const form = byId("goal-entry-form");
  form.reset();
  byId("goal-entry-amount").setCustomValidity("");
  byId("goal-entry-title").textContent = goal.name;
  byId("goal-entry-date").value = settings.today || currentDateValue();
  byId("goal-entry-date").max = settings.today || currentDateValue();
  if (goal.monthly_needed_minor) byId("goal-entry-amount").value = formatSigned(goal.monthly_needed_minor / 100);
  const dialog = byId("goal-entry-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function closeGoalEntry() {
  const dialog = byId("goal-entry-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  goalEntryFor = null;
}

// Hesaba bağlı hedefte birikim gerçek bir transferdir: form hedef hesaba hazır açılır.
function transferToGoal(goal) {
  const accounts = settings.accounts.filter((a) => a.active && a.id !== goal.account_id && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer"));
  const source = goal.member_id
    ? accounts.find((a) => a.owner_member_id === goal.member_id && a.kind === "banka") || accounts.find((a) => a.owner_member_id === goal.member_id)
    : accounts.find((a) => a.kind === "ortak");
  openDialog({ type: "transfer", memberId: goal.member_id, accountId: source && source.id, targetAccountId: goal.account_id,
    amount: (goal.monthly_needed_minor || 0) / 100, title: `${goal.name} için birikim`.slice(0, 80), date: settings.today || currentDateValue() });
}

async function deleteGoalEntry(entry, goal) {
  if (!window.confirm(`“${goal.name}” hedefindeki ${formatDate(entry.entry_date)} kaydı silinsin mi?`)) return;
  try {
    await sendSettings("DELETE", "goal_entries", entry.id);
    await refreshAfterSettingsChange();
    showToast("Kayıt silindi.");
  } catch (error) {
    showToast(`Silinemedi: ${error.message}`);
  }
}

// Biriken tutarın nereden okunduğu her hedefte açıkça yazar.
function goalSource(goal) {
  if (goal.account_id) {
    const account = settings.accounts.find((a) => a.id === goal.account_id);
    const name = account ? `“${account.name}”` : "bağlı hesap";
    return goal.saved_minor === null ? `Biriken hesaplanamıyor: ${name} bakiyesi izlenmiyor.` : `Biriken: ${name} bakiyesi.`;
  }
  const count = settings.goal_entries.filter((e) => e.goal_id === goal.id).length;
  return count ? `Biriken: elle girilen ${count} kaydın toplamı.` : "Biriken: henüz kayıt yok, elle girilir.";
}

function goalNote(goal) {
  const parts = [];
  if (goal.target_date) parts.push(`hedef tarihi ${formatDate(goal.target_date)}`);
  if (goal.monthly_needed_minor) parts.push(goal.months_left > 1 ? `ayda ${formatMoney(goal.monthly_needed_minor / 100)} ayırmak gerekiyor` : `kalan ${formatMoney(goal.remaining_minor / 100)} bu ay gerekiyor`);
  else if (goal.remaining_minor) parts.push(`${formatMoney(goal.remaining_minor / 100)} kaldı`);
  const text = parts.join(", ");
  return text.charAt(0).toLocaleUpperCase("tr-TR") + text.slice(1);
}

function goalItem(goal) {
  const item = makeElement("li", `goal-item${goal.active ? "" : " inactive-row"}`);
  const saved = goal.saved_minor || 0;
  const done = goal.saved_minor !== null && saved >= goal.target_minor;
  const head = makeElement("div", "goal-head");
  const name = makeElement("strong", "", goal.name);
  if (!goal.active) name.appendChild(makeElement("span", "status-tag muted-tag", "Pasif"));
  else if (done) name.appendChild(makeElement("span", "status-tag ok-tag", "Tamamlandı"));
  else if (goal.overdue) name.appendChild(makeElement("span", "status-tag", "Süresi geçti"));
  const amount = makeElement("span", "goal-amount", goal.saved_minor === null ? "—" : formatMoneySigned(saved / 100));
  amount.appendChild(makeElement("small", "", ` / ${formatMoney(goal.target_minor / 100)}`));
  head.append(name, amount);

  const share = Math.max(0, Math.min(100, saved / goal.target_minor * 100));
  const track = makeElement("div", "bar-track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", `${goal.name} ilerlemesi`);
  track.setAttribute("aria-valuenow", String(Math.floor(share)));
  const fill = makeElement("div", `bar-fill${done ? " done" : ""}`);
  fill.style.width = `${share}%`;
  track.appendChild(fill);

  const foot = makeElement("div", "goal-foot");
  foot.appendChild(makeElement("span", "card-muted", `%${Math.floor(share)}. ${goalNote(goal)}`));
  const actions = makeElement("div", "card-actions");
  actions.hidden = !controlsOwner(goal.member_id);
  if (goal.active && goal.account_id) actions.appendChild(actionButton("Para aktar", `${goal.name} hedefine para aktar`, () => transferToGoal(goal), "btn btn-sm"));
  else if (goal.active && editsOwner(goal.member_id)) actions.appendChild(actionButton("Birikim ekle", `${goal.name} hedefine birikim ekle`, () => openGoalEntry(goal), "btn btn-sm"));
  if (editsOwner(goal.member_id)) actions.appendChild(actionButton("Düzenle", `${goal.name} hedefini düzenle`, () => openSettingsDialog("goals", goal)));
  foot.appendChild(actions);
  item.append(head, track, foot, makeElement("small", "goal-source card-muted", goalSource(goal)));

  const entries = goal.account_id ? [] : settings.goal_entries.filter((e) => e.goal_id === goal.id);
  if (entries.length) {
    const history = makeElement("details", "goal-history");
    history.open = openGoalHistory.has(goal.id);
    history.addEventListener("toggle", () => (history.open ? openGoalHistory.add(goal.id) : openGoalHistory.delete(goal.id)));
    history.appendChild(makeElement("summary", "", `Geçmiş, ${entries.length} kayıt`));
    const list = document.createElement("ul");
    entries.forEach((entry) => {
      const row = document.createElement("li");
      row.append(makeElement("span", "card-muted", formatDate(entry.entry_date)),
        makeElement("span", "", entry.note || (entry.amount_minor > 0 ? "Ayrıldı" : "Geri alındı")),
        makeElement("strong", entry.amount_minor > 0 ? "amount-in" : "", `${entry.amount_minor > 0 ? "+" : "−"}${formatMoney(Math.abs(entry.amount_minor) / 100)}`));
      if (editsOwner(goal.member_id)) row.appendChild(actionButton("Sil", `${formatDate(entry.entry_date)} kaydını sil`, () => deleteGoalEntry(entry, goal), "text-action danger"));
      list.appendChild(row);
    });
    history.appendChild(list);
    item.appendChild(history);
  }
  return item;
}

// Bütçedeki "Özel Hedefler" payı ile hedeflerin bu ay istediği tutarı yan yana gösterir.
function renderGoalShare() {
  const category = savingCategories().find((c) => c.behavior === "personal_goal");
  byId("goal-share").hidden = !category;
  if (!category) return;
  const month = (settings.today || currentDateValue()).slice(0, 7);
  const rate = rateFor(category, Number(month.slice(0, 4)));
  const share = budgetBase(month).amount * rate / 100;
  // Sağlık ya da yatırım birikiminde tutulan hedef o paydan karşılanır; burada sayılmaz.
  const boxOf = (goal) => (settings.accounts.find((a) => a.id === goal.account_id) || {}).saving_category_id || category.id;
  const active = (settings.goals || []).filter((g) => g.active);
  const goals = active.filter((g) => boxOf(g) === category.id);
  const needed = (list) => list.reduce((sum, g) => sum + (g.monthly_needed_minor || 0), 0) / 100;
  const family = needed(goals.filter((g) => !g.member_id));
  const personal = needed(goals.filter((g) => g.member_id));
  const total = family + personal;
  const onlyMine = goals.every((g) => !g.member_id || g.member_id === viewerId());

  const line = makeElement("p", "goal-share-line");
  line.append(makeElement("strong", "", formatMoney(share)), ` ${monthWord(month)} ayında ${category.name} payı (gelirin %${formatRate(rate)} kadarı). `,
    total ? `Tarihi olan hedefler bu ay ${formatMoney(total)} istiyor: aile ${formatMoney(family)}, ${onlyMine ? "sizin" : "kişisel"} ${formatMoney(personal)}.`
      : "Tarih girilen hedeflerin ayda ne istediği burada karşılaştırılır.");
  const track = makeElement("div", "bar-track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", "Hedeflerin istediği tutarın paya oranı");
  const used = share > 0 ? Math.min(100, total / share * 100) : total > 0 ? 100 : 0;
  track.setAttribute("aria-valuenow", String(Math.round(used)));
  const fill = makeElement("div", `bar-fill${total > share + 0.005 ? " over" : ""}`);
  fill.style.width = `${used}%`;
  track.appendChild(fill);

  const notes = [];
  if (total > share + 0.005) notes.push(`Pay ${formatMoney(total - share)} yetmiyor: tarihi erteleyebilir, tutarı düşürebilir ya da Yıllık Plan'da payı artırabilirsiniz.`);
  else if (total) notes.push(`Pay yetiyor, ${formatMoney(share - total)} artıyor.`);
  active.filter((g) => boxOf(g) !== category.id).forEach((goal) => {
    const other = categories.find((c) => c.id === boxOf(goal));
    if (other) notes.push(`“${goal.name}” ${other.name} birikiminde tutulduğu için burada sayılmadı.`);
  });
  const accounts = boxAccounts(category).filter((a) => a.track_balance);
  notes.push(accounts.length
    ? `${category.name} birikiminde ${formatMoneySigned(accounts.reduce((sum, a) => sum + a.balance_minor, 0) / 100)} var; ${monthWord(month)} ayında ${formatMoney(savedIn(category, month))} ayrıldı.`
    : "Bu pay için henüz birikim hesabı seçilmemiş; Aile Kasası sayfasından ekleyebilirsiniz.");
  byId("goal-share-body").replaceChildren(line, track, makeElement("p", "card-muted", notes.join(" ")));
}

function renderGoals() {
  renderGoalShare();
  const box = byId("goal-list");
  box.replaceChildren();
  const goals = settings.goals || [];
  const active = goals.filter((g) => g.active);
  byId("goal-totals").hidden = !active.length;
  const sum = (read) => active.reduce((total, goal) => total + (read(goal) || 0), 0) / 100;
  if (active.length) {
    const saved = sum((g) => g.saved_minor);
    const target = sum((g) => g.target_minor);
    byId("goals-saved").textContent = formatMoneySigned(saved);
    byId("goals-saved-note").textContent = `${active.length} etkin hedef`;
    byId("goals-target").textContent = formatMoney(target);
    byId("goals-target-note").textContent = `${formatMoney(sum((g) => g.remaining_minor))} kaldı`;
    byId("goals-monthly").textContent = formatMoney(sum((g) => g.monthly_needed_minor));
  }
  if (!goals.length) {
    box.appendChild(makeElement("section", "card card-empty", "Henüz birikim hedefi yok. Tatil, acil durum fonu ya da kişisel bir alışveriş için “Hedef ekle” ile başlayın; tarih girerseniz ayda ne kadar ayırmanız gerektiğini gösteririz."));
    return;
  }
  // Önce aile hedefleri, sonra giriş yapanınkiler, sonra paylaşan diğer üyeler.
  const others = [...settings.members].sort((a, b) => Number(b.id === viewerId()) - Number(a.id === viewerId()));
  const groups = [["Aile hedefleri", null], ...others.map((m) => [m.id === viewerId() ? "Benim hedeflerim" : `${m.name}: kişisel hedefler`, m.id])];
  groups.forEach(([title, memberId]) => {
    const own = active.filter((g) => g.member_id === memberId);
    if (!own.length) return;
    const card = makeElement("section", "card");
    const header = makeElement("div", "card-header");
    const sumOwn = (read) => own.reduce((total, goal) => total + (read(goal) || 0), 0) / 100;
    header.append(makeElement("h2", "card-title", title),
      makeElement("span", "card-muted", `${formatMoneySigned(sumOwn((g) => g.saved_minor))} birikti, hedef ${formatMoney(sumOwn((g) => g.target_minor))}`));
    const list = makeElement("ul", "goal-list");
    own.forEach((goal) => list.appendChild(goalItem(goal)));
    card.append(header, list);
    box.appendChild(card);
  });
  const archived = goals.filter((g) => !g.active);
  if (archived.length) {
    const card = makeElement("details", "card goal-archive");
    card.appendChild(makeElement("summary", "", `Pasif hedefler (${archived.length})`));
    const list = makeElement("ul", "goal-list");
    archived.forEach((goal) => list.appendChild(goalItem(goal)));
    card.appendChild(list);
    box.appendChild(card);
  }
}

// ---- Benim sayfam ----
// Sayfa giriş yapanındır; başka bir üyenin sekmesi yalnız o üye bir şey paylaşıyorsa görünür.
let pageMemberId = null;
const shares = (member) => member.share_details !== "none" || member.share_wealth;

function visibleMembers() {
  return settings.members.filter((m) => m.active && (!viewerId() || m.id === viewerId() || shares(m)))
    .sort((a, b) => (b.id === viewerId()) - (a.id === viewerId()));
}

function currentMember() {
  const rows = visibleMembers();
  return rows.find((m) => m.id === pageMemberId) || rows.find((m) => m.id === viewerId()) || rows[0] || null;
}

function selectMember(id) {
  pageMemberId = id;
  renderMe();
}

function valueRow(label, note, value, className = "") {
  const item = document.createElement("li");
  const who = makeElement("div", "kasa-who");
  who.appendChild(makeElement("span", "", label));
  if (note) who.appendChild(makeElement("small", "card-muted", note));
  item.append(who, makeElement("span", `kasa-amount ${className}`, value));
  return item;
}

function renderMyWealth(member) {
  const list = byId("me-wealth");
  list.replaceChildren();
  // Kasa sayılan hesap aileye aittir; kişisel toplama katılmaz.
  const owned = settings.accounts.filter((a) => a.owner_member_id === member.id && !a.is_kasa && (a.active || a.balance_minor));
  const accounts = owned.filter((a) => a.kind !== "kredi_karti");
  const assets = portfolioData.assets.filter((a) => a.owner_member_id === member.id && a.quantity_micro);
  accounts.forEach((account) => {
    const balance = balanceText(account);
    list.appendChild(valueRow(account.name, ACCOUNT_KIND_LABELS[account.kind], balance.text, balance.className));
  });
  assets.forEach((asset) => list.appendChild(valueRow(asset.name, ASSET_TYPE_LABELS[asset.asset_type],
    asset.value_minor === null ? "Fiyat yok" : formatMoney(asset.value_minor / 100))));
  const cardBalance = owned.filter((a) => a.kind === "kredi_karti" && a.track_balance).reduce((sum, a) => sum + a.balance_minor, 0);
  if (cardBalance) list.appendChild(valueRow(cardBalance < 0 ? "Kart borcu" : "Kartta fazla ödeme", null, formatMoneySigned(cardBalance / 100), cardBalance < 0 ? "over-text" : ""));
  if (!list.children.length) {
    list.appendChild(makeElement("li", "card-muted", "Kişiye ait hesap ya da yatırım yok. Hesap ve varlık düzenlerken sahibi seçilir."));
    return;
  }
  const total = accounts.reduce((sum, a) => sum + (a.balance_minor || 0), 0) + assets.reduce((sum, a) => sum + (a.value_minor || 0), 0) + cardBalance;
  const row = valueRow("Net toplam", null, formatMoneySigned(total / 100));
  row.className = "value-total";
  list.appendChild(row);
}

function renderMyCards(member) {
  const list = byId("me-cards");
  list.replaceChildren();
  const cards = settings.accounts.filter((a) => a.owner_member_id === member.id && a.card && a.active);
  cards.forEach((account) => {
    const card = account.card;
    const note = card.remaining_minor
      ? `Açık dönem harcaması. Son ekstreden ${formatMoney(card.remaining_minor / 100)} ödenecek${card.due_date ? `, son ödeme ${formatDate(card.due_date)}` : ""}`
      : "Açık dönem harcaması. Ödenecek ekstre yok";
    list.appendChild(valueRow(account.name, note, formatMoney(card.period_spent_minor / 100)));
  });
  if (!cards.length) list.appendChild(makeElement("li", "card-muted", "Kayıtlı kredi kartı yok."));
}

function renderMe() {
  const member = currentMember();
  byId("me-empty").hidden = Boolean(member);
  byId("me-content").hidden = !member;
  const people = visibleMembers();
  const picker = byId("me-picker");
  picker.hidden = people.length < 2;
  const focused = picker.contains(document.activeElement);
  picker.replaceChildren(...people.map((m) => {
    const selected = member && m.id === member.id;
    const button = makeElement("button", `btn${selected ? " active" : ""}`, m.id === viewerId() ? `${m.name} (ben)` : m.name);
    button.type = "button";
    button.setAttribute("aria-pressed", String(Boolean(selected)));
    button.addEventListener("click", () => selectMember(m.id));
    return button;
  }));
  if (focused) picker.querySelector('[aria-pressed="true"]')?.focus();
  renderSharing(member);
  if (!member) return;

  const mine = session.member_id === null || member.id === viewerId();
  // Birikim, yatırım, hedef ve kartlar sahibi paylaşmadıkça gösterilmez; yönetici hesabı hepsini görür.
  const open = mine || isAdminAccount() || member.share_wealth;
  document.querySelectorAll("#page-me .me-private").forEach((card) => { card.hidden = !open; });
  byId("me-closed").hidden = open;
  byId("me-closed").textContent = open ? "" : `${member.name} birikim, yatırım, hedef ve kartlarını paylaşmıyor.`;
  byId("me-wealth-title").textContent = mine ? "Varlıklarım" : "Varlıkları";
  byId("me-goals-title").textContent = mine ? "Hedeflerim" : "Hedefleri";
  byId("me-spending-title").textContent = mine ? "Nereye harcadım" : "Nereye harcadı";
  byId("me-cards-title").textContent = mine ? "Kartlarım" : "Kartları";
  byId("me-add-goal").hidden = !mine && !isAdminAccount();
  byId("me-cards-link").hidden = !mine && !isAdminAccount();

  const month = selectedMonth;
  const monthly = transactionsForSelectedMonth();
  const sum = (rows) => rows.reduce((total, t) => total + t.amount, 0);
  const income = sum(monthly.filter((t) => t.type === "income" && t.memberId === member.id));
  // Üyenin ödediği: kendi hesap ve kartlarından ya da sahipsiz hesaptan (nakit) adına girilenler.
  // Kasadan ödenen sayılmaz; o para kasaya katkı olarak zaten düşülmüştür.
  const accounts = new Map(settings.accounts.map((a) => [a.id, a]));
  const paid = monthly.filter((t) => {
    if (t.type !== "expense") return false;
    const account = accounts.get(t.accountId);
    if (account && account.is_kasa) return false;
    return account && account.owner_member_id ? account.owner_member_id === member.id : t.memberId === member.id;
  });
  const expenses = paid.filter((t) => !t.family);
  const family = sum(paid.filter((t) => t.family));
  const kasa = kasaMonth(month);
  const given = (kasa.contributions[String(member.id)] || 0) / 100;
  const taken = (kasa.withdrawals[String(member.id)] || 0) / 100;
  const incomeRows = (settings.member_incomes || []).filter((r) => r.member_id === member.id && r.effective_month <= month);
  const expected = incomeRows.length ? incomeRows[incomeRows.length - 1].monthly_income_minor / 100 : 0;

  byId("me-income-label").textContent = `${monthWord(month)} geliri`;
  byId("me-income").textContent = formatMoney(income);
  byId("me-income-note").textContent = expected ? `Beklenen düzenli ${formatMoney(expected)}` : "Düzenli gelir girilmemiş";
  byId("me-spent-label").textContent = `${monthWord(month)} kişisel harcaması`;
  byId("me-spent").textContent = formatMoney(sum(expenses));
  byId("me-spent-note").textContent = "Aile harcamaları ayrı sayılır";
  byId("me-kasa").textContent = formatMoney(given + family);
  const parts = [`Kasaya ${formatMoney(given)}`];
  if (family) parts.push(`cebinden aile harcaması ${formatMoney(family)}`);
  if (expectedKasa(member, month)) parts.push(`kasada beklenen ${formatMoney(expectedKasa(member, month) / 100)}`);
  byId("me-kasa-note").textContent = parts.join(", ");
  const left = Math.round((income - sum(expenses) - family - given + taken) * 100) / 100;
  byId("me-left").textContent = formatMoneySigned(left);
  byId("me-left").classList.toggle("negative", left < 0);
  byId("me-left-note").textContent = `${taken ? `Kasadan alınan ${formatMoney(taken)} dahil; ` : ""}kişisel harcama ve aile katkısı düşülünce`;

  if (open) {
    renderMyWealth(member);
    renderMyCards(member);
    const goals = (settings.goals || []).filter((g) => g.active && g.member_id === member.id);
    byId("me-goals").replaceChildren(...(goals.length ? goals.map(goalItem)
      : [makeElement("li", "goal-item card-muted", mine ? "Kişisel hedefiniz yok. “Hedef ekle” ile bir tane oluşturun." : "Kişisel hedef yok.")]));
  }

  const totals = new Map();
  expenses.forEach((t) => totals.set(t.category, (totals.get(t.category) || 0) + t.amount));
  byId("me-spending").replaceChildren(totals.size ? splitList(topCategories([...totals].sort((a, b) => b[1] - a[1])))
    : makeElement("p", "card-muted", "Bu ay kişisel harcama yok."));
}

// ---- Yan menüdeki hesap defteri ----
const SIDE_GROUPS = [
  ["Banka ve nakit", ["ortak", "banka", "nakit"]],
  ["Kredi kartları", ["kredi_karti"]],
  ["Birikim ve yatırım", ["birikim", "yatirim"]]
];
const wholeMoney = new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", maximumFractionDigits: 0 });

function sideAccount(name, value, title, onClick) {
  const button = makeElement("button", "side-account");
  button.type = "button";
  button.title = title;
  button.append(makeElement("span", "", name), makeElement("span", value !== null && value < 0 ? "negative" : "", value === null ? "—" : wholeMoney.format(value)));
  button.addEventListener("click", onClick);
  return button;
}

// Bakiyesi izlenen hesaplar ve portföyün güncel değeri; alttaki toplam kart borcunu düşer.
function renderSideAccounts() {
  const box = byId("side-accounts");
  box.replaceChildren();
  let net = 0;
  let counted = false;
  SIDE_GROUPS.forEach(([title, kinds]) => {
    const rows = settings.accounts.filter((account) => account.active && !account.private && kinds.includes(account.kind));
    const portfolio = kinds.includes("yatirim") ? totalInvestments() : 0;
    if (!rows.length && !portfolio) return;
    const tracked = rows.filter((account) => account.track_balance);
    const total = tracked.reduce((sum, account) => sum + account.balance_minor, 0) / 100 + portfolio;
    const group = makeElement("div", "side-group");
    const head = makeElement("div", "side-group-head", title);
    if (tracked.length || portfolio) {
      head.appendChild(makeElement("span", total < 0 ? "negative" : "", wholeMoney.format(total)));
      net += total;
      counted = true;
    }
    group.appendChild(head);
    rows.forEach((account) => {
      const value = account.track_balance ? account.balance_minor / 100 : null;
      const balance = value === null ? "bakiye izlenmiyor" : formatMoney(value);
      group.appendChild(sideAccount(account.name, value, `${account.name}: ${balance}. İşlemlerini gösterir.`, () => showTransactions({ account: String(account.id) })));
    });
    if (portfolio) group.appendChild(sideAccount("Yatırım portföyü", portfolio, `Güncel değer ${formatMoney(portfolio)}`, () => showPage("investments")));
    box.appendChild(group);
  });
  if (!counted) return;
  const total = makeElement("div", "side-total", "Net varlık");
  if (settings.accounts.some((account) => account.private)) total.title = "Başkalarının paylaşmadığı hesaplar hariç";
  total.appendChild(makeElement("span", net < 0 ? "negative" : "", wholeMoney.format(net)));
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
// [tarih, tutar] çiftleri. Paylaşılmayan harcamaların toplam satırı yerine günlük toplamları kullanılır.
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
  const budget = spendableAllocated();
  const key = (cls, label) => {
    const item = makeElement("span");
    item.append(makeElement("i", `swatch line ${cls}`), label);
    return item;
  };
  legend.replaceChildren(key("", monthWord(month)), ...(hasBefore ? [key("context", monthWord(before))] : []), ...(budget > 0 ? [key("limit", "Harcama bütçesi")] : []));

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
  svg.setAttribute("aria-label", summary.textContent);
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
}

new ResizeObserver((entries) => {
  const width = Math.round(entries[0].contentRect.width);
  if (!width || Math.abs(width - spendChartWidth) < 24 || !settings.household) return;
  renderSpendChart();
}).observe(document.getElementById("spend-chart"));

function showToast(message) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 2600);
}

function resetForm() {
  const formElement = byId("transaction-form");
  formElement.reset();
  editingId = null;
  populateFormOptions();
  byId("transaction-date").value = currentDateValue();
  byId("dialog-title").textContent = "İşlem ekle";
  byId("transaction-amount").setCustomValidity("");
  byId("repeat-field").hidden = false;
  byId("refund-from").hidden = true;
  editingTransaction = null;
  [...byId("transaction-type").options].forEach((option) => { option.disabled = false; });
  familyTouched = false;
  setSplitMode(false);
  byId("refund-of-field").hidden = true;
  byId("split-toggle").hidden = false;
}

function openDialog(transaction) {
  resetForm();
  if (transaction && transaction.id) {
    editingId = transaction.id;
    byId("dialog-title").textContent = "İşlemi düzenle";
    byId("repeat-field").hidden = true;
    const formType = isRefund(transaction) ? "refund" : transaction.type;
    byId("transaction-type").value = formType;
    populateFormOptions(transaction);
    applyTypeToForm(formType, transaction.categoryId, transaction);
    const parts = transaction.splitGroup ? transactions.filter((t) => t.splitGroup === transaction.splitGroup).sort((a, b) => a.id - b.id) : [];
    const total = parts.length ? parts.reduce((sum, t) => sum + t.amount, 0) : Math.abs(transaction.amount);
    byId("transaction-amount").value = String(total.toFixed(2)).replace(".", ",");
    if (parts.length) setSplitMode(true, parts.map((t) => ({ categoryId: t.categoryId, amount: t.amount })));
    // Bölünmüş gider yalnız gider olarak düzenlenir; türü değiştirmek için önce tek kategoriye indirilir.
    [...byId("transaction-type").options].forEach((option) => { option.disabled = Boolean(parts.length) && option.value !== "expense"; });
    byId("refund-from").hidden = formType !== "expense";
    byId("transaction-date").value = normalizeDate(transaction.date);
    byId("transaction-member").value = String(transaction.memberId ?? "");
    byId("transaction-account").value = String(transaction.accountId ?? "");
    byId("transaction-target").value = String(transaction.targetAccountId ?? "");
    byId("transaction-description").value = transaction.title;
    editingTransaction = transaction;
    if (transaction.type === "expense") {
      familyTouched = true;
      byId("transaction-family").checked = transaction.family;
    }
    toggleInstallments();
    if (transaction.installmentGroup) {
      // Taksitli alışveriş bütün olarak düzenlenir: toplam tutar ve ilk taksit tarihi.
      const group = installmentsOf(transaction);
      byId("dialog-title").textContent = "Taksitli alışverişi düzenle";
      byId("transaction-amount").value = formatSigned(purchaseTotal(transaction));
      byId("transaction-date").value = group[0].date;
      [...byId("transaction-type").options].forEach((option) => { option.disabled = option.value !== "expense"; });
      setInstallments(group[0].installmentCount);
    }
  } else if (transaction) {
    // Yeni kayıt, önceden doldurulmuş (ör. kart ekstre ödemesi).
    byId("transaction-type").value = transaction.type;
    applyTypeToForm(transaction.type, transaction.categoryId, transaction.refundOf ? { refundOf: transaction.refundOf } : undefined);
    if (transaction.categoryId) byId("transaction-category").value = String(transaction.categoryId);
    if (transaction.amount) byId("transaction-amount").value = formatSigned(transaction.amount);
    byId("transaction-date").value = transaction.date || currentDateValue();
    if (transaction.memberId) byId("transaction-member").value = String(transaction.memberId);
    if (transaction.accountId) byId("transaction-account").value = String(transaction.accountId);
    if (transaction.targetAccountId) byId("transaction-target").value = String(transaction.targetAccountId);
    byId("transaction-description").value = transaction.title || "";
  }
  if (!editingId) toggleInstallments();
  const dialog = byId("transaction-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function closeDialog() {
  const dialog = byId("transaction-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  resetForm();
}

// Türkçe tutar girişi: "1.234,56", "1234,56", "1234.56" ve "12,5" kabul edilir.
function parseAmount(raw) {
  let text = String(raw).trim().replace(/\s|₺|TL/gi, "");
  if (!text) return NaN;
  if (text.includes(",")) text = text.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return NaN;
  return Number(text);
}

// Seçenek listesi: etkin kayıtlar, düzenlenen işlemin bağlı olduğu pasif kayıt da eklenir.
function optionsFor(rows, keepId, label) {
  return rows.filter((row) => row.active || row.id === keepId).map((row) => new Option(label(row), String(row.id)));
}

// Hesaplar türlerine göre gruplanır.
function addAccountOptions(select, keepId, allowed = () => true) {
  Object.entries(ACCOUNT_KIND_LABELS).forEach(([kind, label]) => {
    const rows = settings.accounts.filter((account) => account.kind === kind && (allowed(account.id) || account.id === keepId));
    const options = optionsFor(rows, keepId, (account) => account.name);
    if (!options.length) return;
    const group = document.createElement("optgroup");
    group.label = label;
    group.append(...options);
    select.appendChild(group);
  });
}

function applyTypeToForm(type, selectedCategoryId, transaction) {
  const categorySelect = byId("transaction-category");
  categorySelect.replaceChildren();
  const keep = transaction ? transaction.categoryId : null;
  if (type !== "expense") setSplitMode(false);
  byId("split-toggle").hidden = type !== "expense" || splitActive;
  byId("refund-of-field").hidden = type !== "refund";
  if (type === "refund") fillRefundOptions(transaction ? transaction.refundOf : null, transaction ? transaction.id : null);
  byId("repeat-field").hidden = Boolean(editingId) || type === "refund" || splitActive;
  if (type === "expense" || type === "refund") {
    addExpenseCategories(categorySelect, keep);
  } else if (type === "income") {
    optionsFor(settings.categories.filter((c) => c.behavior === "income"), keep, (c) => c.name)
      .forEach((option) => categorySelect.add(option));
  } else {
    categorySelect.add(new Option("Transfer (bütçeyi etkilemez)", ""));
  }
  if (selectedCategoryId && [...categorySelect.options].some((option) => option.value === String(selectedCategoryId))) {
    categorySelect.value = String(selectedCategoryId);
  }
  categorySelect.disabled = type === "transfer";
  byId("category-label-text").textContent = type === "income" ? "Gelir türü" : "Kategori";
  const target = byId("transaction-target");
  byId("target-field").hidden = type !== "transfer";
  target.required = type === "transfer";
  if (type !== "transfer") target.value = "";
  byId("account-label-text").textContent = type === "income" ? "Gelirin girdiği hesap" : type === "transfer" ? "Kaynak hesap"
    : type === "refund" ? "Paranın döndüğü hesap" : "Ödeme hesabı";
}

// --- Bölünmüş işlem ve iade ---
let splitActive = false;

// Harcama kategorileri grup başlıklarıyla listelenir.
function addExpenseCategories(select, keepId) {
  const groups = new Map();
  settings.categories.filter((c) => SPENDING_BEHAVIORS.has(c.behavior) && (c.active || c.id === keepId)).forEach((category) => {
    if (!groups.has(category.group_name)) groups.set(category.group_name, []);
    groups.get(category.group_name).push(category);
  });
  groups.forEach((items, name) => {
    const group = document.createElement("optgroup");
    group.label = name;
    items.forEach((category) => group.appendChild(new Option(category.name, String(category.id))));
    select.appendChild(group);
  });
}

function addSplitRow(categoryId, amount) {
  const index = byId("split-rows").children.length + 1;
  const row = makeElement("div", "split-row");
  const select = document.createElement("select");
  select.className = "split-category";
  select.setAttribute("aria-label", `${index}. parça kategorisi`);
  addExpenseCategories(select, categoryId);
  if (categoryId) select.value = String(categoryId);
  else select.selectedIndex = -1;
  const input = document.createElement("input");
  input.className = "split-amount";
  input.inputMode = "decimal";
  input.autocomplete = "off";
  input.placeholder = "Tutar";
  input.setAttribute("aria-label", `${index}. parça tutarı`);
  if (amount) input.value = formatSigned(amount);
  input.addEventListener("input", updateSplitRemaining);
  const remove = makeElement("button", "row-action danger split-remove");
  remove.appendChild(icon("x"));
  remove.type = "button";
  remove.setAttribute("aria-label", `${index}. parçayı kaldır`);
  remove.addEventListener("click", () => {
    row.remove();
    const rest = byId("split-rows").children;
    if (rest.length < 2) {
      // Tek parça kalınca bölme kapanır; kalan parçanın kategorisi işlemin kategorisi olur.
      const last = rest[0] && rest[0].querySelector("select").value;
      setSplitMode(false);
      if (last) byId("transaction-category").value = last;
      return;
    }
    updateSplitRemaining();
  });
  row.append(select, input, remove);
  byId("split-rows").appendChild(row);
}

function splitParts() {
  return [...byId("split-rows").children].map((row) => ({
    categoryId: row.querySelector("select").value ? Number(row.querySelector("select").value) : null,
    amount: parseAmount(row.querySelector("input").value)
  }));
}

function updateSplitRemaining() {
  [...byId("split-rows").children].forEach((row, index) => {
    row.querySelector("select").setAttribute("aria-label", `${index + 1}. parça kategorisi`);
    row.querySelector("input").setAttribute("aria-label", `${index + 1}. parça tutarı`);
    row.querySelector("button").setAttribute("aria-label", `${index + 1}. parçayı kaldır`);
  });
  const total = parseAmount(byId("transaction-amount").value);
  const used = splitParts().reduce((sum, part) => sum + (Number.isNaN(part.amount) ? 0 : part.amount), 0);
  const left = Math.round(((Number.isNaN(total) ? 0 : total) - used) * 100) / 100;
  const label = byId("split-remaining");
  label.textContent = left === 0 ? "Tamamı dağıtıldı" : left > 0 ? `Dağıtılmayan: ${formatMoney(left)}` : `Fazla: ${formatMoney(-left)}`;
  label.className = left === 0 ? "amount-in" : "over-text";
}

const installmentCount = () => (byId("installment-field").hidden ? 1 : Number(byId("transaction-installments").value) || 1);

// Taksit yalnız kredi kartından yapılan gider için seçilir.
// Kutu, kullanıcı elle değiştirmedikçe kategoriye ve hesaba göre kendiliğinden işaretlenir.
let familyTouched = false;
function syncFamily() {
  const type = byId("transaction-type").value;
  byId("transaction-type-help").textContent = TRANSACTION_TYPE_HELP[type] || "";
  byId("family-field").hidden = !(type === "expense" || type === "refund") || splitActive;
  const account = settings.accounts.find((a) => a.id === Number(byId("transaction-account").value));
  const box = byId("transaction-family");
  box.disabled = Boolean(account && account.is_kasa);
  if (box.disabled) box.checked = true;
  else if (!familyTouched) {
    const category = settings.categories.find((c) => c.id === Number(byId("transaction-category").value));
    box.checked = Boolean(category && category.is_family);
  }
}

function toggleInstallments() {
  syncFamily();
  const account = settings.accounts.find((a) => a.id === Number(byId("transaction-account").value));
  const show = byId("transaction-type").value === "expense" && !splitActive && Boolean(account && account.kind === "kredi_karti");
  byId("installment-field").hidden = !show;
  if (!show) byId("transaction-installments").value = "1";
  updateInstallmentHint();
}

function updateInstallmentHint() {
  const count = installmentCount();
  const type = byId("transaction-type").value;
  const amount = parseAmount(byId("transaction-amount").value);
  byId("installment-hint").textContent = count < 2 ? ""
    : amount > 0 ? `Tutar alışverişin toplamıdır. Ayda ${formatMoney(amount / count)}; ilk taksit seçilen tarihte, sonrakiler birer ay arayla.`
      : "Tutar alanına alışverişin toplamını girin.";
  byId("split-toggle").hidden = type !== "expense" || splitActive || count > 1;
  byId("repeat-field").hidden = Boolean(editingId) || type === "refund" || splitActive || count > 1;
}

function setInstallments(count) {
  const select = byId("transaction-installments");
  if (![...select.options].some((o) => o.value === String(count))) select.add(new Option(`${count} taksit`, String(count)));
  select.value = String(count);
  updateInstallmentHint();
}

function setSplitMode(on, parts) {
  splitActive = on;
  byId("split-section").hidden = !on;
  byId("category-field").hidden = on;
  byId("transaction-category").disabled = on || byId("transaction-type").value === "transfer";
  byId("split-toggle").hidden = on || byId("transaction-type").value !== "expense";
  byId("repeat-field").hidden = on || Boolean(editingId) || byId("transaction-type").value === "refund";
  byId("split-rows").replaceChildren();
  if (on) {
    (parts || []).forEach((part) => addSplitRow(part.categoryId, part.amount));
    updateSplitRemaining();
  }
  toggleInstallments();
}

function fillRefundOptions(selectedId, selfId) {
  const select = byId("transaction-refund-of");
  select.replaceChildren(new Option("Bağımsız iade", ""));
  const refunded = (id) => -transactions.filter((t) => t.refundOf === id && t.id !== selfId).reduce((sum, t) => sum + t.amount, 0);
  transactions
    .filter((t) => t.type === "expense" && t.amount > 0 && t.id && !t.private && controlsAccount(t.accountId) && (canManage() || t.memberId === viewerId()) && t.id !== selfId && (!t.installmentGroup || t.id === t.installmentGroup)
      && (t.id === selectedId || refunded(t.id) < purchaseTotal(t)))
    .sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id)
    .slice(0, 60)
    .forEach((t) => select.add(new Option(`${formatDate(t.date)}, ${t.title}, ${formatMoney(purchaseTotal(t))}`, String(t.id))));
  select.value = selectedId && [...select.options].some((o) => o.value === String(selectedId)) ? String(selectedId) : "";
}

function applyRefundOriginal() {
  const original = transactions.find((t) => t.id === Number(byId("transaction-refund-of").value));
  if (!original) return;
  if ([...byId("transaction-category").options].some((o) => o.value === String(original.categoryId))) byId("transaction-category").value = String(original.categoryId);
  if (original.memberId) byId("transaction-member").value = String(original.memberId);
  if (original.accountId && controlsAccount(original.accountId)) byId("transaction-account").value = String(original.accountId);
  familyTouched = true;
  byId("transaction-family").checked = original.family;
  syncFamily();
  if (!byId("transaction-description").value.trim()) byId("transaction-description").value = `${original.title} iadesi`.slice(0, 80);
  const left = purchaseTotal(original) + transactions.filter((t) => t.refundOf === original.id && t.id !== editingId).reduce((sum, t) => sum + t.amount, 0);
  if (!byId("transaction-amount").value.trim() && left > 0) byId("transaction-amount").value = formatSigned(left);
}

function currentDateValue() {
  const today = new Date();
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
}

async function deleteTransaction(transaction) {
  const parts = transaction.splitGroup ? transactions.filter((t) => t.splitGroup === transaction.splitGroup).length : 1;
  const question = transaction.installmentGroup ? `“${transaction.title}” alışverişinin ${transaction.installmentCount} taksiti birlikte silinsin mi?`
    : parts > 1 ? `“${transaction.title}” bölünmüş harcamasının ${parts} parçası birlikte silinsin mi?` : `“${transaction.title}” işlemi silinsin mi?`;
  if (!window.confirm(question)) return;
  try {
    const response = await fetch(`/api/transactions/${transaction.id}`, { method: "DELETE" });
    if (response.status === 404) {
      transactions = transactions.filter((item) => item.id !== transaction.id);
      renderSummary();
      showToast("Kayıt zaten silinmiş; liste güncellendi.");
      return;
    }
    if (!response.ok) throw new Error("İşlem silinemedi.");
    transactions = transactions.filter((item) => item.id !== transaction.id && !(transaction.splitGroup && item.splitGroup === transaction.splitGroup)
      && !(transaction.installmentGroup && item.installmentGroup === transaction.installmentGroup));
    transactionsLoaded = true;
    await loadSettings();
    renderSummary();
    showToast("İşlem silindi.");
  } catch (error) {
    console.error(error);
    showToast("İşlem silinemedi; kayıt listede korundu.");
  }
}

function populateFormOptions(transaction) {
  const memberSelect = byId("transaction-member");
  memberSelect.replaceChildren();
  const members = canManage() ? settings.members : settings.members.filter((m) => m.id === viewerId());
  optionsFor(members, transaction ? transaction.memberId : null, (m) => m.name).forEach((option) => memberSelect.add(option));
  fillSourceAccounts(transaction ? transaction.accountId : null);
  if (!transaction && viewerId()) memberSelect.value = String(viewerId());
  const targetSelect = byId("transaction-target");
  targetSelect.replaceChildren(new Option("Hedef hesap seçin", ""));
  addAccountOptions(targetSelect, transaction ? transaction.targetAccountId : null);
  const ready = settings.members.some((m) => m.active) && settings.accounts.some((a) => a.active);
  byId("setup-hint").hidden = ready;
  byId("transaction-form").querySelector('button[type="submit"]').disabled = !ready;
  if (!transaction) applyTypeToForm(byId("transaction-type").value || "expense");
}

// Kaynak hesaplar işlem türüne göre değişir; seçili hesap listede kaldıkça korunur.
function fillSourceAccounts(keepId) {
  const select = byId("transaction-account");
  const chosen = select.value;
  const type = byId("transaction-type").value || "expense";
  select.replaceChildren();
  addAccountOptions(select, keepId, (id) => mayRecordFrom(id, type));
  if ([...select.options].some((option) => option.value === chosen)) select.value = chosen;
}

// ---- Üye, hesap ve kategori düzenleme penceresi ----
let settingsEditing = null;
const SETTINGS_TITLES = {
  members: ["Üye ekle", "Üyeyi düzenle"],
  accounts: ["Hesap ekle", "Hesabı düzenle"],
  categories: ["Kategori ekle", "Kategoriyi düzenle"],
  recurring: ["Tekrar eden işlem", "Tekrar eden işlemi düzenle"],
  goals: ["Hedef ekle", "Hedefi düzenle"]
};

function parseRate(raw) {
  const text = String(raw).trim().replace("%", "").replace(",", ".");
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(text)) return NaN;
  const value = Number(text);
  return value <= 100 ? Math.round(value * 100) : NaN;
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
  byId("settings-title").textContent = SETTINGS_TITLES[kind][row ? 1 : 0];
  byId("settings-name").value = row ? (kind === "recurring" ? row.title : row.name) : "";
  byId("settings-name").maxLength = kind === "recurring" ? 80 : 40;
  byId("settings-active").checked = row ? Boolean(row.active) : true;
  byId("settings-active-field").hidden = !row;
  const remove = byId("settings-delete");
  remove.hidden = !row || !row.active || (kind === "members" && !isAdmin());
  remove.textContent = row && row.used ? "Pasifleştir" : "Sil";
  if (kind === "members") {
    byId("settings-active-field").hidden = !row || !isAdmin();
    ["settings-income", "settings-income-from", "settings-kasa-expected"].forEach((id) => { byId(id).disabled = !canManage(); });
    byId("settings-manage-field").hidden = !isAdmin();
    byId("settings-can-manage").checked = row ? Boolean(row.can_manage) : true;
    byId("settings-income").value = row ? formatRate(row.monthly_income_minor / 100) : "";
    byId("settings-income-from").value = row ? (settings.today || currentDateValue()).slice(0, 7) : "";
    byId("settings-income-from-field").hidden = !row;
    renderIncomeHistory(row);
    byId("settings-kasa-expected").value = row && row.kasa_expected_minor ? formatSigned(row.kasa_expected_minor / 100) : "";
    byId("settings-kasa-expected").setCustomValidity("");
  }
  if (kind === "accounts") {
    const owner = byId("settings-owner");
    owner.replaceChildren();
    if (canManage()) owner.add(new Option("Ortak (kişiye ait değil)", ""));
    settings.members.filter((m) => (m.active && (canManage() || m.id === viewerId())) || (row && m.id === row.owner_member_id))
      .forEach((m) => owner.add(new Option(m.name, String(m.id))));
    byId("settings-kind").value = row ? row.kind : defaults.kind || "banka";
    byId("settings-is-kasa").checked = row ? Boolean(row.is_kasa) : byId("settings-kind").value === "ortak";
    owner.value = row && row.owner_member_id ? String(row.owner_member_id) : canManage() ? "" : String(viewerId());
    const saving = byId("settings-saving");
    saving.replaceChildren(new Option("Yok", ""), ...savingCategories().map((c) => new Option(c.name, String(c.id))));
    saving.value = String((row ? row.saving_category_id : defaults.saving) || "");
    byId("settings-payment-day").value = row && row.payment_day ? String(row.payment_day) : "";
    byId("settings-statement-day").value = row && row.statement_day ? String(row.statement_day) : "";
    byId("settings-limit").value = row && row.credit_limit_minor !== null && row.credit_limit_minor !== undefined ? formatSigned(row.credit_limit_minor / 100) : "";
    byId("settings-limit").setCustomValidity("");
    byId("settings-track").checked = row ? Boolean(row.track_balance) : false;
    byId("settings-opening").value = row && row.track_balance ? formatSigned(row.opening_balance_minor / 100) : "";
    byId("settings-opening-date").value = row && row.opening_date ? row.opening_date : currentDateValue();
    toggleBalanceFields();
    togglePaymentDay();
  }
  if (kind === "recurring") {
    byId("settings-amount").value = formatSigned(row.amount_minor / 100);
    byId("settings-frequency").value = row.frequency;
    byId("settings-next-date").value = row.next_date;
    byId("settings-end-date").value = row.end_date || "";
    byId("settings-recurring-what").textContent = `${TYPE_LABELS[row.transaction_type]}, ${recurringDescription(row).what}`;
  }
  if (kind === "goals") {
    const member = byId("settings-goal-member");
    member.replaceChildren();
    if (canManage() || (row && !row.member_id)) member.add(new Option("Aile (ortak hedef)", ""));
    settings.members.filter((m) => (m.active && controlsOwner(m.id)) || (row && m.id === row.member_id)).forEach((m) => member.add(new Option(m.name, String(m.id))));
    member.value = row ? String(row.member_id || "") : String(defaults.member || (canManage() ? "" : viewerId()));
    const account = byId("settings-goal-account");
    account.replaceChildren(new Option("Ben elle gireceğim", ""));
    settings.accounts.filter((a) => (a.active && a.track_balance && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer")) || (row && a.id === row.account_id)).forEach((a) => {
      const taken = settings.goals.some((g) => g.active && g.account_id === a.id && (!row || g.id !== row.id));
      const option = new Option(`${a.name} bakiyesi${taken ? " (başka hedefte)" : ""}`, String(a.id));
      option.disabled = taken;
      account.add(option);
    });
    account.value = row && row.account_id ? String(row.account_id) : "";
    byId("settings-goal-target").value = row ? formatSigned(row.target_minor / 100) : "";
    byId("settings-goal-target").setCustomValidity("");
    byId("settings-goal-date").value = row && row.target_date ? row.target_date : "";
  }
  if (kind === "categories") {
    const groups = [...new Set(settings.categories.map((c) => c.group_name))];
    byId("settings-groups").replaceChildren(...groups.map((g) => new Option(g)));
    byId("settings-group").value = row ? row.group_name : "";
    byId("settings-behavior").value = row ? row.behavior : "expense";
    const year = planYear();
    const current = categories.find((c) => row && c.id === row.id);
    byId("settings-rate").value = current ? formatRate(yearClosed(year) ? rateFor(current, year) : yearRate(current, year)) : "0";
    byId("settings-rate").disabled = yearClosed(year);
    byId("settings-rate-label").textContent = `${year} yılı oranı (%)`;
    byId("settings-rate-note").textContent = yearClosed(year)
      ? `${year} yılı kapatıldı; oranları değiştirmek için yılı yeniden açın.`
      : `${year} yılından itibaren geçerli olur; önceki yıllar değişmez.`;
    byId("settings-is-family").checked = Boolean(row && row.is_family);
    toggleRate();
  }
  const dialog = byId("settings-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function closeSettingsDialog() {
  const dialog = byId("settings-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  settingsEditing = null;
}

function formatSigned(value) {
  return new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);
}

// Formlardaki seçimin altında ne anlama geldiğini yazan açıklamalar.
const ACCOUNT_KIND_HELP = {
  banka: "Maaşın yattığı, faturaların ödendiği banka hesabı.",
  ortak: "Birden çok kişinin kullandığı hesap. Yeni ortak hesap aile kasası sayılır.",
  kredi_karti: "Harcamalar kart borcunda birikir. Ekstreyi ödediğinizde bankadan karta \"Hesap transferi\" girin.",
  nakit: "Cüzdandaki ya da evdeki nakit.",
  birikim: "Vadeli ya da para biriktirilen hesap. Buraya aktarmak harcama sayılmaz.",
  yatirim: "Aracı kurum hesabı. Fon, hisse ve altın alışları bu hesaptan düşülür."
};
const OWNER_HELP = {
  shared: " Sahibi \"Ortak\" olan hesap ailenindir.",
  member: " Sahibi olan hesabı yalnız o kişi (ve yönetici) değiştirir; onun sayfasında görünür."
};
const BEHAVIOR_HELP = {
  expense: "Gelirin bir oranı bu kaleme aylık bütçe olur; girdiğiniz harcamalar bu bütçeden düşer.",
  donation: "Harcama gibi bütçeden düşer; bağış ve zekât ayrı görünür.",
  reserve: "Acil durum ve sağlık için kenara ayrılan pay. Harcama sayılmaz.",
  investment_allocation: "Yatırıma ayrılan pay. Harcama sayılmaz.",
  personal_goal: "Hedefler için ayrılan pay. Harcama sayılmaz.",
  income: "Gelir girerken seçilen tür (maaş, kira geliri). Oranı yoktur."
};
const TRANSACTION_TYPE_HELP = {
  expense: "Seçtiğiniz hesaptan ya da karttan çıkan para.",
  income: "Hesaba giren para: maaş, kira, ek iş.",
  transfer: "Paranın hesaplar arasında yer değiştirmesi: kart borcu ödemek, birikime ya da kasaya aktarmak. Harcama sayılmaz.",
  refund: "Daha önceki bir harcamadan geri gelen para; o kategorinin harcamasını azaltır."
};

function describeAccountKind() {
  byId("settings-kind-help").textContent = ACCOUNT_KIND_HELP[byId("settings-kind").value]
    + OWNER_HELP[byId("settings-owner").value ? "member" : "shared"];
}

function toggleBalanceFields() {
  byId("settings-balance-fields").hidden = !byId("settings-track").checked;
  byId("settings-opening-help").hidden = !byId("settings-track").checked;
}

function togglePaymentDay() {
  byId("settings-card-fields").hidden = byId("settings-kind").value !== "kredi_karti";
  byId("settings-kasa-field").hidden = !canManage() || ["kredi_karti", "yatirim"].includes(byId("settings-kind").value);
  byId("settings-saving-field").hidden = !canManage() || byId("settings-kind").value === "kredi_karti" || Boolean(byId("settings-owner").value);
  describeAccountKind();
}

function toggleRate() {
  const income = byId("settings-behavior").value === "income";
  byId("settings-rate-field").hidden = income;
  byId("settings-rate-note").hidden = income;
  if (income) byId("settings-rate").value = "0";
  byId("settings-family-field").hidden = !["expense", "donation"].includes(byId("settings-behavior").value);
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

function resetPin(member) {
  if (!window.confirm(`${member.name} adlı üyenin PIN'i sıfırlansın mı? Üye ilk girişinde yeni PIN belirler.`)) return;
  adminStep(() => sessionRequest("DELETE", `/api/members/${member.id}/pin`), `${member.name} adlı üyenin PIN'i sıfırlandı.`);
}

function renderJoinRequests() {
  const requests = settings.join_requests || [];
  byId("join-card").hidden = !requests.length;
  byId("join-rows").replaceChildren(...requests.map((request) => {
    const item = document.createElement("li");
    const who = document.createElement("div");
    who.appendChild(makeElement("strong", "", request.name));
    who.appendChild(makeElement("small", "card-muted", ` ${formatDate(request.created_at.slice(0, 10))} tarihinde istek gönderdi`));
    const actions = makeElement("div", "card-actions");
    actions.appendChild(actionButton("Onayla", `${request.name} isteğini onayla`,
      () => adminStep(() => sessionRequest("POST", `/api/join/${request.id}`), `${request.name} aileye eklendi. Gelirini ve hesaplarını girin.`), "btn btn-sm btn-primary"));
    actions.appendChild(actionButton("Reddet", `${request.name} isteğini reddet`,
      () => adminStep(() => sessionRequest("DELETE", `/api/join/${request.id}`), "İstek reddedildi."), "btn btn-sm"));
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
byId("admin-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const password = byId("admin-edit-new").value;
  if (password && password.length < 6) {
    showToast("Yeni şifre en az 6 karakter olmalıdır.");
    return;
  }
  adminStep(async () => {
    await sessionRequest("PUT", "/api/admin", { name: byId("admin-edit-name").value.trim(), current_password: byId("admin-edit-current").value, password });
    byId("admin-edit-current").value = "";
    byId("admin-edit-new").value = "";
  }, "Yönetici hesabı kaydedildi.");
});

async function refreshAfterSettingsChange() {
  await loadSettings();
  await loadPortfolio();
  await loadPersistedTransactions();
  renderSummary();
}

async function sendSettings(method, kind, id, body) {
  const response = await fetch(id ? `/api/${kind}/${id}` : `/api/${kind}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Kaydedilemedi.");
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
    const current = id ? settings.members.find((member) => member.id === id) : null;
    if (!current || current.monthly_income_minor !== newIncome || byId("settings-income-from").value !== (settings.today || currentDateValue()).slice(0, 7)) {
      body.monthly_income_minor = newIncome;
      if (id && byId("settings-income-from").value) body.income_from = byId("settings-income-from").value;
    }
    const rawExpected = byId("settings-kasa-expected").value.trim();
    const expected = rawExpected ? parseAmount(rawExpected) : 0;
    if (Number.isNaN(expected)) {
      byId("settings-kasa-expected").setCustomValidity("Tutarı 24.000 ya da 24.000,00 biçiminde girin.");
      byId("settings-kasa-expected").reportValidity();
      return;
    }
    body.kasa_expected_minor = expected ? Math.round(expected * 100) : null;
    if (!byId("settings-manage-field").hidden) body.can_manage = byId("settings-can-manage").checked;
  }
  if (kind === "accounts") {
    body.kind = byId("settings-kind").value;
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
    body.is_family = !byId("settings-family-field").hidden && byId("settings-is-family").checked;
  }
  try {
    await sendSettings(id ? "PUT" : "POST", kind, id, body);
    closeSettingsDialog();
    await refreshAfterSettingsChange();
    showToast(id ? "Değişiklik kaydedildi." : "Kayıt eklendi.");
  } catch (error) {
    showToast(`Kaydedilemedi: ${error.message}`);
  }
});

byId("settings-delete").addEventListener("click", async () => {
  if (!settingsEditing || !settingsEditing.id) return;
  const { kind, id } = settingsEditing;
  const name = byId("settings-name").value.trim();
  if (!window.confirm(`“${name}” silinsin mi? Kullanılmışsa pasifleştirilir, geçmiş kayıtlar korunur.`)) return;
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
  togglePaymentDay();
  if (settingsEditing && !settingsEditing.id) byId("settings-is-kasa").checked = byId("settings-kind").value === "ortak";
});
byId("settings-track").addEventListener("change", toggleBalanceFields);
byId("settings-owner").addEventListener("change", togglePaymentDay);
byId("open-distribute").addEventListener("click", openDistribute);
byId("distribute-form").addEventListener("submit", submitDistribute);
byId("distribute-close").addEventListener("click", closeDistribute);
byId("distribute-cancel").addEventListener("click", closeDistribute);
byId("distribute-source").addEventListener("change", () => { fillDistributeAccounts(); updateDistributeSummary(); });
byId("distribute-rows").addEventListener("input", (event) => { event.target.setCustomValidity(""); updateDistributeSummary(); });
byId("settings-behavior").addEventListener("change", toggleRate);
["settings-income", "settings-rate", "settings-opening", "settings-amount", "settings-limit", "settings-kasa-expected", "settings-goal-target", "goal-entry-amount"].forEach((id) => byId(id).addEventListener("input", (event) => event.target.setCustomValidity("")));

function showPage(name) {
  document.querySelectorAll(".nav-link").forEach((item) => {
    const active = item.dataset.page === name;
    item.classList.toggle("active", active);
    if (active) {
      item.setAttribute("aria-current", "page");
      byId("page-title").textContent = item.querySelector(".nav-label").textContent;
    } else {
      item.removeAttribute("aria-current");
    }
  });
  document.querySelectorAll(".page").forEach((page) => page.classList.toggle("active", page.id === `page-${name}`));
  // Telefonda menüde görünmeyen bir sayfadayken "Diğer" seçili durur.
  byId("nav-more").classList.toggle("active", !document.querySelector(`.nav-link[data-page="${name}"]`)?.hasAttribute("data-primary"));
  byId("month-nav").hidden = !byId(`page-${name}`).hasAttribute("data-months");
  closeMoreMenu();
  if (name === "reports") loadReport();
  window.scrollTo({ top: 0 });
}

function closeMoreMenu() {
  byId("sidebar").classList.remove("more-open");
  byId("nav-more").setAttribute("aria-expanded", "false");
}

document.querySelectorAll(".nav-link").forEach((button) => button.addEventListener("click", () => showPage(button.dataset.page)));
document.querySelectorAll("[data-go]").forEach((button) => button.addEventListener("click", () => showPage(button.dataset.go)));
byId("nav-more").addEventListener("click", () => {
  const open = byId("sidebar").classList.toggle("more-open");
  byId("nav-more").setAttribute("aria-expanded", String(open));
});
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeMoreMenu(); });

function selectMonth(month) {
  selectedMonth = month;
  planChoice = null;
  // Ay düğmeleri basılınca liste yeniden o aya döner.
  txFilter.scope = byId("filter-scope").value = "month";
  renderSummary();
}
byId("month-prev").addEventListener("click", () => selectMonth(monthShift(selectedMonth, -1)));
byId("month-next").addEventListener("click", () => selectMonth(monthShift(selectedMonth, 1)));

byId("open-transaction").addEventListener("click", () => openDialog());
byId("close-dialog").addEventListener("click", closeDialog);
byId("cancel-dialog").addEventListener("click", closeDialog);
byId("transaction-dialog").addEventListener("cancel", (event) => {
  event.preventDefault();
  closeDialog();
});
byId("transaction-type").addEventListener("change", (event) => {
  fillSourceAccounts(editingTransaction ? editingTransaction.accountId : null);
  applyTypeToForm(event.target.value);
  toggleInstallments();
});
byId("transaction-amount").addEventListener("input", (event) => {
  event.target.setCustomValidity("");
  updateInstallmentHint();
  if (splitActive) updateSplitRemaining();
});
byId("split-toggle").addEventListener("click", () => {
  const total = parseAmount(byId("transaction-amount").value);
  const category = byId("transaction-category").value ? Number(byId("transaction-category").value) : null;
  setSplitMode(true, [{ categoryId: category, amount: Number.isNaN(total) ? 0 : total }, { categoryId: null, amount: 0 }]);
  byId("split-rows").lastElementChild.querySelector("select").focus();
});
byId("split-add").addEventListener("click", () => {
  if (byId("split-rows").children.length >= 20) return;
  addSplitRow(null, 0);
  updateSplitRemaining();
});
byId("transaction-refund-of").addEventListener("change", applyRefundOriginal);
byId("transaction-account").addEventListener("change", toggleInstallments);
byId("transaction-category").addEventListener("change", syncFamily);
byId("transaction-family").addEventListener("change", () => { familyTouched = true; });
byId("transaction-installments").addEventListener("change", updateInstallmentHint);
byId("refund-from").addEventListener("click", () => {
  const original = editingTransaction;
  if (!original) return;
  closeDialog();
  openDialog({ type: "refund", refundOf: original.installmentGroup || original.id, categoryId: original.categoryId, memberId: original.memberId,
    accountId: original.accountId, title: `${original.title} iadesi`.slice(0, 80), date: currentDateValue() });
  applyRefundOriginal();
});

byId("transaction-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formElement = event.currentTarget;
  const form = new FormData(formElement);
  const type = form.get("type");
  const amountInput = byId("transaction-amount");
  const amount = parseAmount(form.get("amount"));
  if (!(amount > 0)) {
    amountInput.setCustomValidity("Tutarı 1.234,56 biçiminde, sıfırdan büyük girin.");
    amountInput.reportValidity();
    return;
  }
  const amountMinor = Math.round(amount * 100);
  const description = String(form.get("description")).trim();
  const categoryOption = byId("transaction-category").selectedOptions[0];
  const categoryName = type === "transfer" ? "" : (categoryOption ? categoryOption.textContent.split(" · ")[0] : "");
  const numberOrNull = (value) => (value ? Number(value) : null);
  const body = {
    title: description || (type === "transfer" ? "Hesap transferi" : categoryName || "İşlem"),
    member_id: numberOrNull(form.get("member")),
    account_id: numberOrNull(form.get("account")),
    target_account_id: type === "transfer" ? numberOrNull(form.get("target_account")) : null,
    category_id: type === "transfer" ? null : numberOrNull(byId("transaction-category").value),
    transaction_date: String(form.get("date")),
    amount_minor: amountMinor,
    transaction_type: type
  };
  const installments = installmentCount();
  if (installments > 1 || (editingTransaction && editingTransaction.installmentGroup)) body.installments = installments;
  if (!editingId && type !== "refund" && !splitActive && installments === 1 && form.get("repeat") && form.get("repeat") !== "none") body.repeat = form.get("repeat");
  if (type === "refund") body.refund_of = numberOrNull(byId("transaction-refund-of").value);
  if (!byId("family-field").hidden) body.is_family = byId("transaction-family").checked;
  if (splitActive) {
    const parts = splitParts();
    if (parts.some((part) => !part.categoryId || !(part.amount > 0))) {
      showToast("Her parça için kategori ve sıfırdan büyük tutar girin.");
      return;
    }
    if (parts.reduce((sum, part) => sum + Math.round(part.amount * 100), 0) !== amountMinor) {
      showToast("Parçaların toplamı işlem tutarına eşit olmalı.");
      return;
    }
    body.splits = parts.map((part) => ({ category_id: part.categoryId, amount_minor: Math.round(part.amount * 100) }));
    body.category_id = body.splits[0].category_id;
  } else if (editingTransaction && editingTransaction.splitGroup && type === "expense") {
    // Parçalar tek kategoriye indirildi: grup sıradan işleme döner.
    body.splits = [{ category_id: body.category_id, amount_minor: amountMinor }];
  }

  const saveButton = formElement.querySelector('button[type="submit"]');
  saveButton.disabled = true;
  try {
    const editing = editingId;
    const response = await fetch(editing ? `/api/transactions/${editing}` : "/api/transactions", {
      method: editing ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.error || "İşlem kaydedilemedi.");
    }
    selectedMonth = body.transaction_date.slice(0, 7) || selectedMonth;
    closeDialog();
    await loadSettings();
    await loadPersistedTransactions();
    if (body.repeat) showToast(`Kaydedildi; ${FREQUENCY_LABELS[body.repeat].toLocaleLowerCase("tr-TR")} tekrar edecek. Vadesi gelince Genel Bakış'ta onayınızı bekler.`);
    else if (body.installments > 1) showToast(`${body.installments} taksit olarak kaydedildi.`);
    else showToast(editing ? "İşlem güncellendi." : type === "refund" ? "İade kaydedildi; kategori harcamasından düşüldü." : body.splits ? `Harcama ${body.splits.length} kategoriye bölünerek kaydedildi.` : type === "income" ? "Gelir kaydedildi." : type === "transfer" ? "Transfer kaydedildi; bütçe toplamı değişmedi." : "Harcama kaydedildi.");
  } catch (error) {
    console.error(error);
    showToast(`Kaydedilemedi: ${error.message} Bilgiler formda korundu.`);
  } finally {
    saveButton.disabled = false;
  }
});

// Üye penceresinde gelir geçmişi; yanlış girilen bir ay kaldırılabilir (başlangıç hariç).
function renderIncomeHistory(member) {
  const box = byId("settings-income-history");
  box.replaceChildren();
  const history = member ? (settings.member_incomes || []).filter((row) => row.member_id === member.id) : [];
  box.hidden = history.length < 2;
  if (box.hidden) return;
  box.appendChild(makeElement("span", "history-title", "Gelir geçmişi"));
  history.forEach((row) => {
    const line = makeElement("span", "history-row", `${row.effective_month === "2000-01" ? "Başlangıç" : formatMonth(row.effective_month)}: ${formatMoney(row.monthly_income_minor / 100)}`);
    if (row.effective_month !== "2000-01" && canManage()) {
      line.appendChild(actionButton("Kaldır", `${formatMonth(row.effective_month)} gelir kaydını kaldır`, async () => {
        try {
          await sendSettings("PUT", "members", member.id, { remove_income_from: row.effective_month });
          await refreshAfterSettingsChange();
          renderIncomeHistory(settings.members.find((m) => m.id === member.id));
          showToast(`${formatMonth(row.effective_month)} gelir kaydı kaldırıldı.`);
        } catch (error) {
          showToast(error.message);
        }
      }));
    }
    box.appendChild(line);
  });
}

// Genel Bakış: üye bazında beklenen ve gerçekleşen gelir.
function renderIncomeCheck() {
  const body = byId("income-rows");
  body.replaceChildren();
  const monthTransactions = transactionsForSelectedMonth().filter((transaction) => transaction.type === "income");
  const today = (settings.today || currentDateValue()).slice(0, 7);
  let shown = 0;
  members.forEach((member) => {
    const expected = expectedIncomeFor(member, selectedMonth);
    const own = monthTransactions.filter((transaction) => transaction.memberId === member.id);
    const regular = own.filter((transaction) => transaction.category === "Düzenli gelir").reduce((sum, transaction) => sum + transaction.amount, 0);
    const extra = own.filter((transaction) => transaction.category !== "Düzenli gelir").reduce((sum, transaction) => sum + transaction.amount, 0);
    if (!member.active && !regular && !extra && !expected) return;
    shown += 1;
    const row = makeElement("div", "income-row");
    const info = document.createElement("div");
    const name = makeElement("strong", "", member.name);
    info.appendChild(name);
    const parts = [`Beklenen ${formatMoney(expected)}`];
    if (extra) parts.push(`ek gelir ${formatMoney(extra)}`);
    info.appendChild(makeElement("small", "", parts.join(", ")));
    let tag;
    if (!expected && !regular) tag = ["Gelir yok", "status-tag muted-tag"];
    else if (!regular) tag = selectedMonth > today ? ["Bekleniyor", "status-tag muted-tag"] : ["Girilmedi", "status-tag"];
    else if (Math.abs(regular - expected) < 0.005) tag = ["Tam", "status-tag ok-tag"];
    else tag = [regular > expected ? `${formatMoney(regular - expected)} fazla` : `${formatMoney(expected - regular)} eksik`, regular > expected ? "status-tag ok-tag" : "status-tag"];
    const amount = makeElement("strong", "amount-in", formatMoney(regular));
    name.appendChild(makeElement("span", tag[1], tag[0]));
    row.append(info, amount);
    body.appendChild(row);
  });
  byId("income-empty").hidden = shown > 0;
}

// ---- Yıl sonu ----
let yearCloseRequest = 0;
const formatMoneySigned = (value) => `${value < 0 ? "−" : ""}${formatMoney(Math.abs(value))}`;
async function loadYearClose() {
  if (!settings.household) return; // Ayarlar yüklenmeden (giriş öncesi) istek atılmaz.
  const year = planYear();
  const request = ++yearCloseRequest;
  const panel = byId("year-close-panel");
  // Başlamamış yılın yıl sonu yoktur.
  if (year > Number((settings.today || currentDateValue()).slice(0, 4))) {
    panel.hidden = true;
    return;
  }
  try {
    const response = await fetch(`/api/years/${year}/close`);
    if (!response.ok) throw new Error();
    const summary = await response.json();
    if (request !== yearCloseRequest) return;
    renderYearClose(summary);
    panel.hidden = false;
  } catch {
    panel.hidden = true;
  }
}

function renderYearClose(summary) {
  const { year } = summary;
  byId("year-close-title").textContent = `${year} yıl sonu`;
  const today = settings.today || currentDateValue();
  const thisYear = Number(today.slice(0, 4));
  let status;
  if (summary.closed) status = `Kapatıldı (${formatDate(summary.closed_at.slice(0, 10))}). Oranlar donduruldu; bu yıla kayıt eklenemez.`;
  else if (year > thisYear) status = "Bu yıl henüz başlamadı.";
  else if (year === thisYear && today < summary.closable_from) status = "Yıl henüz bitmedi; 31 Aralık'tan itibaren kapatılabilir. Aşağıdaki rakamlar bugüne kadarki kayıtlardan.";
  else status = "Bu yıl kapatılmadı. Kapatınca kalan tutar sonraki yılın yatırım tahsisine eklenir.";
  byId("year-close-status").textContent = status;
  byId("year-income").textContent = formatMoney(summary.income_minor / 100);
  byId("year-allocated").textContent = formatMoney(summary.allocated_minor / 100);
  byId("year-spent").textContent = formatMoney(summary.spent_minor / 100);
  const leftover = byId("year-leftover");
  leftover.textContent = formatMoneySigned(summary.leftover_minor / 100);
  leftover.classList.toggle("negative", summary.leftover_minor < 0);
  const target = summary.target ? summary.target.name : "yatırım kategorisi";
  byId("year-transfer-note").textContent = summary.transfer_minor > 0
    ? `${formatMoney(summary.transfer_minor / 100)}, ${year + 1} yılında “${target}” tahsisine ${summary.closed ? "aktarıldı" : "aktarılır"}. Bu bir bütçe kaydıdır; hesaplar arasında para taşınmaz.`
    : summary.leftover_minor < 0
      ? `Toplamda harcama tahsisi aşıldığı için ${year + 1} yılına aktarılacak tutar yok.`
      : `${year + 1} yılına aktarılacak kalan yok.`;
  const carried = byId("year-carried-in");
  carried.hidden = !summary.carried_in_minor;
  carried.textContent = summary.carried_in_minor ? `${year - 1} kapanışından bu yıla devreden yatırım tahsisi: ${formatMoney(summary.carried_in_minor / 100)}` : "";
  const body = byId("year-close-rows");
  body.replaceChildren();
  summary.categories.forEach((row) => {
    const tr = document.createElement("tr");
    addCell(tr, row.name);
    addCell(tr, `%${formatRate(row.rate_bp / 100)}`, "align-right");
    addCell(tr, formatMoney(row.allocated_minor / 100), "align-right");
    addCell(tr, formatMoney(row.spent_minor / 100), "align-right");
    addCell(tr, formatMoneySigned(row.leftover_minor / 100), `align-right ${row.leftover_minor < 0 ? "over-text" : "amount-in"}`);
    body.appendChild(tr);
  });
  if (!summary.categories.length) {
    const tr = document.createElement("tr");
    addCell(tr, "Bu yıl için gelir ya da harcama kaydı yok.", "muted-cell").colSpan = 5;
    body.appendChild(tr);
  }
  const button = byId("year-close-button");
  button.hidden = !canManage() || (!summary.closed && today < summary.closable_from) || (summary.closed && summary.next_year_closed);
  button.textContent = summary.closed ? `${year} yılını yeniden aç` : `${year} yılını kapat`;
  button.className = summary.closed ? "btn" : "btn btn-primary";
  button.onclick = () => toggleYearClose(summary);
}

async function toggleYearClose(summary) {
  const { year } = summary;
  const question = summary.closed
    ? `${year} yılı yeniden açılsın mı?\n\nDondurulan oranlar kaldırılır ve ${year + 1} yılına aktarılan tutar geri alınır. Kayıtlar silinmez.`
    : `${year} yılı kapatılsın mı?\n\nKalan ${formatMoneySigned(summary.leftover_minor / 100)}; ${formatMoney(summary.transfer_minor / 100)} ${year + 1} yılının yatırım tahsisine eklenir. Bu yılın oranları dondurulur ve bu yıla kayıt eklenemez. Gerekirse yeniden açabilirsiniz.`
      + (summary.due_recurring ? `\n\n${summary.due_recurring} tekrar eden kaydın tarihi bu yıl içinde; kapattıktan sonra bunları kaydedemez, yalnız atlayabilirsiniz.` : "");
  if (!window.confirm(question)) return;
  try {
    const response = await fetch(`/api/years/${year}/close`, { method: summary.closed ? "DELETE" : "POST" });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "İşlem yapılamadı.");
    await refreshAfterSettingsChange();
    showToast(summary.closed ? `${year} yılı yeniden açıldı.` : `${year} yılı kapatıldı.`);
  } catch (error) {
    showToast(error.message);
  }
}

// ---- Veri ve yedek ----
const BACKUP_REASONS = {
  elle: "Elle alınan",
  gunluk: "Günlük otomatik",
  "geri-yukleme-oncesi": "Geri yüklemeden önce",
};

function describeBackup(name) {
  const match = /^aile-butcesi-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})(?:-\d+)?-(.+)\.sqlite3$/.exec(name);
  if (!match) return { when: name, kind: "" };
  const [, y, mo, d, h, mi, , reason] = match;
  const kind = BACKUP_REASONS[reason] || (reason.startsWith("goc-oncesi") ? "Şema güncellemesinden önce" : reason);
  return { when: `${formatDate(`${y}-${mo}-${d}`)} ${h}:${mi}`, kind };
}

function formatSize(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
}

async function loadBackups() {
  const body = byId("backup-rows");
  try {
    const response = await fetch("/api/backups");
    if (!response.ok) throw new Error();
    const backups = await response.json();
    body.replaceChildren();
    if (!backups.length) {
      const row = document.createElement("tr");
      const cell = addCell(row, "Henüz yedek yok. \"Şimdi yedek al\" ile ilk yedeği alın.", "muted-cell");
      cell.colSpan = 4;
      body.appendChild(row);
      return;
    }
    backups.forEach((backup) => {
      const { when, kind } = describeBackup(backup.name);
      const row = document.createElement("tr");
      addCell(row, when);
      addCell(row, kind, "type-label");
      addCell(row, formatSize(backup.size), "align-right");
      const actions = document.createElement("td");
      const download = makeElement("a", "text-action", "İndir");
      download.href = `/api/backups/${encodeURIComponent(backup.name)}`;
      download.setAttribute("download", backup.name);
      download.setAttribute("aria-label", `${when} yedeğini indir`);
      actions.appendChild(download);
      actions.appendChild(actionButton("Geri yükle", `${when} yedeğini geri yükle`, () => restoreData(`/api/backups/${encodeURIComponent(backup.name)}/restore`, null, null, `${when} yedeği`)));
      row.appendChild(actions);
      body.appendChild(row);
    });
  } catch {
    body.replaceChildren();
  }
}

function countsText(counts) {
  const closed = counts.year_closings ? `, ${counts.year_closings} kapatılmış yıl` : ", kapatılmış yıl yok";
  return `${counts.members} üye, ${counts.accounts} hesap, ${counts.categories} kategori, ${counts.transactions} işlem, ${counts.recurring} tekrar eden kural${closed}`;
}

async function restoreData(url, body, contentType, label) {
  const options = { method: "POST", headers: contentType ? { "Content-Type": contentType } : {}, body: body || undefined };
  try {
    const preview = await fetch(`${url}?dry_run=1`, options);
    const previewResult = await preview.json().catch(() => ({}));
    if (!preview.ok) throw new Error(previewResult.error || "Dosya okunamadı.");
    const question = `${label} içinde ${countsText(previewResult.counts)} var.\n\nŞu anki kayıtların tamamı bunlarla değiştirilecek. Önce şu anki verinin yedeği alınır. Devam edilsin mi?`;
    if (!window.confirm(question)) return;
    const response = await fetch(url, options);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "Geri yüklenemedi.");
    // Sunucu geri yüklemeden sonra herkesi çıkarır (üyeler değişmiş olabilir); sonuç söylenip sayfa yeniden açılır.
    window.alert(`Geri yüklendi: ${result.counts.transactions} işlem. Önceki veri yedeklendi.\nYeniden giriş yapmanız gerekebilir.`);
    location.reload();
  } catch (error) {
    showToast(`Geri yüklenmedi: ${error.message} Mevcut veriler değişmedi.`);
  }
}

byId("backup-now").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  try {
    const response = await fetch("/api/backups", { method: "POST" });
    if (!response.ok) throw new Error();
    await loadBackups();
    showToast("Yedek alındı. Listeden indirip başka bir yere kopyalayabilirsiniz.");
  } catch {
    showToast("Yedek alınamadı.");
  } finally {
    byId("backup-now").disabled = false;
  }
});

byId("restore-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  const isJson = file.name.toLowerCase().endsWith(".json");
  await restoreData("/api/restore", file, isJson ? "application/json" : "application/vnd.sqlite3", `“${file.name}” dosyası`);
});

byId("scenario-select").addEventListener("change", (event) => {
  if (!confirmDiscardScenario()) {
    event.target.value = String(selectedScenarioId);
    return;
  }
  selectedScenarioId = Number(event.target.value);
  scenarioDraft = null;
  renderScenario();
});
byId("scenario-new").addEventListener("click", () => {
  if (!confirmDiscardScenario()) return;
  if (scenarioDirty()) {
    scenarioDraft = null;
    renderScenario();
  }
  openScenarioDialog(null);
});
byId("scenario-settings").addEventListener("click", () => openScenarioDialog(currentScenario()));
byId("scenario-activate").addEventListener("click", async () => {
  const scenario = currentScenario();
  if (!scenario) return;
  const activate = !scenario.active_since;
  try {
    await sendSettings("PUT", "scenarios", scenario.id, { is_active: activate });
    await loadSettings();
    renderScenario();
    showToast(activate ? `“${scenario.name}” devreye alındı. Genel Bakış'ta bu ayın harcaması senaryo sınırıyla gösterilir.` : "Senaryo devreden çıkarıldı.");
  } catch (error) {
    showToast(error.message);
  }
});
// Tek üye seçilince varsayılan, o üyenin gelirinin tamamının gitmesidir.
byId("scenario-member").addEventListener("change", (event) => {
  const drop = byId("scenario-drop");
  if (event.target.value && drop.value === "50") drop.value = "100";
  else if (!event.target.value && drop.value === "100") drop.value = "50";
});
byId("scenario-save").addEventListener("click", saveScenarioRules);
byId("scenario-reset").addEventListener("click", () => {
  scenarioDraft = null;
  renderScenario();
});
byId("scenario-form").addEventListener("submit", submitScenario);
byId("scenario-delete").addEventListener("click", deleteScenario);
byId("scenario-cancel").addEventListener("click", () => byId("scenario-dialog").close());
byId("scenario-close").addEventListener("click", () => byId("scenario-dialog").close());
window.addEventListener("beforeunload", (event) => {
  if (scenarioDirty()) event.preventDefault();
});
byId("fx-refresh").addEventListener("click", () => fetchMarket(false));
byId("asset-price-source").addEventListener("change", () => {
  byId("asset-price-source").dataset.touched = "1";
  applyPriceSource(true);
});
byId("asset-type").addEventListener("change", () => {
  // Yeni varlıkta kaynak elle seçilmediyse türe uygun kaynak önerilir.
  if (byId("asset-price-source").dataset.touched) return;
  byId("asset-price-source").value = DEFAULT_PRICE_SOURCE[byId("asset-type").value] || "elle";
  applyPriceSource(true);
});
byId("asset-symbol").addEventListener("change", () => applyPriceSource(true));
byId("asset-currency").addEventListener("change", () => applyPriceSource(true));
byId("fx-auto").addEventListener("change", async (event) => {
  try {
    await saveHousehold({ auto_fx: event.target.checked });
    showToast(event.target.checked ? "Kurlar ve fiyatlar her gün kendiliğinden alınacak." : "Kurlar ve fiyatlar artık kendiliğinden alınmayacak; elle girebilirsiniz.");
    if (event.target.checked) fetchMarket(true);
  } catch (error) {
    event.target.checked = !event.target.checked;
    showToast(error.message);
  }
});
byId("add-asset").addEventListener("click", () => openInvestDialog("asset"));
byId("asset-check-button").addEventListener("click", checkAssetPrice);
byId("asset-price-code").addEventListener("input", () => { byId("asset-check-result").textContent = ""; });
["asset-account", "asset-currency", "first-date"].forEach((id) => byId(id).addEventListener("change", updateAssetNotes));
["first-quantity", "first-price", "first-fee", "first-fx"].forEach((id) => byId(id).addEventListener("input", updateAssetNotes));
byId("add-trade").addEventListener("click", () => openInvestDialog("trade"));
byId("add-price").addEventListener("click", () => openInvestDialog("price"));
byId("invest-form").addEventListener("submit", submitInvest);
byId("invest-cancel").addEventListener("click", () => byId("invest-dialog").close());
byId("invest-close").addEventListener("click", () => byId("invest-dialog").close());
byId("trade-type").addEventListener("change", applyTradeType);
byId("trade-asset").addEventListener("change", applyTradeType);
byId("price-kind").addEventListener("change", applyPriceKind);
byId("price-asset").addEventListener("change", applyPriceKind);
["trade-quantity", "trade-price", "trade-fee"].forEach((id) => byId(id).addEventListener("input", updateTradeSummary));
byId("invest-delete").addEventListener("click", async () => {
  const asset = (settings.assets || []).find((item) => item.id === investEditing.id);
  if (!asset || !window.confirm(`“${asset.name}” ${asset.used ? "pasifleştirilsin" : "silinsin"} mi? İşlemleri ve fiyatları korunur.`)) return;
  try {
    await sendSettings("DELETE", "assets", asset.id);
    byId("invest-dialog").close();
    await refreshAfterSettingsChange();
    showToast(asset.used ? "Varlık pasifleştirildi." : "Varlık silindi.");
  } catch (error) {
    investError(error.message);
  }
});
byId("report-year").addEventListener("change", (event) => {
  reportYear = Number(event.target.value);
  loadReport();
});
byId("setup-form").addEventListener("submit", submitSetup);
byId("setup-back").addEventListener("click", () => showSetupStep(Math.max(1, setupStep - 1)));
byId("setup-add-member").addEventListener("click", () => addSetupMember());
byId("setup-add-account").addEventListener("click", () => addSetupAccount());
const leaveSetup = () => {
  if (setupMode === "wizard") sessionStorage.setItem("setup-later", "1");
  byId("setup-dialog").close();
  renderSummary();
};
byId("setup-skip").addEventListener("click", leaveSetup);
byId("setup-close").addEventListener("click", leaveSetup);
byId("setup-dialog").addEventListener("cancel", () => { if (setupMode === "wizard") sessionStorage.setItem("setup-later", "1"); });
byId("setup-resume").addEventListener("click", () => openSetup("wizard"));
byId("family-settings").addEventListener("click", () => openSetup("family"));
byId("member-note").addEventListener("click", () => openSettingsDialog("members"));
byId("account-note").addEventListener("click", () => openSettingsDialog("accounts"));
byId("category-note").addEventListener("click", () => openSettingsDialog("categories"));
byId("month-select").addEventListener("change", (event) => {
  if (!event.target.value) {
    event.target.value = selectedMonth;
    return;
  }
  selectedMonth = event.target.value;
  planChoice = null;
  renderSummary();
});
byId("plan-year").addEventListener("change", (event) => {
  planChoice = Number(event.target.value);
  renderPlan();
  loadYearClose();
});

byId("transaction-date").value = currentDateValue();
byId("month-select").value = selectedMonth;
wireSession();
renderSummary();
startSession()
  .then(loadSettings)
  .then(async () => {
    resetForm(); if (isAdmin()) loadBackups(); await loadPortfolio(); await loadPersistedTransactions(); maybeStartSetup();
    if (!settings.household || settings.household.auto_fx !== false) fetchMarket(true);
  })
  .catch((error) => {
    console.error(error);
    byId("transaction-data-source").textContent = "Sunucuya bağlanılamadı";
    showToast("Ayarlar yüklenemedi; sunucunun çalıştığını kontrol edin.");
  });
