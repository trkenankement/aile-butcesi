// Giriş, paylaşım tercihi ve "kim nereye harcadı" tablosu.
// app.js'ten önce yüklenir; oradaki yardımcıları (byId, makeElement...) yalnız işlevleri çağrıldığında kullanır.
// Oturum süresi dolmuşsa hangi istek olursa olsun giriş ekranı açılır.
const plainFetch = window.fetch.bind(window);
window.fetch = async (...request) => {
  const done = markSending();
  const sent = withRequestKey(request);
  // Sayfa hangi kayıtlarla açıldıysa yalnız onlara yazar: başka sekmede demo açılır ya da yedek geri yüklenirse
  // aynı numaralar başka kayıtların olur. Sunucu uyuşmayan isteği geri çevirir.
  if (session.records) request[1] = { ...request[1], headers: { ...request[1]?.headers, "X-Records": session.records } };
  let response;
  try {
    response = await plainFetch(...request);
    if (sent && response.status < 500) lostRequest = null;
  } catch {
    throw new Error("Sunucuya ulaşılamıyor; uygulamanın açık olduğunu denetleyin.");
  } finally {
    done();
  }
  if (response.status === 401 && (await response.clone().json().catch(() => ({}))).login) {
    keepDraft();
    reloadPage();
  }
  if (response.status === 409 && (await response.clone().json().catch(() => ({}))).records) openNewRecords();
  return response;
};

// Geri yükleme ya da demo bu sekmenin kayıtlarını değiştirdi: yazılanlar yeni kayıtlara aktarılmaz.
function openNewRecords() {
  tabStore.setItem("new-records", "1");
  reloadPage();
}

// Yanıtı gelmeyen kayıt yazılmış olabilir. Aynı form değişmeden yeniden gönderilince aynı anahtar gider; sunucu ikinci
// kez yazmaz. Pencere kapanınca unutulur (forms.js): sonradan girilen aynı tutar yeni bir kayıttır.
let lostRequest = null;
function withRequestKey(request) {
  const [url, options] = request;
  if (options?.method !== "POST" || typeof options.body !== "string") return false;
  if (lostRequest?.url !== url || lostRequest.body !== options.body) {
    const key = [...crypto.getRandomValues(new Uint8Array(16))].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    lostRequest = { url, body: options.body, key };
  }
  request[1] = { ...options, headers: { ...options.headers, "X-Request-Key": lostRequest.key } };
  return true;
}

let session = { locked: false, member_id: null, members: [], family: "" };

const viewerId = () => session.member_id;
// Eski kurulumlardan kalan, aileden bağımsız yönetici hesabının oturum kimliği 0'dır.
const isAdminAccount = () => viewerId() === 0;
const isAdmin = () => !viewerId() || Boolean(settings.is_admin);
// Bütün kayıtları gören: "Yönetici" rolündeki üye, ayrı yönetici hesabı ya da girişsiz kullanım.
const seesAll = () => !viewerId() || Boolean(settings.sees_all);
const isAdminMember = (member) => Boolean((settings.roles || []).find((role) => role.id === member?.role_id)?.is_admin);
// Aile ayarlarını (kategoriler, ortak hesaplar, senaryolar) değiştirme yetkisi.
const canManage = () => settings.can_manage !== false;
// Rolün açtığı alan: "budget", "kasa" ya da "investments". Veriyi asıl sunucu süzer; bu yalnız arayüz içindir.
const sees = (area) => settings.permissions?.[area] !== false;
// Sahibi olmayan kayıt ailenindir; sahibi olanı yalnız sahibi (ve yöneticiler) değiştirir.
const controlsOwner = (owner) => seesAll() || !owner || owner === viewerId();
// Tanımı (hesap, hedef, varlık) düzenlemek: aileye ait olan için yetki gerekir.
const editsOwner = (owner) => (owner ? controlsOwner(owner) : canManage());
// Kendi girişi olan üyenin kartı ve hesabı yalnız kendisinindir (sunucu da aynısını uygular).
const hasOwnLogin = (owner) => Boolean(owner) && owner !== viewerId()
  && (settings.members || []).some((m) => m.id === owner && m.active && m.has_pin);
const editsAccount = (account) => !hasOwnLogin(account.owner_member_id) && editsOwner(account.owner_member_id);
function controlsAccount(id) {
  const account = settings.accounts.find((item) => item.id === id);
  return !account || Boolean(account.is_kasa) || controlsOwner(account.owner_member_id);
}
const ownsAccount = (id) => settings.accounts.find((item) => item.id === id)?.owner_member_id === viewerId();
// Yetkisi olmayan üye yalnız kendi adına yazılı kaydı değiştirir: kendi hesabındakileri ve ortak hesaptan yaptığı harcamaları
// (sunucu da aynısını uygular). `type` verilmeyen kayıtlar (tekrar kuralları) yalnız kendi hesabından değişir.
const canChangeRecord = (memberId, accountId, type) => controlsAccount(accountId)
  && (canManage() || (memberId === viewerId() && (ownsAccount(accountId) || (type === "expense" && isSharedSpending(accountId)))));
// Sahipsiz ya da kasa olan, birikim kutusu olmayan hesap: aile adına harcama buradan yazılabilir.
const isSharedSpending = (id) => {
  const account = settings.accounts.find((item) => item.id === id);
  return Boolean(account) && (!account.owner_member_id || account.is_kasa) && !account.saving_category_id;
};
// Yeni kayıtta seçilebilecek hesap: yetkisiz üye ortak hesaba yalnız harcama yazar, oradan para aktaramaz.
const mayRecordFrom = (accountId, type) => controlsAccount(accountId)
  && (canManage() || ownsAccount(accountId) || ((type === "expense" || type === "refund") && isSharedSpending(accountId)));
const assetOwner = (asset) => asset.owner_member_id || settings.accounts.find((a) => a.id === asset.account_id)?.owner_member_id || null;

async function sessionRequest(method, path, body) {
  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(result.error || "İşlem yapılamadı."), { recovery: Boolean(result.recovery), secondFactor: Boolean(result.second_factor) });
  return result;
}

// Aynı tarayıcının öteki sekmelerine haber verir; saklama kapalıysa sekmeler yalnız kendini izler.
function shareTab(name, value) {
  try {
    localStorage.setItem(`aile-butcesi-${name}`, value);
  } catch { /* gizli pencere */ }
}

async function enter(body) {
  const entered = await sessionRequest("POST", "api/session", body);
  shareTab("giren", String(entered.member_id));
  reloadPage();
}

function expireSession() {
  byId("idle-retry").hidden = byId("idle-error").hidden = true;
  if (!byId("idle-screen").open) {
    document.body.classList.add("idle-locked");
    byId("idle-screen").showModal();
  }
  return leaveSession();
}

async function leaveSession() {
  const expired = byId("idle-screen").open;
  if (!expired && !await confirmDiscardScenario()) return;
  keepDraft(); // süre dolunca çıkılırken yarım kalan işlem aynı kişiye geri gelir
  try {
    await sessionRequest("DELETE", "api/session");
  } catch (problem) {
    if (expired) {
      byId("idle-retry").hidden = byId("idle-error").hidden = false;
      byId("idle-retry").focus();
    } else showToast(problem.message);
    return;
  }
  shareTab("giren", "");  // açık öbür sekmeler de giriş ekranına döner
  reloadPage();
}

const PIN_RULE = /^[0-9]{4,8}$/;

// Giriş ekranı: kimin kullandığı, PIN ya da şifre, ilk kurulum ve katılma isteği.
function showLogin(mode) {
  const el = (id) => document.getElementById(id);
  const screen = el("login");
  const list = el("login-members");
  const error = el("login-error");
  const panels = ["login-members", "login-unlock", "login-form", "login-otp-form", "login-setpin", "login-join-form", "login-admin-form", "login-done"];
  let chosen = null;
  let waiting = null;
  const fail = (problem) => {
    error.textContent = problem.message;
    error.hidden = false;
  };
  const show = (panel, title, intro = "") => {
    panels.forEach((id) => { el(id).hidden = id !== panel; });
    el("login-join").hidden = !(panel === "login-members" && session.has_admin);
    el("login-title").textContent = title;
    el("login-intro").textContent = intro;
    el("login-intro").hidden = !intro;
    error.hidden = true;
    el(panel).querySelector("input, button")?.focus();
  };
  const home = () => {
    waiting = null;
    el("login-form").reset();
    el("login-otp-form").reset();
    el("login-setpin").reset();
    show("login-members", "Kim kullanıyor?",
    session.demo ? "Demo verisi açık; buradaki kişiler örnektir. Ailenizin kayıtları duruyor, bir yönetici demoyu silince geri gelir."
      : session.members.length ? "" : "Henüz aile üyesi yok. Yönetici olarak girip üyeleri ekleyin.");
  };
  // kind: "member" (PIN), "password" (yöneticiyken şifre belirlemiş üye), "admin" ya da "account" (ayrı yönetici hesabı).
  const resetHelp = "uygulamanın kurulu olduğu yerden sıfırlayın: Windows'ta \"Yönetici şifresini sıfırla\" kısayolu, Home Assistant'ta eklentinin Yapılandırma sekmesi, Docker'da kurulum belgesindeki komut. Kayıtlarınız silinmez.";
  const askSecret = (title, kind) => {
    const field = el("login-pin");
    const password = kind !== "member";
    field.value = "";
    field.maxLength = password ? 64 : 8;
    field.inputMode = password ? "text" : "numeric";
    el("login-secret-label").textContent = password ? "Şifre" : "PIN";
    el("login-forgot").textContent = {
      member: "PIN'inizi unuttuysanız yönetici sıfırlayabilir.",
      password: "Şifrenizi unuttuysanız yönetici sıfırlayabilir.",
      admin: inLanguage("Şifreyi unuttuysanız diğer yönetici yenisini verebilir. Tek yönetici sizseniz") + " " + inLanguage(resetHelp),
      account: inLanguage("Şifreyi unuttuysanız") + " " + inLanguage(resetHelp)
    }[kind];
    show("login-form", title);
  };
  const choose = (member) => {
    chosen = member;
    const word = member.admin ? "şifre" : "PIN";
    if (member.has_pin) {
      askSecret(`${member.name}, ${member.password ? "şifrenizi" : "PIN'inizi"} girin`,
        member.admin ? "admin" : member.password ? "password" : "member");
    } else if (session.has_admin || member.needs_code) {
      el("login-setpin").reset();
      el("setpin-label").textContent = member.admin ? "Yeni şifre (en az 6 karakter)" : "Yeni PIN (4-8 rakam)";
      el("setpin-again-label").textContent = member.admin ? "Şifre tekrar" : "PIN tekrar";
      ["setpin-new", "setpin-again"].forEach((id) => {
        el(id).maxLength = member.admin ? 64 : 8;
        el(id).inputMode = member.admin ? "text" : "numeric";
      });
      el("setpin-code-field").hidden = !member.needs_code;
      el("setpin-code").required = Boolean(member.needs_code);
      el("setpin-code").value = JSON.parse(tabStore.getItem("reset-codes") || "{}")[member.name] || "";
      show("login-setpin", `${member.name}, ${word} belirleyin`, member.needs_code
        ? `${member.admin || !session.has_admin ? "Size verilen (şifre sıfırlandıysa sıfırlama adımında yazan)" : "İlk girişiniz. Yöneticiden aldığınız"} 6 haneli kodu yazın; bundan sonra belirlediğiniz ${word} ile girersiniz.`
        : `İlk girişiniz. Bundan sonra bu ${word} ile gireceksiniz.`);
    } else {
      enter({ member_id: member.id }).catch(fail);
    }
  };
  const personButton = (name, note, className, onClick) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `btn login-member${className}`;
    const avatar = document.createElement("span");
    avatar.className = "side-avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = (Array.from(name.trim())[0] || "·").toLocaleUpperCase("tr-TR");
    const label = document.createElement("span");
    label.textContent = name;
    if (note) {
      const small = document.createElement("small");
      small.textContent = note;
      label.append(small);
    }
    button.append(avatar, label);
    button.addEventListener("click", onClick);
    return button;
  };

  el("login-family").textContent = session.family;
  el("login-hint").textContent = session.hint || "";
  el("login-hint").hidden = !session.hint;
  list.replaceChildren(...session.members.map((member) =>
    personButton(member.name, member.admin ? "Yönetici" : "", "", () => choose(member))));
  if (session.admin) {
    list.append(personButton(session.admin.name, "Ayrı yönetici hesabı", " login-admin", () => {
      chosen = null;
      askSecret("Yönetici girişi", "account");
    }));
  }
  screen.querySelectorAll(".login-back").forEach((button) => button.addEventListener("click", home));
  el("login-join").addEventListener("click", () => {
    el("login-join-form").reset();
    show("login-join-form", "Yeni kullanıcı", "Yönetici onaylayınca aileye eklenirsiniz.");
  });
  // Şifresi doğru çıkan üye iki adımlı giriş kullanıyorsa sunucu kodu ister; aynı istek kodla yeniden gönderilir.
  const askCode = (body) => {
    waiting = body;
    el("login-form").reset();
    el("login-setpin").reset();
    el("login-otp").value = "";
    el("login-otp").inputMode = "numeric";
    el("login-otp-label").textContent = "Doğrulama kodu";
    el("login-otp-backup").hidden = false;
    el("login-otp-help").textContent = "Kodu telefonunuzdaki doğrulama uygulaması gösterir. Telefonunuz ve yedek kodlarınız yoksa "
      + (chosen?.admin && session.members.filter((member) => member.admin).length < 2 ? resetHelp : "yönetici iki adımlı girişinizi kaldırabilir.");
    show("login-otp-form", `${chosen.name}, doğrulama kodunu yazın`);
  };
  const enterOrAsk = (body) => enter(body).catch((problem) => {
    if (!problem.secondFactor) throw problem;
    askCode(body);
  });
  el("login-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const secret = el("login-pin").value;
    enterOrAsk(chosen ? { member_id: chosen.id, pin: secret } : { member_id: 0, password: secret }).catch((problem) => {
      fail(problem);
      el("login-pin").select();
    });
  });
  el("login-otp-backup").addEventListener("click", () => {
    error.hidden = true;
    el("login-otp").value = "";
    el("login-otp").inputMode = "text";
    el("login-otp-label").textContent = "Yedek kod";
    el("login-otp-backup").hidden = true;
    el("login-otp").focus();
  });
  el("login-otp-form").addEventListener("submit", (event) => {
    event.preventDefault();
    error.hidden = true;
    enter({ ...waiting, otp: el("login-otp").value }).catch((problem) => {
      fail(problem);
      el("login-otp").select();
    });
  });
  // İki kez yazılan PIN ya da şifre kontrol edilir.
  const checked = (value, again, rule, message) => {
    if (!rule(value)) throw new Error(message);
    if (value !== again) throw new Error("İki alan aynı değil.");
    return value;
  };
  const submitting = (id, action) => el(id).addEventListener("submit", async (event) => {
    event.preventDefault();
    error.hidden = true;
    try {
      await action();
    } catch (problem) {
      fail(problem);
    }
  });
  const pinMessage = "PIN 4-8 rakam olmalıdır.";
  const passwordMessage = "Şifre en az 6 karakter olmalıdır.";
  const passwordRule = (v) => v.length >= 6;
  submitting("login-setpin", () => enterOrAsk({
    member_id: chosen.id,
    code: el("setpin-code").value.trim(),
    new_pin: checked(el("setpin-new").value, el("setpin-again").value,
      chosen.admin ? passwordRule : (v) => PIN_RULE.test(v), chosen.admin ? passwordMessage : pinMessage)
  }));
  submitting("login-unlock", async () => {
    let result;
    try {
      result = await sessionRequest("POST", "api/unlock", { secret: el("unlock-secret").value, reset_admin: el("unlock-reset").checked });
    } catch (problem) {
      if (!problem.recovery) throw problem;
      reloadPage();  // kayıt dosyası bozuk: sunucu yedeğe dönme sayfasını gösterir
      return;
    }
    if (result.member_id === null) tabStore.setItem("unlocked", "1");
    if (result.codes) tabStore.setItem("reset-codes", JSON.stringify(result.codes));
    reloadPage();
  });
  submitting("login-join-form", async () => {
    const pin = checked(el("join-pin").value, el("join-again").value, (v) => PIN_RULE.test(v), pinMessage);
    await sessionRequest("POST", "api/join", { name: el("join-name").value.trim(), pin });
    show("login-done", "İstek gönderildi");
  });
  submitting("login-admin-form", async () => {
    const password = checked(el("admin-password").value, el("admin-again").value, passwordRule, passwordMessage);
    await sessionRequest("POST", "api/admin", { name: el("admin-name").value.trim(), password });
    reloadPage();
  });

  document.querySelector(".app-shell").inert = true;
  screen.hidden = false;
  if (mode === "sealed") {
    show("login-unlock", "Kayıtlar kilitli", "Kayıtlarınız şifreli. Uygulama yeniden başladığı için bir yöneticinin kilidi açması gerekiyor; bir kez açılınca herkes girebilir.");
  } else if (mode === "setup") {
    // PIN kullanan eski kurulumda yönetici, giriş yapmış olan üyenin kendisidir.
    const me = session.members.find((member) => member.id === session.member_id);
    el("admin-names").replaceChildren(...session.members.map((member) => new Option(member.name)));
    el("admin-name").value = me ? me.name : "";
    el("admin-name").readOnly = Boolean(me);
    show("login-admin-form", "Yönetici hesabını oluşturun",
      "Kurulum bir kez yapılır. Ailenin yöneticisi siz olursunuz: kullanıcıları yönetir ve bütün kayıtları görürsünüz. Eşinizi ya da başka bir üyeyi sonra ikinci yönetici yapabilirsiniz.");
  } else {
    home();
    // Giriş ekranı açıkken aynı sekmede açılan giriş bağlantısı yalnız adresi değiştirir; sayfa kendiliğinden yenilenmez.
    window.addEventListener("hashchange", () => { if (location.hash.startsWith("#giris/")) location.reload(); });
    // Yöneticinin verdiği QR ya da bağlantı kişiyi ve kodu taşır; kod adreste ve geçmişte bırakılmaz.
    const [, id, code] = location.hash.match(/^#giris\/(\d+)\/(\d{6})$/) || [];
    if (id) history.replaceState(null, "", location.pathname + location.search);
    const invited = session.members.find((member) => member.id === Number(id) && !member.has_pin);
    if (invited) {
      choose(invited);
      el("setpin-code").value = code;
      el("setpin-new").focus();
    } else if (id) {
      fail(new Error("Bu giriş bağlantısı kullanılmış ya da geçersiz. Adınızı seçip girin; giremezseniz yöneticiden yeni kod isteyin."));
    }
  }
}

// Yönetici yoksa önce kurulur; varsa uygulama kimin kullandığını bilmeden açılmaz.
async function startSession() {
  session = await sessionRequest("GET", "api/session");
  const signedIn = session.member_id !== null && session.member_id !== undefined;
  if (session.sealed) showLogin("sealed");
  else if (!session.has_admin && session.can_create_admin) showLogin("setup");
  else if (!signedIn && (session.has_admin || session.members.length)) showLogin("choose");
  else return;
  await new Promise(() => {}); // Girişten sonra sayfa yeniden yüklenir.
}

// ---- Paylaşım ve güvenlik (Benim Sayfam) ----
let shareDirty = false;

function renderSharing(member) {
  const card = byId("me-sharing");
  card.hidden = !member || !viewerId() || member.id !== viewerId();
  if (card.hidden) return;
  if (!shareDirty) byId("sharing").checked = Boolean(member.sharing);
  renderSecondFactor(member);
  const admin = isAdminMember(member);
  // Yöneticilikten ayrılan üye, yenisini belirleyene kadar şifresiyle girer.
  const password = Boolean(member.has_password);
  byId("pin-status").textContent = !member.has_pin ? "PIN'iniz yok; adınıza tıklayan herkes sizin sayfanızı açabilir."
    : admin ? "Yöneticisiniz; şifreyle giriyorsunuz." : password ? "Şifreyle giriyorsunuz; isterseniz PIN belirleyin." : "PIN'iniz var.";
  byId("pin-current-label").textContent = password ? "Şimdiki şifre" : "Şimdiki PIN";
  byId("pin-new-label").textContent = admin ? "Yeni şifre (en az 6 karakter)" : "Yeni PIN (4-8 rakam)";
  byId("pin-current").maxLength = password ? 64 : 8;
  byId("pin-new").maxLength = admin ? 64 : 8;
  byId("pin-current").inputMode = password ? "text" : "numeric";
  byId("pin-new").inputMode = admin ? "text" : "numeric";
  byId("pin-note").textContent = admin ? "Banka şifrenizi kullanmayın."
    : "Banka ya da kart PIN'inizi kullanmayın. Biri PIN belirleyince uygulama herkesten giriş ister.";
  byId("pin-current-field").hidden = !member.has_pin;
  byId("pin-remove").hidden = !member.has_pin || Boolean(settings.has_admin);
  byId("pin-save").textContent = !member.has_pin || (password && !admin) ? "PIN belirle" : admin ? "Şifreyi değiştir" : "PIN'i değiştir";
  const admins = [...settings.members.filter((m) => m.active && isAdminMember(m)).map((m) => m.name), settings.admin?.name].filter(Boolean);
  byId("share-admin-note").hidden = !admins.length;
  byId("share-admin-note").textContent = admin
    ? "Yönetici olduğunuz için bütün kayıtları görürsünüz. Buradaki seçim, yönetici olmayanların sizin kayıtlarınızı görüp görmeyeceğini belirler."
    : `${admins.length > 1 ? "Yöneticiler" : "Yönetici"} (${admins.join(", ")}) paylaşım seçiminizden bağımsız olarak bütün kayıtları görür.`;

  // Yöneticisi olan kurulumda PIN, Aile ve Hesaplar sayfasından sıfırlanır.
  const others = !settings.has_admin && isAdmin() && member.has_pin ? settings.members.filter((m) => m.active && m.id !== viewerId() && m.has_pin) : [];
  byId("pin-admin").replaceChildren(...others.map((other) => actionButton(`${other.name} PIN'ini unuttu, kaldır`, `${other.name} için PIN'i kaldır`, async () => {
    if (!await confirmAction(`${other.name} adlı üyenin PIN'i kaldırılsın mı?`)) return;
    try {
      await sessionRequest("DELETE", `api/members/${other.id}/pin`);
      await refreshAfterSettingsChange();
      showToast(`${other.name} adlı üyenin PIN'i kaldırıldı.`);
    } catch (error) {
      showToast(error.message);
    }
  })));
}

async function saveMe(body, message) {
  try {
    await sessionRequest("PUT", "api/me", body);
    shareDirty = false;
    byId("pin-form").reset();
    await refreshAfterSettingsChange();
    showToast(message);
  } catch (error) {
    // Kaydedilemeyen anahtar eski durumuna döner.
    shareDirty = false;
    renderMe();
    showToast(`Kaydedilemedi: ${error.message}`);
  }
}

// PIN kullanılıyorsa verinin tamamını indirmek için yöneticide de PIN olmalı; sunucu da aynı kuralı uygular.
function blockUnprotectedDownload(event) {
  if (!event.target.closest('a[href^="api/"]')) return;
  const me = settings.members.find((m) => m.id === viewerId());
  if (me && !me.has_pin && settings.members.some((m) => m.active && m.has_pin)) {
    event.preventDefault();
    showToast("Bunun için yönetici olarak önce kendi PIN'inizi belirleyin (Benim Sayfam).");
  }
}

function wireSession() {
  byId("data-panel").addEventListener("click", blockUnprotectedDownload);
  byId("switch-user").addEventListener("click", leaveSession);
  byId("logout").addEventListener("click", leaveSession);
  // Anahtar çevrilince hemen kaydedilir; ayrı bir Kaydet düğmesi yoktur.
  byId("sharing").addEventListener("change", (event) => {
    shareDirty = true;
    saveMe({ sharing: event.target.checked }, event.target.checked ? "Artık kayıtlarınızı paylaşıyorsunuz." : "Artık kayıtlarınızı paylaşmıyorsunuz.");
  });
  byId("pin-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const pin = byId("pin-new").value;
    const admin = isAdminMember(settings.members.find((m) => m.id === viewerId()));
    if (admin ? pin.length < 6 : !PIN_RULE.test(pin)) {
      showToast(admin ? "Şifre en az 6 karakter olmalıdır." : "PIN 4-8 rakam olmalıdır.");
      return;
    }
    saveMe({ pin, current_pin: byId("pin-current").value }, admin ? "Şifre kaydedildi." : "PIN kaydedildi.");
  });
  byId("pin-remove").addEventListener("click", () => saveMe({ pin: null, current_pin: byId("pin-current").value }, "PIN kaldırıldı."));
}

// ---- Genel Bakış: kim nereye harcadı ----
// "Aile" sütunu aile harcamalarını, üye sütunları kişisel harcamaları gösterir.
function renderWhoSpent() {
  const monthly = transactionsForSelectedMonth().filter((t) => t.type === "expense" || t.type === "income");
  const people = settings.members.filter((m) => m.active || monthly.some((t) => t.memberId === m.id));
  const table = byId("who-spent");
  byId("who-card").hidden = !people.length;
  byId("who-empty").hidden = monthly.length > 0;
  byId("who-title").textContent = `${monthWord(selectedMonth)} ayında kim nereye harcadı`;
  if (!monthly.length) {
    table.replaceChildren();
    return;
  }
  const columns = [{ label: "Aile", test: (t) => t.type === "expense" && t.family },
    ...people.map((m) => ({ label: m.name, test: (t) => t.memberId === m.id && !(t.type === "expense" && t.family) }))];
  const amount = (value) => (Math.abs(value) < 0.005 ? "—" : `${value < 0 ? "−" : ""}${wholeMoney.format(Math.abs(value))}`);
  const line = (name, rows, className = "") => {
    const row = makeElement("tr", className);
    const head = makeElement("th", "");
    head.scope = "row";
    head.append(name);
    row.appendChild(head);
    columns.forEach((column) => row.appendChild(makeElement("td", "align-right", amount(rows.filter(column.test).reduce((sum, t) => sum + t.amount, 0)))));
    row.appendChild(makeElement("td", "align-right who-total", amount(rows.reduce((sum, t) => sum + t.amount, 0))));
    return row;
  };
  const byCategory = (type) => {
    const groups = new Map();
    monthly.filter((t) => t.type === type).forEach((t) => {
      if (!groups.has(t.categoryId)) groups.set(t.categoryId, []);
      groups.get(t.categoryId).push(t);
    });
    const total = (rows) => rows.reduce((sum, t) => sum + t.amount, 0);
    return [...groups.values()].sort((a, b) => total(b) - total(a));
  };
  const head = document.createElement("tr");
  ["Kategori", ...columns.map((c) => c.label), "Toplam"].forEach((label, index) => {
    const cell = makeElement("th", index ? "align-right" : "", label);
    cell.scope = "col";
    head.appendChild(cell);
  });
  const thead = document.createElement("thead");
  thead.appendChild(head);
  const body = document.createElement("tbody");
  byCategory("expense").forEach((rows) => {
    const link = makeElement("button", "text-action", rows[0].category);
    link.type = "button";
    link.addEventListener("click", () => showTransactions({ category: String(rows[0].categoryId) }));
    body.appendChild(line(link, rows));
  });
  const spent = monthly.filter((t) => t.type === "expense");
  if (spent.length) body.appendChild(line("Toplam gider", spent, "who-sum"));
  const earned = monthly.filter((t) => t.type === "income");
  if (earned.length) {
    byCategory("income").forEach((rows) => body.appendChild(line(rows[0].category, rows, "who-income")));
    body.appendChild(line("Toplam gelir", earned, "who-sum who-income"));
  }
  table.replaceChildren(thead, body);
}
