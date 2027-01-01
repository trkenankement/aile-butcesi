// Bütün sayfalarda ortak davranış: bildirim, çift gönderim, yarım kalan form, adres çubuğu.

// ---- Bildirim ----
let toastTimer = 0;
let refreshFailed = false; // Kayıt yapıldı ama ekran tazelenemedi: bildirim bunu da söyler.

const sentence = (text) => (/[.!?…]$/.test(text.trim()) ? text.trim() : `${text.trim()}.`);

// Açık pencerenin arkasında kalmasın diye bildirim o pencerenin içine alınır.
function showToast(message, action) {
  const toast = byId("toast");
  const open = [...document.querySelectorAll("dialog[open]")].pop();
  (open || document.body).appendChild(toast);
  toast.textContent = refreshFailed ? `${sentence(message)} Ekran yenilenemedi; sayfayı yenileyin.` : message;
  refreshFailed = false;
  if (action) {
    const button = makeElement("button", "btn btn-sm toast-action", action.label);
    button.type = "button";
    button.addEventListener("click", action.run);
    toast.appendChild(button);
  }
  toast.classList.add("show");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove("show"), Math.max(action ? 12000 : 3000, toast.textContent.length * 70));
}
document.getElementById("toast").addEventListener("click", (event) => event.currentTarget.classList.remove("show"));

// Penceredeki hata yazısı formun sonundadır; telefonda düğme şeridinin altında kalıp düğme çalışmıyor sandırmasın.
function showProblem(id, message) {
  const box = byId(id);
  box.textContent = message;
  box.hidden = !message;
  if (message) box.scrollIntoView({ block: "center" });
}

// İstek sürerken düğme kapatılır; dönen işlev açar. Kapanan düğme odağı düşürür: klavyeyle kullanan, hatadan sonra
// pencerenin başına dönmesin diye odak geri verilir.
function holdButtons(...buttons) {
  const focused = buttons.find((button) => button === document.activeElement);
  buttons.forEach((button) => { button.disabled = true; });
  return () => {
    buttons.forEach((button) => { button.disabled = false; });
    if (focused && document.activeElement === document.body) focused.focus();
  };
}

// ---- Panoya kopyalama ----
// Ev ağında http ile açılınca tarayıcı panoya izin vermez; o zaman metin seçilip eski yolla kopyalanır.
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement("textarea");
    box.value = text;
    box.className = "visually-hidden";
    const focused = document.activeElement;
    ([...document.querySelectorAll("dialog[open]")].pop() || document.body).appendChild(box);
    box.select();
    const copied = document.execCommand("copy");
    box.remove();
    focused?.focus();
    return copied;
  }
}

// ---- Çift gönderim ----
// Kaydet'e art arda basılınca, ilk istek sürerken ikinci gönderim yapılmaz.
let submittingForm = null;
document.addEventListener("submit", (event) => {
  if (event.target.dataset.sending) {
    event.preventDefault();
    event.stopImmediatePropagation();
    return;
  }
  submittingForm = event.target;
  window.setTimeout(() => { submittingForm = null; });
}, true);

// fetch çağrılırken (session.js) sorulur; istek bitince dönen işlev çağrılır.
function markSending() {
  const form = submittingForm;
  if (!form) return () => {};
  form.dataset.sending = "1";
  return () => { delete form.dataset.sending; };
}

// ---- Yarım kalan form ----
let leavingPage = false;

function reloadPage() {
  leavingPage = true;
  location.reload();
}

// An application question is a real modal, not a browser-native confirm. Only
// one pending question can approve an operation; simultaneous requests fail closed.
const confirmationDialog = document.getElementById("confirm-dialog");
let confirmationPending = false;
function confirmAction(question) {
  if (confirmationPending || confirmationDialog.open) return Promise.resolve(false);
  confirmationPending = true;
  const previous = document.activeElement;
  byId("confirm-question").textContent = translateQuestion(question);
  confirmationDialog.returnValue = "";
  return new Promise((resolve) => {
    confirmationDialog.addEventListener("close", () => {
      const accepted = confirmationDialog.returnValue === "confirm";
      confirmationPending = false;
      byId("confirm-question").textContent = "";
      if (previous?.isConnected) previous.focus({ preventScroll: true });
      resolve(accepted);
    }, { once: true });
    confirmationDialog.showModal();
    byId("confirm-cancel").focus();
  });
}
document.getElementById("confirm-cancel").addEventListener("click", () => confirmationDialog.close("cancel"));
document.getElementById("confirm-accept").addEventListener("click", () => confirmationDialog.close("confirm"));
confirmationDialog.addEventListener("cancel", (event) => {
  event.preventDefault();
  confirmationDialog.close("cancel");
});
// The native modal blocks the underlying page, but Tab can still reach browser chrome.
// Keep both keyboard directions inside the two explicit decision buttons.
confirmationDialog.addEventListener("keydown", (event) => {
  if (event.key !== "Tab" || !confirmationDialog.open) return;
  const first = byId("confirm-cancel");
  const last = byId("confirm-accept");
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});

const dialogDirty = (dialog) => Boolean(dialog?.open && dialog.dataset.dirty);
const mayDiscard = async (dialog) => !dialogDirty(dialog) || await confirmAction("Yazdıklarınız kaydedilmedi. Silinsin mi?");

document.addEventListener("input", (event) => {
  // Yıl seçici yalnızca gelir görünümünü değiştirir; gerçek düzenlemeler kirli kalır.
  if (event.target.id === "income-year") return;
  // Language selection alone is not an edit to the dialog's data.
  if (event.target.closest(".lang-select")) return;
  const dialog = event.target.closest("dialog");
  if (dialog && dialog !== confirmationDialog) dialog.dataset.dirty = "1";
}, true);
document.addEventListener("close", (event) => {
  if (event.target === confirmationDialog) return;
  delete event.target.dataset.dirty;
  lostRequest = null;
}, true);
document.addEventListener("cancel", async (event) => {
  const dialog = event.target;
  if (dialog.tagName !== "DIALOG" || dialog === confirmationDialog || !dialogDirty(dialog)) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  if (!await mayDiscard(dialog) || !dialog.open) return;
  delete dialog.dataset.dirty;
  // Replay the dialog's own cancel handler, including any cleanup it performs.
  if (dialog.dispatchEvent(new Event("cancel", { cancelable: true })) && dialog.open) dialog.close();
}, true);
// Tarayıcı, arada tıklama ya da yazma yoksa Escape'te "cancel" olayına söz hakkı vermeden pencereyi, soru penceresiyle
// birlikte altındaki formu da kapatır. Kapanmaması ya da önce sorması gereken pencerede tuş bu yüzden burada tutulur.
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || event.isComposing) return;
  if (confirmationDialog.open) {
    event.preventDefault();
    if (!event.repeat) confirmationDialog.close("cancel");
    return;
  }
  const open = [...document.querySelectorAll("dialog[open]")];
  const dialog = open.find((item) => item.id === "idle-screen") || event.target.closest?.("dialog") || open.at(-1);
  if (!dialog || (dialog.id !== "idle-screen" && !dialogDirty(dialog))) return;
  event.preventDefault();
  if (!event.repeat) dialog.dispatchEvent(new Event("cancel", { cancelable: true }));
}, true);
document.addEventListener("click", async (event) => {
  const button = event.target.closest?.('dialog .btn-close, dialog [id$="cancel"], #cancel-dialog');
  const dialog = button?.closest("dialog");
  if (!button || dialog === confirmationDialog || !dialogDirty(dialog)) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  if (!await mayDiscard(dialog) || !dialog.open) return;
  delete dialog.dataset.dirty;
  // Reuse the original button's action so the form resets exactly as before.
  button.click();
}, true);
window.addEventListener("beforeunload", (event) => {
  if (!leavingPage && [...document.querySelectorAll("dialog[open]")].some(dialogDirty)) event.preventDefault();
});

// ---- Ay kutusu ----
// Bazı tarayıcılarda ay seçici yoktur, düz yazı kutusu çıkar: "Kasım 2026", "11/2026" ve "2026-11" anlaşılır.
function parseMonth(text) {
  const raw = String(text).trim();
  const iso = raw.match(/^(\d{4})-(\d{1,2})$/);
  const typed = raw.match(/^(\d{1,2})[/.\-\s](\d{4})$/);
  const named = raw.match(/^(\p{L}{3,})\.?\s+(\d{4})$/u);
  const [year, month] = iso ? [iso[1], Number(iso[2])] : typed ? [typed[2], Number(typed[1])]
    : named ? [named[2], monthNames[named[1].toLocaleLowerCase("tr-TR").slice(0, 3)]] : [];
  return month >= 1 && month <= 12 ? `${year}-${String(month).padStart(2, "0")}` : "";
}
function writeMonth(input, month) {
  input.value = input.type === "month" || !month ? month : formatMonth(month);
}

// ---- Adres çubuğu ----
// Sayfa ve ay adreste durur: yenileyince aynı yer açılır, geri tuşu önceki sayfaya döner.
const PAGE_SLUGS = { overview: "genel-bakis", me: "benim-sayfam", transactions: "islemler", cards: "kartlar", calendar: "odeme-takvimi", kasa: "aile-kasasi",
  investments: "yatirimlar", goals: "hedefler", plan: "yillik-plan", scenarios: "senaryolar", reports: "raporlar",
  members: "aile-ve-hesaplar", settings: "ayarlar" };
let addressPage = null; // İlk sayfa açılana kadar boş: açılıştaki adres ezilmez.

const activePage = () => document.querySelector(".page.active").id.replace("page-", "");

function readAddress() {
  const [, slug, month] = location.hash.match(/^#([a-z-]+)(?:\/(\d{4}-(?:0[1-9]|1[0-2])))?$/) || [];
  return { page: Object.keys(PAGE_SLUGS).find((name) => PAGE_SLUGS[name] === slug), month };
}

function writeAddress() {
  if (!addressPage) return;
  const page = activePage();
  // İçinde bulunulan ay adrese yazılmaz; açık kalan sekme sonraki ay yenilenince yeni ayı gösterir.
  const past = byId(`page-${page}`).hasAttribute("data-months") && selectedMonth !== currentDateValue().slice(0, 7);
  const hash = `#${PAGE_SLUGS[page]}${past ? `/${selectedMonth}` : ""}`;
  if (page !== addressPage) history.pushState(null, "", hash);
  else if (hash !== location.hash) history.replaceState(null, "", hash);
  addressPage = page;
}

function openAddress() {
  const { page, month } = readAddress();
  if (month) selectedMonth = month;
  else if (addressPage && page && byId(`page-${page}`).hasAttribute("data-months")) selectedMonth = currentDateValue().slice(0, 7);
  if (page && !pageHidden(page) && !document.querySelector(`.nav-link[data-page="${page}"]`).hidden) {
    addressPage = page;
    showPage(page);
  }
  addressPage = activePage();
}

window.addEventListener("popstate", async () => {
  if (!addressPage) return;
  const open = [...document.querySelectorAll("dialog[open]")].pop();
  if (!open) {
    openAddress();
    renderSummary();
    return;
  }
  // Pencere açıkken geri tuşu sayfayı değil pencereyi kapatır.
  addressPage = null;
  if (await mayDiscard(open)) open.close();
  addressPage = readAddress().page || "overview";
  writeAddress();
});

// Yeniden çizilen satırdaki düğme silinince odak kaybolmaz, aynı sıradaki düğmeye geçer.
function keepFocus(draw) {
  const page = document.querySelector(".page.active");
  const buttons = () => [...page.querySelectorAll("button, a[href], input, select, summary")];
  const focused = document.activeElement;
  const index = buttons().indexOf(focused);
  draw();
  if (index < 0 || focused.isConnected) return;
  const next = buttons();
  (next[Math.min(index, next.length - 1)] || byId("page-title")).focus({ preventScroll: true });
}

document.getElementById("skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  byId("page-title").focus();
});
