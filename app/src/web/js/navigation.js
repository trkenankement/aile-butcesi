// Sayfa geçişi ve ekrandaki olayların bağlanması.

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
  // Düğmesi gizlenen sayfadan gelindiyse odak yeni sayfanın başlığına geçer.
  const inPage = Boolean(document.activeElement?.closest(".page"));
  document.querySelectorAll(".page").forEach((page) => page.classList.toggle("active", page.id === `page-${name}`));
  // Telefonda menüde görünmeyen bir sayfadayken "Diğer" seçili durur.
  byId("nav-more").classList.toggle("active", !document.querySelector(`.nav-link[data-page="${name}"]`)?.hasAttribute("data-primary"));
  byId("month-nav").hidden = !byId(`page-${name}`).hasAttribute("data-months");
  closeMoreMenu();
  if (name === "reports") { loadReport(); loadNetWorth(); }
  if (name === "settings") loadSecurityEvents();
  if (name === "plan" && transactionsLoaded && !closedGuides().includes("plan-acildi")) {
    guideMemory = [...closedGuides(), "plan-acildi"];
    shareTab(guideKey(), JSON.stringify(guideMemory));
  }
  renderGuide();
  showTitle();
  writeAddress();
  window.scrollTo({ top: 0 });
  if (inPage) byId("page-title").focus({ preventScroll: true });
}

// Rolün açmadığı sayfalar menüde ve bağlantılarda görünmez.
function applyPermissions() {
  document.querySelectorAll("[data-needs], [data-page], [data-go], [data-admin]").forEach((item) => {
    const { needs, page, go } = item.dataset;
    item.hidden = Boolean((needs && !sees(needs)) || pageHidden(page || go) || ("admin" in item.dataset && !isAdmin()));
  });
  // Genel Bakış yoksa telefonun alt çubuğunda yerini Benim Sayfam alır.
  document.querySelector('.nav-link[data-page="me"]').toggleAttribute("data-primary", !sees("budget"));
  if (document.querySelector(".nav-link.active")?.hidden) showPage("me");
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
  describeEntry();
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
byId("transaction-account").addEventListener("change", ()=>{
  if(settings.account_currency_candidate)fillTargetAccounts(byId("transaction-type").value,editingTransaction?.targetAccountId);
  toggleInstallments();
});
byId("transaction-target").addEventListener("change", syncFxForm);
["fx-target-amount","fx-transfer-rate","fx-transfer-date","fx-source-rate","fx-source-date","fx-target-rate","fx-target-date"].forEach((id)=>byId(id).addEventListener("input",syncFxForm));
byId("settings-account-currency").addEventListener("change",syncFxAccountForm);
byId("transaction-member").addEventListener("change", clearOtherMemberSource);
["transaction-category", "transaction-member", "transaction-date", "transaction-target"].forEach((id) => byId(id).addEventListener("change", describeEntry));
byId("transaction-installments").addEventListener("change", updateInstallmentHint);
byId("refund-from").addEventListener("click", () => {
  const original = editingTransaction;
  if (!original) return;
  closeDialog();
  openDialog({ type: "refund", refundOf: original.installmentGroup || original.id, categoryId: original.categoryId, memberId: original.memberId,
    accountId: original.accountId, title: inLanguage("{0} iadesi", original.title).slice(0, 80), date: currentDateValue() });
  applyRefundOriginal();
});

// Birikmiş fişleri art arda girmek için: tür, tarih ve hesap aynı kalır.
let saveAgain = false;
byId("save-again").addEventListener("click", () => {
  saveAgain = true;
  byId("transaction-form").requestSubmit();
  saveAgain = false;
});

byId("transaction-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formElement = event.currentTarget;
  if (formElement.dataset.saving || formElement.dataset.permissionBlocked || permissionRefreshPending) return;
  const form = new FormData(formElement);
  const again = saveAgain;
  // "Birikime / yatırıma ayır", kutunun hesabına yapılan aktarmadır.
  const saving = form.get("type") === "saving";
  const type = saving ? "transfer" : form.get("type");
  const amountInput = byId("transaction-amount");
  const amount = parseAmount(form.get("amount"));
  if (!(amount > 0)) {
    amountInput.setCustomValidity("Tutarı yalnız rakamla, 1.500 ya da 1.234,56 biçiminde ve sıfırdan büyük girin.");
    amountInput.reportValidity();
    return;
  }
  const amountMinor = Math.round(amount * 100);
  const description = String(form.get("description")).trim();
  const categoryOption = byId("transaction-category").selectedOptions[0];
  const categoryName = type === "transfer" ? "" : (categoryOption ? categoryOption.textContent.split(" · ")[0] : "");
  const numberOrNull = (value) => (value ? Number(value) : null);
  const body = {
    title: description || (saving ? `${byId("transaction-target").selectedOptions[0].textContent.replace(/ \(.*$/, "")} için ayrılan` : type === "transfer" ? "Hesap transferi" : categoryName || "İşlem"),
    member_id: numberOrNull(form.get("member")),
    account_id: numberOrNull(form.get("account")),
    target_account_id: type === "transfer" ? numberOrNull(form.get("target_account")) : null,
    category_id: type === "transfer" ? null : numberOrNull(byId("transaction-category").value),
    transaction_date: String(form.get("date")),
    amount_minor: amountMinor,
    transaction_type: type
  };
  const transferProblem = transferSourceProblem(type, settings.accounts.find((a) => a.id === body.account_id),
    body.member_id, body.target_account_id, amountMinor);
  if (transferProblem) { showToast(transferProblem); return; }
  if (contributionMemberId) body.contribution = true;
  try { applyFxPayload(body,amountMinor); } catch(error) { showToast(error.message); return; }
  if (type === "income") body.outside_budget = !byId("outside-field").hidden && byId("transaction-outside").checked;
  const installments = installmentCount();
  if (installments > 1 || (editingTransaction && editingTransaction.installmentGroup)) body.installments = installments;
  if (!editingId && type !== "refund" && !splitActive && installments === 1 && form.get("repeat") && form.get("repeat") !== "none") body.repeat = form.get("repeat");
  if (type === "refund") body.refund_of = numberOrNull(byId("transaction-refund-of").value);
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

  if (!editingId && matchingTransaction(body, transactions) &&
      !await confirmAction("Aynı gün için bu bilgilerle bir işlem zaten var. Yine de ikinci kez kaydedilsin mi?")) return;
  formElement.dataset.saving = "1";
  const release = holdButtons(formElement.querySelector('button[type="submit"]'), byId("save-again"));
  try {
    const editing = editingId;
    if (editing && editingTransaction) body.version = editingTransaction.version;
    const response = await fetch(editing ? `api/transactions/${editing}` : "api/transactions", {
      method: editing ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new Error(problem.error || "İşlem kaydedilemedi.");
    }
    // Eski bir kaydı düzeltmek bakılan ayı değiştirmez; sonraki kasa işlemi eski aya yazılmasın.
    if (!editing) selectedMonth = body.transaction_date.slice(0, 7) || selectedMonth;
    const accountName = settings.accounts.find((account) => account.id === body.account_id)?.name || "";
    const day = body.transaction_date === (settings.today || currentDateValue()) ? "" : `, ${formatDate(body.transaction_date)}`;
    const displayed=body.source_native_minor ? fxMoney(body.source_native_minor,fxAccount(body.account_id)?.currency||familyCurrency)
      + " ("+formatMoney(body.amount_minor/100)+")" : formatMoney(amount);
    const where = `${displayed} ${categoryName}, ${accountName}${day}`;
    const contributionAgain = contributionMemberId;
    closeDialog();
    // Yeni form yanıt beklenmeden açılır: yavaş bağlantıda sonradan açılırsa o arada yazılanlar silinirdi.
    if (again) openDialog({ type: form.get("type"), contributionMemberId: contributionAgain, date: body.transaction_date, accountId: body.account_id, memberId: body.member_id, targetAccountId: body.target_account_id });
    await refreshAfterSettingsChange();
    if (again && byId("transaction-dialog").open) describeEntry();
    if (body.repeat) showToast(`Kaydedildi; ${FREQUENCY_LABELS[body.repeat].toLocaleLowerCase("tr-TR")} tekrar edecek. Vadesi gelince ${sees("budget") ? "Genel Bakış'ta" : "İşlemler sayfasında"} onayınızı bekler.`);
    else if (body.installments > 1) showToast(`${body.installments} taksit olarak kaydedildi.`);
    else showToast(editing ? "İşlem güncellendi." : type === "refund" ? "İade kaydedildi; kategori harcamasından düşüldü." : body.splits ? `Harcama ${body.splits.length} kategoriye bölünerek kaydedildi.` : type === "income" ? `Gelir kaydedildi: ${where}.` : saving ? "Ayrılan tutar kaydedildi; bütçede o kalemde görünür." : type === "transfer" ? "Transfer kaydedildi; bütçe toplamı değişmedi." : `Harcama kaydedildi: ${where}.`);
  } catch (error) {
    console.error(error);
    showToast(`Kaydedilemedi: ${sentence(error.message)} Bilgiler formda korundu.`);
  } finally {
    delete formElement.dataset.saving;
    release();
  }
});

// Üye penceresinde gelir geçmişi; yanlış girilen bir ay kaldırılabilir (başlangıç hariç).
function renderIncomeHistory(member) {
  const box = byId("settings-income-history");
  box.replaceChildren();
  const history = member ? (settings.member_incomes || []).filter((row) => row.member_id === member.id) : [];
  box.hidden = history.length < 2;
  if (box.hidden) return;
  box.appendChild(makeElement("span", "history-title", history.length > 6 ? "Gelirin son 6 değişikliği" : "Gelir geçmişi"));
  history.slice(-6).forEach((row) => {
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
  byId("income-month").textContent = formatMonth(selectedMonth);
  const monthTransactions = transactionsForSelectedMonth().filter((transaction) => transaction.type === "income");
  const today = (settings.today || currentDateValue()).slice(0, 7);
  let shown = 0;
  members.forEach((member) => {
    const expected = expectedIncomeFor(member, selectedMonth);
    const own = monthTransactions.filter((transaction) => transaction.memberId === member.id);
    const regular = own.filter(isRegular).reduce((sum, transaction) => sum + transaction.amount, 0);
    const extra = own.filter((transaction) => !isRegular(transaction)).reduce((sum, transaction) => sum + transaction.amount, 0);
    if (!member.active && !regular && !extra && !expected) return;
    shown += 1;
    const row = makeElement("div", "income-row");
    const info = document.createElement("div");
    const name = makeElement("strong", "", member.name);
    info.appendChild(name);
    const parts = [`Beklenen ${formatMoney(expected)}`];
    if (extra) parts.push(`düzenli ${formatMoney(regular)}`, `ek gelir ${formatMoney(extra)}`);
    info.appendChild(makeElement("small", "", parts.join(", ")));
    let tag;
    if (!expected && !regular) tag = ["Gelir yok", "status-tag muted-tag"];
    else if (!regular) tag = selectedMonth > today ? ["Bekleniyor", "status-tag muted-tag"] : ["Girilmedi", "status-tag"];
    else if (Math.abs(regular - expected) < 0.005) tag = ["Tam", "status-tag ok-tag"];
    else tag = [regular > expected ? `${formatMoney(regular - expected)} fazla` : `${formatMoney(expected - regular)} eksik`, regular > expected ? "status-tag ok-tag" : "status-tag"];
    const amount = makeElement("strong", "amount-in", formatMoney(regular + extra));
    name.appendChild(makeElement("span", tag[1], tag[0]));
    row.append(info, amount);
    body.appendChild(row);
  });
  byId("income-empty").hidden = shown > 0;
}
