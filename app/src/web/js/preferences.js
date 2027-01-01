// Ayarlar sayfası (yalnız yönetici): görünen sayfalar, oturum süresi, kurlar ve demo verisi.

const OPTIONAL_PAGES = [
  ["cards", "Kartlar", "Kredi kartı ekstresi, borç ve taksitler"],
  ["calendar", "Ödeme Takvimi", "Fatura, kart ödemesi ve taksitler tek ayda"],
  ["kasa", "Aile Kasası", "Ortak para, sağlık ve yatırım birikimi"],
  ["investments", "Yatırımlar", "Fon, hisse, altın ve nakit"],
  ["goals", "Hedefler", "Aile ve kişi hedefleri"],
  ["scenarios", "Senaryolar", "Gelir düşerse ne kısılır"],
  ["reports", "Raporlar", "Yıllık gelir ve gider raporu"]
];
const pageHidden = (name) => (settings.household?.hidden_pages || []).includes(name);

byId("protection-summary").addEventListener("click", (event) => {
  const button = event.target.closest("[data-section]");
  if (!button) return;
  const section = button.dataset.section;
  const target = byId(section === "settings-auto-fx" && settings.market_enabled === false ? "settings-offline" : section);
  if (!target.matches("input, select")) target.tabIndex = -1;
  target.focus({ preventScroll: true });
  target.scrollIntoView({ block: "center" });
});

function renderSettingsPage() {
  const household = settings.household;
  byId("demo-banner").hidden = !settings.demo;
  byId("protection-summary").hidden = !household || !isAdmin() || Boolean(settings.demo);
  if (!household || !isAdmin()) return;
  byId("page-toggles").replaceChildren(...OPTIONAL_PAGES.map(([name, label, note]) => {
    const item = document.createElement("li");
    const text = makeElement("label", "toggle-text", label);
    text.htmlFor = `toggle-${name}`;
    text.appendChild(makeElement("small", "card-muted", note));
    const box = makeElement("span", "form-check form-switch");
    const input = makeElement("input", "form-check-input");
    input.type = "checkbox";
    input.id = `toggle-${name}`;
    input.setAttribute("role", "switch");
    input.checked = !pageHidden(name);
    input.addEventListener("change", async () => {
      // Başka bir sekmede kapatılmış sayfa geri açılmasın diye güncel listeden başlanır.
      const shown = input.checked;
      await loadSettings().catch(() => {});
      const hidden = settings.household.hidden_pages.filter((page) => page !== name);
      if (!shown) hidden.push(name);
      saveSetting({ hidden_pages: hidden }, shown ? `${label} menüde görünüyor.` : `${label} menüden kaldırıldı; kayıtlar duruyor.`);
    });
    box.appendChild(input);
    item.append(text, box);
    return item;
  }));
  byId("session-minutes").value = String(household.session_minutes);
  renderCurrencyChoice("settings-currency");
  byId("settings-auto-fx").closest("li").hidden = settings.market_enabled === false;
  byId("settings-offline").hidden = settings.market_enabled !== false;
  byId("settings-auto-fx").checked = household.auto_fx;
  renderEncryption();
  const encryption = settings.encryption;
  const status = byId("privacy-encryption");
  status.closest("button").hidden = !encryption;
  status.textContent = encryption?.on ? (encryption.auto_open ? "Açık, otomatik açılır" : "Açık")
    : encryption?.available ? "Kapalı" : "Kullanılamıyor";
  status.classList.toggle("caution", !encryption?.on || Boolean(encryption.auto_open));
  byId("privacy-session").textContent = byId("session-minutes").selectedOptions[0]?.textContent || "";
  byId("privacy-market").textContent = settings.market_enabled === false ? "Çevrimdışı mod"
    : household.auto_fx ? "Otomatik alım açık" : "Elle güncelleme";
  const demo = Boolean(settings.demo);
  byId("demo-open").hidden = demo;
  byId("demo-delete").hidden = !demo;
  byId("demo-note").textContent = demo
    ? "Şu anda örnek aileyi görüyorsunuz. Demo verisini silince kendi kayıtlarınız olduğu gibi geri gelir."
    : "Üç kişilik uydurma bir aileyi ayrı bir yerde açar. Kendi kayıtlarınıza dokunulmaz; demo silinince geri gelir. Demo açıkken evdeki herkes örnek aileyi görür ve herkesten yeniden giriş istenir.";
  document.querySelectorAll("#data-panel .btn, #restore-file").forEach((item) => {
    item.toggleAttribute("disabled", demo);
    item.classList.toggle("disabled", demo);
  });
  byId("data-demo-note").hidden = !demo;
  byId("backup-problem").replaceChildren(...[backupNotice(), ...recordNotices()].filter(Boolean));
  if (!isAdmin() || byId("page-settings").classList.contains("active")) loadSecurityEvents();
}

async function saveSetting(body, done) {
  try {
    await saveHousehold(body);
    showToast(done);
  } catch (error) {
    showToast(error.message);
  }
  renderSummary();
}

async function switchDemo(open) {
  const question = open
    ? "Demo verisi açılsın mı? Kendi kayıtlarınız olduğu gibi durur. Örnek üyelerin hepsine sizin şifrenizle girilir."
    : "Demo verisi silinsin mi? Demoda yaptığınız değişiklikler kaybolur, kendi kayıtlarınız geri gelir. Yeniden giriş yapmanız istenir.";
  if (!await confirmAction(question)) return;
  const release = holdButtons(...document.querySelectorAll(".demo-switch"));
  if (open) showToast("Örnek aile hazırlanıyor…");
  try {
    await sessionRequest(open ? "POST" : "DELETE", "api/demo");
    reloadPage();
  } catch (error) {
    showToast(error.message);
    release();
  }
}

byId("settings-currency").addEventListener("change", async (event) => {
  const code = event.target.value;
  if (settings.currency_change_allowed !== true) {
    renderCurrencyChoice("settings-currency");
    return;
  }
  if (!await confirmAction(`Para birimi ${CURRENCY_NAMES[code]} olsun mu?\n\nHenüz parasal kayıt yok. Girilmiş döviz kurları sıfırlanacak.`)) {
    event.target.value = familyCurrency;
    return;
  }
  try {
    await saveHousehold({ currency: code });
    reloadPage();
  } catch (error) {
    event.target.value = familyCurrency;
    showToast(error.message);
  }
});
byId("session-minutes").addEventListener("change", (event) => saveSetting({ session_minutes: Number(event.target.value) }, "Oturum süresi kaydedildi."));
byId("settings-auto-fx").addEventListener("change", (event) => saveSetting({ auto_fx: event.target.checked },
  event.target.checked ? "Kurlar ve fiyatlar her gün alınacak." : "Kurlar ve fiyatlar artık kendiliğinden alınmayacak."));
["demo-open", "setup-demo"].forEach((id) => byId(id).addEventListener("click", () => switchDemo(true)));
["demo-delete", "demo-banner-delete"].forEach((id) => byId(id).addEventListener("click", () => switchDemo(false)));

// Sayfa açık bırakılırsa ekrandaki kayıtlar da oturum süresi dolunca kapanır.
// Son kullanım bütün sekmelerde ortaktır: unutulan bir sekme, kullanılan sekmenin oturumunu kapatmaz.
let lastUse = Date.now();
let lastShared = 0;
byId("idle-screen").addEventListener("cancel", (event) => event.preventDefault());
byId("idle-retry").addEventListener("click", () => expireSession());

function checkIdleSession() {
  if (byId("idle-screen").open) return true;
  if (session.member_id == null || !settings.household) return false;
  if (Date.now() - lastUse < settings.household.session_minutes * 60000) return false;
  expireSession();
  return true;
}

// Bilgisayar uykudan döndüyse ilk tıklama süreyi yeniden başlatmasın.
["pointerdown", "keydown"].forEach((type) => document.addEventListener(type, (event) => {
  if (byId("idle-screen").open) return;
  if (checkIdleSession()) {
    event.preventDefault();
    event.stopImmediatePropagation();
    return;
  }
  lastUse = Date.now();
  if (lastUse - lastShared > 5000) {
    lastShared = lastUse;
    shareTab("son-kullanim", String(lastUse));
  }
}, true));
window.addEventListener("focus", () => {
  if (!checkIdleSession()) checkSessionAccess();
});
window.addEventListener("storage", (event) => {
  if (event.key === "aile-butcesi-son-kullanim") lastUse = Math.max(lastUse, Number(event.newValue) || 0);
  // Başka sekmede başka biri girdiyse bu sekmede öncekinin kayıtları kalmaz.
  if (event.key !== "aile-butcesi-giren" || event.newValue === String(session.member_id)) return;
  if (!event.newValue) keepDraft();  // başka sekmede çıkış yapıldı; yarım kalan işlem aynı kişiye geri gelir
  reloadPage();
});

// Tarayıcının geri tuşu sayfayı bellekten getirirse, çıkıştan önceki kayıtlar ekranda kalmasın.
window.addEventListener("pageshow", (event) => {
  if (event.persisted) reloadPage();
});

// Açık bırakılan sayfaya dönülünce kayıtlar yenilenir; ay değiştiyse ve "bu ay" açıktıysa yeni aya geçilir.
let permissionRefreshPending = false;
let accessCheck = null;

function accessChanged(next) {
  return ["is_admin", "sees_all", "can_manage"].some((key) => next[key] !== settings[key])
    || ["budget", "kasa", "investments"].some((key) => next.permissions[key] !== settings.permissions?.[key]);
}

// Oturum yoklaması pasifken oturum süresini uzatmaz. Rol değişirse açık formu sıfırlamadan izinleri ve veriyi yenile.
async function checkSessionAccess(keepAlive = false) {
  if (session.member_id == null || !settings.household) return false;
  if (accessCheck) return accessCheck;
  accessCheck = (async () => {
    try {
      const current = await sessionRequest("GET", keepAlive ? "api/session" : "api/session?auto=1");
      if (current.member_id !== session.member_id) {
        keepDraft();
        reloadPage();
        return true;
      }
      if (!current.access || (!permissionRefreshPending && !accessChanged(current.access))) return false;
      // Yeni yetkiyle veriler gelene kadar eskisi ekranda kalmasın.
      permissionRefreshPending = true;
      document.body.classList.add("access-refreshing");
      await Promise.all([loadSettings(!keepAlive), loadPortfolio(!keepAlive)]);
      await loadPersistedTransactions(!keepAlive);
      if (!transactionsLoaded || portfolioData.outdated) throw new Error("Ekran yenilenemedi");
      const reviewEntry = byId("transaction-dialog").open;
      if (reviewEntry) refreshEntryPermissions();
      permissionRefreshPending = false;
      lastRefresh = Date.now();
      document.body.classList.remove("access-refreshing");
      showToast(reviewEntry ? "Yetkileriniz değişti; izin verilen seçenekleri yeniden denetleyin. Yazdıklarınız korundu."
        : "Yetkileriniz değişti; ekran yenilendi. Açık formda yazdıklarınız korundu.");
      return true;
    } catch (error) {
      if (permissionRefreshPending) showToast("Yetkileriniz değişti; ekran yenileninceye kadar kayıt yapılamaz. Yeniden denenecek.");
      return permissionRefreshPending;
    } finally {
      accessCheck = null;
    }
  })();
  return accessCheck;
}

let lastRefresh = Date.now();
document.addEventListener("visibilitychange", async () => {
  if (document.hidden || checkIdleSession()) return;
  if (await checkSessionAccess()) return;
  if (!transactionsLoaded || document.querySelector("dialog[open]")) return;
  const before = (settings.today || currentDateValue()).slice(0, 7);
  if (before === currentDateValue().slice(0, 7) && Date.now() - lastRefresh < 5 * 60000) return;
  lastRefresh = Date.now();
  await refreshAfterSettingsChange();
  const now = (settings.today || currentDateValue()).slice(0, 7);
  if (selectedMonth === before && now !== before) selectMonth(now);
});
window.setInterval(() => {
  const signedIn = session.member_id !== null && session.member_id !== undefined;
  if (checkIdleSession()) return;
  // Uzun süre form dolduran sunucuya istek göndermez; oturumu yazarken düşmesin.
  const keepAlive = Date.now() - lastUse < 30000 && Boolean(document.querySelector("dialog[open]"));
  if (signedIn && (!document.hidden || keepAlive)) checkSessionAccess(keepAlive);
}, 30000);
