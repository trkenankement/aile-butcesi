// Yatırımlar: portföy, kur ve fiyatlar, alım satım pencereleri.

const ACTION_ICONS = { "Düzenle": ["pencil", "row-action"], "Sil": ["trash", "row-action danger"] };

function actionButton(label, ariaLabel, onClick, className = "text-action") {
  const iconAction = ACTION_ICONS[label];
  const button = makeElement("button", iconAction ? iconAction[1] : className, iconAction ? undefined : label);
  if (iconAction) {
    button.appendChild(icon(iconAction[0]));
    button.title = label;
  }
  button.type = "button";
  // Okunan ad, düğmede yazanla başlar; sesle komut böylece düğmeyi bulur.
  const seen = iconAction || ariaLabel.toLocaleLowerCase("tr-TR").includes(label.toLocaleLowerCase("tr-TR"));
  button.setAttribute("aria-label", seen ? ariaLabel : `${label}: ${ariaLabel}`);
  // İstek sürerken aynı düğmeye yeniden basmak ikinci kayıt açmaz.
  let busy = false;
  button.addEventListener("click", async () => {
    if (busy) return;
    busy = true;
    try {
      await onClick();
    } finally {
      busy = false;
    }
  });
  return button;
}

const ASSET_TYPE_LABELS = { hisse: "Hisse", fon: "Fon", etf: "ETF", altin: "Altın", doviz: "Döviz", kripto: "Kripto", tahvil: "Tahvil / bono", nakit: "Nakit", diger: "Diğer" };
const TRADE_LABELS = { buy: "Alım", sell: "Satış", dividend: "Temettü / faiz", fee: "Masraf", bonus: "Bedelsiz / bölünme", merge: "Birleştirme" };
const formatQuantity = (micro) => new Intl.NumberFormat(NUM_LOCALE, { maximumFractionDigits: 6 }).format(micro / 1e6);
const formatNative = (minor, currency) => new Intl.NumberFormat(NUM_LOCALE, { style: "currency", currency, minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(minor / 100);
// Birim fiyat × 10^10 olarak gelir. Kuruşa denk gelen 2, fon fiyatı 6, çok ucuz kripto 6 anlamlı basamağa kadar ondalıkla gösterilir.
function formatUnitPrice(scaled, currency) {
  const value = scaled / 1e10;
  let digits = 2;
  if (scaled % 1e8) digits = value >= 1 ? 6 : Math.min(10, Math.max(6, 5 - Math.floor(Math.log10(value))));
  return new Intl.NumberFormat(NUM_LOCALE, { style: "currency", currency, minimumFractionDigits: 2, maximumFractionDigits: digits }).format(value);
}
const PRICE_SOURCE_HINTS = {
  elle: "Fiyatı \"Fiyat / kur gir\" ile siz girersiniz.",
  tefas: "TEFAS'taki fon kodu, örneğin AFT. Fiyat her iş günü akşamı yayımlanır.",
  yahoo: "Yahoo Finance sembolü: Borsa İstanbul için sonuna .IS ekleyin (THYAO.IS), yurt dışı için VOO gibi. Para birimi varlıkla aynı olmalı. \"Fiyatı dene\" sonuç vermezse fiyatı elle girin.",
  coingecko: "CoinGecko'daki kimlik, örneğin bitcoin, ethereum. Fiyat varlığın para biriminde alınır."
};
const COINGECKO_IDS = { BTC: "bitcoin", ETH: "ethereum", USDT: "tether", BNB: "binancecoin", SOL: "solana", XRP: "ripple", ADA: "cardano", DOGE: "dogecoin", AVAX: "avalanche-2", USDC: "usd-coin" };
function defaultPriceSource() {
  return settings.market_enabled === false ? "elle" : DEFAULT_PRICE_SOURCE[byId("asset-type").value] || "elle";
}

const DEFAULT_PRICE_SOURCE = { fon: "tefas", hisse: "yahoo", etf: "yahoo", kripto: "coingecko" };

function suggestedPriceCode(source) {
  const symbol = byId("asset-symbol").value.trim().toUpperCase();
  if (!symbol) return "";
  if (source === "tefas") return symbol;
  if (source === "yahoo" && /[=^-]/.test(symbol)) return symbol;  // parite, endeks: olduğu gibi (USDTRY=X)
  if (source === "yahoo" && byId("asset-currency").value === "TRY") return symbol.includes(".") ? symbol : `${symbol}.IS`;
  if (source === "yahoo") return byId("asset-currency").value === "USD" ? symbol.replace(".", "-") : symbol;  // BRK.B → BRK-B
  if (source === "coingecko") return COINGECKO_IDS[symbol] || symbol.toLowerCase();
  return "";
}

// Altın çeşidi seçilince ad ve sembol hazır gelir; elle yazılmış ad değişmez.
const GOLD_KINDS = { gram: ["Gram altın", "GRAM"], ceyrek: ["Çeyrek altın", "CEYREK"], s1: ["Altın S1 sertifikası", "ALTIN.S1"] };
function applyGoldKind() {
  const kind = GOLD_KINDS[byId("asset-gold").value];
  if (!kind) return;
  [["asset-name", 0], ["asset-symbol", 1]].forEach(([id, index]) => {
    const value = byId(id).value.trim();
    const written = (known) => (index ? known[index] : inLanguage(known[index]));
    if (!value || Object.values(GOLD_KINDS).some((known) => written(known) === value)) byId(id).value = written(kind);
  });
  byId("asset-currency").value = familyCurrency;
  byId("asset-price-source").value = "elle";
  applyPriceSource(false);
  updateAssetNotes();
}
byId("asset-gold").addEventListener("change", applyGoldKind);
byId("asset-currency").addEventListener("change", applyAssetType);

// Döviz olarak tutulan para: birim fiyatı 1'dir, TL karşılığını kur verir.
const isForeignCash = () => byId("asset-type").value === "doviz" && byId("asset-currency").value !== familyCurrency;

// Nakit: fiyatı ve kuru yoktur, yalnız tutar girilir.
function applyAssetType() {
  const cash = byId("asset-type").value === "nakit";
  byId("asset-gold-field").hidden = byId("asset-type").value !== "altin" || Boolean(investEditing.id);
  const used = Boolean((settings.assets || []).find((item) => item.id === investEditing.id)?.used);
  if (cash) {
    byId("asset-currency").value = familyCurrency;
    byId("asset-price-source").value = "elle";
    byId("first-price").value = "1";
    byId("first-fee").value = "";
    applyPriceSource(false);
  } else if (isForeignCash()) {
    byId("first-price").value = "1";
  } else if (byId("first-price").value === "1") {
    byId("first-price").value = "";
  }
  byId("asset-currency").disabled = cash || used;
  byId("asset-source-row").hidden = cash || settings.market_enabled === false;
  ["asset-source-note", "first-price-field", "first-fee-field"].forEach((id) => { byId(id).hidden = cash; });
  byId("first-title").textContent = cash ? "Nakit tutulan tutar" : "İlk alım";
  byId("first-quantity-label").textContent = cash ? `Tutar (${curName()})` : "Adet";
  byId("first-help").textContent = cash ? "Yatırım hesabında duran ve şimdilik nakit kalacak parayı girin."
    : isForeignCash() ? `Adet, elinizdeki döviz tutarıdır. Birim fiyat 1 kalır; ${curName()} karşılığı için alış günündeki kuru girin.`
    : "Elinizde olanı ya da yeni aldığınızı girin. Boş bırakırsanız yalnız varlık tanımlanır.";
  updateAssetNotes();
}

function applyPriceSource(fillCode) {
  const source = byId("asset-price-source").value;
  const code = byId("asset-price-code");
  byId("asset-code-field").hidden = source === "elle";
  code.disabled = source === "elle";
  code.required = source !== "elle";
  code.placeholder = { tefas: "Örn. AFT", yahoo: "Örn. THYAO.IS", coingecko: "Örn. bitcoin" }[source] || "";
  // Kod boşsa ya da hâlâ önceki öneriyse sembol, para birimi ya da kaynak değişince yeniden önerilir.
  if (fillCode && source !== "elle" && (!code.value.trim() || code.value === code.dataset.suggested)) {
    code.value = suggestedPriceCode(source);
    code.dataset.suggested = code.value;
  }
  byId("asset-source-note").textContent = source === "elle" && byId("asset-type").value === "altin"
    ? "Altın için otomatik fiyat kaynağı yoktur (Altın S1 sertifikası Yahoo Finance'te bulunmuyor). Fiyatı bankanızdan ya da aracı kurumunuzdan bakıp \"Fiyat / kur gir\" ile haftada bir güncelleyin. Bir Altın S1 sertifikası 0,01 gramdır."
    : PRICE_SOURCE_HINTS[source];
  byId("asset-price-check").hidden = source === "elle" || settings.market_enabled === false;
  if (settings.market_enabled === false) {
    byId("asset-source-row").hidden = true;
    byId("asset-source-note").textContent = "Kur, fiyat ve enflasyon bilgilerini elle girebilirsiniz.";
  }
  byId("asset-check-result").textContent = "";
}

async function checkAssetPrice() {
  const result = byId("asset-check-result");
  const currency = byId("asset-currency").value;
  const release = holdButtons(byId("asset-check-button"));
  result.className = "";
  result.textContent = "Deneniyor…";
  try {
    const response = await fetch("api/prices/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ price_source: byId("asset-price-source").value, price_code: byId("asset-price-code").value, currency })
    });
    const found = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(found.error || "Denenemedi.");
    result.textContent = `Bulundu: ${formatUnitPrice(found.price_e10, currency)} (${formatDate(found.price_date)}, ${found.source}).`;
  } catch (error) {
    result.className = "over-text";
    result.textContent = error.message;
  } finally {
    release();
  }
}

// İlk alımın parası hangi hesaptan düşer; bağlanmazsa aynı para iki kez sayılabilir.
function updateAssetNotes() {
  const account = settings.accounts.find((a) => String(a.id) === byId("asset-account").value);
  byId("asset-account-note").textContent = account
    ? "Alımda bu hesaptan para düşer, satışta bu hesaba girer; aynı para hem hesapta hem portföyde sayılmaz."
    : "Hiçbir hesap bakiyesi değişmez. Alım parası bir hesapta hâlâ görünüyorsa net varlıkta iki kez sayılır.";
  const currency = byId("asset-currency").value;
  byId("first-fx-field").hidden = currency === familyCurrency;
  const q = toMicro(byId("first-quantity").value), p = parseDecimal(byId("first-price").value, 10);
  const fee = byId("first-fee").value ? toMinor(byId("first-fee").value) : 0;
  const summary = byId("first-summary");
  if (Number.isNaN(q) || Number.isNaN(p) || Number.isNaN(fee)) {
    summary.textContent = "";
    return;
  }
  const total = Math.round(q * p / 1e4) + fee;
  const rate = currency === familyCurrency ? 1e6 : toRate(byId("first-fx").value);
  const parts = [amountText(q, p, total, currency, rate)];
  if (account && account.track_balance && typeof account.balance_minor === "number" && !Number.isNaN(rate)) {
    if (account.opening_date && byId("first-date").value < account.opening_date) {
      parts.push("Alış tarihi hesabın açılışından önce; bakiye değişmez.");
    } else {
      const after = account.balance_minor - Math.round(total * rate / 1e6);
      parts.push(`“${account.name}” bakiyesi ${formatMoneySigned(account.balance_minor / 100)} iken ${formatMoneySigned(after / 100)} olur.`);
      if (after < 0) parts.push("Hesapta bu kadar para görünmüyor: alım eskiyse gerçek alış tarihini girin ya da hesaba bağlamayın.");
    }
  }
  summary.textContent = parts.join(" ");
}

let portfolioRequest = 0;
async function loadPortfolio(automatic = false) {
  const request = ++portfolioRequest;
  try {
    const response = await fetch(automatic ? "api/portfolio?auto=1" : "api/portfolio");
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (request === portfolioRequest) portfolioData = { ...data, outdated: false };
  } catch {
    // Eski liste ekranda kalır; boş liste "varlığınız yok" sanılırdı.
    portfolioData = { ...portfolioData, outdated: true };
  }
}

// --- Merkez Bankası kurları ve varlık fiyatları ---
const fxCodes = () => Object.keys(CURRENCY_NAMES).filter((code) => code !== familyCurrency);

function renderFx() {
  const latest = portfolioData.fx_latest || {};
  const list = byId("fx-list");
  list.replaceChildren(...fxCodes().map((code) => {
    const item = makeElement("div", "fx-item");
    const rate = latest[code];
    item.appendChild(makeElement("span", "fx-code", code));
    item.appendChild(makeElement("strong", "", rate ? `${curSymbol()}${(rate.rate_micro / 1e6).toLocaleString(NUM_LOCALE, { minimumFractionDigits: 4, maximumFractionDigits: 4 })}` : "—"));
    item.appendChild(makeElement("small", "", rate ? `${formatDate(rate.rate_date)}, ${rate.source === "TCMB" ? "Merkez Bankası" : "elle"}` : "henüz kur yok"));
    return item;
  }));
  byId("fx-actions").hidden = settings.market_enabled === false;
  byId("fx-offline").hidden = settings.market_enabled !== false;
  byId("fx-auto").disabled = !canManage();
  byId("fx-auto").checked = !settings.household || settings.household.auto_fx !== false;
  const status = portfolioData.fx_auto || {};
  const prices = portfolioData.prices_auto || {};
  const messages = [];
  if (portfolioData.outdated) messages.push("Yatırımlar yenilenemedi; son alınan bilgiler gösteriliyor.");
  if (status.last_error) messages.push(`${status.last_error}. Kuru elle de girebilirsiniz.`);
  (prices.failed || []).forEach((item) => messages.push(`${item.name}: fiyat alınamadı (${item.error}).`));
  byId("fx-error").hidden = !messages.length;
  byId("fx-error").textContent = messages.join(" ");
}

async function postMarket(path, automatic) {
  const response = await fetch(`${path}${automatic ? "?auto=1" : ""}`, { method: "POST" });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(result.error || "Alınamadı.");
  return result;
}

let marketFetches = 0;

async function fetchMarket(automatic) {
  if (settings.market_enabled === false) return;
  marketFetches += 1;
  const release = holdButtons(byId("fx-refresh"));  // kendiliğinden alım sürerken ikinci istek gönderilmez
  const messages = [];
  let changed = false;
  try {
    try {
      const rates = await postMarket("api/fx/tcmb", automatic);
      if (rates.rate_date) {
        changed = true;
        const kept = (rates.kept_manual || []).length ? ` Elle girdiğiniz ${rates.kept_manual.join(", ")} kuru korundu.` : "";
        const missing = (rates.missing || []).length ? ` Bültende ${rates.missing.join(", ")} kuru yoktu; eski kur kullanılıyor.` : "";
        messages.push(`Merkez Bankası kurları alındı (${formatDate(rates.rate_date)}).${kept}${missing}`);
      }
    } catch (error) {
      changed = true;
      messages.push(error.message);
    }
    try {
      const prices = await postMarket("api/prices/fetch", automatic);
      if (!prices.skipped) {
        changed = true;
        if (prices.updated.length) messages.push(`${prices.updated.length} varlığın fiyatı güncellendi.`);
        if (prices.kept_manual.length) messages.push(`Elle girdiğiniz ${prices.kept_manual.join(", ")} fiyatı korundu.`);
        if (prices.failed.length) messages.push(`${prices.failed.map((item) => item.name).join(", ")} için fiyat alınamadı.`);
      }
    } catch (error) {
      changed = true;
      messages.push(error.message);
    }
    if (changed) {
      await loadPortfolio().catch(() => {});
      renderSummary();
    }
    if (!automatic && messages.length) showToast(messages.join(" "));
  } finally {
    marketFetches -= 1;
    if (!marketFetches) release();
  }
}

let showInactiveAssets = false;

function renderHoldings() {
  renderFx();
  const body = byId("investment-rows");
  body.replaceChildren();
  const hidden = portfolioData.assets.filter((asset) => !asset.active && !asset.quantity_micro).length;
  byId("assets-footer").hidden = !hidden;
  byId("assets-inactive").textContent = showInactiveAssets ? "Pasif varlıkları gizle" : `Pasif varlıkları göster (${hidden})`;
  const shown = portfolioData.assets.filter((asset) => showInactiveAssets || asset.active || asset.quantity_micro);
  if (!shown.length && !portfolioData.outdated) {
    const row = document.createElement("tr");
    addCell(row, "Henüz varlık yok. \"Varlık ekle\" ile fon, hisse, altın ya da döviz tanımlayıp ilk alımı aynı pencerede girin.", "muted-cell").colSpan = 7;
    body.appendChild(row);
  }
  shown.forEach((asset) => {
    const row = document.createElement("tr");
    if (!asset.active) row.classList.add("inactive-row");
    const assetCell = document.createElement("td");
    assetCell.appendChild(makeElement("strong", "plan-category", asset.name));
    if (!asset.active) assetCell.appendChild(makeElement("span", "status-tag", "Pasif"));
    assetCell.appendChild(makeElement("span", "budget-group phone-only", [asset.asset_type === "nakit" ? "" : `${formatQuantity(asset.quantity_micro)} adet`, `maliyet ${formatMoney(asset.cost_minor / 100)}`].filter(Boolean).join(", ")));
    assetCell.appendChild(makeElement("span", "budget-group", [asset.symbol, ASSET_TYPE_LABELS[asset.asset_type], asset.currency].filter(Boolean).join(", ")));
    row.appendChild(assetCell);
    const owner = settings.members.find((member) => member.id === asset.owner_member_id);
    const account = settings.accounts.find((item) => item.id === asset.account_id);
    addCell(row, [account ? account.name : null, owner ? owner.name : "Aile"].filter(Boolean).join(", "));
    const cash = asset.asset_type === "nakit";
    addCell(row, cash ? "—" : formatQuantity(asset.quantity_micro), "align-right");
    addCell(row, formatMoney(asset.cost_minor / 100), "align-right");
    const valueCell = addCell(row, asset.value_minor === null ? "Fiyat yok" : formatMoney(asset.value_minor / 100), "align-right");
    if (asset.price_date && !cash) {
      const origin = asset.price_source === "son işlem" ? " (son işlem)" : asset.price_source && asset.price_source !== "elle" ? `, ${asset.price_source}` : "";
      const note = `${formatUnitPrice(asset.price_e10, asset.currency)}, ${formatDate(asset.price_date)}${origin}`;
      valueCell.appendChild(makeElement("small", "price-meta", note));
    }
    if (asset.stale_price) valueCell.appendChild(makeElement("span", "status-tag", "fiyat eski"));
    if (asset.stale_fx) valueCell.appendChild(makeElement("span", "status-tag", `kur eski (${formatDate(asset.fx_date)})`));
    const difference = asset.unrealized_minor;
    addCell(row, difference === null || cash ? "—" : `${difference >= 0 ? "+" : "−"}${formatMoney(Math.abs(difference) / 100)}`, `align-right ${difference === null || cash ? "" : difference >= 0 ? "amount-in" : "over-text"}`);
    const actions = document.createElement("td");
    if (editsOwner(assetOwner(asset))) actions.appendChild(actionButton("Düzenle", `${asset.name} varlığını düzenle`, () => openInvestDialog("asset", asset)));
    row.appendChild(actions);
    body.appendChild(row);
  });
  renderTrades();
  renderInvestWaiting();
  const p = portfolioData;
  byId("unrealized-total").textContent = `${p.unrealized_minor < 0 ? "−" : ""}${formatMoney(Math.abs(p.unrealized_minor) / 100)}`;
  byId("unrealized-total").classList.toggle("negative", p.unrealized_minor < 0);
  byId("realized-foot").textContent = `Gerçekleşen ${formatMoney(p.realized_minor / 100)}, temettü ${formatMoney(p.income_minor / 100)}, masraf ${formatMoney(p.fees_minor / 100)}`;
  byId("portfolio-foot").textContent = p.missing_price.length
    ? `Fiyatı girilmemiş: ${p.missing_price.join(", ")}`
    : "Son fiyat ve kurlara göre";
  const stale = p.assets.filter((asset) => asset.stale).length;
  byId("investment-foot").textContent = !p.assets.some((asset) => asset.quantity_micro)
    ? "Henüz varlık yok"
    : `Son fiyat ${p.latest_price_date ? formatDate(p.latest_price_date) : "yok"}${stale ? `, ${stale} varlığın fiyatı ya da kuru eski` : ""}`;
}

// Yatırım payı olarak ayrılıp henüz bir varlığa dönmemiş para: o hesapların bakiyesi.
function investmentBoxes() {
  const ids = new Set(savingCategories().filter((c) => c.behavior === "investment_allocation").map((c) => c.id));
  return settings.accounts.filter((a) => ids.has(a.saving_category_id) && a.active && a.track_balance && typeof a.balance_minor === "number");
}
const waitingInvestment = () => investmentBoxes().reduce((sum, a) => sum + a.balance_minor, 0) / 100;

// Ayrılan para bir varlığa işlenmediyse hatırlatır; Genel Bakış'ta ve Yatırımlar'da görünür.
function investmentNotice(onPage) {
  const waiting = waitingInvestment();
  if (waiting < 1 || pageHidden("investments") || !sees("kasa") || !sees("investments")) return null;
  const box = makeElement("div", "notice notice-action");
  box.appendChild(makeElement("span", "", `Yatırım hesabında ${formatMoney(waiting)} bekliyor (ayrılan pay, satış ya da temettü). Hangi fona, hisseye ya da altına gittiğini girin; hesapta duracaksa nakit olarak işaretleyin.`));
  if (!canManage()) return box;
  const actions = makeElement("span", "card-actions");
  if (onPage) {
    actions.append(actionButton("Alım gir", "Yatırım alımı gir", () => openInvestDialog((settings.assets || []).some((a) => a.active && !a.owner_member_id && a.asset_type !== "nakit") ? "trade" : "asset"), "btn btn-sm btn-primary"),
      actionButton("Nakit olarak tut", "Bekleyen parayı nakit olarak işaretle", keepAsCash, "btn btn-sm"));
  } else {
    actions.appendChild(actionButton("Yatırımlara git", "Yatırımlar sayfasını aç", () => showPage("investments"), "btn btn-sm btn-primary"));
  }
  box.appendChild(actions);
  return box;
}

function keepAsCash() {
  const account = investmentBoxes().sort((a, b) => b.balance_minor - a.balance_minor)[0];
  if (!account || account.balance_minor <= 0) return;
  const amount = formatSigned(account.balance_minor / 100);
  const asset = (settings.assets || []).find((a) => a.active && a.asset_type === "nakit" && a.account_id === account.id);
  if (asset) {
    openInvestDialog("trade");
    byId("trade-asset").value = String(asset.id);
    applyTradeType();
    byId("trade-quantity").value = amount;
    updateTradeSummary();
    return;
  }
  openInvestDialog("asset");
  byId("asset-type").value = "nakit";
  applyAssetType();
  byId("asset-name").value = inLanguage("Nakit");
  byId("asset-account").value = String(account.id);
  byId("first-quantity").value = amount;
  updateAssetNotes();
}

// Ay ay: yatırıma ayrılan, varlığa dönen ve ay sonunda bekleyen para.
function renderInvestmentFlow() {
  const rows = [...(settings.investment_flow || [])].reverse().slice(0, 12);
  byId("invest-flow-card").hidden = !rows.length;
  byId("invest-flow-rows").replaceChildren(...rows.map((month) => {
    const row = document.createElement("tr");
    addCell(row, formatMonth(month.month), "plan-category");
    addCell(row, formatMoneySigned(month.allocated_minor / 100), "align-right");
    addCell(row, formatMoneySigned(month.invested_minor / 100), "align-right");
    addCell(row, formatMoneySigned((month.other_minor || 0) / 100), "align-right");
    addCell(row, formatMoneySigned(month.waiting_minor / 100), "align-right");
    return row;
  }));
}

function renderInvestWaiting() {
  const tracked = investmentBoxes();
  byId("invest-notice").replaceChildren(...[investmentNotice(true)].filter(Boolean));
  renderInvestmentFlow();
  byId("invest-waiting").closest(".stat").hidden = !sees("kasa"); // yatırım birikimi aile kasasının parçasıdır
  byId("invest-waiting").textContent = tracked.length ? formatMoneySigned(tracked.reduce((sum, a) => sum + a.balance_minor, 0) / 100) : "—";
  byId("invest-waiting-note").textContent = tracked.length
    ? `${tracked.map((a) => a.name).join(", ")} bakiyesi; alım girince buradan düşer`
    : "Aile Kasası'nda yatırım birikimine bir hesap bağlayın";
}

// Liste yıllar içinde uzar; başta yalnız son kayıtlar gösterilir.
const TRADE_PAGE = 12;
let showAllTrades = false;

function renderTrades() {
  const body = byId("trade-rows");
  body.replaceChildren();
  const trades = settings.trades || [];
  if (!trades.length) {
    const row = document.createElement("tr");
    addCell(row, "Henüz yatırım işlemi yok.", "muted-cell").colSpan = 6;
    body.appendChild(row);
  }
  byId("trades-footer").hidden = trades.length <= TRADE_PAGE;
  byId("trades-more").textContent = showAllTrades ? `Yalnız son ${TRADE_PAGE} kaydı göster` : `Tümünü göster (${trades.length} kayıt)`;
  (showAllTrades ? trades : trades.slice(0, TRADE_PAGE)).forEach((trade) => {
    const asset = (settings.assets || []).find((item) => item.id === trade.asset_id);
    if (!asset) return;
    const row = document.createElement("tr");
    const dateCell = addCell(row, formatDate(trade.trade_date));
    if (trade.trade_date > (settings.today || currentDateValue())) dateCell.appendChild(makeElement("span", "status-tag muted-tag", "günü gelince"));
    const nameCell = addCell(row, asset.name, "plan-category");
    const target = settings.accounts.find((account) => account.id === trade.moved_to_account_id);
    if (target) nameCell.appendChild(makeElement("small", "price-meta", `Para “${target.name}” hesabına geçti`));
    if (trade.note) nameCell.appendChild(makeElement("small", "price-meta", trade.note));
    addCell(row, TRADE_LABELS[trade.trade_type], "type-label");
    addCell(row, asset.asset_type === "nakit" && trade.quantity_micro ? formatMoney(trade.quantity_micro / 1e6) : SPLIT_TYPES.includes(trade.trade_type) ? `${trade.trade_type === "bonus" ? "+" : "−"}${formatQuantity(trade.quantity_micro)} adet`
      : trade.quantity_micro ? `${formatQuantity(trade.quantity_micro)} × ${formatUnitPrice(tradePrice(trade), asset.currency)}` : formatNative(trade.amount_minor, asset.currency), "align-right");
    addCell(row, trade.cash_try_minor ? formatMoneySigned(trade.cash_try_minor / 100) : "—", `align-right ${trade.cash_try_minor > 0 ? "amount-in" : "amount-out"}`);
    const actions = document.createElement("td");
    // Kapalı yıldaki kayıt değişmez; İşlemler listesindeki gibi düğme yerine bu yazılır.
    if ((settings.closings || []).some((closing) => closing.year === Number(trade.trade_date.slice(0, 4)))) actions.append(makeElement("span", "year-lock", "Kapalı yıl"));
    else if (editsOwner(assetOwner(asset))) actions.append(actionButton("Düzenle", `${formatDate(trade.trade_date)}, ${asset.name}, ${TRADE_LABELS[trade.trade_type]} kaydını düzenle`, () => openInvestDialog("trade", trade)),
      actionButton("Sil", `${formatDate(trade.trade_date)}, ${asset.name}, ${TRADE_LABELS[trade.trade_type]} kaydını sil`, () => deleteTrade(trade, asset)));
    row.appendChild(actions);
    body.appendChild(row);
  });
}


async function deleteTrade(trade, asset) {
  if (!await confirmAction(`${formatDate(trade.trade_date)} tarihli ${asset.name}: ${TRADE_LABELS[trade.trade_type].toLocaleLowerCase("tr-TR")} kaydı silinsin mi?${trade.moved_to_account_id ? " Birlikte girilen para aktarması da silinir." : ""}`)) return;
  try {
    await sendSettings("DELETE", "trades", trade.id);
    await refreshAfterSettingsChange();
    showToast("Yatırım işlemi silindi.");
  } catch (error) {
    showToast(error.message);
  }
}

// ---- Yatırım pencereleri ----
let investEditing = null;
function parseDecimal(raw, digits) {
  let text = String(raw).trim().replace(/\s|₺|TL|TRY|USD|EUR|GBP|\$|€|£/gi, "");
  if (!text) return NaN;
  text = localNumber(text);
  // "0.125" ondalık, "1.250" binliktir; "1,234.5" gibi karışık yazım kabul edilmez.
  if (/^([1-9]\d{0,2}(\.\d{3})+|\d+),\d+$/.test(text)) text = text.replace(/\./g, "").replace(",", ".");
  else if (/^[1-9]\d{0,2}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, "");
  if (!new RegExp(`^\\d+(\\.\\d{1,${digits}})?$`).test(text)) return NaN;
  return Number(text);
}
const toMinor = (raw) => { const v = parseDecimal(raw, 2); return Number.isNaN(v) ? NaN : Math.round(v * 100); };
// Kur binlerce lira olmaz: "42.123" yazımı kırk iki lira on iki kuruştur.
const toRate = (raw) => toMicro(LANG === "tr" && /^\s*\d{1,3}\.\d{3}\s*$/.test(String(raw)) ? String(raw).replace(".", ",") : raw);
const SPLIT_TYPES = ["bonus", "merge"];
const tradePrice = (trade) => trade.price_e10 || trade.price_minor * 1e8;
// Birim fiyat: kuruşa denk geliyorsa kuruş, daha ayrıntılıysa (fon, kripto) × 10^10 gönderilir.
function priceFields(raw) {
  const value = parseDecimal(raw, 10);
  if (Number.isNaN(value)) return { price_minor: NaN };
  const cents = Math.round(value * 100);
  return Math.abs(cents / 100 - value) < 1e-12 ? { price_minor: cents } : { price_e10: Math.round(value * 1e10) };
}
const unitText = (value) => new Intl.NumberFormat(NUM_LOCALE, { maximumFractionDigits: 10 }).format(value);
// Yazılan sayılar geri okunur; yanlış yere konan nokta burada fark edilir.
function amountText(quantity, price, total, currency, rate) {
  const lira = currency !== familyCurrency && rate > 0 ? ` (${unitText(rate / 1e6)} kurla ${formatMoney(total * rate / 1e8)})` : "";
  return `${formatQuantity(quantity)} adet × ${unitText(price)} ${currency === "TRY" ? "TL" : currency}, toplam ${formatNative(total, currency)}${lira}.`;
}
const toMicro = (raw) => { const v = parseDecimal(raw, 6); return Number.isNaN(v) ? NaN : Math.round(v * 1e6); };

function fillSelect(select, rows, label, empty) {
  select.replaceChildren();
  if (empty) select.add(new Option(empty, ""));
  rows.forEach((row) => select.add(new Option(label(row), String(row.id))));
}

function fillAssetAccountOptions(asset, selected = "") {
  const owner = byId("asset-owner").value;
  const account = byId("asset-account");
  const label = (item) => (item.owner_member_id ? item.name : inLanguage("{0} (ortak hesap)", item.name)) + (item.active ? "" : " (pasif)");
  fillSelect(account, settings.accounts.filter((a) => {
    const sameOwner = !a.owner_member_id || String(a.owner_member_id) === owner;
    const original = asset && a.id === asset.account_id && String(asset.owner_member_id || "") === owner;
    return original || (sameOwner && !fxRestrictedLink(a) && a.active && a.kind && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer"));
  }), label, "Hesaba bağlı değil");
  account.value = [...account.options].some((option) => option.value === selected) ? selected : "";
}

function openInvestDialog(mode, row) {
  // Yatırım işlemi düzenlenirken kimlik işlemindir; varlık penceresinde varlığındır.
  investEditing = { mode, id: row ? (mode === "trade" ? row.id : row.asset_id || row.id) : null };
  const form = byId("invest-form");
  form.reset();
  byId("invest-error").hidden = true;
  form.querySelectorAll("[data-mode]").forEach((section) => {
    const show = section.dataset.mode === mode;
    section.hidden = !show;
    section.querySelectorAll("input, select").forEach((field) => { field.disabled = !show; });
  });
  const assets = (settings.assets || []).filter((asset) => (asset.active || (mode === "trade" && row && row.asset_id === asset.id)) && editsOwner(assetOwner(asset)));
  byId("invest-delete").hidden = true;
  if (mode === "asset") {
    byId("invest-title").textContent = row ? "Varlığı düzenle" : "Varlık ekle";
    const asset = row ? (settings.assets || []).find((item) => item.id === investEditing.id) : null;
    // Şimdiki sahip ve hesap pasif olsa da listede kalır; yoksa kaydederken boşalırdı.
    const label = (item) => `${item.name}${item.active ? "" : " (pasif)"}`;
    fillSelect(byId("asset-owner"), settings.members.filter((m) => (m.active && controlsOwner(m.id)) || (asset && m.id === asset.owner_member_id)), label, canManage() || (asset && !asset.owner_member_id) ? "Aile (ortak)" : "");
    // Bağlı hesap seçenekleri seçilen sahibe göre aşağıda doldurulur.
    byId("asset-name").value = asset ? asset.name : "";
    byId("asset-symbol").value = asset && asset.symbol ? asset.symbol : "";
    byId("asset-type").value = asset ? asset.asset_type : "fon";
    byId("asset-gold").value = "";
    byId("asset-currency").value = asset ? asset.currency : familyCurrency;
    byId("asset-currency").disabled = Boolean(asset && asset.used);
    byId("asset-owner").value = asset ? String(asset.owner_member_id || "") : canManage() ? "" : String(viewerId());
    fillAssetAccountOptions(asset, asset && asset.account_id ? String(asset.account_id) : "");
    byId("asset-active").checked = asset ? Boolean(asset.active) : true;
    byId("asset-price-source").value = asset ? asset.price_source || "elle" : defaultPriceSource();
    byId("asset-price-code").value = asset && asset.price_code ? asset.price_code : "";
    byId("asset-price-code").dataset.suggested = "";
    byId("asset-price-source").dataset.touched = asset ? "1" : "";
    applyPriceSource(false);
    byId("asset-active-field").hidden = !asset;
    byId("asset-first").hidden = Boolean(asset);
    byId("asset-first").querySelectorAll("input").forEach((field) => { field.disabled = Boolean(asset); });
    byId("first-date").value = currentDateValue();
    byId("first-date").max = currentDateValue();
    if (!asset) {
      // Yeni varlık, yatırım payının tutulduğu hesaba bağlı gelir.
      const investment = savingCategories().find((c) => c.behavior === "investment_allocation");
      const box = investment && boxAccounts(investment).find((a) => a.active && !fxForeignAccount(a) && a.kind !== "kredi_karti" && mayRecordFrom(a.id, "transfer"));
      if (box && [...byId("asset-account").options].some((option) => option.value === String(box.id))) byId("asset-account").value = String(box.id);
    }
    applyAssetType();
    if (asset) {
      byId("invest-delete").hidden = !asset.active;
      byId("invest-delete").textContent = asset.used ? "Pasifleştir" : "Sil";
    }
  }
  if (mode === "trade") {
    byId("invest-title").textContent = row ? "Yatırım işlemini düzenle" : "Alım / satım gir";
    fillSelect(byId("trade-asset"), assets, (a) => `${a.name} (${a.currency})`);
    byId("trade-date").value = currentDateValue();
    byId("trade-target").replaceChildren();
    if (row) fillTrade(row);
    applyTradeType();
  }
  if (mode === "price") {
    byId("invest-title").textContent = "Fiyat ya da kur gir";
    byId("price-kind").querySelector('option[value="asset"]').disabled = !assets.length;
    byId("price-kind").querySelector('option[value="fx"]').disabled = !canManage();
    byId("price-date").max = currentDateValue();
    fillSelect(byId("price-asset"), assets.filter((a) => a.asset_type !== "nakit"), (a) => `${a.name} (${a.currency})`);
    byId("price-date").value = currentDateValue();
    applyPriceKind();
  }
  const dialog = byId("invest-dialog");
  if (!assets.length && mode === "price" && !canManage()) {
    showToast("Fiyatını girebileceğiniz bir varlık yok.");
    return;
  } else if (!assets.length && mode === "price") {
    byId("price-kind").value = "fx";
    applyPriceKind();
  } else if (!assets.length && mode !== "asset") {
    showToast("Önce \"Varlık ekle\" ile bir varlık tanımlayın.");
    return;
  }
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function fillTrade(trade) {
  const amount = (minor) => (minor ? formatSigned(minor / 100) : "");
  byId("trade-asset").value = String(trade.asset_id);
  byId("trade-type").value = trade.trade_type;
  byId("trade-date").value = trade.trade_date;
  byId("trade-quantity").value = trade.quantity_micro ? formatQuantity(trade.quantity_micro) : "";
  byId("trade-price").value = tradePrice(trade) ? unitText(tradePrice(trade) / 1e10) : "";
  byId("trade-amount").value = amount(trade.amount_minor);
  byId("trade-fee").value = amount(trade.fee_minor);
  byId("trade-fx").value = SPLIT_TYPES.includes(trade.trade_type) ? "" : unitText(trade.fx_rate_micro / 1e6);
  byId("trade-note").value = trade.note || "";
}

function selectedTradeAsset() {
  return (settings.assets || []).find((asset) => String(asset.id) === byId("trade-asset").value);
}

function applyTradeType() {
  const type = byId("trade-type").value;
  const asset = selectedTradeAsset();
  const priced = type === "buy" || type === "sell";
  const split = SPLIT_TYPES.includes(type);  // yalnız adet değişir; para hareketi yoktur
  // Nakitte adet, tutarın kendisidir; birim fiyat hep 1 TL.
  const cash = asset?.asset_type === "nakit";
  byId("trade-quantity-label").textContent = split ? (type === "bonus" ? "Eklenen adet" : "Azalan adet") : cash ? `Tutar (${curName()})` : "Adet";
  byId("trade-price-field").hidden = cash || split;
  // Nakitte ve elde tutulan dövizde birim fiyat 1'dir. Başka varlığa geçilince yalnız kendiliğinden yazılan 1 silinir.
  const price = byId("trade-price");
  const foreignCash = asset?.asset_type === "doviz" && asset.currency !== familyCurrency;
  if (cash || (foreignCash && priced && !price.value)) {
    price.value = price.dataset.unit = "1";
  } else if (price.dataset.unit && !foreignCash) {
    if (price.value === "1") price.value = "";
    price.dataset.unit = "";
  }
  byId("trade-qty-row").hidden = !priced && !split;
  byId("trade-quantity").required = priced || split;
  byId("trade-price").required = priced;
  byId("trade-amount-field").hidden = priced || split;
  byId("trade-amount").required = !priced && !split;
  byId("trade-fee-field").hidden = type === "fee" || split || (cash && priced);
  const foreign = asset && asset.currency !== familyCurrency && !split;
  byId("trade-fx-field").hidden = !foreign;
  byId("trade-fx").required = Boolean(foreign);
  byId("trade-amount").placeholder = asset ? `Tutar (${asset.currency})` : "";
  fillTradeTarget(asset, type);
  updateTradeSummary();
}

// Satış ve temettü parası, istenirse aynı kayıtla başka hesaba geçer; ayrıca transfer girilmez.
const PAYING_TYPES = ["sell", "dividend"];
const originalTarget = () => (settings.trades || []).find((trade) => trade.id === investEditing?.id)?.moved_to_account_id || null;

function fillTradeTarget(asset, type) {
  const select = byId("trade-target");
  const source = settings.accounts.find((a) => a.id === asset?.account_id);
  const kept = originalTarget();
  // Pencere yeni açıldığında kayıtlı hesap, sonra kullanıcının son seçimi korunur.
  const chosen = select.options.length ? select.value : String(kept || "");
  const shown = Boolean(source) && PAYING_TYPES.includes(type) && mayRecordFrom(source.id, "transfer");
  byId("trade-target-field").hidden = !shown;
  if (!shown) return;
  fillSelect(select, settings.accounts.filter((a) => a.id !== source.id && ((a.active && !fxForeignAccount(a) && a.kind !== "kredi_karti" && !a.name_hidden) || a.id === kept)),
    (a) => a.name, `${source.name} hesabında kalsın`);
  select.value = chosen;
  if (select.selectedIndex < 0) select.value = "";
}

const heldQuantity = (asset) => portfolioData.assets.find((row) => row.asset_id === asset?.id)?.quantity_micro || 0;

byId("trade-sell-all").addEventListener("click", () => {
  byId("trade-quantity").value = formatQuantity(heldQuantity(selectedTradeAsset()));
  updateTradeSummary();
});

function updateTradeSummary() {
  const asset = selectedTradeAsset();
  const type = byId("trade-type").value;
  const selling = Boolean(asset) && !investEditing?.id && type === "sell";
  byId("trade-held").hidden = !selling;
  if (!asset) return;
  if (selling) {
    byId("trade-held-text").textContent = asset.asset_type === "nakit" ? `Nakit olarak duran: ${formatMoney(heldQuantity(asset) / 1e6)}.` : `Elinizde ${formatQuantity(heldQuantity(asset))} adet var.`;
    byId("trade-sell-all").hidden = !heldQuantity(asset);
  }
  const q = toMicro(byId("trade-quantity").value), p = parseDecimal(byId("trade-price").value, 10);
  const rate = asset.currency === familyCurrency ? 1e6 : toRate(byId("trade-fx").value);
  const fee = byId("trade-fee").value ? toMinor(byId("trade-fee").value) : 0;
  if ((type === "buy" || type === "sell") && !Number.isNaN(q) && !Number.isNaN(p) && !Number.isNaN(fee)) {
    const gross = Math.round(q * p / 1e4);
    const account = settings.accounts.find((a) => a.id === asset.account_id);
    const target = byId("trade-target-field").hidden ? null : settings.accounts.find((a) => String(a.id) === byId("trade-target").value);
    const effect = type === "sell" && target ? ` ${formatMoney(Math.round((gross - fee) * rate / 1e6) / 100)} “${target.name}” hesabına geçer.` : account ? ` Para “${account.name}” hesabı${type === "buy" ? "ndan düşer" : "na girer"}.` : "";
    // Hesapta görünen nakitten büyük alım uyarılır.
    const cost = Math.round((gross + fee) * rate / 1e6);
    const short = type === "buy" && !investEditing?.id && account?.track_balance && typeof account.balance_minor === "number" && cost > account.balance_minor
      ? ` Dikkat: hesapta ${formatMoneySigned(account.balance_minor / 100)} görünüyor; alım bundan büyük.` : "";
    // Her cümle ayrı yazı düğümüdür; İngilizce çeviri cümle cümle yapılır.
    byId("trade-summary").replaceChildren(amountText(q, p, gross, asset.currency, rate), fee ? ` Masraf ${formatNative(fee, asset.currency)}.` : "", effect, short);
  } else if (SPLIT_TYPES.includes(type)) {
    byId("trade-summary").textContent = type === "bonus"
      ? "Bedelsiz pay ya da bölünmeyle eklenen adedi girin (100 adet %100 bedelsizde 100). Tarih olarak payların bölündüğü günü yazın. Maliyet ve hesap bakiyesi değişmez."
      : "Hisse birleştirmede azalan adedi girin (100 adet 10 adede inerse 90). Tarih olarak borsadaki birleşme gününü yazın. Maliyet ve hesap bakiyesi değişmez.";
  } else {
    byId("trade-summary").textContent = "";
  }
}

function applyPriceKind() {
  const fx = byId("price-kind").value === "fx";
  byId("price-asset-field").hidden = fx;
  byId("price-asset").disabled = fx;
  byId("price-currency-field").hidden = !fx;
  byId("price-currency").disabled = !fx;
  const asset = (settings.assets || []).find((a) => String(a.id) === byId("price-asset").value);
  updatePriceSummary();
  byId("price-value-label").textContent = fx ? `1 birim kaç ${curName()}` : `Birim fiyat${asset ? ` (${asset.currency})` : ""}`;
}

function updatePriceSummary() {
  const fx = byId("price-kind").value === "fx";
  const raw = byId("price-value").value;
  const value = fx ? toRate(raw) / 1e6 : parseDecimal(raw, 10);
  const code = fx ? byId("price-currency").value : "";
  const latest = fx ? ((portfolioData.fx_latest || {})[code] || {}).rate_micro / 1e6 : NaN;
  const far = value > 0 && latest > 0 && (value > latest * 1.5 || value < latest / 1.5) ? ` Son kur ${unitText(latest)} idi; sayıyı kontrol edin.` : "";
  const asset = (settings.assets || []).find((a) => String(a.id) === byId("price-asset").value);
  byId("price-summary").textContent = !(value > 0) ? "" : fx ? `1 ${code} = ${unitText(value)} ${curName()} olarak kaydedilir.${far}`
    : `Birim fiyat ${unitText(value)} ${asset && asset.currency !== familyCurrency ? asset.currency : curName()} olarak kaydedilir.`;
}

const investError = (message) => showProblem("invest-error", message);

const INVEST_FIELDS = { quantity_micro: ["Adet", 6], price_minor: ["Birim fiyat", 10], amount_minor: ["Tutar", 2], fee_minor: ["Masraf", 2], fx_rate_micro: ["Kur", 6] };
// Okunamayan ilk alanı adıyla söyler.
function wrongFields(body) {
  const key = Object.keys(INVEST_FIELDS).find((name) => Number.isNaN(body[name]));
  if (!key) return "";
  const [label, digits] = INVEST_FIELDS[key];
  return `${label} okunamadı: 1.234,56 biçiminde girin; virgülden sonra en çok ${digits} hane olabilir.`;
}

async function submitInvest(event) {
  event.preventDefault();
  const { mode, id } = investEditing;
  try {
    if (mode === "asset") {
      const body = {
        name: byId("asset-name").value.trim(),
        symbol: byId("asset-symbol").value.trim() || null,
        asset_type: byId("asset-type").value,
        owner_member_id: byId("asset-owner").value ? Number(byId("asset-owner").value) : null,
        account_id: byId("asset-account").value ? Number(byId("asset-account").value) : null,
        price_source: byId("asset-price-source").value,
        price_code: byId("asset-price-source").value === "elle" ? null : byId("asset-price-code").value.trim()
      };
      if (!byId("asset-currency").disabled) body.currency = byId("asset-currency").value;
      if (id) body.active = byId("asset-active").checked;
      if (!id && (byId("first-quantity").value.trim() || byId("first-price").value.trim())) {
        const first = {
          trade_date: byId("first-date").value,
          quantity_micro: toMicro(byId("first-quantity").value),
          ...priceFields(byId("first-price").value),
          fee_minor: byId("first-fee").value ? toMinor(byId("first-fee").value) : 0
        };
        if (byId("asset-currency").value !== familyCurrency) first.fx_rate_micro = toRate(byId("first-fx").value);
        // Boş bırakılan kur "okunamadı" değil "girilmedi" diye söylenir.
        const currency = byId("asset-currency").value;
        const wrong = currency !== familyCurrency && !byId("first-fx").value.trim() ? `Alış günündeki kuru girin: 1 ${currency} kaç ${curName()} idi?` : wrongFields(first);
        if (wrong || !first.trade_date) {
          investError(wrong || "Alış tarihini girin ya da adet ile fiyatı boş bırakın.");
          return;
        }
        body.first_trade = first;
      }
      const before = (settings.assets || []).find((item) => item.id === id);
      const saved = await sendSettings(id ? "PUT" : "POST", "assets", id, body);
      // Kaynağı yeni seçilen varlığın fiyatı beklemeden alınır; alınamazsa neden Yatırımlar'da yazar.
      if (settings.market_enabled !== false && body.price_source !== "elle" && (!before || before.price_source !== body.price_source || before.price_code !== body.price_code)) {
        // Pencere açık beklerken ikinci kez "Kaydet", kaydedilen varlığı "zaten var" diye reddettirirdi.
        const release = holdButtons(...[event.submitter].filter(Boolean));
        await postMarket(`api/prices/fetch?auto=1&asset=${saved.id}`, false).catch(() => {}).finally(release);
      }
    } else if (mode === "trade") {
      const asset = selectedTradeAsset();
      const type = byId("trade-type").value;
      const body = { asset_id: asset.id, trade_type: type, trade_date: byId("trade-date").value, note: byId("trade-note").value.trim() || null };
      const split = SPLIT_TYPES.includes(type);
      if (split) {
        body.quantity_micro = toMicro(byId("trade-quantity").value);
      } else if (type === "buy" || type === "sell") {
        body.quantity_micro = toMicro(byId("trade-quantity").value);
        Object.assign(body, priceFields(byId("trade-price").value));
      } else {
        body.amount_minor = toMinor(byId("trade-amount").value);
      }
      body.fee_minor = type !== "fee" && !split && byId("trade-fee").value ? toMinor(byId("trade-fee").value) : 0;
      if (asset.currency !== familyCurrency && !split) body.fx_rate_micro = toRate(byId("trade-fx").value);
      const target = byId("trade-target-field").hidden ? null : Number(byId("trade-target").value) || null;
      // Değişmeyen hedef gönderilmez; göremediğiniz bir aktarma yanlışlıkla silinmesin.
      if (target !== originalTarget()) body.move_to_account_id = target;
      const wrong = wrongFields(body);
      if (wrong) {
        investError(wrong);
        return;
      }
      await sendSettings(id ? "PUT" : "POST", "trades", id, body);
    } else {
      const fx = byId("price-kind").value === "fx";
      const price = priceFields(byId("price-value").value);
      const value = fx ? toRate(byId("price-value").value) : price.price_e10 || price.price_minor;
      if (Number.isNaN(value) || value <= 0) {
        investError("Değeri 1.234,56 biçiminde, sıfırdan büyük girin.");
        return;
      }
      const response = await fetch(fx ? "api/fx" : "api/prices", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(fx
          ? { currency: byId("price-currency").value, rate_date: byId("price-date").value, rate_micro: value }
          : { asset_id: Number(byId("price-asset").value), price_date: byId("price-date").value, ...price })
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || "Kaydedilemedi.");
    }
    byId("invest-dialog").close();
    await refreshAfterSettingsChange();
    showToast({ asset: "Varlık kaydedildi.", trade: "Yatırım işlemi kaydedildi.", price: "Fiyat kaydedildi." }[mode]);
  } catch (error) {
    investError(error.message);
  }
}
