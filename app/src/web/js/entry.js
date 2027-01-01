// İşlem ekleme ve düzeltme penceresi.

// Yalnızca görülebilen, tek seferlik ve aynı gün girilmiş işlemleri karşılaştır.
function matchingTransaction(body, rows) {
  if (body.splits || body.repeat || body.installments > 1) return false;
  const title = (value) => String(value).trim().replace(/\s+/g, " ").toLocaleLowerCase("tr-TR");
  const description = title(body.title);
  const refund = body.transaction_type === "refund";
  return rows.some((row) => !row.private && !row.splitGroup && !row.installmentGroup && !row.recurringId &&
    row.date === body.transaction_date && row.memberId === body.member_id && row.accountId === body.account_id &&
    (row.targetAccountId ?? null) === body.target_account_id && (row.categoryId ?? null) === body.category_id &&
    (row.refundOf ?? null) === (body.refund_of ?? null) && Boolean(row.outsideBudget) === Boolean(body.outside_budget) &&
    row.type === (refund ? "expense" : body.transaction_type) &&
    Math.round(row.amount * 100) === (refund ? -body.amount_minor : body.amount_minor) && title(row.title) === description);
}

let contributionMemberId = null;

function resetForm() {
  contributionMemberId = null;
  const formElement = byId("transaction-form");
  formElement.reset();
  delete formElement.dataset.permissionBlocked;
  editingId = null;
  populateFormOptions();
  byId("transaction-date").value = currentDateValue();
  byId("dialog-title").textContent = "İşlem ekle";
  byId("transaction-amount").setCustomValidity("");
  byId("repeat-field").hidden = false;
  byId("refund-from").hidden = true;
  editingTransaction = null;
  byId("transaction-type").querySelector('option[value="saving"]').hidden = !savingBoxes().length;
  [...byId("transaction-type").options].forEach((option) => { option.disabled = false; });
  setSplitMode(false);
  byId("refund-of-field").hidden = true;
  byId("split-toggle").hidden = false;
}

// ---- Oturum düşerse yazılanlar ----
// Giriş ekranı sayfayı yeniden açar; yarım kalan işlem yalnız bu sekmede tutulur ve aynı kişi girince geri gelir.
const DRAFT_FIELDS = ["amount", "date", "category", "member", "account", "target", "refund-of", "installments", "repeat", "description"];
const regularChosen = () => regularIncome.has(Number(byId("transaction-category").value));

function keepDraft() {
  if (!dialogDirty(byId("transaction-dialog"))) return;
  tabStore.setItem("draft", JSON.stringify({ viewer: viewerId(), records: session.records, id: editingId, type: byId("transaction-type").value, contributionMemberId,
    fields: DRAFT_FIELDS.map((name) => byId(`transaction-${name}`).value), parts: splitActive ? splitParts() : null, outside: byId("transaction-outside").checked,
    fx: settings.account_currency_candidate ? FX_FIELD_IDS.map((id)=>byId(id).value) : null }));
}

function restoreDraft() {
  const raw = tabStore.getItem("draft");
  tabStore.removeItem("draft");
  const replaced = tabStore.getItem("new-records");
  tabStore.removeItem("new-records");
  let draft;
  try { draft = JSON.parse(raw); } catch { /* bozuk taslak açılmaz */ }
  // Kayıtlar bu arada değiştiyse taslaktaki hesap ve kategori numaraları başka kayıtlarındır.
  if (replaced || (draft?.records && draft.records !== session.records)) {
    showToast("Kayıtlar geri yüklendi ya da demo verisi açılıp silindi; sayfa yenilendi. Kaydetmediğiniz bilgiler aktarılmadı.");
    return;
  }
  if (!draft || draft.viewer !== viewerId() || !Array.isArray(draft.fields) ||
      draft.fields.length !== DRAFT_FIELDS.length || !draft.fields.every((v) => typeof v === "string") ||
      !Array.from(byId("transaction-type").options).some((option) => option.value === draft.type)) return;
  if (draft.parts && (!Array.isArray(draft.parts) || !draft.parts.every((p) => p && typeof p === "object"))) return;
  const original = draft.id ? transactions.find((t) => t.id === draft.id) : null;
  if (draft.id && !original) return;
  openDialog(original || { type: draft.type, contributionMemberId: draft.contributionMemberId,
    memberId: draft.contributionMemberId });
  if (draft.parts) setSplitMode(true, draft.parts.map((part) => ({ ...part, amount: part.amount || 0 })));
  DRAFT_FIELDS.forEach((name, index) => { byId(`transaction-${name}`).value = draft.fields[index]; });
  byId("transaction-outside").checked = Boolean(draft.outside);
  if(settings.account_currency_candidate&&Array.isArray(draft.fx)&&draft.fx.length===FX_FIELD_IDS.length&&draft.fx.every(v=>typeof v==="string"))
    FX_FIELD_IDS.forEach((id,i)=>{byId(id).value=draft.fx[i]});
  toggleInstallments();
  byId("transaction-dialog").dataset.dirty = "1";
  showToast("Oturumunuz sona ermişti; yazdıklarınız duruyor.");
}

function openDialog(transaction) {
  resetForm();
  if (transaction && transaction.id) {
    editingId = transaction.id;
    byId("dialog-title").textContent = "İşlemi düzenle";
    byId("repeat-field").hidden = true;
    const formType = isRefund(transaction) ? "refund" : savingMove(transaction)?.saved ? "saving" : transaction.type;
    byId("transaction-type").value = formType;
    populateFormOptions(transaction);
    applyTypeToForm(formType, transaction.categoryId, transaction);
    const parts = transaction.splitGroup ? transactions.filter((t) => t.splitGroup === transaction.splitGroup).sort((a, b) => a.id - b.id) : [];
    const total = parts.length ? parts.reduce((sum, t) => sum + t.amount, 0) : Math.abs(transaction.amount);
    byId("transaction-amount").value = localNumber(total.toFixed(2).replace(".", ","));
    if (parts.length) setSplitMode(true, parts.map((t) => ({ categoryId: t.categoryId, amount: t.amount })));
    // Bölünmüş gider yalnız gider olarak düzenlenir; türü değiştirmek için önce tek kategoriye indirilir.
    [...byId("transaction-type").options].forEach((option) => { option.disabled = Boolean(parts.length) && option.value !== "expense"; });
    byId("refund-from").hidden = formType !== "expense";
    byId("transaction-date").value = normalizeDate(transaction.date);
    byId("transaction-member").value = String(transaction.memberId ?? "");
    byId("transaction-account").value = String(transaction.accountId ?? "");
    byId("transaction-target").value = String(transaction.targetAccountId ?? "");
    byId("transaction-description").value = transaction.title;
    byId("transaction-outside").checked = transaction.outsideBudget;
    editingTransaction = transaction;
    toggleInstallments();
    if (transaction.installmentGroup) {
      // Taksitli alışveriş bütün olarak düzenlenir: toplam tutar ve ilk taksit tarihi.
      const group = installmentsOf(transaction);
      byId("dialog-title").textContent = "Taksitli alışverişi düzenle";
      byId("transaction-amount").value = formatSigned(purchaseTotal(transaction));
      byId("transaction-date").value = group[0].date;
      [...byId("transaction-type").options].forEach((option) => { option.disabled = option.value !== "expense"; });
      setInstallments(group[0].installmentCount);
    }
  } else if (transaction) {
    // Yeni kayıt, önceden doldurulmuş (ör. kart ekstre ödemesi).
    contributionMemberId = transaction.contributionMemberId || null;
    if (contributionMemberId) {
      const member = settings.members.find((m) => m.id === contributionMemberId && m.active);
      if (!member) { showToast("Katkı üyesi bulunamadı."); resetForm(); return; }
      byId("transaction-member").replaceChildren(new Option(member.name, String(member.id)));
      [...byId("transaction-type").options].forEach((option) => { option.disabled = option.value !== "transfer"; });
    }
    byId("transaction-type").value = transaction.type;
    applyTypeToForm(transaction.type, transaction.categoryId, transaction.refundOf ? { refundOf: transaction.refundOf } : undefined);
    if (transaction.categoryId) byId("transaction-category").value = String(transaction.categoryId);
    if (transaction.amount) byId("transaction-amount").value = formatSigned(transaction.amount);
    byId("transaction-date").value = transaction.date || currentDateValue();
    if (transaction.memberId) byId("transaction-member").value = String(transaction.memberId);
    if (contributionMemberId) fillSourceAccounts(null);
    if (transaction.accountId) byId("transaction-account").value = String(transaction.accountId);
    if (transaction.targetAccountId) byId("transaction-target").value = String(transaction.targetAccountId);
    byId("transaction-description").value = transaction.title || "";
  }
  if (!editingId) toggleInstallments();
  const dialog = byId("transaction-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
  if (!editingId) byId("transaction-amount").focus();
}

function closeDialog() {
  const dialog = byId("transaction-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  resetForm();
}

// Türkçe tutar girişi: "1.234,56", "1234,56", "1234.56" ve "12,5" kabul edilir.
function parseAmount(raw) {
  let text = String(raw).trim().replace(/\s|₺|\$|€|£|TL|TRY|USD|EUR|GBP/gi, "");
  if (!text) return NaN;
  text = localNumber(text);
  // Binlik nokta yalnız doğru yerdeyse silinir: "1.23,45" hatalı yazımdır, sessizce 123,45 olmaz.
  if (/^([1-9]\d{0,2}(\.\d{3})+|\d+),\d+$/.test(text)) text = text.replace(/\./g, "").replace(",", ".");
  else if (/^[1-9]\d{0,2}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(text)) return NaN;
  return Number(text);
}

// Seçenek listesi: etkin kayıtlar, düzenlenen işlemin bağlı olduğu pasif kayıt da eklenir.
function optionsFor(rows, keepId, label, also = () => false) {
  return rows.filter((row) => row.active || row.id === keepId || also(row)).map((row) => new Option(label(row), String(row.id)));
}

// Hesaplar türlerine göre gruplanır.
function addAccountOptions(select, keepId, allowed = () => true, also = () => false, includeForeign = false) {
  Object.entries(ACCOUNT_KIND_LABELS).forEach(([kind, label]) => {
    const rows = settings.accounts.filter((account) => account.kind === kind &&
      (includeForeign || !fxForeignAccount(account)) && (allowed(account.id) || account.id === keepId));
    const options = optionsFor(rows, keepId, (account) => account.name + (fxForeignAccount(account) ? " ("+account.currency+")" : ""), also);
    if (!options.length) return;
    const group = document.createElement("optgroup");
    group.label = label;
    group.append(...options);
    select.appendChild(group);
  });
  // Paylaşmayan üyelerin hesapları: adı ve türü bilinmez ama onlara para gönderilebilir.
  const hidden = settings.accounts.filter((account) => account.name_hidden && (allowed(account.id) || account.id === keepId));
  if (!hidden.length) return;
  const others = document.createElement("optgroup");
  others.label = "Diğer üyeler";
  others.append(...optionsFor(hidden, keepId, (account) => account.name));
  if (others.children.length) select.appendChild(others);
}

function applyTypeToForm(type, selectedCategoryId, transaction) {
  const categorySelect = byId("transaction-category");
  // Kategori hazır seçili gelmez; unutulan seçim sessizce ilk kategoriye yazılırdı.
  categorySelect.replaceChildren(new Option("Seçin", ""));
  const keep = transaction ? transaction.categoryId : null;
  if (type !== "expense") setSplitMode(false);
  byId("split-toggle").hidden = type !== "expense" || splitActive;
  byId("refund-of-field").hidden = type !== "refund";
  if (type === "refund") fillRefundOptions(transaction ? transaction.refundOf : null, transaction ? transaction.id : null);
  byId("repeat-field").hidden = Boolean(editingId) || type === "refund" || splitActive;
  if (type === "expense" || type === "refund") {
    addExpenseCategories(categorySelect, keep);
  } else if (type === "income") {
    optionsFor(settings.categories.filter((c) => c.behavior === "income"), keep, (c) => c.name)
      .forEach((option) => categorySelect.add(option));
  } else {
    categorySelect.replaceChildren(new Option(type === "saving" ? "Hedef hesabın kategorisi" : "Transfer (bütçeyi etkilemez)", ""));
  }
  if (selectedCategoryId && [...categorySelect.options].some((option) => option.value === String(selectedCategoryId))) {
    categorySelect.value = String(selectedCategoryId);
  }
  const transfer = type === "transfer" || type === "saving";
  categorySelect.disabled = transfer;
  byId("category-field").hidden = transfer || splitActive;
  byId("category-label-text").textContent = type === "income" ? "Gelir türü" : "Kategori";
  const target = byId("transaction-target");
  byId("target-field").hidden = !transfer;
  target.required = transfer;
  fillTargetAccounts(type, transaction ? transaction.targetAccountId : null);
  byId("target-label-text").textContent = type === "saving" ? "Hangi birikime" : "Hedef hesap";
  byId("account-label-text").textContent = type === "income" ? "Gelirin girdiği hesap" : transfer ? "Kaynak hesap"
    : type === "refund" ? "Paranın döndüğü hesap" : "Ödeme hesabı";
}

// --- Bölünmüş işlem ve iade ---
let splitActive = false;

// Harcama kategorileri grup başlıklarıyla listelenir.
function addExpenseCategories(select, keepId) {
  const groups = new Map();
  settings.categories.filter((c) => SPENDING_BEHAVIORS.has(c.behavior) && (c.active || c.id === keepId)).forEach((category) => {
    if (!groups.has(category.group_name)) groups.set(category.group_name, []);
    groups.get(category.group_name).push(category);
  });
  groups.forEach((items, name) => {
    const group = document.createElement("optgroup");
    group.label = name;
    items.forEach((category) => group.appendChild(new Option(category.name, String(category.id))));
    select.appendChild(group);
  });
}

function addSplitRow(categoryId, amount) {
  const index = byId("split-rows").children.length + 1;
  const row = makeElement("div", "split-row");
  const select = document.createElement("select");
  select.className = "split-category";
  select.setAttribute("aria-label", `${index}. parça kategorisi`);
  addExpenseCategories(select, categoryId);
  if (categoryId) select.value = String(categoryId);
  else select.selectedIndex = -1;
  const input = document.createElement("input");
  input.className = "split-amount";
  input.inputMode = "decimal";
  input.autocomplete = "off";
  input.placeholder = "Tutar";
  input.setAttribute("aria-label", `${index}. parça tutarı`);
  if (amount) input.value = formatSigned(amount);
  input.addEventListener("input", updateSplitRemaining);
  const remove = makeElement("button", "row-action danger split-remove");
  remove.appendChild(icon("x"));
  remove.type = "button";
  remove.setAttribute("aria-label", `${index}. parçayı kaldır`);
  remove.addEventListener("click", () => {
    row.remove();
    const rest = byId("split-rows").children;
    if (rest.length < 2) {
      // Tek parça kalınca bölme kapanır; kalan parçanın kategorisi işlemin kategorisi olur.
      const last = rest[0] && rest[0].querySelector("select").value;
      setSplitMode(false);
      if (last) byId("transaction-category").value = last;
      return;
    }
    updateSplitRemaining();
  });
  row.append(select, input, remove);
  byId("split-rows").appendChild(row);
}

function splitParts() {
  return [...byId("split-rows").children].map((row) => ({
    categoryId: row.querySelector("select").value ? Number(row.querySelector("select").value) : null,
    amount: parseAmount(row.querySelector("input").value)
  }));
}

function updateSplitRemaining() {
  [...byId("split-rows").children].forEach((row, index) => {
    row.querySelector("select").setAttribute("aria-label", `${index + 1}. parça kategorisi`);
    row.querySelector("input").setAttribute("aria-label", `${index + 1}. parça tutarı`);
    row.querySelector("button").setAttribute("aria-label", `${index + 1}. parçayı kaldır`);
  });
  const total = parseAmount(byId("transaction-amount").value);
  const used = splitParts().reduce((sum, part) => sum + (Number.isNaN(part.amount) ? 0 : part.amount), 0);
  const left = Math.round(((Number.isNaN(total) ? 0 : total) - used) * 100) / 100;
  const label = byId("split-remaining");
  label.textContent = left === 0 ? "Tamamı dağıtıldı" : left > 0 ? `Dağıtılmayan: ${formatMoney(left)}` : `Fazla: ${formatMoney(-left)}`;
  label.className = left === 0 ? "amount-in" : "over-text";
}

const installmentCount = () => (byId("installment-field").hidden ? 1 : Number(byId("transaction-installments").value) || 1);

// Birikim kutusu olan etkin hesaplar ("Birikime / yatırıma ayır" bunlara aktarır).
const savingBoxes = () => settings.accounts.filter((a) => a.active && a.saving_category_id && !a.is_kasa && a.kind !== "kredi_karti");

function fillTargetAccounts(type, keepId) {
  const select = byId("transaction-target");
  const chosen = select.value;
  if (type === "saving") {
    select.replaceChildren(...savingBoxes().map((account) => {
      const category = categories.find((c) => c.id === account.saving_category_id);
      return new Option(`${inLanguage(category ? category.name : "Birikim")} (${account.name})`, String(account.id));
    }));
  } else {
    select.replaceChildren(new Option("Hedef hesap seçin", ""));
    // Kullanımdan kalkan kartın borcu ödenebilir.
    if (type === "transfer") {
      const source=fxAccount(byId("transaction-account").value);
      addAccountOptions(select, keepId,
        contributionMemberId ? (id) => settings.accounts.some((a)=>a.id===id&&a.is_kasa&&a.active&&!fxForeignAccount(a))
          : (id)=>fxPairAllowed(source,fxAccount(id)), owesOnCard, !contributionMemberId);
    }
  }
  if ([...select.options].some((option) => option.value === chosen)) select.value = chosen;
}

// Harcamanın aileye mi kişiye mi ait olduğunu kategori belirler; formda yalnız ne anlama geldiği yazar.
function describeEntry() {
  const type = byId("transaction-type").value;
  byId("transaction-type-help").textContent = TRANSACTION_TYPE_HELP[type] || "";
  const account = settings.accounts.find((a) => a.id === Number(byId("transaction-account").value));
  const category = categories.find((c) => c.id === Number(byId("transaction-category").value));
  const oneOff = type === "income" && Boolean(byId("transaction-category").value) && !regularChosen();
  byId("outside-field").hidden = !oneOff;
  let note = "";
  if ((type === "expense" || type === "refund") && !splitActive && category) {
    const member = members.find((m) => m.id === Number(byId("transaction-member").value));
    const limit = member && !category.is_family
      ? personalLimits(member, byId("transaction-date").value.slice(0, 7) || selectedMonth).find((row) => row.category.id === category.id) : null;
    if (account && account.is_kasa) note = "Kasadan ödendiği için aile harcamasıdır; kimsenin kişisel sınırından düşmez.";
    else if (category.is_family) note = "Aile harcamasıdır: ortak bütçeden düşer, bütçeyi görenler bu satırı görür.";
    else if (member) note = `Kişisel harcamadır: ${member.name} için ayrılan sınırdan düşer.${limit ? ` ${limit.left < 0 ? `Sınır ${formatMoney(-limit.left)} aşılmış.` : `${limit.yearly ? "Birikmiş paydan" : "Bu ay"} ${formatMoney(limit.left)} kaldı.`}` : ""}`;
  }
  // Paylaşmayan üyenin adına yazılan kişisel harcamayı yazan kişi sonradan göremez.
  const owner = settings.members.find((m) => m.id === Number(byId("transaction-member").value));
  if (note.startsWith("Kişisel") && owner && owner.id !== viewerId() && !seesAll() && !owner.sharing) {
    note += ` ${owner.name} kayıtlarını paylaşmıyor; kaydettikten sonra bu satırı göremez ve düzeltemezsiniz.`;
  }
  byId("family-note").textContent = note;
  const transferProblem = transferSourceProblem(type, account, Number(byId("transaction-member").value),
    Number(byId("transaction-target").value), toMinor(byId("transaction-amount").value));
  byId("pay-note").textContent = transferProblem || payingFromSavings(type, account);
  syncFxForm();
  const day = byId("transaction-date").value;
  byId("date-note").textContent = [beforeOpeningNote(account, day), editingId ? "" : farDateNote(day)].filter(Boolean).join(" ");
}

function transferSourceProblem(type, source, memberId, targetId, amount) {
  if (!["transfer", "saving"].includes(type)) return "";
  const target = settings.accounts.find((a) => a.id === targetId);
  if (contributionMemberId && (!source || source.owner_member_id !== contributionMemberId || !target?.is_kasa))
    return "Kasaya katkı için seçilen üyenin kendi hesabını ve aile kasasını seçin.";
  if (!source || !target) return "";
  const contribution = target.is_kasa && !source.is_kasa && !source.saving_category_id;
  if (contribution && source.kind === "kredi_karti") return "Kredi kartından kasaya katkı yapılamaz.";
  if ((contribution || target.kind === "kredi_karti") && source.owner_member_id && source.owner_member_id !== memberId)
    return "Seçilen üye kaynak hesabın sahibi değil.";
  if (contribution && source.owner_member_id && !source.track_balance)
    return "Kaynak hesabın bakiyesi izlenmiyor; önce bakiyeyi tanımlayın.";
  if (contribution && source.track_balance) {
    const day = byId("transaction-date").value;
    if (source.opening_date && day < source.opening_date) return "Aktarım tarihi kaynak hesabın bakiye izleme tarihinden önce.";
    if (day === settings.today && !editingId && amount > source.balance_minor) return "Kaynak hesabın bakiyesi bu aktarım için yetersiz.";
  }
  return "";
}

// Hesabın açılışından eski kayıt bütçeye girer ama bakiyeyi değiştirmez; ilk gün eski fişler girilirken şaşırtır.
function beforeOpeningNote(account, date) {
  if (!account || !account.track_balance || !account.opening_date || !date || date >= account.opening_date) return "";
  return `Bu hesabın bakiyesi ${formatDate(account.opening_date)} tarihinden beri izleniyor; daha eski kayıt bakiyeyi değiştirmez.`;
}

// Yıl ya da ay yanlış yazılınca kayıt görünmeyen bir döneme gider; bir aydan ileri ve geçen yıllardaki tarih söylenir.
function farDateNote(date) {
  const today = settings.today || currentDateValue();
  if (!date) return "";
  if (Date.parse(date) - Date.parse(today) > 31 * 864e5) return `Dikkat: ${formatDate(date)} ileri bir tarih. Doğruysa kaydedebilirsiniz.`;
  if (date < today.slice(0, 4) && Date.parse(today) - Date.parse(date) > 31 * 864e5) return `Dikkat: ${formatDate(date)} geçmiş bir yılda. Doğruysa kaydedebilirsiniz.`;
  return date.slice(0, 7) < today.slice(0, 7) ? `Kayıt ${formatMonth(date.slice(0, 7))} ayına yazılır.` : "";
}

// Yatırım ve birikim hesabından ödeme: yalnız hesapta nakit duran para harcanabilir.
function payingFromSavings(type, account) {
  const amountMinor = Math.round(parseAmount(byId("transaction-amount").value) * 100);
  if (fxForeignAccount(account)) {
    if (type === "income") return "";
    return account.native_balance_minor < amountMinor
      ? "Kaynak hesapta yeterli yerel bakiye yok."
      : "Yerel bakiye: "+fxMoney(account.native_balance_minor,account.currency);
  }
  if (account && account.kind === "kredi_karti" && type === "expense" && !editingId
      && account.track_balance && typeof account.credit_limit_minor === "number") {
    // Kartlar sayfasındaki kalan limit: ileri aylara yazılmış taksitler de limiti doldurur.
    const available = account.card?.available_minor ?? account.credit_limit_minor + account.balance_minor;
    return amountMinor > available
      ? `Kartta kullanılabilir limit ${formatMoneySigned(available / 100)}; bu harcama limiti aşar.` : "";
  }
  if (!account || account.kind === "kredi_karti" || !["expense", "transfer", "saving"].includes(type)) return "";
  if (!["yatirim", "birikim"].includes(account.kind)) {
    // Günlük hesaplarda yalnız hesap eksiye düşecekse uyarılır.
    const short = !editingId && account.track_balance && typeof account.balance_minor === "number"
      && amountMinor > account.balance_minor;
    return short ? `Bu hesapta ${formatMoneySigned(account.balance_minor / 100)} görünüyor; kaydederseniz hesap eksiye düşer.` : "";
  }
  const parts = [];
  if (account.track_balance && typeof account.balance_minor === "number") {
    parts.push(`Bu hesapta ${formatMoneySigned(account.balance_minor / 100)} nakit var${!editingId && amountMinor > account.balance_minor ? "; tutar bundan fazla" : ""}.`);
  }
  if (portfolioData.assets.some((asset) => asset.account_id === account.id && asset.quantity_micro)) {
    parts.push("Para fonda, hissede ya da altındaysa önce Yatırımlar sayfasında satışı girin; satış tutarı bu hesaba geçer, sonra ödemeyi buradan yaparsınız.");
  }
  return parts.join(" ");
}

// Taksit yalnız kredi kartından yapılan gider için seçilir.
function toggleInstallments() {
  describeEntry();
  const account = settings.accounts.find((a) => a.id === Number(byId("transaction-account").value));
  const show = byId("transaction-type").value === "expense" && !splitActive && Boolean(account && account.kind === "kredi_karti");
  byId("installment-field").hidden = !show;
  if (!show) byId("transaction-installments").value = "1";
  updateInstallmentHint();
}

function installmentHint(amount, count) {
  if (count < 2) return "";
  if (!(amount > 0)) return "Tutar alanına alışverişin toplamını girin.";
  // ledger.py gibi, bölünmeyen kuruşları ilk taksite ekle.
  const total = Math.round(amount * 100);
  if (total < count) return "Tutar taksit sayısına bölünemeyecek kadar küçük";
  const each = Math.floor(total / count);
  const first = each + total % count;
  if (first !== each) return inLanguage("İlk taksit seçilen tarihte {0}, sonraki taksitler birer ay arayla {1}.", formatMoney(first / 100), formatMoney(each / 100));
  return `Tutar alışverişin toplamıdır. Ayda ${formatMoney(each / 100)}; ilk taksit seçilen tarihte, sonrakiler birer ay arayla.`;
}

function updateInstallmentHint() {
  const count = installmentCount();
  const type = byId("transaction-type").value;
  const amount = parseAmount(byId("transaction-amount").value);
  byId("installment-hint").textContent = installmentHint(amount, count);
  byId("split-toggle").hidden = type !== "expense" || splitActive || count > 1;
  byId("repeat-field").hidden = Boolean(editingId) || type === "refund" || splitActive || count > 1;
  syncFxForm();
}

function setInstallments(count) {
  const select = byId("transaction-installments");
  if (![...select.options].some((o) => o.value === String(count))) select.add(new Option(`${count} taksit`, String(count)));
  select.value = String(count);
  updateInstallmentHint();
}

function setSplitMode(on, parts) {
  splitActive = on;
  byId("split-section").hidden = !on;
  const transfer = ["transfer", "saving"].includes(byId("transaction-type").value);
  byId("category-field").hidden = on || transfer;
  byId("transaction-category").disabled = on || transfer;
  byId("split-toggle").hidden = on || byId("transaction-type").value !== "expense";
  byId("repeat-field").hidden = on || Boolean(editingId) || byId("transaction-type").value === "refund";
  byId("split-rows").replaceChildren();
  if (on) {
    (parts || []).forEach((part) => addSplitRow(part.categoryId, part.amount));
    updateSplitRemaining();
  }
  toggleInstallments();
}

// İadeleri her harcama için yeniden taramak yerine kuruş olarak tek geçişte topla.
function refundTotals(selfId) {
  const totals = new Map();
  for (const t of transactions) {
    if (!t.refundOf || t.id === selfId) continue;
    totals.set(t.refundOf, (totals.get(t.refundOf) || 0) - Math.round(t.amount * 100));
  }
  return totals;
}

function fillRefundOptions(selectedId, selfId) {
  const select = byId("transaction-refund-of");
  select.replaceChildren(new Option("Bağımsız iade", ""));
  const refunded = refundTotals(selfId);
  const choices = transactions
    .filter((t) => t.type === "expense" && t.amount > 0 && t.id && !t.private && controlsAccount(t.accountId) && (canManage() || t.memberId === viewerId()) && t.id !== selfId && (!t.installmentGroup || t.id === t.installmentGroup)
      && (t.id === selectedId || !refunded.has(t.id) || refunded.get(t.id) < Math.round(purchaseTotal(t) * 100)))
    .sort(compareNewestFirst);
  // Seçili harcama ne kadar eski olursa olsun listede kalır; yoksa kaydederken iadenin bağı kopardı.
  choices.filter((t, index) => index < 300 || t.id === selectedId)
    .forEach((t) => select.add(new Option(`${formatDate(t.date)}, ${t.title}, ${formatMoney(purchaseTotal(t))}`, String(t.id))));
  select.value = selectedId && [...select.options].some((o) => o.value === String(selectedId)) ? String(selectedId) : "";
}

function applyRefundOriginal() {
  const original = transactions.find((t) => t.id === Number(byId("transaction-refund-of").value));
  if (!original) return;
  if ([...byId("transaction-category").options].some((o) => o.value === String(original.categoryId))) byId("transaction-category").value = String(original.categoryId);
  if (original.memberId) byId("transaction-member").value = String(original.memberId);
  if (original.accountId && controlsAccount(original.accountId)) byId("transaction-account").value = String(original.accountId);
  describeEntry();
  if (!byId("transaction-description").value.trim()) byId("transaction-description").value = inLanguage("{0} iadesi", original.title).slice(0, 80);
  const left = Math.round(purchaseTotal(original) * 100) - (refundTotals(editingId).get(original.id) || 0);
  if (!byId("transaction-amount").value.trim() && left > 0) byId("transaction-amount").value = formatSigned(left / 100);
}

function currentDateValue() {
  const today = new Date();
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
}

async function undoDelete(token) {
  try {
    await sessionRequest("POST", "api/transactions/undo", { undo: token });
    await refreshAfterSettingsChange();
    showToast("Silinen işlem geri alındı.");
  } catch (error) {
    showToast(error.message);
  }
}

async function deleteTransaction(transaction) {
  const parts = transaction.splitGroup ? transactions.filter((t) => t.splitGroup === transaction.splitGroup).length : 1;
  const question = transaction.installmentGroup ? `“${transaction.title}” alışverişinin ${transaction.installmentCount} taksiti birlikte silinsin mi?`
    : parts > 1 ? `“${transaction.title}” bölünmüş harcamasının ${parts} parçası birlikte silinsin mi?` : `“${transaction.title}” işlemi silinsin mi?`;
  const refunds = transactions.some((t) => t.refundOf && (t.refundOf === transaction.id || t.refundOf === transaction.installmentGroup));
  if (!await confirmAction(refunds ? `${question} İadesi silinmez, bağımsız iade olarak kalır.` : question)) return;
  try {
    const response = await fetch(`api/transactions/${transaction.id}`, {
      method: "DELETE", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version: transaction.version })
    });
    if (response.status === 404) {
      transactions = transactions.filter((item) => item.id !== transaction.id);
      renderSummary();
      showToast("Kayıt zaten silinmiş; liste güncellendi.");
      return;
    }
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || "Sunucu yanıt vermedi.");
    transactions = transactions.filter((item) => item.id !== transaction.id && !(transaction.splitGroup && item.splitGroup === transaction.splitGroup)
      && !(transaction.installmentGroup && item.installmentGroup === transaction.installmentGroup));
    transactionsLoaded = true;
    const { undo } = await response.json().catch(() => ({}));
    await refreshAfterSettingsChange();
    showToast("İşlem silindi.", undo ? { label: "Geri al", run: () => undoDelete(undo) } : null);
  } catch (error) {
    console.error(error);
    showToast(`İşlem silinemedi: ${sentence(error.message)}`);
  }
}

function populateFormOptions(transaction) {
  const memberSelect = byId("transaction-member");
  memberSelect.replaceChildren();
  const members = canManage() ? settings.members : settings.members.filter((m) => m.id === viewerId());
  optionsFor(members, transaction ? transaction.memberId : null, (m) => m.name).forEach((option) => memberSelect.add(option));
  fillSourceAccounts(transaction ? transaction.accountId : null);
  if (!transaction && viewerId()) memberSelect.value = String(viewerId());
  if (!transaction) chooseUsualAccount();
  const ready = settings.members.some((m) => m.active) && settings.accounts.some((a) => a.active);
  byId("setup-hint").hidden = ready;
  const noMember = !settings.members.some((m) => m.active);
  byId("setup-hint-text").textContent = noMember ? "İşlem girmek için önce bir aile üyesi ekleyin." : "İşlem girmek için önce paranızın durduğu bir hesap ekleyin (nakit, banka ya da kart).";
  byId("setup-hint-add").textContent = noMember ? "Üye ekle" : "Hesap ekle";
  byId("setup-hint-add").hidden = noMember && !canManage();
  byId("setup-hint-add").onclick = () => { closeDialog(); openSettingsDialog(noMember ? "members" : "accounts"); };
  byId("save-again").disabled = !ready;
  byId("save-again").hidden = Boolean(transaction);
  byId("transaction-form").querySelector('button[type="submit"]').disabled = !ready;
  if (!transaction) applyTypeToForm(byId("transaction-type").value || "expense");
}

// Rol değişirken açık formdaki tutar, tarih, açıklama ve diğer girilen bilgiler sürer.
// Artık izin verilmeyen seçenek yerine sessizce başka hesap/üye seçilmez.
function refreshEntryPermissions() {
  const member = byId("transaction-member");
  const source = byId("transaction-account");
  const target = byId("transaction-target");
  const category = byId("transaction-category");
  const refund = byId("transaction-refund-of");
  const chosen = [member.value, source.value, target.value, category.value, refund.value];
  const type = byId("transaction-type").value;
  const current = editingId ? transactions.find((row) => row.id === editingId && !row.private) : null;
  const editable = !editingId || Boolean(current && canChangeRecord(current.memberId, current.accountId, current.type));
  const form = byId("transaction-form");

  const allowedMembers = canManage() ? settings.members : settings.members.filter((row) => row.id === viewerId());
  member.replaceChildren(...optionsFor(allowedMembers, editable ? current?.memberId : null, (row) => row.name));
  member.required = true;
  member.value = chosen[0];
  const keptSource = current && editable && mayRecordFrom(current.accountId, type === "saving" ? "transfer" : type) ? current.accountId : null;
  fillSourceAccounts(keptSource);
  source.value = chosen[1];
  applyTypeToForm(type, Number(chosen[3]), editable ? current : null);
  target.value = chosen[2];
  if (type === "refund") fillRefundOptions(Number(chosen[4]), editingId);
  describeEntry();
  if (splitActive) updateSplitRemaining();

  // Düzenlenen kaydın yetkisi kalkmışsa, metin yerinde kalır ama kaydetme ve iade yapılamaz.
  if (editable) delete form.dataset.permissionBlocked;
  else form.dataset.permissionBlocked = "1";
  const ready = Boolean(member.options.length && source.options.length && editable);
  byId("save-again").disabled = !ready;
  form.querySelector('button[type="submit"]').disabled = !ready;
  if (!editable) byId("refund-from").hidden = true;
}

// Yeni kayıtta kişinin en son kullandığı hesap, yoksa kendi hesabı hazır gelir.
function chooseUsualAccount() {
  const select = byId("transaction-account");
  const offered = (id) => [...select.options].some((option) => option.value === String(id));
  const last = transactions.filter((t) => t.id && t.type === "expense" && (!viewerId() || t.memberId === viewerId()) && offered(t.accountId))
    .reduce((latest, t) => (!latest || t.id > latest.id ? t : latest), null);
  const own = settings.accounts.find((account) => viewerId() && account.owner_member_id === viewerId() && offered(account.id));
  const choice = last ? last.accountId : own?.id;
  if (choice) select.value = String(choice);
}

// Üye değişince önceki kişinin hesabı ya da kartı seçili kalmaz; kasa ve ortak hesap herkes için geçerlidir.
function clearOtherMemberSource() {
  const select = byId("transaction-account");
  const account = settings.accounts.find((row) => row.id === Number(select.value));
  const member = Number(byId("transaction-member").value);
  if (contributionMemberId || byId("transaction-type").value === "refund" || !account?.owner_member_id || account.is_kasa || account.owner_member_id === member) return;
  if (![...select.options].some((option) => !option.value)) select.prepend(new Option("Hesap seçin", ""));
  select.value = "";
  toggleInstallments();
}

// Kaynak hesaplar işlem türüne göre değişir; seçili hesap listede kaldıkça korunur.
function fillSourceAccounts(keepId) {
  const select = byId("transaction-account");
  const chosen = select.value;
  const type = byId("transaction-type").value || "expense";
  const boxes = new Set(type === "saving" ? savingBoxes().map((account) => account.id) : []);
  select.replaceChildren();
  const eligible = (id) => {
    const a = settings.accounts.find((row) => row.id === id);
    return (!contributionMemberId || (a?.owner_member_id === contributionMemberId && !a.is_kasa && a.kind !== "kredi_karti"))
      && (!fxForeignAccount(a) || (!contributionMemberId && a.fx_transfer_eligible===true && ["transfer","income","expense"].includes(type))) && !boxes.has(id) && mayRecordFrom(id, type === "saving" ? "transfer" : type);
  };
  if (contributionMemberId) select.add(new Option("Üyenin kaynak hesabını seçin", ""));
  addAccountOptions(select, contributionMemberId ? null : keepId, eligible, undefined, !contributionMemberId);
  if ([...select.options].some((option) => option.value === chosen)) select.value = chosen;
}
