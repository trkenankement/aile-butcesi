// Banka ve kart ekstresini dosyadan aktarma: dosya sunucuda okunur, satırlar burada seçilip kategorilenir.

let statementFile = null;
let statementData = null;
let statementRequest = 0;
const STATEMENT_COLUMNS = [["date", "Tarih"], ["text", "Açıklama"], ["amount", "Tutar"], ["out", "Çıkan (borç)"], ["in", "Giren (alacak)"]];

const statementError = (message) => showProblem("statement-error", message);

function openStatement() {
  byId("statement-form").reset();
  statementFile = statementData = null;
  statementError("");
  byId("statement-rows").replaceChildren();
  byId("statement-review").hidden = true;
  byId("statement-done").hidden = true;
  byId("statement-setup").hidden = false;
  byId("statement-save").hidden = false;
  const accounts = settings.accounts.filter((a) => a.active && !a.name_hidden && mayRecordFrom(a.id, "expense"));
  byId("statement-account").replaceChildren(...accounts.map((a) => new Option(a.name, String(a.id))));
  const people = canManage() ? settings.members.filter((m) => m.active) : settings.members.filter((m) => m.id === viewerId());
  byId("statement-member").replaceChildren(...people.map((m) => new Option(m.name, String(m.id))));
  pickStatementMember();
  updateStatementCount();
  openDialogBox("statement-dialog");
}

function pickStatementMember() {
  const account = settings.accounts.find((a) => a.id === Number(byId("statement-account").value));
  const wanted = String(account?.owner_member_id || viewerId() || "");
  if ([...byId("statement-member").options].some((o) => o.value === wanted)) byId("statement-member").value = wanted;
}

async function readStatement(columns, flip) {
  if (!statementFile || !byId("statement-account").value) return;
  const request = ++statementRequest;
  const query = new URLSearchParams({ account: byId("statement-account").value });
  Object.entries(columns || {}).forEach(([key, place]) => query.set(key, place));
  if (flip !== undefined) query.set("flip", flip ? "1" : "0");
  statementError("");
  try {
    const response = await fetch(`api/statement/read?${query}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: statementFile });
    const result = await response.json().catch(() => ({}));
    if (request !== statementRequest) return;
    if (!response.ok) throw new Error(result.error || "Dosya okunamadı.");
    statementData = result;
    renderStatement();
  } catch (error) {
    if (request !== statementRequest) return;
    if (!columns) {
      statementData = null;
      byId("statement-review").hidden = true;
      updateStatementCount();
    }
    statementError(sentence(error.message));
  }
}

function renderStatement() {
  const { names, columns, rows, skipped, foreign, flip } = statementData;
  byId("statement-review").hidden = false;
  const split = columns.amount === undefined;
  byId("statement-columns").replaceChildren(...STATEMENT_COLUMNS.filter(([key]) => (split ? key !== "amount" : key !== "out" && key !== "in")).map(([key, label]) => {
    const select = document.createElement("select");
    select.dataset.column = key;
    if (columns[key] === undefined) select.add(new Option("Yok", ""));
    names.forEach((name, index) => select.add(new Option(name || `${index + 1}. sütun`, String(index))));
    select.value = columns[key] === undefined ? "" : String(columns[key]);
    select.addEventListener("change", rereadStatement);
    const box = makeElement("label", "", label);
    box.appendChild(select);
    return box;
  }));
  byId("statement-flip-field").hidden = split;
  byId("statement-flip").checked = flip;
  const same = rows.filter((row) => row.same).length;
  const closed = rows.filter((row) => row.closed).length;
  byId("statement-note").textContent = [`${rows.length} işlem bulundu.`,
    same && `${same} tanesi daha önce girilmiş görünüyor; işaretleri kaldırıldı.`,
    closed && `${closed} tanesi kapalı yılda olduğu için aktarılamaz.`,
    skipped && `Tarihi ya da tutarı olmayan ${skipped} satır atlandı.`,
    foreign && `Başka para biriminde olan ${foreign} satır atlandı; karşılığını elle girin.`].filter(Boolean).join(" ");
  byId("statement-rows").replaceChildren(...rows.map(statementRow));
  const bulk = byId("statement-bulk");
  bulk.replaceChildren(new Option("Kategorisi boş harcamalar için seçin", ""));
  addExpenseCategories(bulk);
  updateStatementCount();
}

function rereadStatement() {
  const columns = {};
  byId("statement-columns").querySelectorAll("select").forEach((select) => { if (select.value !== "") columns[select.dataset.column] = select.value; });
  readStatement(columns, byId("statement-flip").checked);
}

// Satırın ne olduğu tek listeden seçilir: harcama ya da iade kategorisi, gelir türü veya öteki hesap.
function statementChoices(row) {
  const select = document.createElement("select");
  const incoming = row.amount_minor > 0;
  select.setAttribute("aria-label", `${row.title}: kategori`);
  select.add(new Option("Seçin", ""));
  const group = (label, options) => {
    if (!options.length) return;
    const box = document.createElement("optgroup");
    box.label = label;
    box.append(...options);
    select.appendChild(box);
  };
  const account = Number(byId("statement-account").value);
  if (incoming) group("Gelir", settings.categories.filter((c) => c.active && c.behavior === "income").map((c) => new Option(c.name, `c${c.id}`)));
  const spending = settings.categories.filter((c) => c.active && SPENDING_BEHAVIORS.has(c.behavior));
  if (!incoming) [...new Set(spending.map((c) => c.group_name))].forEach((name) => group(name, spending.filter((c) => c.group_name === name).map((c) => new Option(c.name, `c${c.id}`))));
  group(incoming ? "Kendi hesabınızdan aktarma" : "Kendi hesabınıza aktarma, kart borcu ödeme", settings.accounts
    .filter((a) => a.active && a.id !== account && (!incoming || mayRecordFrom(a.id, "transfer"))).map((a) => new Option(a.name, `h${a.id}`)));
  if (incoming) group("Harcama iadesi", spending.map((c) => new Option(`İade: ${c.name}`, `c${c.id}`)));
  if (row.category_id) select.value = `c${row.category_id}`;
  if (row.other_account_id) select.value = `h${row.other_account_id}`;
  if (select.selectedIndex < 0) select.value = "";
  return select;
}

function statementRow(row, index) {
  const line = document.createElement("tr");
  line.dataset.index = String(index);
  const check = Object.assign(document.createElement("input"), { type: "checkbox", className: "form-check-input", checked: !row.same && !row.closed, disabled: row.closed });
  check.setAttribute("aria-label", `${formatDate(row.date)}, ${row.title}: aktar`);
  addCell(line, "").appendChild(check);
  addCell(line, formatDate(row.date));
  const title = addCell(line, row.title, "statement-title");
  if (row.closed) title.appendChild(makeElement("small", "", "Kapalı yıl"));
  else if (row.same) title.appendChild(makeElement("small", "", `Zaten girilmiş olabilir: ${formatDate(row.same.date)}, ${row.same.title}`));
  if (row.card_payment) title.appendChild(makeElement("small", "", "Kart borcu ödemesi: harcama sayılmaz, listeden hesabı seçin."));
  addCell(line, `${row.amount_minor > 0 ? "+" : "−"}${formatMoney(Math.abs(row.amount_minor) / 100)}`, `align-right ${row.amount_minor > 0 ? "amount-in" : ""}`);
  const select = statementChoices(row);
  addCell(line, "").appendChild(select);
  check.addEventListener("change", updateStatementCount);
  select.addEventListener("change", () => {
    // Aynı işyerinin boş satırları da aynı seçimi alır.
    if (select.value && row.key) {
      statementLines().forEach((other) => {
        const twin = statementData.rows[other.index];
        if (twin.key === row.key && !other.select.value && [...other.select.options].some((o) => o.value === select.value)) other.select.value = select.value;
      });
    }
    updateStatementCount();
  });
  return line;
}

const statementLines = () => [...byId("statement-rows").children].map((line) => ({ index: Number(line.dataset.index),
  check: line.querySelector("input"), select: line.querySelector("select") }));

function updateStatementCount() {
  const chosen = statementLines().filter((line) => line.check.checked);
  const empty = chosen.filter((line) => !line.select.value).length;
  byId("statement-save").disabled = !chosen.length || empty > 0;
  byId("statement-save").textContent = chosen.length ? `${chosen.length} işlemi aktar` : "Aktar";
  byId("statement-missing").textContent = empty ? `${empty} satırın kategorisi seçilmedi.` : "";
}

async function submitStatement(event) {
  event.preventDefault();
  if (!statementData) return;
  const rows = statementLines().filter((line) => line.check.checked).map((line) => {
    const { date, title, amount_minor } = statementData.rows[line.index];
    const id = Number(line.select.value.slice(1));
    return { date, title, amount_minor, ...(line.select.value.startsWith("h") ? { other_account_id: id } : { category_id: id }) };
  });
  statementError("");
  const release = holdButtons(byId("statement-save"));
  try {
    const { ids } = await sessionRequest("POST", "api/statement/import", { account_id: Number(byId("statement-account").value),
      member_id: Number(byId("statement-member").value), rows });
    delete byId("statement-dialog").dataset.dirty;
    byId("statement-setup").hidden = byId("statement-review").hidden = byId("statement-save").hidden = true;
    byId("statement-done").hidden = false;
    byId("statement-done-text").textContent = `${ids.length} işlem kaydedildi.`;
    byId("statement-undo").hidden = false;
    byId("statement-undo").onclick = () => undoStatement(ids);
    selectedMonth = rows.map((row) => row.date.slice(0, 7)).sort().pop();
    await refreshAfterSettingsChange();
  } catch (error) {
    statementError(sentence(error.message));
    release();
    updateStatementCount();
  }
}

async function undoStatement(ids) {
  byId("statement-undo").hidden = true;
  try {
    const { removed } = await sessionRequest("POST", "api/statement/undo", { ids });
    byId("statement-done-text").textContent = `Aktarma geri alındı; ${removed} işlem silindi.`;
    await refreshAfterSettingsChange();
  } catch (error) {
    byId("statement-undo").hidden = false;
    statementError(sentence(error.message));
  }
}

byId("statement-open").addEventListener("click", openStatement);
// Dosya belleğe alınır: seçildikten sonra Excel'de kaydedilen dosyayı tarayıcı yeniden gönderemez.
byId("statement-file").addEventListener("change", async (event) => {
  const [file] = event.target.files;
  const content = file && file.size <= 5 * 1024 * 1024 ? await file.arrayBuffer().catch(() => file) : file;
  if (file !== event.target.files[0]) return;  // bu arada başka dosya seçildi ya da pencere yeniden açıldı
  statementFile = content || null;
  readStatement();
});
byId("statement-account").addEventListener("change", () => { pickStatementMember(); readStatement(); });
byId("statement-flip").addEventListener("change", rereadStatement);
byId("statement-bulk").addEventListener("change", (event) => {
  statementLines().forEach((line) => {
    if (line.check.checked && !line.select.value && statementData.rows[line.index].amount_minor < 0 && !statementData.rows[line.index].card_payment) line.select.value = `c${event.target.value}`;
  });
  event.target.value = "";
  updateStatementCount();
});
byId("statement-form").addEventListener("submit", submitStatement);
byId("statement-close").addEventListener("click", () => byId("statement-dialog").close());
byId("statement-cancel").addEventListener("click", () => byId("statement-dialog").close());
