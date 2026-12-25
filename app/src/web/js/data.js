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
    panel.hidden = true;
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
      ? `Harcamalar, harcamaya ayrılan payı aştığı için ${year + 1} yılına aktarılacak tutar yok.${summary.income_minor > summary.allocated_minor ? ` Gelirin ${formatMoney((summary.income_minor - summary.allocated_minor) / 100)} kadarı sağlık ve yatırıma ayrıldığından bu hesaba girmez.` : ""}`
      : `${year + 1} yılına aktarılacak kalan yok.`;
  const carried = byId("year-carried-in");
  carried.hidden = !summary.carried_in_minor;
  carried.textContent = summary.carried_in_minor ? `${year - 1} kapanışından bu yıla devreden yatırım tahsisi: ${formatMoney(summary.carried_in_minor / 100)}` : "";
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
  button.hidden = !canManage() || (!summary.closed && today < summary.closable_from) || (summary.closed && summary.next_year_closed);
  button.textContent = summary.closed ? `${year} yılını yeniden aç` : `${year} yılını kapat`;
  button.className = summary.closed ? "btn" : "btn btn-primary";
  button.onclick = () => toggleYearClose(summary);
}

async function toggleYearClose(summary) {
  const { year } = summary;
  const question = summary.closed
    ? `${year} yılı yeniden açılsın mı?\n\nDondurulan oranlar kaldırılır ve ${year + 1} yılına aktarılan tutar geri alınır. Kayıtlar silinmez.`
    : `${year} yılı kapatılsın mı?\n\n${summary.transfer_minor > 0 ? `Kalan ${formatMoney(summary.transfer_minor / 100)}, ${year + 1} yılının yatırım tahsisine eklenir.` : `${year + 1} yılına aktarılacak kalan yok.`} Bu yılın oranları dondurulur ve bu yıla kayıt eklenemez. Gerekirse yeniden açabilirsiniz.`
      + (summary.due_recurring ? `\n\n${summary.due_recurring} tekrar eden kaydın tarihi bu yıl içinde; kapattıktan sonra bunları kaydedemez, yalnız atlayabilirsiniz.` : "");
  if (!window.confirm(question)) return;
  try {
    const response = await fetch(`api/years/${year}/close`, { method: summary.closed ? "DELETE" : "POST" });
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
  const match = /^aile-butcesi-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})(?:-\d+)?-(.+)\.(?:sqlite3|aile-yedek)$/.exec(name);
  if (!match) return { when: name, kind: "" };
  const [, y, mo, d, h, mi, , reason] = match;
  const kind = BACKUP_REASONS[reason] || (reason.startsWith("goc-oncesi") ? "Şema güncellemesinden önce" : reason);
  return { when: `${formatDate(`${y}-${mo}-${d}`)} ${h}:${mi}`, kind: name.endsWith(".aile-yedek") ? `${kind}, şifreli` : kind };
}

function formatSize(bytes) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
}

// Bugünün yedeği alınamadıysa yönetici Genel Bakış'ta ve Ayarlar'da görür.
function backupNotice() {
  return settings.backup_problem ? makeElement("div", "notice", settings.backup_problem) : null;
}

async function loadBackups() {
  const body = byId("backup-rows");
  try {
    const response = await fetch("api/backups");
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
      download.href = `api/backups/${encodeURIComponent(backup.name)}`;
      download.setAttribute("download", backup.name);
      download.setAttribute("aria-label", `${when} yedeğini indir`);
      actions.appendChild(download);
      actions.appendChild(actionButton("Geri yükle", `${when} yedeğini geri yükle`, () => restoreData(`api/backups/${encodeURIComponent(backup.name)}/restore`, null, null, `${when} yedeği`)));
      row.appendChild(actions);
      body.appendChild(row);
    });
  } catch {
    body.replaceChildren();
  }
}

const RESTORE_COUNTS = [["members", "üye"], ["accounts", "hesap"], ["categories", "kategori"], ["transactions", "işlem"], ["recurring", "tekrar eden kural"],
  ["goals", "hedef"], ["assets", "yatırım varlığı"], ["investment_trades", "yatırım işlemi"], ["scenarios", "senaryo"]];

// Bugün kaydı olup dosyada hiç olmayan türler ayrıca söylenir: geri yükleyince silinirler.
function missingText(counts, current) {
  const gone = RESTORE_COUNTS.filter(([key]) => current?.[key] && !counts[key]).map(([key, label]) => `${current[key]} ${label}`);
  return gone.length ? `\n\nDikkat: şu an kayıtlı olan ${gone.join(", ")} bu dosyada yok; geri yükleyince silinir.` : "";
}

function countsText(counts) {
  const closed = counts.year_closings ? `, ${counts.year_closings} kapatılmış yıl` : ", kapatılmış yıl yok";
  return `${RESTORE_COUNTS.map(([key, label]) => `${counts[key] || 0} ${label}`).join(", ")}${closed}`;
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

async function restoreData(url, body, contentType, label, key = "") {
  const headers = { ...(contentType && { "Content-Type": contentType }), ...(key && { "X-Backup-Key": encodeURIComponent(key) }) };
  const options = { method: "POST", headers, body: body || undefined };
  try {
    const preview = await fetch(`${url}?dry_run=1`, options);
    const previewResult = await preview.json().catch(() => ({}));
    if (preview.status === 428) { // başka bir anahtarla şifrelenmiş yedek
      const given = await askBackupSecret(previewResult.error);
      if (given) await restoreData(url, body, contentType, label, given);
      return;
    }
    if (!preview.ok) throw new Error(previewResult.error || "Dosya okunamadı.");
    const question = `${label} içinde ${countsText(previewResult.counts)} var.${missingText(previewResult.counts, previewResult.current)}\n\nŞu anki kayıtların tamamı bunlarla değiştirilecek. Şifreler, PIN'ler ve paylaşım tercihleri de o günkü haline döner. Önce şu anki verinin yedeği alınır. Devam edilsin mi?`;
    if (!window.confirm(question)) return;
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
  event.currentTarget.disabled = true;
  try {
    const response = await fetch("api/backups", { method: "POST" });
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
  await restoreData("api/restore", file, isJson ? "application/json" : "application/vnd.sqlite3", `“${file.name}” dosyası`);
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
  if (activate && !window.confirm(`“${scenario.name}” senaryosu devreye alınsın mı?\n\nGenel Bakış'ta bu ayın harcaması bu senaryonun sınırıyla gösterilir. İstediğiniz an devreden çıkarabilirsiniz.`)) return;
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
  if (!asset || !window.confirm(`“${asset.name}” ${asset.used ? "pasifleştirilsin" : "silinsin"} mi? İşlemleri ve fiyatları korunur.${held ? ` Elinizde hâlâ ${formatQuantity(held)} adet var; sattıysanız önce satışı girin. Pasifleştirilse de toplamda sayılır.` : ""}`)) return;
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
const leaveSetup = () => {
  if (!mayDiscard(byId("setup-dialog"))) return;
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
