// Ortak biçimler, sunucudan gelen veriler ve gelir hesabı.
// Dosyalar index.html'deki sırayla yüklenir ve aynı genel kapsamı paylaşır.

// Ailenin para birimi. Sayılar her durumda Türkçe yazılır; yalnız birim değişir.
const CURRENCY_NAMES = { TRY: "Türk lirası (₺)", USD: "ABD doları ($)", EUR: "Euro (€)", GBP: "İngiliz sterlini (£)" };
let familyCurrency = "TRY";
let money, wholeMoney;
const curName = () => (familyCurrency === "TRY" ? "TL" : familyCurrency);
const curSymbol = () => money.formatToParts(0).find((part) => part.type === "currency").value;
// Sayfada hazır duran "Tutar (TL)" gibi yazılar; seçeneklerdeki TL, lira demektir ve değişmez.
const currencyTexts = [];
for (let walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), node = walker.nextNode(); node; node = walker.nextNode()) {
  if (/\bTL\b/.test(node.nodeValue) && node.parentElement.tagName !== "OPTION") currencyTexts.push([node, node.nodeValue]);
}
function setCurrency(code) {
  familyCurrency = CURRENCY_NAMES[code] ? code : "TRY";
  const options = { style: "currency", currency: familyCurrency, currencyDisplay: "narrowSymbol" };
  money = new Intl.NumberFormat(NUM_LOCALE, { ...options, minimumFractionDigits: 2, maximumFractionDigits: 2 });
  wholeMoney = new Intl.NumberFormat(NUM_LOCALE, { ...options, maximumFractionDigits: 0 });
  currencyTexts.forEach(([node, text]) => { node.nodeValue = text.replace(/\bTL\b/g, curName()); });
  const others = Object.keys(CURRENCY_NAMES).filter((other) => other !== familyCurrency);
  document.getElementById("price-currency").replaceChildren(...others.map((other) => new Option(other, other)));
}
setCurrency(familyCurrency);

// Üyeler, hesaplar ve kategoriler sunucudaki tablolardan yüklenir (/api/settings).
let settings = { members: [], accounts: [], categories: [] };
let members = [];
let categories = [];
let regularIncome = new Set();  // beklenen maaşla karşılaştırılan gelir türleri

const BEHAVIOR_LABELS = {
  expense: "Harcama",
  donation: "Bağış",
  reserve: "Birikim",
  investment_allocation: "Yatırım payı",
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

// Harcama, bağış ve kişisel hedef kategorileri "harcanabilir" bütçeyi oluşturur; sağlık ve yatırım
// payları ayrılır, kalan bütçeye katılmaz.
const SPENDING_BEHAVIORS = new Set(["expense", "donation", "personal_goal"]);
const isSpending = (category) => SPENDING_BEHAVIORS.has(category.behavior);

function applySettings(data) {
  settings = data;
  setCurrency(data.household?.currency);
  renderHousehold();
  members = data.members.map((member) => ({ ...member, income: member.monthly_income_minor / 100 }));
  regularIncome = new Set(data.categories.filter((category) => category.is_regular).map((category) => category.id));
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

const monthNames = { oca: 1, şub: 2, mar: 3, nis: 4, may: 5, haz: 6, tem: 7, ağu: 8, eyl: 9, eki: 10, kas: 11, ara: 12,
  jan: 1, feb: 2, apr: 4, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };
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
  const [year, month, day] = normalized.split("-");
  return `${day}/${month}/${year}`;
}

// Sunucunun UTC damgasının ("2026-12-24 22:19:00") buradaki günü: gece yarısından sonra bir önceki gün yazılmasın.
function stampDate(value) {
  const local = new Date(`${value.replace(" ", "T")}Z`);
  return `${local.getFullYear()}-${String(local.getMonth() + 1).padStart(2, "0")}-${String(local.getDate()).padStart(2, "0")}`;
}

function formatMonth(value) {
  const [year, month] = value.split("-").map(Number);
  return new Intl.DateTimeFormat(DATE_LOCALE, { month: "long", year: "numeric" }).format(new Date(year, month - 1, 1));
}

function compareNewestFirst(a, b) {
  // Tarihler liste yüklenirken YYYY-AA-GG biçimine çevrilmiştir; düz karşılaştırma uzun listede çok daha hızlıdır.
  return a.date < b.date ? 1 : a.date > b.date ? -1 : (b.id || 0) - (a.id || 0);
}

// Seçili ayın kayıtları. Bir çizimde her kategori için yeniden istenir; liste ya da ay değişmedikçe bir kez süzülür.
let monthList = { source: null, month: "", rows: [] };
function transactionsForSelectedMonth() {
  if (monthList.source !== transactions || monthList.month !== selectedMonth) {
    monthList = { source: transactions, month: selectedMonth,
      rows: transactions.filter((transaction) => transaction.date.slice(0, 7) === selectedMonth).sort(compareNewestFirst) };
  }
  return monthList.rows;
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
const isRegular = (transaction) => regularIncome.has(transaction.categoryId);
const recordedRegular = () => transactionsForSelectedMonth().filter((t) => t.type === "income" && isRegular(t)).reduce((sum, t) => sum + t.amount, 0);
const yearMonths = (year) => Array.from({ length: 12 }, (_, index) => `${year}-${String(index + 1).padStart(2, "0")}`);
const expectedAnnualIncome = (year = monthYear()) => yearMonths(year).reduce((sum, month) => sum + expectedIncome(month), 0);


// Aylık tahsis gerçekleşen gelire göre yapılır; ay içinde hiç gelir girilmediyse beklenen gelir kullanılır.
// İçinde bulunulan ve gelecek aylarda her üye için: maaşı girildiyse girilen, girilmediyse beklenen tutar.
// Geçmiş aylarda maaş girildiyse yalnız girilenler sayılır; hiç maaş girilmediyse beklenen gelir kullanılır.
// Ek gelirler her durumda üstüne eklenir.
function budgetBase(month = selectedMonth) {
  // Bütçe dışı tutulan tek seferlik gelir dağıtılmaz.
  const income = transactions.filter((t) => t.type === "income" && !t.outsideBudget && normalizeDate(t.date).slice(0, 7) === month);
  const pastMonth = month < (settings.today || currentDateValue()).slice(0, 7);
  if (pastMonth) {
    const actual = income.reduce((sum, t) => sum + t.amount, 0);
    return income.some((t) => isRegular(t) && t.amount > 0) ? { amount: actual, planned: false } : { amount: actual + expectedIncome(month), planned: true };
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

// Geç gelen eski yanıt yenisinin üstüne yazılmaz.
let settingsRequest = 0;
let transactionsRequest = 0;
let transactionsTag = ""; // elimizdeki listenin özeti; değişmediyse sunucu listeyi yeniden göndermez

async function loadSettings(automatic = false) {
  const request = ++settingsRequest;
  const response = await fetch(automatic ? "api/settings?auto=1" : "api/settings");
  if (response.status === 401) reloadPage();
  if (!response.ok) throw new Error("Ayarlar yüklenemedi");
  const data = await response.json();
  // Sunucu yeniden başladıysa oturum düşmüştür; giriş ekranı yeniden açılır.
  if (session.member_id !== null && session.member_id !== undefined && data.viewer_id !== session.member_id) reloadPage();
  if (request !== settingsRequest) return;
  applySettings(data);
  // Açık işlem penceresinde seçilenler değişmesin; pencere kapanınca liste zaten yeniden kurulur.
  if (!byId("transaction-dialog").open) populateFormOptions();
}

async function loadPersistedTransactions(automatic = false) {
  const request = ++transactionsRequest;
  try {
    const response = await fetch(automatic ? "api/transactions?auto=1" : "api/transactions", { headers: transactionsLoaded && transactionsTag ? { "If-None-Match": transactionsTag } : {} });
    if (response.status === 304) {
      if (request === transactionsRequest) renderSummary();
      return;
    }
    if (!response.ok) throw new Error("Kayıtlar yüklenemedi");
    const saved = await response.json();
    if (request !== transactionsRequest) return;
    transactionsTag = response.headers.get("ETag") || "";
    transactions = saved.map((transaction) => ({
      id: transaction.id,
      version: transaction.version,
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
      outsideBudget: Boolean(transaction.outside_budget),
      // Başkasının paylaşmadığı harcamalar: yalnız ay, üye ve kategori toplamı gelir.
      private: Boolean(transaction.private),
      date: normalizeDate(transaction.transaction_date),
      amount: transaction.amount_minor / 100,
      fx: transaction.reporting_currency && (transaction.source_currency !== transaction.reporting_currency ||
               (transaction.target_currency && transaction.target_currency !== transaction.reporting_currency))
        ? {source:transaction.source_currency,target:transaction.target_currency,
           sourceMinor:transaction.source_native_minor,targetMinor:transaction.target_native_minor,
           targetReport:transaction.target_reporting_minor,report:transaction.reporting_currency} : null,
      type: transaction.transaction_type
    }));
    transactionsLoaded = true;
    renderSummary();
  } catch (error) {
    transactionsLoaded = false;
    refreshFailed = true;
    byId("transaction-data-source").textContent = "Sunucuya bağlanılamadı";
    console.error("Kalıcı işlem kayıtları yüklenemedi.", error);
  }
}
