// Benim Sayfam > İki adımlı giriş: şifreden sonra telefondaki doğrulama uygulamasının kodu istenir.

const SECOND_MODES = {
  open: {
    title: "İki adımlı girişi aç", button: "Devam",
    note: "Bundan sonra girişte telefonunuzdaki doğrulama uygulamasının gösterdiği kod da istenir. Google Authenticator, Microsoft Authenticator, Aegis ya da başka bir doğrulama uygulaması kullanabilirsiniz."
  },
  codes: {
    title: "Yedek kodları yenile", button: "Yeni kodlar oluştur",
    note: "Eski yedek kodlar bundan sonra geçmez."
  },
  off: {
    title: "İki adımlı girişi kapat", button: "İki adımlı girişi kapat",
    note: "Bundan sonra yalnız PIN'iniz ya da şifrenizle girilir."
  }
};
let secondMode = "open";
let secondStep = "password";
let secondSetupId = null;

function renderSecondFactor(member) {
  const state = settings.second_factor;
  byId("second-factor").hidden = !state || !member.has_pin || Boolean(settings.demo);
  if (byId("second-factor").hidden) return;
  byId("second-factor-state").textContent = state.on ? "Açık" : "Kapalı";
  byId("second-factor-state").classList.toggle("ok-tag", state.on);
  byId("second-factor-state").classList.toggle("muted-tag", !state.on);
  byId("second-factor-note").textContent = !state.on ? "Açarsanız PIN'inizi ya da şifrenizi bilen biri telefonunuz olmadan giremez"
    : state.backup_left ? `Kalan yedek kod: ${state.backup_left}` : "Yedek kodunuz kalmadı; yenileyin";
  byId("second-factor-open").hidden = state.on;
  byId("second-factor-codes").hidden = byId("second-factor-off").hidden = !state.on;
}

function showSecondStep(step, button) {
  secondStep = step;
  byId("second-note").hidden = step !== "password";
  byId("second-password-step").hidden = step !== "password";
  byId("second-setup-step").hidden = step !== "setup";
  byId("second-code-step").hidden = step === "codes" || (step === "password" && secondMode === "open");
  byId("second-backup-step").hidden = step !== "codes";
  byId("second-password").required = step === "password";
  byId("second-code").required = !byId("second-code-step").hidden;
  byId("second-cancel").hidden = step === "codes";
  byId("second-submit").textContent = button;
}

function openSecondDialog(mode) {
  secondMode = mode;
  byId("second-form").reset();
  byId("second-title").textContent = SECOND_MODES[mode].title;
  byId("second-note").textContent = SECOND_MODES[mode].note;
  byId("second-password-label").textContent = settings.members.find((m) => m.id === viewerId())?.has_password ? "Şifreniz" : "PIN'iniz";
  byId("second-code-label").textContent = mode === "open" ? "Uygulamanın gösterdiği 6 haneli kod" : "Uygulamadaki kod ya da bir yedek kod";
  byId("second-code").inputMode = mode === "open" ? "numeric" : "text";
  byId("second-error").hidden = true;
  showSecondStep("password", SECOND_MODES[mode].button);
  byId("second-dialog").showModal();
  byId("second-password").focus();
}

function showBackupCodes(codes) {
  byId("second-backup").replaceChildren(...codes.map((code) => makeElement("li", "", code)));
  byId("second-copy").textContent = "Kopyala";
  showSecondStep("codes", "Sakladım, kapat");
  byId("second-submit").focus();
}

async function submitSecondFactor(event) {
  event.preventDefault();
  if (secondStep === "codes") {
    byId("second-dialog").close();
    return;
  }
  const release = holdButtons(byId("second-submit"));
  byId("second-error").hidden = true;
  const password = byId("second-password").value;
  const code = byId("second-code").value;
  try {
    if (secondStep === "setup") {
      const { backup_codes: codes } = await sessionRequest("POST", "api/me/second-factor/confirm", { code });
      showBackupCodes(codes);
    } else if (secondMode === "open") {
      const { secret, address, setup_id: setupId } = await sessionRequest("POST", "api/me/second-factor", { password });
      secondSetupId = setupId;
      byId("second-password").value = "";
      drawQr(byId("second-qr"), address);
      byId("second-key").textContent = secret.match(/.{1,4}/g).join(" ");
      byId("second-key-copy").textContent = "Anahtarı kopyala";
      showSecondStep("setup", "Onayla ve aç");
      byId("second-code").focus();
      return;
    } else if (secondMode === "codes") {
      const { backup_codes: codes } = await sessionRequest("POST", "api/me/second-factor/codes", { password, code });
      showBackupCodes(codes);
    } else {
      await sessionRequest("POST", "api/me/second-factor/off", { password, code });
      byId("second-dialog").close();
      showToast("İki adımlı giriş kapatıldı.");
    }
    await refreshAfterSettingsChange();
  } catch (error) {
    showProblem("second-error", error.message);
    if (secondStep === "setup") byId("second-code").select();
  } finally {
    release();
  }
}

byId("second-factor-open").addEventListener("click", () => openSecondDialog("open"));
byId("second-factor-codes").addEventListener("click", () => openSecondDialog("codes"));
byId("second-factor-off").addEventListener("click", () => openSecondDialog("off"));
byId("second-form").addEventListener("submit", submitSecondFactor);
byId("second-cancel").addEventListener("click", () => byId("second-dialog").close());
byId("second-close").addEventListener("click", () => byId("second-dialog").close());
byId("second-dialog").addEventListener("close", () => {
  if (secondStep === "setup" && secondSetupId) sessionRequest("POST", "api/me/second-factor/cancel", { setup_id: secondSetupId }).catch(() => {});
  secondSetupId = null;
  // Anahtar ve kodlar kapanan pencerede kalmaz.
  byId("second-key").textContent = "";
  byId("second-form").reset();
  byId("second-qr").replaceChildren();
  byId("second-backup").replaceChildren();
});
byId("second-key-copy").addEventListener("click", async () => {
  if (await copyText(byId("second-key").textContent.replace(/ /g, ""))) byId("second-key-copy").textContent = "Kopyalandı";
  else window.getSelection().selectAllChildren(byId("second-key"));
});
byId("second-copy").addEventListener("click", async () => {
  const codes = [...byId("second-backup").children].map((item) => item.textContent).join("\n");
  if (await copyText(codes)) byId("second-copy").textContent = "Kopyalandı";
  else window.getSelection().selectAllChildren(byId("second-backup"));
});

// Telefonunu ve yedek kodlarını kaybeden üye için.
async function resetSecondFactor(member) {
  const confirm = typeof confirmAction === "function" ? confirmAction : (text) => window.confirm(text);
  if (!await confirm(`${member.name} için iki adımlı giriş kaldırılsın mı? Kişi yalnız PIN'i ya da şifresiyle girebilir; isterse yeniden açar.`)) return;
  adminStep(() => sessionRequest("DELETE", `api/members/${member.id}/second-factor`), `${member.name} için iki adımlı giriş kaldırıldı.`);
}
