// Benim Sayfam.

// ---- Benim sayfam ----
// Sayfa giriş yapanındır; başka bir üyenin sekmesi yalnız o üye paylaşıyorsa görünür.
let pageMemberId = null;

function visibleMembers() {
  return settings.members.filter((m) => m.active && (seesAll() || m.id === viewerId() || (m.sharing && sees("budget"))))
    .sort((a, b) => (b.id === viewerId()) - (a.id === viewerId()));
}

function currentMember() {
  const rows = visibleMembers();
  return rows.find((m) => m.id === pageMemberId) || rows.find((m) => m.id === viewerId()) || rows[0] || null;
}

function selectMember(id) {
  pageMemberId = id;
  renderMe();
}

function valueRow(label, note, value, className = "") {
  const item = document.createElement("li");
  const who = makeElement("div", "kasa-who");
  who.appendChild(makeElement("span", "", label));
  if (note) who.appendChild(makeElement("small", "card-muted", note));
  item.append(who, makeElement("span", `kasa-amount ${className}`, value));
  return item;
}

function renderMyWealth(member) {
  const list = byId("me-wealth");
  list.replaceChildren();
  // Kasa sayılan hesap aileye aittir; kişisel toplama katılmaz.
  // Pasif banka/nakit/birikim hesabı bugünkü varlık toplamına girmez; kart borcu kalabilir.
  const owned = settings.accounts.filter((a) => a.owner_member_id === member.id && !a.is_kasa
    && (a.active || (a.kind === "kredi_karti" && a.balance_minor)));
  const accounts = owned.filter((a) => a.kind !== "kredi_karti");
  const assets = portfolioData.assets.filter((a) => a.owner_member_id === member.id && a.quantity_micro);
  accounts.forEach((account) => {
    const balance = balanceText(account);
    list.appendChild(valueRow(account.name, ACCOUNT_KIND_LABELS[account.kind], balance.text, balance.className));
  });
  assets.forEach((asset) => list.appendChild(valueRow(asset.name, ASSET_TYPE_LABELS[asset.asset_type],
    asset.value_minor === null ? "Fiyat yok" : formatMoney(asset.value_minor / 100))));
  const cardAmounts = owned.filter(a=>a.kind==="kredi_karti" && a.track_balance).map(a=>a.balance_minor);
  const cardBalance = fxSafeSumMinor(cardAmounts);
  if (cardBalance===null) list.appendChild(valueRow("Kart borcu",null,"Değerleme sınır dışında"));
  else if (cardBalance) list.appendChild(valueRow(cardBalance < 0 ? "Kart borcu" : "Kartta fazla ödeme", null, fxMinorMoney(cardBalance), cardBalance < 0 ? "over-text" : ""));
  if (!list.children.length) {
    list.appendChild(makeElement("li", "card-muted", "Kişiye ait hesap ya da yatırım yok. Hesap ve varlık düzenlerken sahibi seçilir."));
    return;
  }
  const total = fxSafeSumMinor([...accounts.map(a=>a.balance_minor), ...assets.map(a=>a.value_minor), ...cardAmounts]);
  const row = valueRow("Net toplam", null, total===null || accounts.some(a=>a.valuation_missing) ? fxUnavailableLabel(accounts,false,total===null) : fxMinorMoney(total));
  row.className = "value-total";
  list.appendChild(row);
}

function renderMyCards(member) {
  const list = byId("me-cards");
  list.replaceChildren();
  const cards = settings.accounts.filter((a) => a.owner_member_id === member.id && a.card && a.active);
  cards.forEach((account) => {
    const card = account.card;
    const note = card.remaining_minor
      ? `Açık dönem harcaması. Son ekstreden ${formatMoney(card.remaining_minor / 100)} ödenecek${card.due_date ? `, son ödeme ${formatDate(card.due_date)}` : ""}`
      : "Açık dönem harcaması. Ödenecek ekstre yok";
    list.appendChild(valueRow(account.name, note, formatMoney(card.period_spent_minor / 100)));
  });
  if (!cards.length) list.appendChild(makeElement("li", "card-muted", "Kayıtlı kredi kartı yok."));
}

// Kişisel kategorilerde üyenin kendi sınırı, harcadığı ve kalanı.
function renderMyLimits(member, mine) {
  const rows = personalLimits(member);
  byId("me-limits-card").hidden = !rows.length;
  if (!rows.length) return;
  byId("me-limits-title").textContent = mine ? "Harcama sınırım" : "Harcama sınırı";
  const monthly = rows.filter((row) => !row.yearly);
  const left = monthly.reduce((sum, row) => sum + row.left, 0);
  byId("me-limits-left").textContent = monthly.length ? `${monthWord(selectedMonth)} ayında ${left < 0 ? `${formatMoney(-left)} aşıldı` : `${formatMoney(left)} kaldı`}` : "";
  byId("me-limits").replaceChildren(...rows.map(({ category, yearly, limit, spent, left: rest }) => {
    const row = makeElement("li", "budget-row");
    const name = makeElement("div", "budget-name", category.name);
    if (yearly) name.appendChild(makeElement("small", "price-meta", "Yıl içinde birikir"));
    const ratio = Math.max(0, Math.min(100, limit ? spent / limit * 100 : 0));
    const track = makeElement("div", "bar-track");
    track.setAttribute("role", "img");
    track.setAttribute("aria-label", rest < 0 ? `Sınır ${formatMoney(-rest)} aşıldı` : `${formatMoney(rest)} kaldı`);
    const fill = makeElement("div", `bar-fill${rest < 0 ? " over" : ratio > 80 ? " warn" : ""}`);
    fill.style.width = `${ratio}%`;
    track.appendChild(fill);
    const amount = makeElement("div", "budget-amount");
    amount.append(makeElement("strong", rest < 0 ? "over-text" : "", formatMoney(spent)), ` / ${formatMoney(limit)}`);
    row.append(categoryBadge(category.name), name, track, amount);
    return row;
  }));
}

function renderMe() {
  const member = currentMember();
  byId("me-empty").hidden = Boolean(member);
  byId("me-content").hidden = !member;
  const people = visibleMembers();
  const picker = byId("me-picker");
  picker.hidden = people.length < 2;
  const focused = picker.contains(document.activeElement);
  picker.replaceChildren(...people.map((m) => {
    const selected = member && m.id === member.id;
    const button = makeElement("button", `btn${selected ? " active" : ""}`, m.id === viewerId() ? `${m.name} (ben)` : m.name);
    button.type = "button";
    button.setAttribute("aria-pressed", String(Boolean(selected)));
    button.addEventListener("click", () => selectMember(m.id));
    return button;
  }));
  if (focused) picker.querySelector('[aria-pressed="true"]')?.focus();
  renderSharing(member);
  if (!member) return;

  const mine = session.member_id === null || member.id === viewerId();
  byId("me-wealth-title").textContent = mine ? "Varlıklarım" : "Varlıkları";
  byId("me-goals-title").textContent = mine ? "Hedeflerim" : "Hedefleri";
  byId("me-spending-title").textContent = mine ? "Nereye harcadım" : "Nereye harcadı";
  byId("me-cards-title").textContent = mine ? "Kartlarım" : "Kartları";
  byId("me-add-goal").hidden = !mine && !seesAll();
  byId("me-cards-link").hidden = !mine && !seesAll();

  const month = selectedMonth;
  const monthly = transactionsForSelectedMonth();
  const sum = (rows) => rows.reduce((total, t) => total + t.amount, 0);
  const income = sum(monthly.filter((t) => t.type === "income" && t.memberId === member.id));
  // Üyenin ödediği: kendi hesap ve kartlarından ya da sahipsiz hesaptan (nakit) adına girilenler.
  // Kasadan ödenen sayılmaz; o para kasaya katkı olarak zaten düşülmüştür.
  const accounts = new Map(settings.accounts.map((a) => [a.id, a]));
  const paid = monthly.filter((t) => {
    if (t.type !== "expense") return false;
    const account = accounts.get(t.accountId);
    if (account && account.is_kasa) return false;
    return account && account.owner_member_id ? account.owner_member_id === member.id : t.memberId === member.id;
  });
  const expenses = paid.filter((t) => !t.family);
  const family = sum(paid.filter((t) => t.family));
  const kasa = kasaMonth(month);
  const given = (kasa.contributions[String(member.id)] || 0) / 100;
  const taken = (kasa.withdrawals[String(member.id)] || 0) / 100;
  const incomeRows = (settings.member_incomes || []).filter((r) => r.member_id === member.id && r.effective_month <= month);
  const expected = incomeRows.length ? incomeRows[incomeRows.length - 1].monthly_income_minor / 100 : 0;

  byId("me-income-label").textContent = `${monthWord(month)} geliri`;
  byId("me-income").textContent = formatMoney(income);
  byId("me-income-note").textContent = expected ? `Beklenen düzenli ${formatMoney(expected)}` : "Düzenli gelir girilmemiş";
  byId("me-incomes").hidden = !mine || !canManage();
  byId("me-spent-label").textContent = `${monthWord(month)} kişisel harcaması`;
  byId("me-spent").textContent = formatMoney(sum(expenses));
  byId("me-spent-note").textContent = "Aile harcamaları ayrı sayılır";
  byId("me-kasa").textContent = formatMoney(given + family);
  const parts = [`Kasaya ${formatMoney(given)}`];
  if (family) parts.push(`cebinden aile harcaması ${formatMoney(family)}`);
  if (expectedKasa(member, month)) parts.push(`kasada beklenen ${formatMoney(expectedKasa(member, month) / 100)}`);
  byId("me-kasa-note").textContent = parts.join(", ");
  // Başka bir üyenin kendi hesabından gelen ya da ona giden para (harçlık gibi).
  const ownerOf = (id) => { const account = accounts.get(id); return account && !account.is_kasa ? account.owner_member_id : null; };
  const between = monthly.filter((t) => t.type === "transfer" && ownerOf(t.accountId) !== ownerOf(t.targetAccountId)
    && ownerOf(t.accountId) && ownerOf(t.targetAccountId));
  const fromFamily = sum(between.filter((t) => ownerOf(t.targetAccountId) === member.id)) - sum(between.filter((t) => ownerOf(t.accountId) === member.id));
  const left = Math.round((income - sum(expenses) - family - given + taken + fromFamily) * 100) / 100;
  byId("me-left").textContent = formatMoneySigned(left);
  byId("me-left").classList.toggle("negative", left < 0);
  byId("me-left-note").textContent = `${taken ? `Kasadan alınan ${formatMoney(taken)} dahil; ` : ""}${fromFamily > 0 ? `Aileden alınan ${formatMoney(fromFamily)} dahil; ` : fromFamily < 0 ? `Aileden birine verilen ${formatMoney(-fromFamily)} düşüldü; ` : ""}kişisel harcama ve aile katkısı düşülünce`;

  // Sınırlı üyede gelir ve bütçe hesabı gösterilmez; yalnız kendi sınırı, harcaması ve hesapları vardır.
  ["me-income", "me-left"].forEach((id) => { byId(id).closest(".stat").hidden = !sees("budget"); });
  byId("me-limits-note").textContent = sees("budget") ? "Kişisel kategorilerin bütçesi üyelere eşit bölünür; yönetici bir üyeye sabit sınır yazabilir. Aile kategorileri bu sınırdan düşmez."
    : "Kendiniz için harcayabileceğiniz tutar.";
  renderMyLimits(member, mine);
  renderMyWealth(member);
  renderMyCards(member);
  const goals = (settings.goals || []).filter((g) => g.active && g.member_id === member.id);
  byId("me-goals").replaceChildren(...(goals.length ? goals.map(goalItem)
    : [makeElement("li", "goal-item card-muted", mine ? "Kişisel hedefiniz yok. “Hedef ekle” ile bir tane oluşturun." : "Kişisel hedef yok.")]));

  const totals = new Map();
  expenses.forEach((t) => totals.set(t.category, (totals.get(t.category) || 0) + t.amount));
  byId("me-spending").replaceChildren(totals.size ? splitList(topCategories([...totals].sort((a, b) => b[1] - a[1])))
    : makeElement("p", "card-muted", "Bu ay kişisel harcama yok."));
}
