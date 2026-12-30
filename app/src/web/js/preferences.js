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

function renderSettingsPage() {
  const household = settings.household;
  byId("demo-banner").hidden = !settings.demo;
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
    input.addEventListener("change", () => {
      const hidden = household.hidden_pages.filter((page) => page !== name);
      if (!input.checked) hidden.push(name);
      saveSetting({ hidden_pages: hidden }, input.checked ? `${label} menüde görünüyor.` : `${label} menüden kaldırıldı; kayıtlar duruyor.`);
    });
    box.appendChild(input);
    item.append(text, box);
    return item;
  }));
  byId("session-minutes").value = String(household.session_minutes);
  byId("settings-currency").value = household.currency;
  byId("settings-auto-fx").closest("li").hidden = settings.market_enabled === false;
  byId("settings-offline").hidden = settings.market_enabled !== false;
  byId("settings-auto-fx").checked = household.auto_fx;
  renderEncryption();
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
  byId("backup-problem").replaceChildren(...[backupNotice()].filter(Boolean));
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
  if (!window.confirm(question)) return;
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
  if (!window.confirm(`Para birimi ${CURRENCY_NAMES[code]} olsun mu?\n\nKayıtlardaki tutarlar çevrilmez; aynı sayılar yeni birimle gösterilir. Girilmiş döviz kurları silinir ve yeniden alınır.`)) {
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
["pointerdown", "keydown"].forEach((type) => document.addEventListener(type, () => {
  if (Date.now() - lastUse > 5000) shareTab("son-kullanim", String(Date.now()));
  lastUse = Date.now();
}, { passive: true }));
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
let lastRefresh = Date.now();
document.addEventListener("visibilitychange", async () => {
  if (document.hidden || !transactionsLoaded || document.querySelector("dialog[open]")) return;
  const before = (settings.today || currentDateValue()).slice(0, 7);
  if (before === currentDateValue().slice(0, 7) && Date.now() - lastRefresh < 5 * 60000) return;
  lastRefresh = Date.now();
  await refreshAfterSettingsChange();
  const now = (settings.today || currentDateValue()).slice(0, 7);
  if (selectedMonth === before && now !== before) selectMonth(now);
});
window.setInterval(() => {
  const signedIn = session.member_id !== null && session.member_id !== undefined;
  if (signedIn && settings.household && Date.now() - lastUse > settings.household.session_minutes * 60000) leaveSession();
  // Uzun süre form dolduran sunucuya istek göndermez; oturumu yazarken düşmesin.
  else if (signedIn && Date.now() - lastUse < 30000 && document.querySelector("dialog[open]")) fetch("api/session").catch(() => {});
}, 30000);
