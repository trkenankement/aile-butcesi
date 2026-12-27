// Açık, koyu ya da cihaza uyan görünüm; seçim bu tarayıcıda saklanır.
// Stil dosyalarından önce çalışır ki koyu görünümde sayfa beyaz açılıp kararmasın.

const THEMES = ["auto", "light", "dark"];
const THEME_KEY = "gorunum";
const darkDevice = window.matchMedia("(prefers-color-scheme: dark)");

// Depolamaya izin vermeyen tarayıcıda seçim yalnız sayfa açıkken geçerlidir.
let themeChoice = "auto";
try {
  const saved = localStorage.getItem(THEME_KEY);
  if (THEMES.includes(saved)) themeChoice = saved;
} catch { /* saklanmış seçim okunamadı */ }

const themeFor = (choice, deviceIsDark) => (choice === "auto" ? (deviceIsDark ? "dark" : "light") : choice);

function applyTheme(theme = themeFor(themeChoice, darkDevice.matches)) {
  document.documentElement.setAttribute("data-bs-theme", theme);
}

function chooseTheme(choice) {
  themeChoice = THEMES.includes(choice) ? choice : "auto";
  try {
    localStorage.setItem(THEME_KEY, themeChoice);
  } catch { /* seçim bu sayfayla sınırlı kalır */ }
  applyTheme();
}

applyTheme();
darkDevice.addEventListener("change", () => applyTheme());
// Kâğıda her zaman açık görünüm basılır.
window.addEventListener("beforeprint", () => applyTheme("light"));
window.addEventListener("afterprint", () => applyTheme());
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[name='theme']").forEach((input) => {
    input.checked = input.value === themeChoice;
    input.addEventListener("change", () => chooseTheme(input.value));
  });
});
