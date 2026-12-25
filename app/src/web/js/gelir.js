// Aylara göre gelir: net maaşı aydan aya değişen ya da geliri kesilen üyenin her ayı ayrı yazılır.

let incomeMember = null;
let incomeShownYear = 0;
let incomeDraft = {};  // yıl → 12 tutar (TL); yalnız değiştirilen yıllar

const incomeMonth = (year, index) => `${year}-${String(index + 1).padStart(2, "0")}`;
const explicitIncomeYears = () => [...new Set((settings.member_incomes || []).filter((row) => row.member_id === incomeMember.id && row.effective_month !== "2000-01")
  .map((row) => Number(row.effective_month.slice(0, 4))))];

// Ayın tutarı: taslaktaki yıl, yoksa kayıtlı tutar; taslaktan sonraki yıl kendi kaydı yoksa taslağın son ayını izler.
function plannedIncome(year, index) {
  if (incomeDraft[year]) return incomeDraft[year][index];
  const month = incomeMonth(year, index);
  const drafted = Object.keys(incomeDraft).map(Number).filter((y) => y < year).sort((a, b) => b - a)[0];
  const own = (settings.member_incomes || []).some((row) => row.member_id === incomeMember.id && row.effective_month > `${drafted}-12` && row.effective_month <= month);
  // Geçmiş bir yılı düzeltmek bugünün gelirini değiştirmez (sunucu da böyle yazar).
  return drafted && drafted >= currentYear() && !own ? incomeDraft[drafted][11] : expectedIncomeFor(incomeMember, month);
}
const yearIncomes = (year) => Array.from({ length: 12 }, (_, index) => plannedIncome(year, index));

function incomeError(message) {
  byId("income-error").textContent = message;
  byId("income-error").hidden = !message;
}

function openIncomes(memberId) {
  incomeMember = settings.members.find((member) => member.id === memberId);
  incomeDraft = {};
  const now = currentYear();
  incomeShownYear = yearClosed(monthYear()) ? now : monthYear();
  const first = Math.min(now - 1, incomeShownYear);
  const years = Array.from({ length: Math.max(now + 2, incomeShownYear) - first + 1 }, (_, i) => first + i).filter((year) => !yearClosed(year));
  if (!years.includes(incomeShownYear)) incomeShownYear = years[0];
  byId("incomes-title").textContent = `${incomeMember.name}: aylara göre gelir`;
  byId("income-year").replaceChildren(...years.map((year) => new Option(String(year), String(year))));
  byId("income-change-month").replaceChildren(...years.filter((year) => year >= now).flatMap((year) => MONTH_NAMES.map((name, index) => new Option(`${name} ${year}`, incomeMonth(year, index)))));
  byId("income-change-month").value = (settings.today || currentDateValue()).slice(0, 7);
  byId("income-change-amount").value = byId("income-change-count").value = "";
  drawIncomes();
  openDialogBox("incomes-dialog");
}

function drawIncomes() {
  incomeError("");
  const year = incomeShownYear;
  byId("income-year").value = String(year);
  const amounts = yearIncomes(year);
  byId("income-months").replaceChildren(...MONTH_NAMES.map((name, index) => {
    const line = makeElement("li", "");
    const label = makeElement("label", "", name);
    const input = Object.assign(document.createElement("input"), { type: "text", inputMode: "decimal", autocomplete: "off", value: formatSigned(amounts[index]) });
    input.setAttribute("aria-label", `${name} ${year} net geliri (TL)`);
    input.addEventListener("input", totalIncomes);
    label.appendChild(input);
    line.appendChild(label);
    const recorded = transactions.filter((t) => t.type === "income" && isRegular(t) && t.memberId === incomeMember.id && t.date.slice(0, 7) === incomeMonth(year, index)).reduce((sum, t) => sum + t.amount, 0);
    if (recorded) line.appendChild(makeElement("small", "card-muted", `Gelen: ${formatMoney(recorded)}`));
    return line;
  }));
  totalIncomes();
}

// Boş ay bir önceki ayla aynıdır; okunamayan tutar NaN döner.
function readIncomes() {
  let last = plannedIncome(incomeShownYear - 1, 11);
  return [...byId("income-months").querySelectorAll("input")].map((input) => {
    if (input.value.trim() !== "") last = parseAmount(input.value);
    return last;
  });
}

function totalIncomes() {
  const amounts = readIncomes();
  const total = amounts.reduce((sum, amount) => sum + amount, 0);
  byId("income-total").textContent = Number.isNaN(total) ? "Okunamayan bir tutar var." : `${incomeShownYear} toplamı ${formatMoney(total)}, aylık ortalama ${formatMoney(total / 12)}`;
}

// Ekrandaki yılı taslağa alır; hatalı ay varsa oraya gider.
function keepIncomes() {
  const amounts = readIncomes();
  const wrong = amounts.findIndex((amount) => !(amount >= 0));
  if (wrong >= 0) {
    incomeError(`${MONTH_NAMES[wrong]} tutarını 98.500 ya da 98.500,00 biçiminde yazın.`);
    byId("income-months").querySelectorAll("input")[wrong].focus();
    return false;
  }
  if (incomeDraft[incomeShownYear] || amounts.some((amount, index) => Math.round(amount * 100) !== Math.round(plannedIncome(incomeShownYear, index) * 100))) incomeDraft[incomeShownYear] = amounts;
  return true;
}

// Gelir kesildi ya da değişti: seçilen aydan başlayarak yazar; süre verilirse sonrası 0 olur.
function applyIncomeChange() {
  if (!keepIncomes()) return;
  const amount = byId("income-change-amount").value.trim() ? parseAmount(byId("income-change-amount").value) : 0;
  const rawCount = byId("income-change-count").value.trim();
  const count = rawCount ? Number(rawCount) : Infinity;
  if (!(amount >= 0) || !(count === Infinity || (Number.isInteger(count) && count >= 1 && count <= 60))) {
    incomeError(amount >= 0 ? "Süreyi ay sayısı olarak yazın: 10 gibi." : "Tutarı 98.500 ya da 98.500,00 biçiminde yazın.");
    return;
  }
  const [startYear, startMonth] = byId("income-change-month").value.split("-").map(Number);
  const lastYear = Math.max(startYear, ...explicitIncomeYears(), ...Object.keys(incomeDraft).map(Number),
    count === Infinity ? startYear : startYear + Math.floor((startMonth - 1 + count) / 12));
  for (let year = startYear; year <= lastYear; year += 1) {
    incomeDraft[year] = yearIncomes(year).map((old, index) => {
      const passed = (year - startYear) * 12 + index - (startMonth - 1);
      return passed < 0 ? old : passed < count ? amount : 0;
    });
  }
  incomeShownYear = startYear;
  if (![...byId("income-year").options].some((option) => option.value === String(startYear))) byId("income-year").add(new Option(String(startYear), String(startYear)));
  drawIncomes();
  byId("incomes-dialog").dataset.dirty = "1";
  const from = `${MONTH_NAMES[startMonth - 1]} ${startYear}`;
  byId("income-change-done").textContent = count === Infinity ? `${from} ve sonrası ${formatMoney(amount)} yazıldı. Kaydet deyince geçerli olur.`
    : `${from} ayından başlayarak ${count} ay ${formatMoney(amount)}, sonrası ${formatMoney(0)} yazıldı. Kaydet deyince geçerli olur.`;
}

async function submitIncomes(event) {
  event.preventDefault();
  if (!keepIncomes()) return;
  const dialog = byId("incomes-dialog");
  if (Object.keys(incomeDraft).length) {
    const incomes = Object.fromEntries(Object.entries(incomeDraft).map(([year, amounts]) => [year, amounts.map((amount) => Math.round(amount * 100))]));
    try {
      await sendSettings("PUT", "members", incomeMember.id, { incomes });
    } catch (error) {
      incomeError(sentence(error.message));
      return;
    }
  }
  delete dialog.dataset.dirty;
  dialog.close();
  await refreshAfterSettingsChange();
  const today = (settings.today || currentDateValue()).slice(0, 7);
  const salary = salaryRule(incomeMember.id);
  const ended = salary && !expectedIncomeFor(settings.members.find((m) => m.id === incomeMember.id), today);
  showToast(ended ? `Gelirler kaydedildi. Tekrar eden “${salary.title}” kaydı sürüyor; maaş artık gelmiyorsa İşlemler sayfasından pasifleştirin.` : "Gelirler kaydedildi; bütçe her ay kendi tutarıyla hesaplanır.");
}

// Üyenin tek maaş tekrarı varsa o; birden çoksa hangisinin değiştiği bilinemez.
function salaryRule(memberId) {
  const rules = (settings.recurring || []).filter((rule) => rule.active && rule.transaction_type === "income" && rule.member_id === memberId && regularIncome.has(rule.category_id));
  return rules.length === 1 && rules[0].frequency === "monthly" ? rules[0] : null;
}

// Vadesi gelen maaş, o ay için yazılan gelirle hazır gelir; başka kayıtlar kendi tutarıyla.
function dueAmount(rule) {
  const member = members.find((m) => m.id === rule.member_id);
  const planned = member && salaryRule(rule.member_id)?.id === rule.id ? Math.round(expectedIncomeFor(member, rule.next_date.slice(0, 7)) * 100) : 0;
  return planned || rule.amount_minor;
}

byId("income-year").addEventListener("change", (event) => {
  const wanted = Number(event.target.value);
  if (!keepIncomes()) {
    event.target.value = String(incomeShownYear);
    return;
  }
  incomeShownYear = wanted;
  drawIncomes();
});
byId("income-change-apply").addEventListener("click", applyIncomeChange);
byId("incomes-form").addEventListener("submit", submitIncomes);
byId("incomes-close").addEventListener("click", () => byId("incomes-dialog").close());
byId("incomes-cancel").addEventListener("click", () => { if (mayDiscard(byId("incomes-dialog"))) byId("incomes-dialog").close(); });
byId("me-incomes").addEventListener("click", () => openIncomes(viewerId()));
byId("settings-incomes").addEventListener("click", () => {
  const { id } = settingsEditing;
  closeSettingsDialog();
  if (!byId("settings-dialog").open) openIncomes(id);
});
