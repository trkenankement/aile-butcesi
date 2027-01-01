// Arayüz Türkçe yazılır. İngilizce seçiliyse ekrandaki metinler en.js sözlüğünden çevrilir; sözlüğü js/tema.js ister.
// Tarayıcı saklamayı engelliyorsa (çerezler kapalı) uygulama yine açılır; seçimler yalnız sayfa açıkken hatırlanır.
function openStore(read) {
  try {
    const store = read();
    store.getItem("lang");
    return store;
  } catch {
    const kept = new Map();
    return { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => { kept.set(key, String(value)); }, removeItem: (key) => { kept.delete(key); } };
  }
}
const deviceStore = openStore(() => localStorage);
const tabStore = openStore(() => sessionStorage);
// İngilizce sözlük indirilemediyse uygulama Türkçe açılır; seçim saklı kalır, sonraki açılışta yeniden denenir.
const LANG = (deviceStore.getItem("lang") || ((navigator.language || "tr").toLowerCase().startsWith("tr") ? "tr" : "en")) === "en" && window.EN_TEXT ? "en" : "tr";
const NUM_LOCALE = LANG === "en" ? "en-US" : "tr-TR";
const DATE_LOCALE = LANG === "en" ? "en-GB" : "tr-TR";
// İngilizcede sayı 1,234.56 yazılır; ayrıştırıcılar Türkçe biçimi bekler (ve tersi).
const localNumber = (raw) => (LANG === "en" ? String(raw).replace(/[.,]/g, (mark) => (mark === "." ? "," : ".")) : String(raw));
// Kullanıcının yazdığı adlar; kalıba benzese de çevrilmez ("Ortak ev hesabı").
const userNames = new Set();
// Kayda yazılacak hazır metin, seçili dilde: inLanguage("{0} iadesi", ad).
const inLanguage = (text, ...values) => ((LANG === "en" && window.EN_TEXT[text]) || text).replace(/\{(\d+)\}/g, (whole, index) => values[index] ?? "");

document.querySelectorAll(".lang-select").forEach((select) => {
  select.value = LANG;
  select.addEventListener("change", () => {
    if (select.value === LANG) return;
    // Do not reload over a dirty dialog or unsaved scenario decisions.
    if (document.querySelector("dialog[open][data-dirty]") ||
        (typeof scenarioDirty === "function" && scenarioDirty())) {
      select.value = LANG;
      showToast("Kaydedilmemiş değişiklikler var. Dil değiştirmeden önce kaydedin veya vazgeçin.");
      return;
    }
    deviceStore.setItem("lang", select.value);
    window.location.reload();
  });
});

let translateQuestion = (message) => String(message);

if (LANG === "en") {
  document.documentElement.lang = "en";
  const exact = new Map(Object.entries(window.EN_TEXT));
  const escape = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const patterns = [];
  exact.forEach((english, turkish) => {
    if (!/\{\d+\}/.test(turkish)) return;
    const literals = turkish.split(/\{\d+\}/);
    const anchor = literals.reduce((a, b) => (b.length > a.length ? b : a), "");
    if (literals.join("").replace(/[^A-Za-zÇĞİÖŞÜçğıöşü]/g, "").length < 2) return;
    const order = [...turkish.matchAll(/\{(\d+)\}/g)].map((match) => match[1]);
    patterns.push({ anchor, order, english, size: literals.join("").length, several: literals.some((part) => /[.!?] /.test(part)), regex: new RegExp(`^${literals.map(escape).join("([\\s\\S]*?)")}$`) });
  });
  patterns.sort((a, b) => b.size - a.size);
  const cache = new Map();
  const MONTHS = new Set(["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]);
  // Cümlelere ayırır: [cümle, boşluk, cümle, ...]. Geriye bakış (?<=) kullanılmaz; eski iPhone tarayıcısı betiği hiç okuyamaz.
  const sentences = (text, ending) => text.replace(ending, "$1\u0001$2\u0001").split("\u0001");
  const find = (text, depth) => {
    if (exact.has(text)) return exact.get(text);
    // "Dönem: … | Brüt: … | Net: …": her bölüm kendi başına çevrilir.
    if (text.includes(" | ")) return text.split(" | ").map((part) => translate(part, depth + 1)).join(" | ");
    // Hata iletisi cümleye katılırken sonuna nokta alır; sözlükte noktasız durur.
    // "Kaydedilemedi: …": baştaki bölüm sözlükteyse önce ayrılır; yoksa sonrasını bir kalıp yutabilir.
    const prefixed = /^([^:{}]{3,60}): ([\s\S]+)$/.exec(text);
    if (prefixed) {
      const wrapper = window.EN_TEXT[`${prefixed[1]}: {0}`];
      if (wrapper) return wrapper.replace("{0}", () => translate(prefixed[2], depth + 1));
      if (exact.has(prefixed[1])) return `${exact.get(prefixed[1])}: ${translate(prefixed[2], depth + 1)}`;
    }
    const bare = /[^.]\.$/.test(text) ? text.slice(0, -1) : null;
    const single = bare !== null && !/[.!?] /.test(text);
    if (bare !== null && exact.has(bare)) return `${exact.get(bare)}.`;
    // "Ocak 2026", "31 Ocak 2026"
    const dated = /^(\d{1,2} )?(\p{Lu}\p{Ll}+) (\d{4})$/u.exec(text);
    if (dated && MONTHS.has(dated[2])) return `${dated[1] || ""}${exact.get(dated[2])} ${dated[3]}`;
    if (depth > 3) return null;
    for (const pattern of patterns) {
      if (!text.includes(pattern.anchor)) continue;
      const match = pattern.regex.exec(text);
      const short = match || bare === null || !(single || pattern.several) ? null : pattern.regex.exec(bare);
      if (!match && !short) continue;
      const values = {};
      pattern.order.forEach((key, index) => { values[key] = translate((match || short)[index + 1], depth + 1); });
      return pattern.english.replace(/\{(\d+)\}/g, (whole, key) => values[key] ?? "") + (short ? "." : "");
    }
    // Bütün cümleye uyan kalıp yoksa noktasız haline bakılır; önce bakılsaydı cümle virgülden bölünüp yarım çevrilirdi.
    if (single) {
      const found = find(bare, depth + 1);
      if (found) return `${found}.`;
    }
    // Sözlükteki birkaç cümlelik yazının ardına başka cümle eklenmiş olabilir.
    for (const end of text.matchAll(/[.!?] /g)) {
      const head = exact.get(text.slice(0, end.index + 1));
      if (head) return `${head} ${translate(text.slice(end.index + 2), depth + 1)}`;
    }
    // Birleştirilmiş yazılar: cümleler, sonra virgül, noktalı virgül, iki nokta ve okla ayrılan parçalar.
    for (const pieces of [sentences(text, /([.!?])(\s+)(?=[A-ZÇĞİÖŞÜ0-9“"])/g), text.split(/(; |, | → |: )/)]) {
      if (pieces.length < 2) continue;
      const parts = pieces.map((piece, index) => (index % 2 ? piece : translate(piece, depth + 1)));
      if (parts.some((part, index) => part !== pieces[index])) return parts.join("");
    }
    // Küçük harfe çevrilip cümleye katılan adlar ("alım", "satış").
    const capital = text.charAt(0).toLocaleUpperCase("tr-TR") + text.slice(1);
    return capital !== text && exact.has(capital) ? exact.get(capital).toLowerCase() : null;
  };
  function translate(text, depth = 0) {
    if (!/[A-Za-zÇĞİÖŞÜçğıöşü%]/.test(text)) return text;
    const [, before, body, after] = /^(\s*)([\s\S]*?)(\s*)$/.exec(text);
    let result = cache.get(body);
    if (result === undefined) {
      let core = body.replace(/\s+/g, " ");
      const held = [];
      // Ad yalnız tam sözcükken korunur ("Maaş" adlı kayıt "Maaşın" sözcüğünü bölmez); sözlükte aynen bulunan cümleye dokunulmaz.
      const protect = (piece) => {
        [...userNames].filter((name) => piece.includes(name)).sort((a, b) => b.length - a.length).forEach((name) => {
          // Geriye bakış (?<!) kullanılmaz: eski iPhone tarayıcılarında hata verip çeviriyi durdurur.
          piece = piece.replace(new RegExp(`(^|[^\\p{L}\\p{N}])${escape(name)}(?![\\p{L}\\p{N}])`, "gu"), (whole, before) => `${before}\u0002${held.push(name) - 1}\u0002`);
        });
        return piece;
      };
      if (depth === 0 && !exact.has(core)) core = sentences(core, /([.!?])( )/g).map((piece) => (exact.has(piece) ? piece : protect(piece))).join("");
      const original = core;
      result = (find(core, depth) ?? core).replace(/%(\d+(?:[.,]\d+)?)/g, "$1%");
      result = result === original ? body : result.replace(/\u0002(\d+)\u0002/g, (whole, index) => held[index] ?? whole);
      if (depth === 0 && cache.size < 20000) cache.set(body, result);
    }
    return before + result + after;
  }
  const ATTRIBUTES = ["placeholder", "aria-label", "title", "alt", "data-label"];
  const skipped = (element) => element && /^(SCRIPT|STYLE|TEXTAREA)$/.test(element.tagName);
  const text = (node) => {
    if (skipped(node.parentElement)) return;
    // Aynı Türkçe sözcüğün başka anlamı varsa ("Açık": görünümde aydınlık) karşılığı öğenin kendisinde yazar.
    const next = node.parentElement?.dataset?.en ?? translate(node.nodeValue);
    if (next === node.nodeValue) return;
    const option = node.parentElement?.tagName === "OPTION" ? node.parentElement : null;
    if (option && !option.hasAttribute("value")) option.value = option.value;
    node.nodeValue = next;
  };
  const attribute = (element, name) => {
    const value = element.getAttribute(name);
    if (!value) return;
    const next = translate(value);
    if (next !== value) element.setAttribute(name, next);
  };
  const walk = (root) => {
    if (root.nodeType === Node.TEXT_NODE) return text(root);
    if (root.nodeType !== Node.ELEMENT_NODE) return;
    ATTRIBUTES.forEach((name) => attribute(root, name));
    root.childNodes.forEach(walk);
  };
  walk(document.documentElement);
  new MutationObserver((changes) => changes.forEach((change) => {
    if (change.type === "childList") change.addedNodes.forEach(walk);
    else if (change.type === "characterData") text(change.target);
    else attribute(change.target, change.attributeName);
  })).observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES });
  // Sunucudan gelen adlar ekrana yazılmadan önce öğrenilir.
  const NAME_KEYS = new Set(["name", "title", "member", "account", "targetAccount", "owner_name", "note"]);
  // Uygulamanın kendi yazdığı açıklamalar ad sayılmaz; yoksa İngilizce ekranda Türkçe kalırlardı.
  const GENERATED = / (birikimi|iadesi|için birikim|için ayrılan|borç ödemesi)$/;
  const learn = (value, key) => {
    if (typeof value === "string") {
      if (NAME_KEYS.has(key) && value.length > 2 && !exact.has(value) && !userNames.has(value) && (key === "name" || !GENERATED.test(value))) {
        userNames.add(value);
        cache.clear();
      }
    } else if (value && typeof value === "object") {
      Object.entries(value).forEach(([childKey, child]) => learn(child, childKey));
    }
  };
  const request = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const response = await request(...args);
    if (/api\/(settings|transactions|portfolio)/.test(String(args[0])) && response.ok && response.status !== 304) {
      try { learn(await response.clone().json()); } catch { /* gövde yoksa öğrenilecek ad da yok */ }
    }
    return response;
  };
  // Translate multiline warnings consistently for the application dialog and other prompts.
  translateQuestion = (message) => {
    const lines = String(message).split("\n").map((line) => translate(line)).join("\n");
    const whole = translate(String(message).replace(/\s*\n\s*/g, " "));
    const left = (text) => (text.match(/[çğışİ]/g) || []).length;
    return left(whole) < left(lines) ? whole : lines;
  };
  ["confirm", "alert", "prompt"].forEach((name) => {
    const original = window[name].bind(window);
    window[name] = (message, ...rest) => original(translateQuestion(message), ...rest);
  });
  // Alanın altında çıkan tarayıcı uyarısı da çevrilir.
  [window.HTMLInputElement, window.HTMLSelectElement].forEach((type) => {
    const original = type?.prototype?.setCustomValidity;
    if (original) type.prototype.setCustomValidity = function (message) { original.call(this, message ? translate(String(message)) : ""); };
  });
}
