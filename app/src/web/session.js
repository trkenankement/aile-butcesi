// Giriş, paylaşım tercihi ve "kim nereye harcadı" tablosu.
// app.js'ten önce yüklenir; oradaki yardımcıları (byId, makeElement...) yalnız işlevleri çağrıldığında kullanır.
let session = { locked: false, member_id: null, members: [], family: "" };

const viewerId = () => session.member_id;
const isAdmin = () => !viewerId() || Boolean(settings.is_admin);
// Sahibi olmayan kayıt ailenindir; sahibi olanı yalnız sahibi değiştirir.
const controlsOwner = (owner) => !viewerId() || !owner || owner === viewerId();
function controlsAccount(id) {
  const account = settings.accounts.find((item) => item.id === id);
  return !account || Boolean(account.is_kasa) || controlsOwner(account.owner_member_id);
}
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

async function enterAs(memberId, pin) {
  await sessionRequest("POST", "/api/session", { member_id: memberId, pin });
  location.reload();
}

async function leaveSession() {
  await sessionRequest("DELETE", "/api/session");
  location.reload();
}

function showLogin() {
  const screen = document.getElementById("login");
  const list = document.getElementById("login-members");
  const form = document.getElementById("login-form");
  const pin = document.getElementById("login-pin");
  const error = document.getElementById("login-error");
  let chosen = null;
  const fail = (problem) => {
    error.textContent = problem.message;
    error.hidden = false;
  };
  const choose = (member) => {
    chosen = member;
    error.hidden = true;
    if (!member.has_pin) {
      enterAs(member.id).catch(fail);
      return;
    }
    list.hidden = true;
    form.hidden = false;
    document.getElementById("login-title").textContent = `${member.name}, PIN'inizi girin`;
    pin.value = "";
    pin.focus();
  };
  document.getElementById("login-family").textContent = session.family;
  list.replaceChildren(...session.members.map((member) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn login-member";
    const avatar = document.createElement("span");
    avatar.className = "side-avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = (Array.from(member.name.trim())[0] || "·").toLocaleUpperCase("tr-TR");
    const name = document.createElement("span");
    name.textContent = member.name;
    button.append(avatar, name);
    button.addEventListener("click", () => choose(member));
    return button;
  }));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    enterAs(chosen.id, pin.value).catch((problem) => {
      fail(problem);
      pin.select();
    });
  });
  document.getElementById("login-back").addEventListener("click", () => {
    form.hidden = true;
    list.hidden = false;
    error.hidden = true;
    document.getElementById("login-title").textContent = "Kim kullanıyor?";
  });
  document.querySelector(".app-shell").inert = true;
  screen.hidden = false;
  list.querySelector("button")?.focus();
}

// Üye tanımlıysa uygulama kimin kullandığını bilmeden açılmaz.
async function startSession() {
  session = await sessionRequest("GET", "/api/session");
  if (session.member_id || !session.members.length) return;
  const only = session.members.length === 1 && !session.members[0].has_pin ? session.members[0] : null;
  if (only) {
    session.member_id = (await sessionRequest("POST", "/api/session", { member_id: only.id })).member_id;
    return;
  }
  showLogin();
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
  byId("pin-remove").hidden = !member.has_pin;
  byId("pin-save").textContent = member.has_pin ? "PIN'i değiştir" : "PIN belirle";

  const others = isAdmin() && member.has_pin ? settings.members.filter((m) => m.active && m.id !== viewerId() && m.has_pin) : [];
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
