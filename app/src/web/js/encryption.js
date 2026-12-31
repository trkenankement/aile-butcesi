// Ayarlar > Şifreleme: açma, kapatma, kendiliğinden açılma ve kurtarma anahtarı.

const ENCRYPT_MODES = {
  open: {
    title: "Şifrelemeyi aç", button: "Devam",
    note: "Kayıtlar ve bu cihazdaki yedekler şifrelenir. Uygulama yeniden başladığında yönetici şifresi istenir."
  },
  close: {
    title: "Şifrelemeyi kapat", button: "Şifrelemeyi kapat",
    note: "Kayıtlar yeniden şifresiz saklanır; dosyalara erişen kişi okuyabilir. Şifreli yedekler şifreli kalır ve alındıkları günkü şifre ya da kurtarma anahtarıyla açılır."
  },
  auto: {
    title: "Kendiliğinden açılsın", button: "Kaydet",
    note: "Anahtar bu cihazda saklanır; yeniden başlatınca şifre istenmez. Cihazı, diskini ya da veri klasörünün yedeğini ele geçiren kişi kayıtları okuyabilir."
  },
  manual: {
    title: "Yeniden başlatınca şifre istensin", button: "Kaydet",
    note: "Anahtar bu cihazdan silinir. Uygulama yeniden başladığında bir yönetici şifresini yazana kadar kayıtlar kapalı kalır."
  },
  recovery: {
    title: "Yeni kurtarma anahtarı", button: "Yeni anahtar oluştur",
    note: "Eski kurtarma anahtarı bundan sonra kayıtları açmaz; daha önce alınmış yedekleri açmaya devam eder."
  }
};
let encryptMode = "open";
let encryptStep = "password";

function renderEncryption() {
  const state = settings.encryption;
  byId("encryption-panel").hidden = !state;
  if (!state) return;
  const blocked = Boolean(settings.demo) || !state.available;
  byId("encryption-state").textContent = state.on ? "Açık" : "Kapalı";
  byId("encryption-state").classList.toggle("ok-tag", state.on);
  byId("encryption-note").textContent = settings.demo ? "Demo verisi açıkken şifreleme değiştirilemez."
    : !state.available ? "Bu kurulumda şifreleme kitaplığı yok. Hazır paketlerde (Home Assistant, Docker, Windows) bulunur."
    : state.on ? "Kayıtlar ve yeni yedekler şifreli. Dışa aktarılan JSON, CSV ve XLSX dosyaları şifrelenmez."
    : "Kayıt dosyası ve yedekler şimdi şifresiz; dosyalara erişen kişi okuyabilir. Açarsanız yönetici şifresi ya da kurtarma anahtarı olmadan okunamaz.";
  byId("encryption-open").hidden = state.on;
  byId("encryption-open").disabled = blocked;
  byId("encryption-options").hidden = !state.on;
  byId("encryption-auto").checked = state.auto_open;
  byId("encryption-options").querySelectorAll("input, button").forEach((item) => { item.disabled = blocked; });
  byId("encryption-plain").hidden = !(state.on && state.plain_backups);
  byId("encryption-plain").textContent = `${state.plain_backups} eski yedek şifresiz duruyor.`;
  byId("encryption-unreadable").hidden = !(state.on && state.unreadable);
  byId("encryption-unreadable-text").textContent = `Yedeğe dönülürken kenara konan ${state.unreadable} bozuk kayıt dosyası veri klasöründe duruyor; şifresiz olabilir.`;
}

function openEncryptDialog(mode) {
  encryptMode = mode;
  encryptStep = "password";
  const text = ENCRYPT_MODES[mode];
  byId("encrypt-form").reset();
  byId("encrypt-title").textContent = text.title;
  byId("encrypt-note").textContent = text.note;
  byId("encrypt-note").hidden = false;
  byId("encrypt-submit").textContent = text.button;
  byId("encrypt-password-step").hidden = false;
  byId("encrypt-password").required = true;
  byId("encrypt-key-step").hidden = true;
  byId("encrypt-confirm").hidden = true;
  byId("encrypt-cancel").hidden = false;
  byId("encrypt-last").required = false;
  byId("encrypt-understood").required = false;
  byId("encrypt-error").hidden = true;
  byId("encrypt-dialog").showModal();
  byId("encrypt-password").focus();
}

function showRecoveryKey(key) {
  encryptStep = encryptMode === "open" ? "confirm" : "done";
  byId("encrypt-key").textContent = key;
  byId("encrypt-note").hidden = true;
  byId("encrypt-password-step").hidden = true;
  byId("encrypt-password").required = false;
  byId("encrypt-key-step").hidden = false;
  const confirming = encryptStep === "confirm";
  byId("encrypt-confirm").hidden = !confirming;
  byId("encrypt-last").required = confirming;
  byId("encrypt-understood").required = confirming;
  byId("encrypt-cancel").hidden = !confirming;
  byId("encrypt-submit").textContent = confirming ? "Kayıtları şifrele" : "Sakladım, kapat";
}

async function submitEncryption(event) {
  event.preventDefault();
  const button = byId("encrypt-submit");
  if (encryptStep === "done") {
    byId("encrypt-dialog").close();
    return;
  }
  const release = holdButtons(button);
  byId("encrypt-error").hidden = true;
  try {
    if (encryptStep === "confirm") {
      const result = await sessionRequest("POST", "api/encryption/confirm",
        { last: byId("encrypt-last").value, understood: byId("encrypt-understood").checked });
      byId("encrypt-dialog").close();
      showToast(result.failed_backups ? `Kayıtlar şifrelendi; ${result.failed_backups} eski yedek şifrelenemedi.` : "Kayıtlar ve yedekler şifrelendi.");
    } else {
      const password = byId("encrypt-password").value;
      const change = { close: { on: false }, auto: { auto_open: true }, manual: { auto_open: false }, recovery: { new_recovery_key: true } }[encryptMode];
      const result = await sessionRequest(change ? "PUT" : "POST", "api/encryption", { password, ...change });
      if (result.recovery_key) {
        showRecoveryKey(result.recovery_key);
        return;
      }
      byId("encrypt-dialog").close();
      showToast(encryptMode === "close" ? "Şifreleme kapatıldı." : "Kaydedildi.");
    }
    await refreshAfterSettingsChange();
    loadBackups();
  } catch (error) {
    showProblem("encrypt-error", error.message);
  } finally {
    release();
  }
}

byId("encryption-unreadable-delete").addEventListener("click", async () => {
  if (!await confirmAction("Bozuk kayıt dosyaları silinsin mi? Bugünkü kayıtlarınız ve yedekleriniz değişmez; silinen dosyalar geri getirilemez.")) return;
  try {
    await sessionRequest("DELETE", "api/unreadable-files");
    await refreshAfterSettingsChange();
    showToast("Bozuk kayıt dosyaları silindi.");
  } catch (error) {
    showToast(error.message);
  }
});
byId("encryption-open").addEventListener("click", () => openEncryptDialog("open"));
byId("encryption-close").addEventListener("click", () => openEncryptDialog("close"));
byId("encryption-recovery").addEventListener("click", () => openEncryptDialog("recovery"));
byId("encryption-auto").addEventListener("change", (event) => {
  const mode = event.target.checked ? "auto" : "manual";
  event.target.checked = !event.target.checked; // şifre doğrulanıp kaydedilince değişir
  openEncryptDialog(mode);
});
byId("encrypt-form").addEventListener("submit", submitEncryption);
byId("encrypt-cancel").addEventListener("click", () => byId("encrypt-dialog").close());
byId("encrypt-close").addEventListener("click", () => byId("encrypt-dialog").close());
byId("encrypt-dialog").addEventListener("close", () => { byId("encrypt-key").textContent = ""; });
byId("encrypt-copy").addEventListener("click", async () => {
  if (await copyText(byId("encrypt-key").textContent)) byId("encrypt-copy").textContent = "Kopyalandı";
  else window.getSelection().selectAllChildren(byId("encrypt-key"));
});
