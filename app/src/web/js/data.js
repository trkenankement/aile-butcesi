// Yıl kapanışı, veri ve yedek, açılış.

// ---- Yıl sonu ----
let yearCloseRequest = 0;
const formatMoneySigned = (value) => `${value < 0 ? "−" : ""}${formatMoney(Math.abs(value))}`;
async function loadYearClose() {
  if (!settings.household || !sees("budget")) return; // Ayarlar yüklenmeden ya da izin yokken istek atılmaz.
  const year = planYear();
  const request = ++yearCloseRequest;
  const panel = byId("year-close-panel");
  // Başlamamış yılın yıl sonu yoktur.
  if (!year || year > Number((settings.today || currentDateValue()).slice(0, 4))) {
    panel.hidden = true;
    return;
  }
  try {
    const response = await fetch(`api/years/${year}/close`);
    if (!response.ok) throw new Error();
    const summary = await response.json();
    if (request !== yearCloseRequest) return;
    renderYearClose(summary);
    panel.hidden = false;
  } catch {
    if (request === yearCloseRequest) panel.hidden = true;
  }
}

function renderYearClose(summary) {
  const { year } = summary;
  byId("year-close-title").textContent = `${year} yıl sonu`;
  const today = settings.today || currentDateValue();
  const thisYear = Number(today.slice(0, 4));
  let status;
  if (summary.closed) status = `Kapatıldı (${formatDate(stampDate(summary.closed_at))}). Oranlar donduruldu; bu yıla kayıt eklenemez.`;
  else if (year > thisYear) status = "Bu yıl henüz başlamadı.";
  else if (year === thisYear && today < summary.closable_from) status = "Yıl henüz bitmedi; 31 Aralık'tan itibaren kapatılabilir. Aşağıdaki rakamlara yılın ileri tarihli kayıtları (taksitler) da girer.";
  else status = "Bu yıl kapatılmadı. Kapatırken harcanmayan ve ayrılmamış para bu yılın birikimlerine aktarılır; sonraki yıla tutar geçmez.";
  byId("year-close-status").textContent = status;
  byId("year-income").textContent = formatMoney(summary.income_minor / 100);
  byId("year-outside").textContent = summary.outside_minor ? `${formatMoney(summary.outside_minor / 100)} bütçe dışı gelir hariç` : "";
  byId("year-allocated").textContent = formatMoney(summary.allocated_minor / 100);
  byId("year-spent").textContent = formatMoney(summary.spent_minor / 100);
  const leftover = byId("year-leftover");
  leftover.textContent = formatMoneySigned(summary.leftover_minor / 100);
  leftover.classList.toggle("negative", summary.leftover_minor < 0);
  const waiting = summary.remaining.reduce((sum, row) => sum + row.amount_minor, 0);
  byId("year-transfer-note").textContent = summary.closed
    ? summary.moved_minor ? `Kapanışta ${formatMoney(summary.moved_minor / 100)} bu yılın birikimlerine aktarıldı.` : "Kapanışta birikime para aktarılmadı."
    : waiting ? `Henüz birikime ayrılmamış ${formatMoney(waiting / 100)} var; yılı kapatırken ${year} birikimlerine aktarılması sorulur.`
      : summary.leftover_minor < 0 ? "Harcamalar, harcamaya ayrılan payı aştı; aktarılacak tutar yok." : "";
  const body = byId("year-close-rows");
  body.replaceChildren();
  summary.categories.forEach((row) => {
    const tr = document.createElement("tr");
    const name = addCell(tr, row.name);
    if (row.personal_goal) name.appendChild(makeElement("small", "price-meta", "kişiye ait; üstteki toplama girmez"));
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
  button.hidden = !canManage() || (!summary.closed && today < summary.closable_from);
  button.textContent = summary.closed ? `${year} yılını yeniden aç` : `${year} yılını kapat`;
  button.className = summary.closed ? "btn" : "btn btn-primary";
  button.onclick = () => toggleYearClose(summary);
}

const closeWarning = (summary) => (summary.due_recurring
  ? `${summary.due_recurring} tekrar eden kaydın tarihi bu yıl içinde; kapattıktan sonra bunları kaydedemez, yalnız atlayabilirsiniz.` : "");

async function toggleYearClose(summary) {
  const { year } = summary;
  if (!summary.closed && summary.remaining.some((row) => row.amount_minor)) {
    openCloseYear(summary);
    return;
  }
  const question = summary.closed
    ? `${year} yılı yeniden açılsın mı?\n\nDondurulan oranlar kaldırılır. Kayıtlar silinmez;${summary.moved_minor ? " kapanışta birikime aktarılan para da yerinde kalır, geri almak isterseniz İşlemler sayfasından silin." : " yılı istediğinizde yeniden kapatabilirsiniz."}`
    : `${year} yılı kapatılsın mı?\n\n${year + 1} yılına tutar geçmez. Bu yılın oranları dondurulur ve bu yıla kayıt eklenemez. Gerekirse yeniden açabilirsiniz.${summary.due_recurring ? `\n\n${closeWarning(summary)}` : ""}`;
  if (!await confirmAction(question)) return;
  try {
    await saveYearClose(year, summary.closed ? "DELETE" : "POST");
    showToast(summary.closed ? `${year} yılı yeniden açıldı.` : `${year} yılı kapatıldı.`);
  } catch (error) {
    showToast(error.message);
  }
}

async function saveYearClose(year, method, body) {
  const response = await fetch(`api/years/${year}/close`, { method, ...(body ? { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}) });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "İşlem yapılamadı.");
  await refreshAfterSettingsChange();
}

// ---- Yılı kapatırken kalan parayı o yılın birikimlerine aktarma ----
let closingYear = null;
const closeRows = () => [...byId("close-year-rows").children];

function openCloseYear(summary) {
  const { year } = summary;
  closingYear = year;
  byId("close-year-title").textContent = `${year} yılını kapat`;
  byId("close-year-note").textContent = `Bu tutarlar için birikime ya da yatırıma aktarma girilmemiş. 31/12/${year} tarihiyle ${year} birikimlerine aktarılsın mı? Tutarı değiştirebilirsiniz. ${year + 1} yılına tutar geçmez.`;
  byId("close-year-warning").textContent = closeWarning(summary);
  byId("close-year-error").hidden = true;
  const sources = settings.accounts.filter((a) => a.active && !fxForeignAccount(a) && a.kind !== "kredi_karti" && !a.saving_category_id && mayRecordFrom(a.id, "transfer"));
  const preferred = sources.find((a) => a.is_kasa && a.kind === "ortak") || sources.find((a) => a.is_kasa) || sources[0];
  byId("close-year-source").replaceChildren(...sources.map((a) => new Option(a.name, String(a.id))));
  if (preferred) byId("close-year-source").value = String(preferred.id);
  byId("close-year-rows").replaceChildren(...summary.remaining.filter((row) => row.amount_minor).map((row) => {
    const box = makeElement("fieldset", "distribute-row");
    box.dataset.category = String(row.category_id);
    const parts = [`Plan ${formatMoney(row.plan_minor / 100)}, ayrılan ${formatMoney(row.saved_minor / 100)}`];
    if (row.leftover_minor > 0) parts.push(`harcama bütçesinden kalan ${formatMoney(row.leftover_minor / 100)}`);
    if (row.leftover_minor < 0) parts.push(`harcama bütçesindeki ${formatMoney(-row.leftover_minor / 100)} aşım düşüldü`);
    const select = document.createElement("select");
    select.setAttribute("aria-label", `${row.name} hesabı`);
    const input = Object.assign(document.createElement("input"), { type: "text", inputMode: "decimal", autocomplete: "off", value: formatSigned(row.amount_minor / 100) });
    input.setAttribute("aria-label", `${row.name} tutarı (${curName()})`);
    const fields = makeElement("div", "form-row");
    fields.append(select, input);
    box.append(makeElement("legend", "", row.name), makeElement("p", "card-muted", `${parts.join(", ")}.`), fields);
    return box;
  }));
  fillCloseAccounts();
  openDialogBox("close-year-dialog");
}

function fillCloseAccounts() {
  const source = Number(byId("close-year-source").value);
  closeRows().forEach((box) => {
    const category = Number(box.dataset.category);
    const select = box.querySelector("select");
    const previous = select.value;
    const usable = settings.accounts.filter((a) => a.active && a.id !== source && !a.owner_member_id && a.kind !== "kredi_karti");
    const linked = usable.filter((a) => a.saving_category_id === category);
    const options = linked.length ? linked : usable.filter((a) => !a.saving_category_id);
    select.replaceChildren(...(linked.length ? [] : [new Option(options.length ? "Hesap seçin" : "Uygun aile hesabı yok", "")]), ...options.map((a) => new Option(a.name, String(a.id))));
    if (options.some((a) => String(a.id) === previous)) select.value = previous;
  });
  updateCloseTotal();
}

function closeDateProblem() {
  const rows = closeRows().filter((box) => parseAmount(box.querySelector("input").value));
  if (!rows.length) return "";
  const date = `${closingYear}-12-31`;
  const ids = [Number(byId("close-year-source").value), ...rows.map((box) => Number(box.querySelector("select").value))];
  const account = settings.accounts.find((a) => ids.includes(a.id) && a.track_balance && a.opening_date && date < a.opening_date);
  return account ? `${account.name}: kapanış tarihi hesap açılışından önce olamaz` : "";
}

function closeFundsProblem(totalMinor) {
  if (totalMinor <= 0) return "";
  const source = settings.accounts.find((a) => a.id === Number(byId("close-year-source").value));
  if (!source || !source.track_balance) return "Kapanış aktarımı için bakiyesi izlenen bir kaynak hesap seçin.";
  if (totalMinor > source.balance_minor) return "Kaynak hesabın bugün yeterli bakiyesi yok.";
  return "";
}

function updateCloseTotal() {
  const total = closeRows().reduce((sum, box) => sum + (parseAmount(box.querySelector("input").value) || 0), 0);
  const source = settings.accounts.find((a) => a.id === Number(byId("close-year-source").value));
  const known = source && source.track_balance;
  const summary = byId("close-year-summary");
  summary.textContent = `Aktarılacak ${formatMoney(total)}.${known ? ` Seçili hesapta bugün ${formatMoneySigned(source.balance_minor / 100)} var.` : ""}`;
  const dateProblem = closeDateProblem();
  const fundsProblem = closeFundsProblem(closeRows().reduce((sum, box) => sum + Math.round((parseAmount(box.querySelector("input").value) || 0) * 100), 0));
  const problem = dateProblem || fundsProblem;
  showProblem("close-year-error", problem);
  summary.classList.toggle("negative", Boolean(problem));
  byId("close-year-save").disabled = Boolean(problem);
}

async function submitCloseYear(transfer) {
  const problem = (text) => showProblem("close-year-error", text);
  const items = [];
  if (transfer) {
    const dateProblem = closeDateProblem();
    if (dateProblem) { problem(dateProblem); return; }
    for (const box of closeRows()) {
      const name = box.querySelector("legend").textContent;
      const raw = box.querySelector("input").value.trim();
      const amount = raw ? parseAmount(raw) : 0;
      if (Number.isNaN(amount)) { problem(`${name} tutarını 1.234,56 biçiminde girin.`); return; }
      if (!amount) continue;
      if (!box.querySelector("select").value) { problem(`${name} için paranın gideceği hesabı seçin. Uygun hesap yoksa Aile ve Hesaplar sayfasından ekleyin.`); return; }
      items.push({ category_id: Number(box.dataset.category), account_id: Number(box.querySelector("select").value), amount_minor: Math.round(amount * 100) });
    }
    const fundsProblem = closeFundsProblem(items.reduce((sum, item) => sum + item.amount_minor, 0));
    if (fundsProblem) { problem(fundsProblem); return; }
  }
  const release = holdButtons(byId("close-year-save"), byId("close-year-skip"));
  const year = closingYear;
  try {
    await saveYearClose(year, "POST", items.length ? { source_account_id: Number(byId("close-year-source").value), items } : {});
    byId("close-year-dialog").close();
    showToast(items.length ? `${year} yılı kapatıldı; ${formatMoney(items.reduce((sum, item) => sum + item.amount_minor, 0) / 100)} ${year} birikimlerine aktarıldı.` : `${year} yılı kapatıldı.`);
  } catch (error) {
    problem(error.message);
  } finally {
    release();
  }
}

byId("close-year-source").addEventListener("change", fillCloseAccounts);
byId("close-year-rows").addEventListener("input", updateCloseTotal);
byId("close-year-rows").addEventListener("change", updateCloseTotal);
byId("close-year-form").addEventListener("submit", (event) => { event.preventDefault(); submitCloseYear(true); });
byId("close-year-skip").addEventListener("click", () => submitCloseYear(false));
["close-year-cancel", "close-year-x"].forEach((id) => byId(id).addEventListener("click", () => byId("close-year-dialog").close()));

// ---- Veri ve yedek ----
const BACKUP_REASONS = {
  elle: "Elle alınan",
  gunluk: "Günlük otomatik",
  "geri-yukleme-oncesi": "Geri yüklemeden önce",
};

function describeBackup(name) {
  const match = /^aile-butcesi-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})(?:-\d+)?-(.+)\.(?:sqlite3|aile-yedek)$/.exec(name);
  if (!match) return { when: name, kind: "" };
  const [, y, mo, d, h, mi, , reason] = match;
  const kind = BACKUP_REASONS[reason] || (reason.startsWith("goc-oncesi") ? "Şema güncellemesinden önce" : reason);
  return { when: `${formatDate(`${y}-${mo}-${d}`)} ${h}:${mi}`, kind: name.endsWith(".aile-yedek") ? `${kind}, şifreli` : kind };
}

function formatSize(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${localNumber((bytes / 1024 / 1024).toFixed(1).replace(".", ","))} MB`;
}

// Bugünün yedeği alınamadıysa yönetici Genel Bakış'ta ve Ayarlar'da görür.
function recordNotices() {
  return (settings.record_problems || []).map((problem) => makeElement("div", "notice caution", problem));
}

function backupNotice() {
  return settings.backup_problem ? makeElement("div", "notice", settings.backup_problem) : null;
}

// Bu onay yalnızca yanlışlıkla şifresiz bir kopya indirmeyi önler.
function warnPlainDownload(link) {
  let confirmed = false;
  link.addEventListener("click", async (event) => {
    if (confirmed) return;
    event.preventDefault();
    if (!await confirmAction("Bu dosya şifresizdir. Dosyaya erişen kişiler mali bilgileri okuyabilir. İndirmek istiyor musunuz?")) return;
    confirmed = true;
    try { link.click(); } finally { confirmed = false; }
  });
}
warnPlainDownload(byId("export-json"));
if (LANG === "en") byId("export-xlsx").setAttribute("href", "api/export.xlsx?lang=en");
warnPlainDownload(byId("export-xlsx"));
warnPlainDownload(byId("report-csv"));

let backupRequest = 0;
async function loadBackups() {
  const request = ++backupRequest;
  const summary = byId("privacy-backup");
  const body = byId("backup-rows");
  try {
    const response = await fetch("api/backups");
    if (!response.ok) throw new Error();
    const backups = await response.json();
    if (request !== backupRequest) return;
    summary.textContent = backups.length ? describeBackup(backups[0].name).when : "Henüz yedek yok";
    summary.classList.toggle("caution", !backups.length || Boolean(settings.backup_problem));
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
      download.href = `api/backups/${encodeURIComponent(backup.name)}`;
      download.setAttribute("download", backup.name);
      download.setAttribute("aria-label", `${when} yedeğini indir`);
      if (!backup.name.endsWith(".aile-yedek")) warnPlainDownload(download);
      actions.appendChild(download);
      actions.appendChild(actionButton("Geri yükle", `${when} yedeğini geri yükle`, () => restoreData(`api/backups/${encodeURIComponent(backup.name)}/restore`, null, null, `${when} yedeği`)));
      // Otomatik yedekler sınırla temizlenir; elle alınanlar yalnız buradan silinir.
      if (backup.manual) actions.appendChild(actionButton("Sil", `${when} yedeğini sil`, () => deleteBackup(backup.name, when)));
      row.appendChild(actions);
      body.appendChild(row);
    });
  } catch {
    if (request !== backupRequest) return;
    summary.textContent = "Liste alınamadı";
    summary.classList.add("caution");
    const row = document.createElement("tr");
    const cell = addCell(row, "Yedek listesi alınamadı.", "muted-cell");
    cell.colSpan = 4;
    cell.append(" ", actionButton("Yeniden dene", "Yedek listesini yeniden yükle", loadBackups));
    body.replaceChildren(row);
  }
}

async function deleteBackup(name, when) {
  if (!await confirmAction(`${when} yedeği silinsin mi? Silinen yedek geri getirilemez; kayıtlarınız değişmez.`)) return;
  try {
    await sessionRequest("DELETE", `api/backups/${encodeURIComponent(name)}`);
    showToast("Yedek silindi.");
  } catch (error) {
    showToast(error.message);
  }
  loadBackups();
}

const RESTORE_COUNTS = [["members", "üye"], ["accounts", "hesap"], ["categories", "kategori"], ["transactions", "işlem"], ["interest_postings", "faiz kaydı"], ["recurring", "tekrar eden kural"],
  ["goals", "hedef"], ["assets", "yatırım varlığı"], ["investment_trades", "yatırım işlemi"], ["scenarios", "senaryo"], ["year_closings", "kapatılmış yıl"]];

// Bugün kaydı olup dosyada hiç olmayan türler ayrıca söylenir: geri yükleyince silinirler.
function missingText(counts, current) {
  const gone = RESTORE_COUNTS.filter(([key]) => current?.[key] && !counts[key]).map(([key, label]) => `${current[key]} ${inLanguage(label)}`);
  return gone.length ? `\n\nDikkat: şu an kayıtlı olan ${gone.join(", ")} bu dosyada yok; geri yükleyince silinir.` : "";
}

// Dosyayı başkası değiştirmiş olabilir; geri yükleyen, kimin yönetici olacağını önceden görür.
function newAdminsText(names) {
  return names?.length ? `\n\nDikkat: ${names.join(", ")} bu dosyada yönetici; geri yükleyince bütün kayıtları görür ve değiştirir.` : "";
}

function countsText(counts) {
  return RESTORE_COUNTS.map(([key, label]) => `${counts[key] || 0} ${inLanguage(label)}`).join(", ");
}

// Başka anahtarla şifrelenmiş yedeğin şifresi; yazılan ekranda açık görünmez. Vazgeçilirse boş döner.
function askBackupSecret(message) {
  const dialog = byId("secret-dialog");
  byId("secret-form").reset();
  byId("secret-value").type = "password";
  byId("secret-note").textContent = sentence(message);
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => {
      const value = dialog.returnValue === "ok" ? byId("secret-value").value : "";
      byId("secret-form").reset();
      resolve(value);
    }, { once: true });
  });
}
byId("secret-form").addEventListener("submit", (event) => { event.preventDefault(); byId("secret-dialog").close("ok"); });
["secret-close", "secret-cancel"].forEach((id) => byId(id).addEventListener("click", () => byId("secret-dialog").close("")));
byId("secret-show").addEventListener("change", (event) => { byId("secret-value").type = event.target.checked ? "text" : "password"; });

const RESTORE_LOGINS = {
  file: "Şifreler, PIN'ler ve paylaşım tercihleri de o günkü haline döner.",
  device: "Paylaşım tercihleri de o günkü haline döner. Bu dosyada şifre ve PIN yoktur: bu cihazda aynı adla giriş yapanların girişi sürer, ötekilere yöneticinin giriş kodu vermesi gerekir."
};

async function restoreData(url, body, contentType, label, key = "") {
  const headers = { ...(contentType && { "Content-Type": contentType }), ...(key && { "X-Backup-Key": encodeURIComponent(key) }) };
  const options = { method: "POST", headers, body: body || undefined };
  try {
    // Sunucu büyük dosyayı okumadan bağlantıyı kapatır; tarayıcı da bunu "sunucuya ulaşılamıyor" sanır.
    if (body && (!body.size || body.size > 50 * 1024 * 1024)) throw new Error("Dosya boş ya da 50 MB'tan büyük");
    const preview = await fetch(`${url}?dry_run=1`, options);
    const previewResult = await preview.json().catch(() => ({}));
    if (preview.status === 428) { // başka bir anahtarla şifrelenmiş yedek
      const given = await askBackupSecret(previewResult.error);
      if (given) await restoreData(url, body, contentType, label, given);
      return;
    }
    if (!preview.ok) throw new Error(previewResult.error || "Dosya okunamadı.");
    const question = `${label} içinde ${countsText(previewResult.counts)} var.${missingText(previewResult.counts, previewResult.current)}${newAdminsText(previewResult.new_admins)}\n\nŞu anki kayıtların tamamı bunlarla değiştirilecek. ${RESTORE_LOGINS[previewResult.logins] || "Paylaşım tercihleri de o günkü haline döner."} Önce şu anki verinin yedeği alınır. Devam edilsin mi?`;
    if (!await confirmAction(question)) return;
    const response = await fetch(url, options);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "Geri yüklenemedi.");
    // Sunucu geri yüklemeden sonra herkesi çıkarır (üyeler değişmiş olabilir); sonuç söylenip sayfa yeniden açılır.
    window.alert(`Geri yüklendi: ${result.counts.transactions} işlem. Önceki veri yedeklendi.\nYeniden giriş yapmanız gerekebilir.`);
    reloadPage();
  } catch (error) {
    showToast(`Geri yüklenmedi: ${sentence(error.message)} Mevcut veriler değişmedi.`);
  }
}

byId("backup-now").addEventListener("click", async (event) => {
  const release = holdButtons(event.currentTarget);
  try {
    const response = await fetch("api/backups", { method: "POST" });
    if (!response.ok) throw new Error();
    await loadBackups();
    showToast("Yedek alındı. Listeden indirip başka bir yere kopyalayabilirsiniz.");
  } catch {
    showToast("Yedek alınamadı.");
  } finally {
    release();
  }
});

byId("restore-file").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  const isJson = file.name.toLowerCase().endsWith(".json");
  await restoreData("api/restore", file, isJson ? "application/json" : "application/vnd.sqlite3", `“${file.name}” dosyası`);
});

byId("scenario-select").addEventListener("change", async (event) => {
  if (!await confirmDiscardScenario()) {
    event.target.value = String(selectedScenarioId);
    return;
  }
  selectedScenarioId = Number(event.target.value);
  scenarioDraft = null;
  renderScenario();
});
byId("scenario-new").addEventListener("click", async () => {
  if (!await confirmDiscardScenario()) return;
  if (scenarioDirty()) {
    scenarioDraft = null;
    renderScenario();
  }
  openScenarioDialog(null);
});
byId("overview-scenario-off").addEventListener("click", async () => {
  try {
    await sendSettings("PUT", "scenarios", activeScenario().id, { is_active: false });
    await loadSettings();
    renderSummary();
    showToast("Senaryo devreden çıkarıldı.");
  } catch (error) {
    showToast(error.message);
  }
});
byId("scenario-settings").addEventListener("click", () => openScenarioDialog(currentScenario()));
byId("scenario-activate").addEventListener("click", async () => {
  const scenario = currentScenario();
  if (!scenario) return;
  const activate = !scenario.active_since;
  if (activate && !await confirmAction(`“${scenario.name}” senaryosu devreye alınsın mı?\n\nGenel Bakış'ta bu ayın harcaması bu senaryonun sınırıyla gösterilir. İstediğiniz an devreden çıkarabilirsiniz.`)) return;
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
  if (!leavingPage && scenarioDirty()) event.preventDefault();
});
byId("fx-refresh").addEventListener("click", () => fetchMarket(false));
byId("asset-price-source").addEventListener("change", () => {
  byId("asset-price-source").dataset.touched = "1";
  applyPriceSource(true);
});
byId("asset-type").addEventListener("change", () => {
  applyAssetType();
  // Yeni varlıkta kaynak elle seçilmediyse türe uygun kaynak önerilir.
  if (byId("asset-price-source").dataset.touched) return;
  byId("asset-price-source").value = defaultPriceSource();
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
byId("asset-owner").addEventListener("change", () => {
  const asset = (settings.assets || []).find((item) => item.id === investEditing?.id);
  fillAssetAccountOptions(asset, byId("asset-account").value);
  updateAssetNotes();
});
["asset-account", "asset-currency", "first-date"].forEach((id) => byId(id).addEventListener("change", updateAssetNotes));
["first-quantity", "first-price", "first-fee", "first-fx"].forEach((id) => byId(id).addEventListener("input", updateAssetNotes));
byId("add-trade").addEventListener("click", () => openInvestDialog("trade"));
byId("add-price").addEventListener("click", () => openInvestDialog("price"));
byId("invest-form").addEventListener("submit", submitInvest);
byId("invest-cancel").addEventListener("click", () => byId("invest-dialog").close());
byId("invest-close").addEventListener("click", () => byId("invest-dialog").close());
byId("trade-type").addEventListener("change", applyTradeType);
byId("trade-asset").addEventListener("change", applyTradeType);
byId("trade-target").addEventListener("change", updateTradeSummary);
byId("price-kind").addEventListener("change", applyPriceKind);
byId("price-asset").addEventListener("change", applyPriceKind);
["trade-quantity", "trade-price", "trade-fee", "trade-fx"].forEach((id) => byId(id).addEventListener("input", updateTradeSummary));
byId("price-value").addEventListener("input", updatePriceSummary);
byId("price-currency").addEventListener("change", updatePriceSummary);
byId("assets-inactive").addEventListener("click", () => {
  showInactiveAssets = !showInactiveAssets;
  renderHoldings();
});
byId("invest-delete").addEventListener("click", async () => {
  const asset = (settings.assets || []).find((item) => item.id === investEditing.id);
  const held = asset ? heldQuantity(asset) : 0;
  if (!asset || !await confirmAction(`“${asset.name}” ${asset.used ? "pasifleştirilsin" : "silinsin"} mi? İşlemleri ve fiyatları korunur.${held ? ` Elinizde hâlâ ${formatQuantity(held)} adet var; sattıysanız önce satışı girin. Pasifleştirilse de toplamda sayılır.` : ""}`)) return;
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
byId("setup-back").addEventListener("click", () => {
  const typed = byId("setup-dialog").dataset.dirty;
  showSetupStep(Math.max(1, setupStep - 1));
  if (typed) byId("setup-dialog").dataset.dirty = typed;
});
byId("setup-add-member").addEventListener("click", () => addSetupMember());
byId("setup-add-account").addEventListener("click", () => addSetupAccount());
const leaveSetup = async () => {
  if (!await mayDiscard(byId("setup-dialog"))) return;
  if (setupMode === "wizard") tabStore.setItem("setup-later", "1");
  byId("setup-dialog").close();
  renderSummary();
};
byId("setup-skip").addEventListener("click", leaveSetup);
byId("setup-close").addEventListener("click", leaveSetup);
byId("setup-dialog").addEventListener("cancel", () => { if (setupMode === "wizard") tabStore.setItem("setup-later", "1"); });
byId("setup-resume").addEventListener("click", () => openSetup("wizard"));
byId("family-settings").addEventListener("click", () => openSetup("family"));
byId("member-note").addEventListener("click", () => openSettingsDialog("members"));
byId("role-note").addEventListener("click", () => openSettingsDialog("roles"));
byId("account-note").addEventListener("click", () => openSettingsDialog("accounts"));
byId("month-select").addEventListener("change", (event) => {
  const month = parseMonth(event.target.value);
  if (month) selectMonth(month);
  else {
    writeMonth(event.target, selectedMonth);
    showToast("Ayı 11/2026 ya da Kasım 2026 biçiminde yazın.");
  }
});

byId("transaction-date").value = currentDateValue();
selectedMonth = readAddress().month || selectedMonth;
writeMonth(byId("month-select"), selectedMonth);
wireSession();
renderSummary();
startSession()
  .then(loadSettings)
  .then(async () => {
    resetForm(); if (isAdmin()) loadBackups(); await loadPortfolio(); await loadPersistedTransactions(); openAddress(); restoreDraft(); maybeStartSetup();
    if (!settings.household || settings.household.auto_fx !== false) fetchMarket(true);
  })
  .catch((error) => {
    console.error(error);
    byId("transaction-data-source").textContent = "Kayıtlar okunamadı";
    // Boş rakamlar gerçek sanılmasın; yönetici yedeklerden geri dönebilsin.
    const box = makeElement("div", "notice");
    box.textContent = "Kayıtlarınız okunamadı; ekrandaki rakamlar gerçek değil. Sayfayı yenileyin. Sürerse Ayarlar sayfasındaki yedeklerden birine geri dönün.";
    byId("overview-notices").replaceChildren(box);
    loadBackups();
    showToast("Ayarlar yüklenemedi; sunucunun çalıştığını kontrol edin.");
  });
