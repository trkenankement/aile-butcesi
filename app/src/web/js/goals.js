// Hedefler sayfası.

// ---- Birikim hedefleri ----
const openGoalHistory = new Set();
let goalEntryFor = null;

function openGoalEntry(goal) {
  goalEntryFor = goal;
  const form = byId("goal-entry-form");
  form.reset();
  byId("goal-entry-amount").setCustomValidity("");
  byId("goal-entry-title").textContent = goal.name;
  byId("goal-entry-date").value = settings.today || currentDateValue();
  byId("goal-entry-date").max = settings.today || currentDateValue();
  if (goal.monthly_needed_minor) byId("goal-entry-amount").value = formatSigned(goal.monthly_needed_minor / 100);
  const dialog = byId("goal-entry-dialog");
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function closeGoalEntry() {
  const dialog = byId("goal-entry-dialog");
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
  goalEntryFor = null;
}

// Hesaba bağlı hedefte birikim gerçek bir transferdir: form hedef hesaba hazır açılır.
function transferToGoal(goal) {
  const accounts = settings.accounts.filter((a) => a.active && !fxForeignAccount(a) && a.id !== goal.account_id && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer"));
  const source = goal.member_id
    ? accounts.find((a) => a.owner_member_id === goal.member_id && a.kind === "banka") || accounts.find((a) => a.owner_member_id === goal.member_id)
    : accounts.find((a) => a.kind === "ortak");
  openDialog({ type: "transfer", memberId: goal.member_id, accountId: source && source.id, targetAccountId: goal.account_id,
    amount: (goal.monthly_needed_minor || 0) / 100, title: inLanguage("{0} için birikim", goal.name).slice(0, 80), date: settings.today || currentDateValue() });
}

async function completeGoal(goal) {
  const short = goal.saved_minor === null || goal.saved_minor < goal.target_minor;
  if (!await confirmAction(`“${goal.name}” tamamlandı sayılsın mı?${short ? " Birikim şu anda hedefin altında görünüyor; parayı harcadıysanız bu olağandır." : ""}\n\nHedef listeden kalkar, geçmişte tarihiyle durur. Para ve hesap değişmez.`)) return;
  try {
    await sendSettings("PUT", "goals", goal.id, { completed: true });
    await refreshAfterSettingsChange();
    showToast(`“${goal.name}” tamamlandı.`);
  } catch (error) {
    showToast(error.message);
  }
}

async function deleteGoalEntry(entry, goal) {
  if (!await confirmAction(`“${goal.name}” hedefindeki ${formatDate(entry.entry_date)} kaydı silinsin mi?`)) return;
  try {
    await sendSettings("DELETE", "goal_entries", entry.id);
    await refreshAfterSettingsChange();
    showToast("Kayıt silindi.");
  } catch (error) {
    showToast(`Silinemedi: ${error.message}`);
  }
}

// Biriken tutarın nereden okunduğu her hedefte açıkça yazar.
function goalSource(goal) {
  if (goal.account_id) {
    const account = settings.accounts.find((a) => a.id === goal.account_id);
    const name = account ? `“${account.name}”` : "bağlı hesap";
    if (goal.saved_minor === null) return "Biriken hesaplanamıyor: " + name + " bakiyesi izlenmiyor.";
    if (goal.linked_assets_minor) {
      return inLanguage("Biriken: {0} nakit bakiyesi {1} + bağlı varlıklar {2} (fiyat yoksa maliyet).", name,
        formatMoneySigned(goal.linked_balance_minor / 100), formatMoneySigned(goal.linked_assets_minor / 100));
    }
    return inLanguage("Biriken: {0} bakiyesi.", name);
  }
  const count = settings.goal_entries.filter((e) => e.goal_id === goal.id).length;
  return count ? `Biriken: elle girilen ${count} kaydın toplamı.` : "Biriken: henüz kayıt yok, elle girilir.";
}

function goalNote(goal) {
  const parts = [];
  if (goal.target_date) parts.push(`hedef tarihi ${formatDate(goal.target_date)}`);
  if (goal.monthly_needed_minor) parts.push(goal.months_left > 1 ? `ayda ${formatMoney(goal.monthly_needed_minor / 100)} ayırmak gerekiyor` : `kalan ${formatMoney(goal.remaining_minor / 100)} bu ay gerekiyor`);
  else if (goal.remaining_minor) parts.push(`${formatMoney(goal.remaining_minor / 100)} kaldı`);
  const text = parts.join(", ");
  return text.charAt(0).toLocaleUpperCase("tr-TR") + text.slice(1);
}

function goalItem(goal) {
  const item = makeElement("li", `goal-item${goal.active ? "" : " inactive-row"}`);
  const saved = goal.saved_minor || 0;
  const done = goal.saved_minor !== null && saved >= goal.target_minor;
  const head = makeElement("div", "goal-head");
  const name = makeElement("strong", "", goal.name);
  if (goal.completed_date) name.appendChild(makeElement("span", "status-tag ok-tag", `${formatDate(goal.completed_date)} tarihinde tamamlandı`));
  else if (!goal.active) name.appendChild(makeElement("span", "status-tag muted-tag", "Pasif"));
  else if (done) name.appendChild(makeElement("span", "status-tag ok-tag", "Hedefe ulaşıldı"));
  else if (goal.overdue) name.appendChild(makeElement("span", "status-tag", "Süresi geçti"));
  const amount = makeElement("span", "goal-amount", goal.saved_minor === null ? "—" : formatMoneySigned(saved / 100));
  amount.appendChild(makeElement("small", "", ` / ${formatMoney(goal.target_minor / 100)}`));
  head.append(name, amount);

  const share = Math.max(0, Math.min(100, saved / goal.target_minor * 100));
  const track = makeElement("div", "bar-track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", `${goal.name} ilerlemesi`);
  track.setAttribute("aria-valuenow", String(Math.floor(share)));
  const fill = makeElement("div", `bar-fill${done ? " done" : ""}`);
  fill.style.width = `${share}%`;
  track.appendChild(fill);

  const foot = makeElement("div", "goal-foot");
  foot.appendChild(makeElement("span", "card-muted", `%${Math.floor(share)}. ${goalNote(goal)}`));
  const actions = makeElement("div", "card-actions");
  actions.hidden = !controlsOwner(goal.member_id);
  if (goal.active && goal.account_id) actions.appendChild(actionButton("Para aktar", `${goal.name} hedefine para aktar`, () => transferToGoal(goal), "btn btn-sm"));
  else if (goal.active && editsOwner(goal.member_id)) actions.appendChild(actionButton("Birikim ekle", `${goal.name} hedefine birikim ekle`, () => openGoalEntry(goal), "btn btn-sm"));
  if (goal.active && editsOwner(goal.member_id)) actions.appendChild(actionButton("Tamamlandı", `${goal.name} hedefini tamamlandı say`, () => completeGoal(goal), done ? "btn btn-sm btn-primary" : "btn btn-sm"));
  if (editsOwner(goal.member_id)) actions.appendChild(actionButton("Düzenle", `${goal.name} hedefini düzenle`, () => openSettingsDialog("goals", goal)));
  foot.appendChild(actions);
  if (goal.completed_date) {
    // Para harcanmış olabilir; bugünkü bakiye tamamlanan hedefte yanıltır.
    amount.textContent = formatMoney(goal.target_minor / 100);
    foot.firstChild.textContent = "";
    item.append(head, foot);
  } else item.append(head, track, foot, makeElement("small", "goal-source card-muted", goalSource(goal)));

  const entries = goal.account_id ? [] : settings.goal_entries.filter((e) => e.goal_id === goal.id);
  if (entries.length) {
    const history = makeElement("details", "goal-history");
    history.open = openGoalHistory.has(goal.id);
    history.addEventListener("toggle", () => (history.open ? openGoalHistory.add(goal.id) : openGoalHistory.delete(goal.id)));
    history.appendChild(makeElement("summary", "", `Geçmiş, ${entries.length} kayıt`));
    const list = document.createElement("ul");
    entries.forEach((entry) => {
      const row = document.createElement("li");
      row.append(makeElement("span", "card-muted", formatDate(entry.entry_date)),
        makeElement("span", "", entry.note || (entry.amount_minor > 0 ? "Ayrıldı" : "Geri alındı")),
        makeElement("strong", entry.amount_minor > 0 ? "amount-in" : "", `${entry.amount_minor > 0 ? "+" : "−"}${formatMoney(Math.abs(entry.amount_minor) / 100)}`));
      if (editsOwner(goal.member_id)) row.appendChild(actionButton("Sil", `${formatDate(entry.entry_date)} kaydını sil`, () => deleteGoalEntry(entry, goal), "text-action danger"));
      list.appendChild(row);
    });
    history.appendChild(list);
    item.appendChild(history);
  }
  return item;
}

// Kişisel hedef kategorisindeki pay kişiye özeldir: ocaktan beri biriken payı, harcadığı ve hedeflerinin istediği.
function renderGoalShare() {
  const member = settings.members.find((m) => m.id === viewerId()) || currentMember();
  const month = (settings.today || currentDateValue()).slice(0, 7);
  const rows = member ? personalLimits(member, month).filter((row) => row.yearly) : [];
  byId("goal-share").hidden = !rows.length;
  if (!rows.length) return;
  const names = rows.map((row) => row.category.name).join(", ");
  const total = (key) => rows.reduce((sum, row) => sum + row[key], 0);
  const monthly = rows.reduce((sum, row) => sum + (memberLimit(member.id, month, row.category.id) || 0), 0) / 100;
  const line = makeElement("p", "goal-share-line");
  line.append(makeElement("strong", "", formatMoneySigned(total("left"))), ` ${names} payınızdan kalan. `,
    `Ayda ${formatMoney(monthly)} ayrılıyor; ocak ayından beri ${formatMoney(total("limit"))} birikti, ${formatMoney(total("spent"))} harcandı.`);
  const track = makeElement("div", "bar-track");
  const used = total("limit") > 0 ? Math.max(0, Math.min(100, total("spent") / total("limit") * 100)) : 0;
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", "Payın harcanan kısmı");
  track.setAttribute("aria-valuenow", String(Math.round(used)));
  const fill = makeElement("div", `bar-fill${total("left") < 0 ? " over" : ""}`);
  fill.style.width = `${used}%`;
  track.appendChild(fill);
  const needed = (settings.goals || []).filter((g) => g.active && g.member_id === member.id).reduce((sum, g) => sum + (g.monthly_needed_minor || 0), 0) / 100;
  const note = !needed ? "Kendiniz için yaptığınız harcamayı İşlemler'den bu kategoriyle girin; payınızdan düşer."
    : needed > monthly + 0.005 ? `Tarihli kişisel hedefleriniz bu ay ${formatMoney(needed)} istiyor; aylık payınızdan ${formatMoney(needed - monthly)} fazla.`
      : `Tarihli kişisel hedefleriniz bu ay ${formatMoney(needed)} istiyor; aylık payınız yetiyor.`;
  byId("goal-share-body").replaceChildren(line, track, makeElement("p", "card-muted", note));
}

function renderGoals() {
  renderGoalShare();
  const box = byId("goal-list");
  box.replaceChildren();
  const goals = settings.goals || [];
  const active = goals.filter((g) => g.active);
  byId("goal-totals").hidden = !active.length;
  const sum = (read) => active.reduce((total, goal) => total + (read(goal) || 0), 0) / 100;
  if (active.length) {
    const saved = sum((g) => g.saved_minor);
    const target = sum((g) => g.target_minor);
    byId("goals-saved").textContent = formatMoneySigned(saved);
    byId("goals-saved-note").textContent = `${active.length} etkin hedef`;
    byId("goals-target").textContent = formatMoney(target);
    byId("goals-target-note").textContent = `${formatMoney(sum((g) => g.remaining_minor))} kaldı`;
    byId("goals-monthly").textContent = formatMoney(sum((g) => g.monthly_needed_minor));
  }
  if (!goals.length) {
    box.appendChild(makeElement("section", "card card-empty", "Henüz birikim hedefi yok. Tatil, acil durum fonu ya da kişisel bir alışveriş için “Hedef ekle” ile başlayın; tarih girerseniz ayda ne kadar ayırmanız gerektiğini gösteririz."));
    return;
  }
  // Önce aile hedefleri, sonra giriş yapanınkiler, sonra paylaşan diğer üyeler.
  const others = [...settings.members].sort((a, b) => Number(b.id === viewerId()) - Number(a.id === viewerId()));
  const groups = [["Aile hedefleri", null], ...others.map((m) => [m.id === viewerId() ? "Benim hedeflerim" : `${m.name}: kişisel hedefler`, m.id])];
  groups.forEach(([title, memberId]) => {
    const own = active.filter((g) => g.member_id === memberId);
    if (!own.length) return;
    const card = makeElement("section", "card");
    const header = makeElement("div", "card-header");
    const sumOwn = (read) => own.reduce((total, goal) => total + (read(goal) || 0), 0) / 100;
    header.append(makeElement("h2", "card-title", title),
      makeElement("span", "card-muted", `${formatMoneySigned(sumOwn((g) => g.saved_minor))} birikti, hedef ${formatMoney(sumOwn((g) => g.target_minor))}`));
    const list = makeElement("ul", "goal-list");
    own.forEach((goal) => list.appendChild(goalItem(goal)));
    card.append(header, list);
    box.appendChild(card);
  });
  const archived = goals.filter((g) => !g.active);
  if (archived.length) {
    const card = makeElement("details", "card goal-archive");
    card.appendChild(makeElement("summary", "", `Tamamlanan ve pasif hedefler (${archived.length})`));
    const list = makeElement("ul", "goal-list");
    archived.forEach((goal) => list.appendChild(goalItem(goal)));
    card.appendChild(list);
    box.appendChild(card);
  }
}
