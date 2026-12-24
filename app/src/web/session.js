// Giriş, paylaşım tercihi ve "kim nereye harcadı" tablosu.
// app.js'ten önce yüklenir; oradaki yardımcıları (byId, makeElement...) yalnız işlevleri çağrıldığında kullanır.
let session = { locked: false, member_id: null, members: [], family: "" };

const viewerId = () => session.member_id;
// Aileden bağımsız yönetici hesabının oturum kimliği 0'dır.
const isAdminAccount = () => viewerId() === 0;
const isAdmin = () => !viewerId() || Boolean(settings.is_admin);
// Aile ayarlarını (kategoriler, ortak hesaplar, senaryolar) değiştirme yetkisi.
const canManage = () => settings.can_manage !== false;
// Sahibi olmayan kayıt ailenindir; sahibi olanı yalnız sahibi (ve yönetici hesabı) değiştirir.
const controlsOwner = (owner) => !viewerId() || !owner || owner === viewerId();
// Tanımı (hesap, hedef, varlık) düzenlemek: aileye ait olan için yetki gerekir.
const editsOwner = (owner) => (owner ? controlsOwner(owner) : canManage());
function controlsAccount(id) {
  const account = settings.accounts.find((item) => item.id === id);
  return !account || Boolean(account.is_kasa) || controlsOwner(account.owner_member_id);
}
const ownsAccount = (id) => settings.accounts.find((item) => item.id === id)?.owner_member_id === viewerId();
// Yetkisi olmayan üye var olan kaydı yalnız kendi adına ve kendi hesabındansa değiştirir (sunucu da aynısını uygular).
const canChangeRecord = (memberId, accountId) => controlsAccount(accountId) && (canManage() || (memberId === viewerId() && ownsAccount(accountId)));
// Sahipsiz ya da kasa olan, birikim kutusu olmayan hesap: aile adına harcama buradan yazılabilir.
const isSharedSpending = (id) => {
  const account = settings.accounts.find((item) => item.id === id);
  return Boolean(account) && !account.owner_member_id && !account.saving_category_id;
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
  if (!response.ok) throw new Error(result.error || "İşlem yapılamadı.");
  return result;
}

async function enter(body) {
  await sessionRequest("POST", "/api/session", body);
  location.reload();
}

async function leaveSession() {
  await sessionRequest("DELETE", "/api/session");
  location.reload();
}

const PIN_RULE = /^[0-9]{4,8}$/;

// Giriş ekranı: kimin kullandığı, PIN ya da şifre, ilk kurulum ve katılma isteği.
function showLogin(mode) {
  const el = (id) => document.getElementById(id);
  const screen = el("login");
  const list = el("login-members");
  const error = el("login-error");
  const panels = ["login-members", "login-form", "login-setpin", "login-join-form", "login-admin-form", "login-done"];
  let chosen = null;
  const fail = (problem) => {
    error.textContent = problem.message;
    error.hidden = false;
  };
  const show = (panel, title, intro = "") => {
    panels.forEach((id) => { el(id).hidden = id !== panel; });
    el("login-join").hidden = !(panel === "login-members" && session.admin);
    el("login-title").textContent = title;
    el("login-intro").textContent = intro;
    el("login-intro").hidden = !intro;
    error.hidden = true;
    el(panel).querySelector("input, button")?.focus();
  };
  const home = () => show("login-members", "Kim kullanıyor?",
    session.members.length ? "" : "Henüz aile üyesi yok. Yönetici olarak girip üyeleri ekleyin.");
  const askSecret = (title, admin) => {
    const field = el("login-pin");
    field.value = "";
    field.maxLength = admin ? 64 : 8;
    field.inputMode = admin ? "text" : "numeric";
    el("login-secret-label").textContent = admin ? "Şifre" : "PIN";
    el("login-forgot").textContent = admin ? "Şifreyi unuttuysanız README'deki sıfırlama komutunu kullanın."
      : "PIN'inizi unuttuysanız yönetici sıfırlayabilir.";
    show("login-form", title);
  };
  const choose = (member) => {
    chosen = member;
    if (member.has_pin) {
      askSecret(`${member.name}, PIN'inizi girin`, false);
    } else if (session.admin) {
      el("login-setpin").reset();
      show("login-setpin", `${member.name}, PIN belirleyin`, "İlk girişiniz. Bundan sonra bu PIN ile gireceksiniz.");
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
  list.replaceChildren(...session.members.map((member) => personButton(member.name, "", "", () => choose(member))));
  if (session.admin) {
    list.append(personButton(session.admin.name, "Yönetici hesabı, her şeyi görür", " login-admin", () => {
      chosen = null;
      askSecret("Yönetici girişi", true);
    }));
  }
  screen.querySelectorAll(".login-back").forEach((button) => button.addEventListener("click", home));
  el("login-join").addEventListener("click", () => {
    el("login-join-form").reset();
    show("login-join-form", "Yeni kullanıcı", "Yönetici onaylayınca aileye eklenirsiniz.");
  });
  el("login-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const secret = el("login-pin").value;
    enter(chosen ? { member_id: chosen.id, pin: secret } : { member_id: 0, password: secret }).catch((problem) => {
      fail(problem);
      el("login-pin").select();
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
  submitting("login-setpin", () => enter({
    member_id: chosen.id,
    new_pin: checked(el("setpin-new").value, el("setpin-again").value, (v) => PIN_RULE.test(v), pinMessage)
  }));
  submitting("login-join-form", async () => {
    const pin = checked(el("join-pin").value, el("join-again").value, (v) => PIN_RULE.test(v), pinMessage);
    await sessionRequest("POST", "/api/join", { name: el("join-name").value.trim(), pin });
    show("login-done", "İstek gönderildi");
  });
  submitting("login-admin-form", async () => {
    const password = checked(el("admin-password").value, el("admin-again").value, (v) => v.length >= 6, "Şifre en az 6 karakter olmalıdır.");
    await sessionRequest("POST", "/api/admin", { name: el("admin-name").value.trim(), password });
    location.reload();
  });

  document.querySelector(".app-shell").inert = true;
  screen.hidden = false;
  if (mode === "setup") {
    show("login-admin-form", "Yönetici hesabını oluşturun",
      "Kurulum bir kez yapılır. Yönetici aileyi, hesapları ve kullanıcıları yönetir ve bütün kayıtları görür. Sonra kendiniz için de bir aile üyesi ekleyin.");
  } else {
    home();
  }
}

// Yönetici hesabı yoksa önce kurulur; varsa uygulama kimin kullandığını bilmeden açılmaz.
async function startSession() {
  session = await sessionRequest("GET", "/api/session");
  const signedIn = session.member_id !== null && session.member_id !== undefined;
  if (!session.admin && session.can_create_admin) showLogin("setup");
  else if (!signedIn && (session.admin || session.members.length)) showLogin("choose");
  else return;
  await new Promise(() => {}); // Girişten sonra sayfa yeniden yüklenir.
}

// ---- Paylaşım ve güvenlik (Benim Sayfam) ----
let shareDirty = false;

function renderSharing(member) {
  const card = byId("me-sharing");
  card.hidden = !member || !viewerId() || member.id !== viewerId();
  if (card.hidden) return;
  if (!shareDirty) {
    const radio = document.querySelector(`#share-form input[name="share_details"][value="${member.share_details}"]`);
    if (radio) radio.checked = true;
    byId("share-wealth").checked = Boolean(member.share_wealth);
    const chosen = new Set(member.share_categories || []);
    byId("share-categories").replaceChildren(...settings.categories
      .filter((category) => isSpending(category) && (category.active || chosen.has(category.id)))
      .map((category) => {
        const label = makeElement("label", "checkbox-label");
        const box = document.createElement("input");
        box.type = "checkbox";
        box.value = String(category.id);
        box.checked = chosen.has(category.id);
        label.append(box, makeElement("span", "", category.name));
        return label;
      }));
    byId("share-categories").hidden = member.share_details !== "categories";
  }
  byId("pin-status").textContent = member.has_pin ? "PIN'iniz var." : "PIN'iniz yok; adınıza tıklayan herkes sizin sayfanızı açabilir.";
  byId("pin-current-field").hidden = !member.has_pin;
  byId("pin-remove").hidden = !member.has_pin || Boolean(settings.admin);
  byId("share-admin-note").hidden = !settings.admin;
  byId("pin-save").textContent = member.has_pin ? "PIN'i değiştir" : "PIN belirle";

  // Yönetici hesabı olan kurulumda PIN, Aile ve Hesaplar sayfasından sıfırlanır.
  const others = !settings.admin && isAdmin() && member.has_pin ? settings.members.filter((m) => m.active && m.id !== viewerId() && m.has_pin) : [];
  byId("pin-admin").replaceChildren(...others.map((other) => actionButton(`${other.name} PIN'ini unuttu, kaldır`, `${other.name} için PIN'i kaldır`, async () => {
    if (!window.confirm(`${other.name} adlı üyenin PIN'i kaldırılsın mı?`)) return;
    try {
      await sessionRequest("DELETE", `/api/members/${other.id}/pin`);
      await refreshAfterSettingsChange();
      showToast(`${other.name} adlı üyenin PIN'i kaldırıldı.`);
    } catch (error) {
      showToast(error.message);
    }
  })));
}

async function saveMe(body, message) {
  try {
    await sessionRequest("PUT", "/api/me", body);
    shareDirty = false;
    byId("pin-form").reset();
    await refreshAfterSettingsChange();
    showToast(message);
  } catch (error) {
    showToast(`Kaydedilemedi: ${error.message}`);
  }
}

// PIN kullanılıyorsa verinin tamamını indirmek için yöneticide de PIN olmalı; sunucu da aynı kuralı uygular.
function blockUnprotectedDownload(event) {
  if (!event.target.closest('a[href^="/api/"]')) return;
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
  byId("share-form").addEventListener("input", () => {
    shareDirty = true;
    byId("share-categories").hidden = document.querySelector('#share-form input[name="share_details"]:checked')?.value !== "categories";
  });
  byId("share-form").addEventListener("submit", (event) => {
    event.preventDefault();
    saveMe({
      share_details: document.querySelector('#share-form input[name="share_details"]:checked')?.value || "none",
      share_categories: [...document.querySelectorAll("#share-categories input:checked")].map((box) => Number(box.value)),
      share_wealth: byId("share-wealth").checked
    }, "Paylaşım tercihiniz kaydedildi.");
  });
  byId("pin-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const pin = byId("pin-new").value;
    if (!/^[0-9]{4,8}$/.test(pin)) {
      showToast("PIN 4-8 rakam olmalıdır.");
      return;
    }
    saveMe({ pin, current_pin: byId("pin-current").value }, "PIN kaydedildi.");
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
