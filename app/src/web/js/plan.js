// Yıllık Plan: yıllar, oranlar, kategori grupları ve kişisel harcama sınırları.

function formatRate(value) {
  return new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 }).format(value);
}

const ratesTotal = (year) => categories.reduce((sum, category) => sum + rateFor(category, year), 0);

// Önceki yılın kapanışından bu yılın yatırım tahsisine devreden tutar (TL).
function carriedInFor(category, year = monthYear()) {
  const previous = (settings.closings || []).find((closing) => closing.year === year - 1);
  if (!previous) return 0;
  // Devredenin yazıldığı kategori sonradan kaldırıldıysa pay, etkin yatırım kategorisine geçer.
  const target = categories.find((c) => c.id === previous.target_category_id && c.active)
    || categories.find((c) => c.active && c.behavior === "investment_allocation") || { id: previous.target_category_id };
  return target.id === category.id ? previous.transfer_minor / 100 : 0;
}

const activePeople = () => members.filter((member) => member.active).length;

// ---- Kişisel sınır: kişisel kategorinin aylık bütçesi etkin üyelere eşit bölünür ----
// Kişisel hedefte pay ocaktan beri birikir; diğerlerinde her ay yeniden başlar.
function personalLimits(member, month = selectedMonth) {
  const limits = settings.limits || {};
  const since = `${month.slice(0, 4)}-01`;
  return categories.filter((category) => !category.is_family && (limits[month] || {})[category.id]).map((category) => {
    const yearly = category.behavior === "personal_goal";
    const months = yearly ? yearMonths(Number(month.slice(0, 4))).filter((m) => m <= month) : [month];
    const limit = months.reduce((sum, m) => sum + ((limits[m] || {})[category.id] || 0), 0) / 100;
    const spent = transactions.filter((t) => t.type === "expense" && !t.family && t.memberId === member.id && t.categoryId === category.id
      && t.date.slice(0, 7) <= month && t.date.slice(0, 7) >= (yearly ? since : month)).reduce((sum, t) => sum + t.amount, 0);
    return { category, yearly, limit, spent, left: Math.round((limit - spent) * 100) / 100 };
  });
}

// ---- Yıl seçimi ve özet ----
const currentYear = () => Number((settings.today || currentDateValue()).slice(0, 4));

// Yıl plana eklenmediyse kayıt engellenmez: önceki yılın oranları geçici olarak kullanılır ve haber verilir.
function missingYearNotice(year) {
  if (yearPlanned(year) || !sees("budget")) return null;
  const source = planYears().filter((y) => y < year).pop();
  const box = makeElement("div", "notice notice-action");
  box.appendChild(makeElement("span", "", `${year} yılı plana eklenmedi. ${source ? `${source} oranları geçici olarak kullanılıyor.` : "Kategorilerin başlangıç oranları geçici olarak kullanılıyor."}`));
  if (canManage()) box.appendChild(actionButton(`${year} yılını ekle`, `${year} yılını plana ekle`, () => openYearDialog(year), "btn btn-sm btn-primary"));
  return box;
}

// Kapatılmayan geçen yılın kalanı bu yıla devretmez; ocaktan başlayarak hatırlatılır.
function openYearNotice() {
  const year = currentYear() - 1;
  if (!canManage() || !sees("budget") || yearClosed(year) || !transactions.some((t) => t.date.startsWith(`${year}-`))) return null;
  const box = makeElement("div", "notice notice-action");
  box.appendChild(makeElement("span", "", `${year} yılı kapatılmadı. Kapatınca harcanmayan bütçe ${year + 1} yatırım payına devreder.`));
  box.appendChild(actionButton(`${year} yılını kapat`, `Yıllık Plan'da ${year} yılını aç`, () => {
    showPage("plan");
    planChoice = year;
    renderSummary();
    byId("year-close-panel").scrollIntoView({ block: "start" });
  }, "btn btn-sm"));
  return box;
}

function renderPlanStats(year) {
  byId("plan-year").replaceChildren(...planYears().map((y) => new Option(String(y), String(y))));
  byId("plan-year").value = String(year);
  byId("plan-title").textContent = `${year} planı${yearClosed(year) ? " (kapatıldı)" : ""}`;
  byId("plan-notice").replaceChildren(...[missingYearNotice(currentYear())].filter(Boolean));
  const removable = canManage() && !yearClosed(year) && planYears().length > 1
    && (year > currentYear() || !transactions.some((t) => t.date.startsWith(String(year))));
  byId("plan-year-delete").hidden = !removable;
  const income = expectedAnnualIncome(year);
  byId("annual-income").textContent = formatMoney(income);
  byId("plan-source").textContent = income > 0 ? "üyelerin ay ay geçerli düzenli gelirleri" : "üye geliri tanımlı değil";
  const rateTotal = ratesTotal(year);
  byId("rate-total").textContent = `%${formatRate(rateTotal)}`;
  byId("rate-note").textContent = rateTotal < 100 ? `%${formatRate(100 - rateTotal)} dağıtılmamış` : "Gelirin tamamı dağıtıldı";
  byId("monthly-allocation").textContent = formatMoney(categories.reduce((sum, category) => sum + income / 12 * rateFor(category, year) / 100 + carriedInFor(category, year) / 12, 0));
  const carried = categories.reduce((sum, category) => sum + carriedInFor(category, year), 0);
  byId("monthly-note").textContent = carried > 0 ? "Ek gelir hariç, geçen yıldan devreden dahil" : "Ek gelir hariç";
}

// ---- Kategori tablosu ----
const planGroups = () => [...new Set(categories.map((category) => category.group))];

function planGroupRow(name, items, annualBase, year) {
  const row = makeElement("tr", "group-row");
  const head = makeElement("th", "", name);
  head.scope = "rowgroup";
  row.appendChild(head);
  addCell(row, "");
  const rate = items.reduce((sum, category) => sum + rateFor(category, year), 0);
  const annual = items.reduce((sum, category) => sum + annualBase * rateFor(category, year) / 100 + carriedInFor(category, year), 0);
  const income = items.every((category) => category.behavior === "income");
  addCell(row, income ? "" : `%${formatRate(rate)}`, "align-right");
  addCell(row, income ? "" : formatMoney(annual), "align-right");
  addCell(row, income ? "" : formatMoney(annual / 12), "align-right");
  const actions = makeElement("td", "group-actions");
  if (canManage()) {
    const add = makeElement("button", "row-action group-add");
    add.type = "button";
    add.title = "Bu gruba kategori ekle";
    add.setAttribute("aria-label", `${name} grubuna kategori ekle`);
    add.appendChild(icon("plus"));
    add.addEventListener("click", () => openSettingsDialog("categories", null, { group: name, behavior: income ? "income" : "expense" }));
    actions.append(add, actionButton("Düzenle", `${name} grubunu düzenle`, () => openGroupDialog(name)));
  }
  row.appendChild(actions);
  return row;
}

function planRow(category, annualBase, year) {
  const row = document.createElement("tr");
  if (!category.active) row.classList.add("inactive-row");
  const income = category.behavior === "income";
  const nameCell = addCell(row, "");
  nameCell.appendChild(makeElement("span", "plan-category", category.name));
  if (!category.active) nameCell.appendChild(makeElement("span", "status-tag", "Pasif"));
  if (income && category.is_regular) nameCell.appendChild(makeElement("span", "kind-tag", "Düzenli"));
  const carried = income ? 0 : carriedInFor(category, year);
  if (carried) nameCell.appendChild(makeElement("span", "carry-tag", `+${formatMoney(carried)} ${year - 1} yılından devreden`));
  addCell(row, income ? BEHAVIOR_LABELS.income : category.behavior === "personal_goal" ? category.type : `${category.type}, ${category.is_family ? "aile" : "kişisel"}`, "type-label");
  if (income) {
    ["—", "—", "—"].forEach((text) => addCell(row, text, "align-right"));
  } else {
    const rate = rateFor(category, year);
    const annual = annualBase * rate / 100 + carried;
    const rateCell = addCell(row, `%${formatRate(rate)}`, "align-right");
    const before = rateFor(category, year - 1);
    if (planYears().includes(year - 1) && before !== rate) rateCell.appendChild(makeElement("small", "price-meta", `${year - 1}: %${formatRate(before)}`));
    addCell(row, formatMoney(annual), "align-right");
    const monthly = addCell(row, formatMoney(annual / 12), "align-right");
    if (activePeople() > 1 && annual) monthly.appendChild(makeElement("small", "price-meta", `kişi başına ${formatMoney(annual / 12 / activePeople())}`));
  }
  const actions = addCell(row, "");
  if (canManage()) actions.appendChild(actionButton("Düzenle", `${category.name} kategorisini düzenle`, () => openSettingsDialog("categories", category)));
  return row;
}

function renderPlan() {
  const year = planYear();
  renderPlanStats(year);
  const annualBase = expectedAnnualIncome(year);
  const incomes = settings.categories.filter((category) => category.behavior === "income");
  const rows = planGroups().map((name) => [name, categories.filter((category) => category.group === name)]);
  // Gelir türleri de aynı yerden yönetilir; oranları yoktur.
  [...new Set(incomes.map((category) => category.group_name))].forEach((name) => rows.push([name, incomes.filter((category) => category.group_name === name)]));
  byId("plan-categories").replaceChildren(...rows.flatMap(([name, items]) => [
    planGroupRow(name, items, annualBase, year), ...items.map((category) => planRow(category, annualBase, year))]));
}

// ---- Yıl ekleme ----
function openYearDialog(year) {
  const years = planYears();
  const suggested = year || (yearPlanned(currentYear()) ? Math.max(...years, currentYear()) + 1 : currentYear());
  byId("year-form").reset();
  byId("year-error").hidden = true;
  byId("year-new").value = String(suggested);
  byId("year-new-categories").replaceChildren();
  fillYearRates();
  openDialogBox("year-dialog");
}

function openDialogBox(id) {
  const dialog = byId(id);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function rateInput(label, value) {
  const input = document.createElement("input");
  input.type = "text";
  input.inputMode = "decimal";
  input.autocomplete = "off";
  input.className = "rate-input";
  input.setAttribute("aria-label", label);
  input.value = value;
  return input;
}

// Oranlar bir önceki yılın planıyla dolu gelir.
function fillYearRates() {
  const year = Number(byId("year-new").value) || currentYear();
  const body = byId("year-rates");
  body.replaceChildren();
  planGroups().forEach((name) => {
    const items = categories.filter((category) => category.active && category.group === name);
    if (!items.length) return;
    const head = makeElement("tr", "group-row");
    const title = makeElement("th", "", name);
    title.colSpan = 3;
    title.scope = "rowgroup";
    head.appendChild(title);
    body.appendChild(head);
    items.forEach((category) => {
      const row = document.createElement("tr");
      row.dataset.category = String(category.id);
      addCell(row, category.name);
      addCell(row, "", "align-right").appendChild(rateInput(`${category.name} oranı (%)`, formatRate(yearRate(category, year))));
      addCell(row, "", "align-right year-amount");
      body.appendChild(row);
    });
  });
  updateYearTotals();
}

function addYearCategory() {
  const row = makeElement("fieldset", "year-category");
  row.appendChild(makeElement("legend", "", "Yeni kategori"));
  const field = (label, element) => {
    const box = makeElement("label", "", label);
    box.appendChild(element);
    return box;
  };
  const input = (className, options = {}) => Object.assign(document.createElement("input"), { className, maxLength: 40, required: true, ...options });
  const group = input("year-category-group", { value: planGroups()[0] || "" });
  group.setAttribute("list", "settings-groups");
  const kind = document.createElement("select");
  kind.className = "year-category-kind";
  [["family", "Aile harcaması"], ["personal", "Kişisel harcama"], ["reserve", "Birikim (sağlık, acil durum)"], ["investment_allocation", "Yatırım payı"], ["personal_goal", "Kişisel hedef"]]
    .forEach(([value, text]) => kind.add(new Option(text, value)));
  const first = makeElement("div", "form-row");
  first.append(field("Ad", input("year-category-name")), field("Grup", group));
  const second = makeElement("div", "form-row");
  second.append(field("Tür", kind), field("Oran (%)", rateInput("Yeni kategorinin oranı (%)", "")));
  const remove = makeElement("button", "btn btn-link btn-sm", "Bu kategoriyi çıkar");
  remove.type = "button";
  remove.addEventListener("click", () => { row.remove(); updateYearTotals(); });
  row.append(first, second, remove);
  byId("settings-groups").replaceChildren(...planGroups().map((g) => new Option(g)));
  byId("year-new-categories").appendChild(row);
  row.querySelector("input").focus();
}

const readRate = (input) => (input.value.trim() ? parseRate(input.value) : 0);

function updateYearTotals() {
  const income = expectedAnnualIncome(Number(byId("year-new").value) || currentYear());
  let total = 0;
  byId("year-form").querySelectorAll(".rate-input").forEach((input) => {
    const rate = readRate(input);
    input.setCustomValidity(Number.isNaN(rate) ? "Oranı 0-100 arasında girin, örn. 12 ya da 2,5." : "");
    if (Number.isNaN(rate)) return;
    total += rate;
    const amount = input.closest("tr")?.querySelector(".year-amount");
    if (amount) amount.textContent = formatMoney(income * rate / 10000);
  });
  const box = byId("year-total");
  const rest = 10000 - total;
  box.textContent = `Toplam %${formatRate(total / 100)}. ${rest === 0 ? "Gelirin tamamı dağıtıldı."
    : rest > 0 ? `Dağıtılmamış %${formatRate(rest / 100)}, yılda ${formatMoney(income * rest / 10000)}.` : `%${formatRate(-rest / 100)} fazla; toplam %100'ü aşamaz.`}`;
  box.classList.toggle("over-text", rest < 0);
  byId("year-save").disabled = rest < 0;
}

async function submitYear(event) {
  event.preventDefault();
  const rates = {};
  byId("year-rates").querySelectorAll("tr[data-category]").forEach((row) => { rates[row.dataset.category] = readRate(row.querySelector(".rate-input")); });
  const added = [...byId("year-new-categories").children].map((row) => {
    const kind = row.querySelector(".year-category-kind").value;
    const spending = kind === "family" || kind === "personal";
    return { name: row.querySelector(".year-category-name").value.trim(), group_name: row.querySelector(".year-category-group").value.trim(),
      behavior: spending ? "expense" : kind, is_family: kind === "family", rate_bp: readRate(row.querySelector(".rate-input")) };
  });
  try {
    const { year } = await sendSettings("POST", "years", null, { year: Number(byId("year-new").value), rates, categories: added });
    byId("year-dialog").close();
    planChoice = year;
    await refreshAfterSettingsChange();
    showToast(`${year} yılı plana eklendi.`);
  } catch (error) {
    byId("year-error").textContent = error.message;
    byId("year-error").hidden = false;
  }
}

async function deleteYear() {
  const year = planYear();
  if (!window.confirm(`${year} yılı plandan silinsin mi? Yalnız bu yılın oranları silinir; kategoriler ve kayıtlar kalır.`)) return;
  try {
    await sendSettings("DELETE", "years", year);
    planChoice = null;
    await refreshAfterSettingsChange();
    showToast(`${year} yılı plandan silindi.`);
  } catch (error) {
    showToast(error.message);
  }
}

// ---- Kategori grubu ----
let groupEditing = null;

function openGroupDialog(name) {
  groupEditing = name;
  const groups = planGroups();
  const spending = groups.includes(name);
  byId("group-error").hidden = true;
  byId("group-name").value = name;
  byId("group-position-field").hidden = !spending || groups.length < 2;
  byId("group-position").replaceChildren(...groups.map((_, index) => new Option(`${index + 1}. sıra`, String(index))));
  byId("group-position").value = String(Math.max(0, groups.indexOf(name)));
  const others = settings.categories.filter((category) => category.group_name === name && category.active);
  byId("group-note").textContent = `${others.length} kategori: ${others.map((category) => category.name).join(", ") || "etkin kategori yok"}. Var olan başka bir grubun adını yazarsanız iki grup birleşir.`;
  openDialogBox("group-dialog");
}

async function saveGroup(body, done) {
  try {
    const result = await sendSettings("PUT", "category-groups", null, { name: groupEditing, ...body });
    byId("group-dialog").close();
    await refreshAfterSettingsChange();
    showToast(typeof done === "function" ? done(result) : done);
  } catch (error) {
    byId("group-error").textContent = error.message;
    byId("group-error").hidden = false;
  }
}

function removeGroup() {
  if (!window.confirm(`“${groupEditing}” grubu kaldırılsın mı? İçindeki kategorilerden hiç kullanılmamış olanlar silinir; kaydı olanlar pasifleşir, geçmiş kayıtlar korunur.`)) return;
  saveGroup({ remove: true }, (result) => (result.deactivated ? `Grup kaldırıldı; kaydı olan ${result.deactivated} kategori pasif duruyor.` : "Grup kaldırıldı."));
}

byId("plan-year").addEventListener("change", (event) => {
  planChoice = Number(event.target.value);
  renderPlan();
  loadYearClose();
});
byId("plan-year-add").addEventListener("click", () => openYearDialog());
byId("plan-year-delete").addEventListener("click", deleteYear);
byId("category-note").addEventListener("click", () => openSettingsDialog("categories"));
byId("year-new").addEventListener("change", fillYearRates);
byId("year-form").addEventListener("input", (event) => { if (event.target.classList.contains("rate-input")) updateYearTotals(); });
byId("year-form").addEventListener("submit", submitYear);
byId("year-add-category").addEventListener("click", addYearCategory);
["year-cancel", "year-close"].forEach((id) => byId(id).addEventListener("click", () => byId("year-dialog").close()));
byId("group-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const body = { new_name: byId("group-name").value.trim() };
  if (!byId("group-position-field").hidden) body.position = Number(byId("group-position").value);
  saveGroup(body, "Grup kaydedildi.");
});
byId("group-remove").addEventListener("click", removeGroup);
["group-cancel", "group-close"].forEach((id) => byId(id).addEventListener("click", () => byId("group-dialog").close()));
