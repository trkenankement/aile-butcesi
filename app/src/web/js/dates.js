// Tarih alanları. Tarayıcının kendi kutusu tarayıcı diline uyar (ay/gün/yıl çıkabilir); burada her yerde gün/ay/yıl yazılır.
// Asıl <input type="date"> yerinde kalır: değeri YYYY-MM-DD'dir, kodun geri kalanı onu okur; takvim simgesi odur.

function parseTypedDate(text) {
  const parts = text.trim().match(/^(\d{1,2})[/.\-\s](\d{1,2})[/.\-\s](\d{4})$/) || text.trim().match(/^(\d{2})(\d{2})(\d{4})$/);
  if (!parts) return "";
  const [day, month, year] = parts.slice(1).map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  if (year < 1000 || date.getUTCMonth() !== month - 1 || date.getUTCDate() !== day) return "";
  return date.toISOString().slice(0, 10);
}

function setupDateField(native) {
  const value = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
  const text = document.createElement("input");
  text.type = "text";
  text.id = `${native.id}-text`;
  text.className = `${native.className} date-text`.trim();
  text.placeholder = "gg/aa/yyyy";
  text.inputMode = "numeric";
  text.autocomplete = "off";
  text.maxLength = 10;
  text.required = native.required;
  document.querySelector(`label[for="${native.id}"]`)?.setAttribute("for", text.id);
  const wrap = makeElement("span", "date-field");
  native.replaceWith(wrap);
  native.classList.add("date-native");
  native.tabIndex = -1;
  native.title = "Takvimden seç";
  native.setAttribute("aria-hidden", "true");
  wrap.append(text, icon("calendar", "date-icon"), native);

  const check = () => {
    const iso = parseTypedDate(text.value);
    let message = "";
    if (text.value && !iso) message = "Tarihi gün/ay/yıl olarak yazın, örneğin 05/01/2026";
    else if (iso && native.min && iso < native.min) message = `En erken ${formatDate(native.min)} yazılabilir`;
    else if (iso && native.max && iso > native.max) message = `En geç ${formatDate(native.max)} yazılabilir`;
    text.setCustomValidity(message);
  };
  const show = () => {
    const iso = value.get.call(native);
    text.value = iso ? formatDate(iso) : "";
    check();
  };
  Object.defineProperty(native, "value", {
    configurable: true,
    get() { return value.get.call(this); },
    set(next) { value.set.call(this, next); show(); }
  });
  const announce = (type) => native.dispatchEvent(new Event(type, { bubbles: true }));

  text.addEventListener("input", (event) => {
    event.stopPropagation();
    // Eğik çizgi kendiliğinden konur; silerken karışılmaz.
    const adding = !(event.inputType || "").startsWith("delete");
    if (adding && text.selectionStart === text.value.length && /^(\d{2}|\d{2}\/\d{2})$/.test(text.value)) text.value += "/";
    const iso = parseTypedDate(text.value);
    check();
    // Yarım yazılmış tarih eski değeri silmez; kaydetmeyi alanın uyarısı durdurur.
    if ((iso || !text.value) && iso !== value.get.call(native)) {
      value.set.call(native, iso);
      announce("input");
    }
  });
  text.addEventListener("change", (event) => {
    event.stopPropagation();
    if (parseTypedDate(text.value) || !text.form) show();
    announce("change");
  });
  native.addEventListener("input", (event) => { if (event.isTrusted) show(); });
  native.addEventListener("change", (event) => { if (event.isTrusted) show(); });
  native.addEventListener("click", () => {
    try { native.showPicker(); } catch { /* eski tarayıcı takvimi kendisi açar */ }
  });
  native.form?.addEventListener("reset", () => setTimeout(show));
  new MutationObserver(() => { text.disabled = native.disabled; check(); })
    .observe(native, { attributes: true, attributeFilter: ["min", "max", "disabled"] });
  text.disabled = native.disabled;
  show();
}

document.querySelectorAll('input[type="date"]').forEach(setupDateField);
