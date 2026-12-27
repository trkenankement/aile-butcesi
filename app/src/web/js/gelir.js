// Aylara göre gelir: net maaşı aydan aya değişen ya da geliri kesilen üyenin her ayı ayrı yazılır.

const INCOME_CHANGE_HELP = "İşsiz kaldıysanız ödeneğin aylık tutarını ve kaç ay ödeneceğini yazın; süre bitince gelir 0 olur. Ödenek yoksa tutarı boş bırakın.";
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
  if (message) byId("income-pasted").textContent = "";
}

// Başka üyenin gelirini yalnız yönetici değiştirir; diğerleri pencereyi salt okunur görür (sunucu da böyle denetler).
const editsIncomes = () => isAdmin() || incomeMember.id === viewerId();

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
  const today = (settings.today || currentDateValue()).slice(0, 7);
  if (!yearClosed(now)) byId("income-change-month").value = today;  // yıl kapandıysa ilk açık ay seçili gelir
  byId("income-change-amount").value = byId("income-change-count").value = "";
  byId("income-change-done").textContent = INCOME_CHANGE_HELP;
  byId("incomes-save").hidden = byId("incomes-dialog").querySelector(".dialog-note").hidden = byId("incomes-dialog").querySelector(".income-change").hidden = !editsIncomes();
  byId("incomes-cancel").textContent = editsIncomes() ? "Vazgeç" : "Kapat";
  drawIncomes();
  openDialogBox("incomes-dialog");
}

function drawIncomes() {
  incomeError("");
  const year = incomeShownYear;
  byId("income-year").value = String(year);
  const amounts = yearIncomes(year);
  byId("income-pasted").textContent = "";
  let anyRecorded = false;
  byId("income-months").replaceChildren(...MONTH_NAMES.map((name, index) => {
    const line = document.createElement("tr");
    const head = makeElement("th", "", name);
    head.scope = "row";
    const cell = document.createElement("td");
    const input = Object.assign(document.createElement("input"), { type: "text", inputMode: "decimal", autocomplete: "off", value: formatSigned(amounts[index]), readOnly: !editsIncomes() });
    input.setAttribute("aria-label", `${name} ${year} net geliri (${curName()})`);
    input.addEventListener("input", totalIncomes);
    input.addEventListener("focus", () => input.select());
    input.addEventListener("blur", () => {
      const amount = parseAmount(input.value);
      if (amount >= 0) input.value = formatSigned(amount);
    });
    input.addEventListener("keydown", (event) => moveInIncomes(event, index));
    input.addEventListener("paste", (event) => pasteIncomes(event, index));
    cell.appendChild(input);
    const recorded = transactions.filter((t) => t.type === "income" && isRegular(t) && t.memberId === incomeMember.id && t.date.slice(0, 7) === incomeMonth(year, index)).reduce((sum, t) => sum + t.amount, 0);
    anyRecorded ||= recorded > 0;
    line.append(head, cell, makeElement("td", "income-came", recorded ? formatMoney(recorded) : "—"));
    return line;
  }));
  byId("income-table").classList.toggle("no-came", !anyRecorded);
  totalIncomes();
}

// Excel'deki gibi: Enter ve aşağı ok sonraki aya, yukarı ok önceki aya gider.
function moveInIncomes(event, index) {
  const step = { Enter: 1, ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step) return;
  event.preventDefault();
  const next = byId("income-months").querySelectorAll("input")[index + step];
  if (next) next.focus();
  else if (event.key === "Enter") byId("incomes-save").focus();
}

// Excel'den gelen tutar: "98.450,50", "98,450.50" ve "98450,5034" okunur; kuruşa yuvarlanır. Okunamazsa NaN.
function pastedAmount(raw) {
  const text = String(raw).replace(/\s|₺|\$|€|£|TL|TRY|USD|EUR|GBP/gi, "");
  if (/^[-–]$/.test(text)) return 0;  // muhasebe biçiminde sıfır
  const plain = /^\d+$/.test(text) || /^[1-9]\d{0,2}([.,])\d{3}(\1\d{3})*$/.test(text) ? text.replace(/[.,]/g, "")
    : /^\d+[.,]\d+$/.test(text) ? text.replace(",", ".")
      : /^[1-9]\d{0,2}(\.\d{3})+,\d+$/.test(text) || /^[1-9]\d{0,2}(,\d{3})+\.\d+$/.test(text) ? text.replace(/[.,](?=.*[.,])/g, "").replace(",", ".") : "";
  return plain ? Math.round(Number(plain) * 100) / 100 : NaN;
}

const ENGLISH_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];

// "Ocak", "Oca.26", "January", "01.02.2026" → ayın sırası; ay değilse -1.
function pastedMonth(raw) {
  const text = String(raw).trim().toLocaleLowerCase("tr-TR");
  const day = text.match(/^\d{1,2}[./](\d{1,2})[./]\d{4}$/);
  if (day) return Number(day[1]) <= 12 ? Number(day[1]) - 1 : -1;
  const word = text.match(/^\p{L}+/u)?.[0] || "";
  const turkish = MONTH_NAMES.findIndex((name) => [name, name.slice(0, 3)].some((form) => form.toLocaleLowerCase("tr-TR") === word));
  if (turkish >= 0) return turkish;
  const english = String(raw).trim().toLowerCase().match(/^[a-z]+/)?.[0];
  return ENGLISH_MONTHS.findIndex((name) => name === english || name.slice(0, 3) === english);
}

// Kopyalanan hücreler → [[ay sırası, tutar ya da boş için null]]. Ay adı varsa ona, yoksa sıraya göre yerleşir.
function readPasted(text, start) {
  let rows = text.replace(/\r?\n$/, "").split(/\r?\n/).map((row) => row.split("\t").map((cell) => cell.trim()));
  const sideways = rows[0].filter((cell) => pastedMonth(cell) >= 0).length > 1 || (rows.length === 1 && rows[0].length > 1 && pastedMonth(rows[0][0]) < 0);
  if (sideways) rows = rows[0].map((_, column) => rows.map((row) => row[column] ?? ""));
  const isHeader = (row) => row.some(Boolean) && row.every((cell) => pastedMonth(cell) < 0 && Number.isNaN(pastedAmount(cell)));
  if (rows.length > 1 && (isHeader(rows[0]) || (rows[0].length === 1 && /^20\d\d$/.test(rows[0][0])))) rows.shift();
  const width = Math.max(...rows.map((row) => row.length));
  let columns = Array.from({ length: width }, (_, column) => column).filter((column) => rows.some((row) => row[column]));
  const named = columns.find((column) => rows.some((row) => pastedMonth(row[column] ?? "") >= 0));
  const counted = named === undefined && columns.length > 1 && rows.length > 1 && rows.every((row, index) => row[columns[0]] === String(index + 1)) ? columns[0] : undefined;
  columns = columns.filter((column) => column !== named && column !== counted);
  if (columns.length !== 1) return { error: "Birden çok tutar sütunu kopyalandı. Tek sütun kopyalayıp yeniden yapıştırın." };
  const cells = [];
  let extra = 0;
  for (const [index, row] of rows.entries()) {
    const value = row[columns[0]] ?? "";
    const month = named !== undefined ? pastedMonth(row[named] ?? "") : counted !== undefined ? index : start + index;
    if (month < 0 || month > 11) {  // "Toplam" satırı ya da Aralık'tan sonrası
      if (value) extra += 1;
      continue;
    }
    const amount = value ? pastedAmount(value) : null;
    if (Number.isNaN(amount)) return { error: `“${value.slice(0, 30)}” tutar olarak okunamadı; hiçbir ay değiştirilmedi.` };
    cells.push([month, amount]);
  }
  return cells.length ? { cells, extra } : { error: "Yapıştırılan yerde tutar bulunamadı." };
}

function pasteIncomes(event, index) {
  if (!editsIncomes()) return;
  const text = event.clipboardData?.getData("text/plain") || "";
  if (!text.trim()) return;
  event.preventDefault();
  const { cells, extra, error } = readPasted(text, index);
  incomeError(error || "");
  if (error) return;
  const inputs = byId("income-months").querySelectorAll("input");
  cells.forEach(([month, amount]) => { inputs[month].value = amount === null ? "" : formatSigned(amount); });
  byId("incomes-dialog").dataset.dirty = "1";
  totalIncomes();
  const months = cells.map(([month]) => month);
  const first = MONTH_NAMES[Math.min(...months)];
  const last = MONTH_NAMES[Math.max(...months)];
  byId("income-pasted").textContent = cells.length === 1 ? "" : `${cells.length} ay yapıştırıldı (${first}–${last}).${extra ? ` ${extra} satır aya denk gelmediği için alınmadı.` : ""} Kaydet deyince geçerli olur.`;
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
  byId("income-months").querySelectorAll("input").forEach((input, index) => {
    const wrong = !(amounts[index] >= 0) && input.value.trim() !== "";
    input.classList.toggle("is-invalid", wrong);
    input.setAttribute("aria-invalid", String(wrong));
    input.placeholder = amounts[index] >= 0 ? formatSigned(amounts[index]) : "";  // boş ayda geçerli olacak tutar soluk görünür
  });
  const total = amounts.reduce((sum, amount) => sum + amount, 0);
  byId("income-total").textContent = total >= 0 ? formatMoney(total) : "—";
  byId("income-average").textContent = total >= 0 ? formatMoney(total / 12) : "—";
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
  byId("income-change-amount").value = byId("income-change-count").value = "";
  const from = `${MONTH_NAMES[startMonth - 1]} ${startYear}`;
  byId("income-change-done").textContent = count === Infinity ? `${from} ve sonrası ${formatMoney(amount)} yazıldı. Kaydet deyince geçerli olur.`
    : `${from} ayından başlayarak ${count} ay ${formatMoney(amount)}, sonrası ${formatMoney(0)} yazıldı. Kaydet deyince geçerli olur.`;
}

async function submitIncomes(event) {
  event.preventDefault();
  if (!keepIncomes()) return;
  if (byId("income-change-amount").value.trim() || byId("income-change-count").value.trim()) {
    incomeError("“Gelir kesildi ya da değişti” bölümündeki tutar henüz aylara yazılmadı. “Aylara yaz”a basın ya da oradaki kutuları boşaltın.");
    byId("income-change-apply").focus();
    return;
  }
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
["income-change-amount", "income-change-count"].forEach((id) => byId(id).addEventListener("keydown", (event) => {
  if (event.key !== "Enter") return;
  event.preventDefault();
  applyIncomeChange();
}));
byId("incomes-form").addEventListener("submit", submitIncomes);
byId("incomes-close").addEventListener("click", () => byId("incomes-dialog").close());
byId("incomes-cancel").addEventListener("click", () => byId("incomes-dialog").close());
byId("me-incomes").addEventListener("click", () => openIncomes(viewerId()));
byId("settings-incomes").addEventListener("click", () => {
  const { id } = settingsEditing;
  closeSettingsDialog();
  if (!byId("settings-dialog").open) openIncomes(id);
});
