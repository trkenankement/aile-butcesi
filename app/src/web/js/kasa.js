// Aile Kasası, birikim kutuları ve kalanı dağıtma.

// ---- Aile kasası ----
const sumValues = (totals) => Object.values(totals).reduce((sum, value) => sum + value, 0);
const kasaOut = (entry) => entry.spent_minor + entry.card_paid_minor + entry.moved_minor + sumValues(entry.withdrawals) + sumValues(entry.saved || {});
const kasaMonth = (month) => (settings.kasa || []).find((entry) => entry.month === month)
  || { month, contributions: {}, withdrawals: {}, spent_minor: 0, card_paid_minor: 0, moved_minor: 0, categories: {}, balance_minor: null, saved: {}, from_savings_minor: 0 };

// Beklenen katkı, girildiği aydan öncesini yargılamaz.
const expectedKasa = (member, month) => (member && (settings.kasa_expectations || [])
  .filter((row) => row.member_id === member.id && row.effective_month <= month).pop()?.amount_minor) || 0;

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
  const target = accounts.find((a) => a.is_kasa && a.kind === "ortak") || accounts.find((a) => a.is_kasa && a.kind !== "kredi_karti");
  const own = accounts.filter((a) => !a.is_kasa && a.owner_member_id === member.id && a.kind !== "kredi_karti");
  const source = own.find((a) => a.kind === "banka") || own[0];
  if (!source || !target) {
    showToast("Kasaya katkı için seçilen üyenin kendi banka veya nakit hesabı ve etkin aile kasası gerekir.");
    return;
  }
  const missing = expectedKasa(member, selectedMonth) - given;
  openDialog({ type: "transfer", contributionMemberId: member.id, memberId: member.id, accountId: source.id, targetAccountId: target.id,
    amount: missing > 0 ? missing / 100 : 0, title: inLanguage("Kasaya katkı"), date: selectedMonth === today.slice(0, 7) ? today : `${selectedMonth}-01` });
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
    .forEach((label, index) => { head.appendChild(makeElement("th", index ? "align-right" : "", label)).scope = "col"; });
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
  // Kasayı yalnız aile ayarlarını yöneten açabilir; başkasına bu düğme kişisel hesap açtırırdı.
  byId("kasa-add-account").hidden = !canManage();
  byId("kasa-content").hidden = !accounts.length;
  if (!accounts.length) return;
  const month = selectedMonth;
  const year = month.slice(0, 4);
  const entry = kasaMonth(month);
  const yearEntries = (settings.kasa || []).filter((e) => e.month.startsWith(year));

  const open = accounts.filter((a) => a.active);
  const tracked = open.filter((a) => a.track_balance);
  byId("kasa-balance").textContent = tracked.length ? formatMoneySigned(tracked.reduce((sum, a) => sum + a.balance_minor, 0) / 100) : "—";
  byId("kasa-balance-note").textContent = !tracked.length ? "Kasa hesaplarında bakiye izlenmiyor"
    : tracked.length === open.length ? `${open.length} hesapta, bugün itibarıyla` : `Bakiyesi izlenen ${tracked.length} hesapta`;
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
    if (editsAccount(account)) item.appendChild(actionButton("Düzenle", `${account.name} hesabını düzenle`, () => openSettingsDialog("accounts", account)));
    list.appendChild(item);
  });
}

// ---- Birikim kutuları: sağlık / acil durum ve yatırım payları ----
const SAVING_BEHAVIORS = ["reserve", "investment_allocation"];
const savingCategories = () => categories.filter((category) => category.active && SAVING_BEHAVIORS.includes(category.behavior));
const boxAccounts = (category) => settings.accounts.filter((account) => account.saving_category_id === category.id);
const savedIn = (category, month) => (((settings.savings || {})[month] || {})[category.id] || 0) / 100;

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

function savingBox(category, plan, yearPlan) {
  const month = selectedMonth;
  const year = month.slice(0, 4);
  const accounts = boxAccounts(category);
  const tracked = accounts.filter((account) => account.track_balance);
  const assets = boxAssets(category);
  const assetTotal = assets.reduce((sum, asset) => sum + asset.value_minor, 0);
  const saved = savedIn(category, month);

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
    // Birikim kutusunu yalnız aile ayarlarını yöneten bağlayabilir; başkasına bu düğme bağlanmayan bir hesap açtırırdı.
    const add = canManage() && actionButton("Hesap ekle", `${category.name} için hesap ekle`, () => openSettingsDialog("accounts", null,
      { kind: category.behavior === "investment_allocation" ? "yatirim" : "birikim", saving: category.id }), "btn btn-sm");
    if (add) box.appendChild(add);
  }

  const progress = makeElement("div", "saving-month");
  progress.append(makeElement("span", "", `${monthWord(month)}: ${formatMoney(saved)} ayrıldı`), makeElement("span", "card-muted", sees("budget") ? `plan ${formatMoney(plan)}` : ""));
  const share = plan > 0 ? Math.max(0, Math.min(100, saved / plan * 100)) : saved > 0 ? 100 : 0;
  const track = makeElement("div", "bar-track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", `${category.name}, bu ay ayrılan`);
  track.setAttribute("aria-valuenow", String(Math.floor(share)));
  const fill = makeElement("div", `bar-fill${plan > 0 && saved >= plan - 0.005 ? " done" : ""}`);
  fill.style.width = `${share}%`;
  track.appendChild(fill);

  const yearSaved = yearMonths(year).reduce((sum, m) => sum + savedIn(category, m), 0);
  box.append(progress, track, makeElement("small", "card-muted", `${year}: ${formatMoney(yearSaved)} ayrıldı${sees("budget") ? `, yıllık plan ${formatMoney(yearPlan)}` : ""}`));
  return box;
}

function renderSavings() {
  const boxes = savingCategories();
  byId("savings-card").hidden = !boxes.length;
  const { targets } = monthlyAllocation();
  const annual = categoryAllocation(expectedAnnualIncome(monthYear()), monthYear());
  byId("savings-boxes").replaceChildren(...boxes.map((category) =>
    savingBox(category, targets.get(category.id) / 100, annual.targets.get(category.id) / 100)));
}

// Dağıtım seçili aya yazılır: içinde bulunulan ayda bugün, gelecek ayda ayın ilk, geçmiş ayda ayın son günü.
function distributeDate() {
  const today = settings.today || currentDateValue();
  if (selectedMonth === today.slice(0, 7)) return today;
  if (selectedMonth > today.slice(0, 7)) return `${selectedMonth}-01`;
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
  if (!known) summary.textContent += " Kaynak hesabın bakiyesi izlenmiyor; dağıtım yapılamaz.";
  summary.classList.toggle("negative", !known || left < 0);
}

async function openDistribute() {
  // Başka bir yönetici az önce dağıtmış olabilir; pencere güncel tutarlarla açılır.
  await refreshAfterSettingsChange();
  const sources = settings.accounts.filter((a) => a.active && a.is_kasa && a.kind !== "kredi_karti");
  if (!sources.length) return;
  const preferred = sources.find((a) => a.kind === "ortak" && !a.saving_category_id) || sources.find((a) => !a.saving_category_id) || sources[0];
  byId("distribute-source").replaceChildren(...sources.map((a) => new Option(a.name, String(a.id))));
  byId("distribute-source").value = String(preferred.id);
  byId("distribute-date").value = distributeDate();
  renderDistributeRows();
  const dialog = byId("distribute-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

// Plan ve ayrılan tutarlar, dağıtımın yazılacağı ayındır; tarih değişince yenilenir.
function renderDistributeRows() {
  const month = (byId("distribute-date").value || distributeDate()).slice(0, 7);
  const current = (settings.today || currentDateValue()).slice(0, 7);
  byId("distribute-month").textContent = month === current ? "" : `Dikkat: para ${formatMonth(month)} ayına yazılacak, bu aya değil.`;
  const { targets } = monthlyAllocation(month);
  byId("distribute-rows").replaceChildren(...savingCategories().map((category) => {
    const plan = targets.get(category.id) / 100;
    const saved = savedIn(category, month);
    const rest = Math.max(0, Math.round((plan - saved) * 100) / 100);
    const row = makeElement("fieldset", "distribute-row");
    row.dataset.category = String(category.id);
    row.dataset.saved = String(Math.round(saved * 100));
    const legend = makeElement("legend", "", category.name);
    const note = makeElement("p", "card-muted", `${monthWord(month)} planı ${formatMoney(plan)}, ayrılan ${formatMoney(saved)}`);
    const select = document.createElement("select");
    select.setAttribute("aria-label", `${category.name} hesabı`);
    const input = document.createElement("input");
    input.type = "text";
    input.inputMode = "decimal";
    input.autocomplete = "off";
    input.placeholder = "0";
    input.value = rest ? formatSigned(rest) : "";
    input.setAttribute("aria-label", `${category.name} tutarı (${curName()})`);
    const fields = makeElement("div", "form-row");
    fields.append(select, input);
    row.append(legend, note, fields);
    return row;
  }));
  fillDistributeAccounts();
  updateDistributeSummary();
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
    items.push({ category_id: Number(row.dataset.category), account_id: Number(select.value), amount_minor: Math.round(amount * 100),
      saved_minor: Number(row.dataset.saved) });
  }
  if (!items.length) {
    showToast("Dağıtılacak bir tutar girin.");
    return;
  }
  const source = settings.accounts.find((a) => a.id === Number(byId("distribute-source").value));
  const total = items.reduce((sum, item) => sum + item.amount_minor, 0);
  if (!source?.track_balance || (byId("distribute-date").value === settings.today && total > source.balance_minor)) {
    showToast(!source?.track_balance ? "Kaynak hesabın bakiyesi izlenmiyor; dağıtım yapılamaz." : "Kasa bakiyesi dağıtılacak tutar için yetersiz.");
    return;
  }
  const release = holdButtons(byId("distribute-save"));
  try {
    const response = await fetch("api/kasa/distribute", {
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
    release();
  }
}
