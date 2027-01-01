// Gelir düşüşü senaryoları ve ay özeti.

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

// Üyenin gelir düşmeden önceki geliri. Maaş kaydı da düşürüldüyse kesinti ikinci kez sayılmaz; senaryo eski gelirle karşılaştırır.
function incomeBeforeDrop(scenario, member) {
  const month = scenarioMonth();
  const now = expectedIncomeFor(member, month);
  if (scenario.member_id ? scenario.member_id !== member.id : !member.active) return now;
  let before = 0;
  if (scenario.active_since) {
    const [year, number] = scenario.active_since.split("-").map(Number);
    before = expectedIncomeFor(member, number === 1 ? `${year - 1}-12` : `${year}-${String(number - 1).padStart(2, "0")}`);
  }
  if (!now && !before && scenario.member_id) {
    const history = (settings.member_incomes || []).filter((row) => row.member_id === member.id && row.effective_month <= month && row.monthly_income_minor);
    before = history.length ? history[history.length - 1].monthly_income_minor / 100 : 0;
  }
  return Math.max(now, before);
}
// Gelirden giden: maaş kaydındaki düşüş ile senaryodaki düşüşten büyük olanı.
const incomeLost = (scenario, member) => {
  if (scenario.member_id && scenario.member_id !== member.id) return 0;
  const before = incomeBeforeDrop(scenario, member);
  return Math.max(before - expectedIncomeFor(member, scenarioMonth()), before * scenario.income_drop_bp / 10000);
};

// Sabit harcama sınırı senaryoda kendiliğinden kısılmaz; kategoriye kalan tutarla çelişirse söylenir.
function fixedLimitWarnings(outcome) {
  const month = scenarioMonth();
  return outcome.rows.filter(({ category }) => !category.is_family).map(({ category, cut, kept }) => {
    const people = members.filter((member) => member.active && fixedLimit(member.id, month, category.id));
    const total = people.reduce((sum, member) => sum + fixedLimit(member.id, month, category.id), 0) / 100;
    if (!total || (!cut && total <= kept + 0.005)) return "";
    const who = people.map((member) => `${member.name} ${formatMoney(fixedLimit(member.id, month, category.id) / 100)}`).join(", ");
    return `${category.name}: sabit sınırlar kendiliğinden kısılmaz (${who}). Senaryoda bu kategoriye ${formatMoney(kept)} kalıyor.`;
  }).filter(Boolean);
}

// Senaryo seçili aydan bağımsızdır: bu ayın beklenen geliri ve güncel oranlarla hesaplanır.
function scenarioBase(scenario) {
  const thisMonth = scenarioMonth();
  const expected = members.reduce((sum, member) => sum + incomeBeforeDrop(scenario, member), 0);
  if (expected > 0) return expected;
  return transactions.filter((t) => t.type === "income" && isRegular(t) && t.date.slice(0, 7) === thisMonth)
    .reduce((sum, t) => sum + t.amount, 0);
}

function scenarioOutcome(scenario, rules) {
  const base = scenarioBase(scenario);
  const year = Number(scenarioMonth().slice(0, 4));
  const rows = categories.filter((category) => category.active && rateFor(category, year) > 0).map((category) => {
    const normal = base * rateFor(category, year) / 100;
    const cut = rules[String(category.id)] || 0;
    return { category, normal, cut, kept: normal * (10000 - cut) / 10000 };
  });
  const member = scenarioMember(scenario);
  const planned = members.some((person) => incomeBeforeDrop(scenario, person) > 0);
  // Tek üyenin senaryosunda yalnız onun geliri düşer. Hiç maaş tanımlanmadıysa bu ay girilen gelire bakılır.
  const recorded = () => !member ? base : transactions.filter((t) => t.type === "income" && isRegular(t) && t.memberId === member.id && t.date.slice(0, 7) === scenarioMonth())
      .reduce((sum, t) => sum + t.amount, 0);
  const lost = planned ? members.reduce((sum, person) => sum + incomeLost(scenario, person), 0) : recorded() * scenario.income_drop_bp / 10000;
  const income = base - lost + scenario.extra_income_minor / 100;
  const spending = rows.reduce((sum, row) => sum + row.kept, 0);
  return { base, rows, income, spending, gap: Math.round((income - spending) * 100) / 100 };
}

// Bakiyesi izlenen nakit, banka, ortak ve birikim hesapları; kart borcu düşülür, yatırımlar sayılmaz.
function liquidSavings() {
  const tracked = (settings.accounts || []).filter((account) => account.active && account.track_balance
    && account.kind !== "yatirim");
  if (tracked.some(a=>a.valuation_missing)) return null;
  const total=fxSafeSumMinor(tracked.map(a=>a.balance_minor));
  return tracked.length && total!==null ? total/100 : null;
}

function showWarnings(id, warnings) {
  byId(id).hidden = !warnings.length;
  byId(id).replaceChildren(...warnings.map((text) => makeElement("p", "", text)));
}

function runwayText(gap, base) {
  if (!base) return "Hesap için önce Aile ve Hesaplar'da üyelerin aylık gelirini girin.";
  if (gap === 0) return "Açık yok; birikim tüketilmiyor.";
  if (gap > 0) return `Senaryo geliri harcamayı karşılıyor; her ay ${formatMoney(gap)} artar.`;
  const deficit = formatMoney(-gap);
  const liquid = liquidSavings();
  if (liquid === null) return `Her ay ${deficit} açık var. Bakiyesi izlenen hesap olmadığı için birikimin kaç ay yeteceği hesaplanamıyor.`;
  if (liquid <= 0) return `Her ay ${deficit} açık var ve izlenen hesaplarda kullanılabilir birikim yok.`;
  const months = Math.floor(liquid / -gap);
  const span = months >= 120 ? "10 yıldan uzun" : months < 1 ? "bir aydan kısa" : `yaklaşık ${months} ay`;
  // Başkalarının paylaşmadığı hesaplar görünmez; sayı kişiye göre değişir.
  const partial = settings.accounts.some((account) => account.name_hidden) ? " Paylaşılmayan hesaplar bu hesaba girmez; birikim daha uzun yetebilir." : "";
  return `Her ay ${deficit} açık var. İzlenen hesaplardaki ${formatMoney(liquid)} (kart borcu düşülmüş, yatırımlar hariç) ${span} yeter.${partial}`;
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
  byId("scenario-meaning").textContent = scenario.active_since
    ? "Bu senaryo devrede: Genel Bakış'ta bu ayın harcaması senaryo sınırıyla karşılaştırılır, sınırı aşan kategori aşağıda işaretlenir. Bütçe oranlarınız ve kayıtlarınız değişmez."
    : "Bu senaryo yalnız bir hesaplamadır. Gelir gerçekten düşerse devreye alın: Genel Bakış'ta bu ayın harcaması senaryo sınırıyla karşılaştırılır. Bütçe oranlarınız ve kayıtlarınız değişmez.";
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
    percent.disabled = decision.value !== "cut" || !canManage();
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
  gap.textContent = outcome.gap === 0 ? "Açık yok" : `${outcome.gap < 0 ? "Açık " : "Fazla "}${formatMoney(Math.abs(outcome.gap))}`;
  gap.className = outcome.gap < 0 ? "over-text" : "amount-in";
  byId("scenario-runway").textContent = runwayText(outcome.gap, outcome.base);
  showWarnings("scenario-warnings", fixedLimitWarnings(outcome));
  const dirty = scenarioDirty();
  byId("scenario-dirty").hidden = !dirty;
  byId("scenario-save").disabled = !dirty;
  byId("scenario-reset").disabled = !dirty;
}

function renderScenarioOverview() {
  // Kutu yalnız bir senaryo devredeyken görünür.
  const scenario = activeScenario();
  byId("overview-scenario").hidden = !scenario;
  if (!scenario) return;
  const outcome = scenarioOutcome(scenario, scenario.rules);
  byId("overview-scenario-off").hidden = !canManage();
  byId("overview-scenario-name").textContent = `${scenario.name}: ${scenarioDropText(scenario)}`;
  const limit = outcome.rows.filter((row) => isSpending(row.category)).reduce((sum, row) => sum + row.kept, 0);
  byId("overview-scenario-result").textContent = `Bu ay ${formatMoney(spentThisMonth())} harcandı, sınır ${formatMoney(limit)}`;
  const stopped = outcome.rows.filter((row) => row.cut === 10000).length;
  const cut = outcome.rows.filter((row) => row.cut > 0 && row.cut < 10000).length;
  const decisions = [stopped ? `${stopped} kategori durdurulur` : "", cut ? `${cut} kategori kısılır` : ""].filter(Boolean).join(", ");
  byId("overview-scenario-detail").textContent = decisions || "Henüz kesinti kararı yok";
  showWarnings("overview-scenario-warnings", canManage() ? fixedLimitWarnings(outcome) : []);
}

async function confirmDiscardScenario() {
  return !scenarioDirty() || await confirmAction("Kaydedilmemiş kategori kararları silinsin mi?");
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

const scenarioError = (message) => showProblem("scenario-error", message);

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
  if (!scenario || !await confirmAction(`“${scenario.name}” senaryosu silinsin mi?`)) return;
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
  keepFocus(drawSummary);
  renderGuide();
  writeAddress();
}

function drawSummary() {
  const monthTransactions = transactionsForSelectedMonth();
  const spent = totalSpent();
  const { basis, targets, spendable: allocated, reserved } = monthlyAllocation();
  const remaining = Math.round((allocated - spent) * 100) / 100;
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
  byId("budget-note").textContent = !basis.amount
    ? "Bu ay ne girilmiş ne de beklenen gelir var; bütçe, gelir girilince hesaplanır. Aşağıda yalnız harcananlar görünür."
    : basis.planned
    ? (monthlyIncome() > 0
      ? `Bazı maaşlar henüz girilmedi; hedefler girilenler ve beklenenlerle ${formatMoney(basis.amount)} gelire göre planlandı.`
      : `Bu ay henüz gelir girilmedi; hedefler beklenen ${formatMoney(basis.amount)} gelire göre planlandı.`)
    : "Bu ay girilen gelire göre tahsis; ek gelir de aynı oranlarla dağıtılır.";
  const outside = incomeTransactions.filter((t) => t.outsideBudget).reduce((sum, t) => sum + t.amount, 0);
  if (outside) byId("budget-note").textContent += ` ${formatMoney(outside)} tek seferlik gelir bütçeye katılmadı.`;
  byId("budget-list").classList.toggle("is-planned", basis.planned);
  renderIncomeCheck();
  byId("expense-value").textContent = formatMoney(spent);
  byId("spent-note").textContent = allocated ? `Harcama bütçesinin %${Math.round(spent / allocated * 100)} kadarı` : "Bu ay gelir olmadığı için bütçe hesaplanamadı";
  byId("remaining-value").textContent = formatMoney(remaining);
  // Ailenin yatırımları gizliyse ve kendi varlığı da yoksa "₺0, varlık yok" demek yanlış olur.
  byId("investment-value").closest(".stat").hidden = !sees("investments") && !portfolioData.assets.length;
  byId("investment-value").textContent = formatMoney(totalInvestments());
  byId("pool-allocated").textContent = formatMoney(allocated);
  byId("pool-reserved").textContent = formatMoney(reserved);
  byId("remaining-value").classList.toggle("negative", remaining < 0);
  byId("pool-remaining").textContent = formatMoney(remaining);
  byId("pool-progress").style.width = `${allocated ? Math.max(0, Math.min(100, spent / allocated * 100)) : 0}%`;
  writeMonth(byId("month-select"), selectedMonth);
  byId("portfolio-total").textContent = formatMoney(totalInvestments());
  byId("cost-total").textContent = formatMoney(totalCost());
  byId("overview-notices").replaceChildren(...[...securityNotices(), backupNotice(), ...recordNotices(), missingYearNotice(monthYear()), openYearNotice(), investmentNotice(false)].filter(Boolean));
  renderWhoSpent();
  renderBudget(targets);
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
  renderCalendar();
  renderKasa();
  renderGoals();
  renderMe();
  renderScenario();
  renderSideAccounts();
  renderSpendChart();
  if (reportPageActive()) { loadReport(); loadNetWorth(); }
}
