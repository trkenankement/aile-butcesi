// Ayarlar > Güvenlik kaydı ve Genel Bakış'taki güvenlik uyarıları (yalnız yönetici görür).

const SECURITY_EVENTS = {
  new_device: ({ member }) => `${member} yeni bir cihazdan giriş yaptı.`,
  lockout: ({ member, detail }) => {
    const [place, minutes] = detail.split(":");
    if (place === "lock") return `Şifreli kayıtların kilidinde çok sayıda yanlış deneme yapıldı; ${minutes} dakika bekletildi.`;
    return place === "code" ? `${member} için çok sayıda yanlış doğrulama kodu denendi; giriş ${minutes} dakika bekletildi.`
      : `${member} için çok sayıda yanlış PIN ya da şifre denendi; giriş ${minutes} dakika bekletildi.`;
  },
  first_login: ({ member }) => `${member} ilk girişini yaptı ve kendi PIN'ini ya da şifresini belirledi.`,
  admin_created: ({ member }) => `${member} yönetici hesabını oluşturdu.`,
  secret_changed: ({ member }) => `${member} PIN'ini ya da şifresini değiştirdi.`,
  secret_reset: ({ member }) => `${member} için PIN ya da şifre sıfırlandı.`,
  code_given: ({ member }) => `${member} için giriş kodu verildi.`,
  admin_reset: () => "Yönetici şifresi sıfırlandı.",
  second_factor_on: ({ member }) => `${member} iki adımlı girişi açtı.`,
  second_factor_off: ({ member }) => `${member} iki adımlı girişi kapattı.`,
  second_factor_reset: ({ member }) => `${member} için iki adımlı giriş kaldırıldı.`,
  backup_codes_renewed: ({ member }) => `${member} yedek kodlarını yeniledi.`,
  backup_code_used: ({ member, detail }) => `${member} yedek kod kullandı; ${detail} kod kaldı.`,
  member_added: ({ member }) => `${member} aileye eklendi.`,
  member_off: ({ member }) => `${member} adlı üye pasifleştirildi.`,
  member_on: ({ member }) => `${member} adlı üye yeniden etkinleştirildi.`,
  member_deleted: ({ member }) => `${member} adlı üye silindi.`,
  admin_role_given: ({ member }) => `${member} yönetici yapıldı.`,
  admin_role_taken: ({ member, detail }) => `${member} artık yönetici değil; yeni rolü ${detail}.`,
  role_changed: ({ member, detail }) => `${member} için rol değişti; yeni rolü ${detail}.`,
  role_rights: ({ detail }) => `${detail} rolünün yetkileri değişti.`,
  exported: ({ member }) => `${member} bütün kayıtları dışa aktardı.`,
  backup_taken: ({ member }) => `${member} yedek aldı.`,
  backup_downloaded: ({ member }) => `${member} bir yedeği indirdi.`,
  backup_deleted: ({ member }) => `${member} bir yedeği sildi.`,
  restored: ({ member }) => `${member} kayıtları bir yedekten geri yükledi.`,
  encryption_on: ({ member }) => `${member} şifrelemeyi açtı.`,
  encryption_off: ({ member }) => `${member} şifrelemeyi kapattı.`,
  auto_open_on: ({ member }) => `${member} kayıtların yeniden başlatınca kendiliğinden açılmasını seçti.`,
  auto_open_off: ({ member }) => `${member} yeniden başlatınca şifre istenmesini seçti.`,
  recovery_key_renewed: ({ member }) => `${member} kurtarma anahtarını yeniledi.`,
  recovery_key_used: () => "Kayıtların kilidi kurtarma anahtarıyla açıldı.",
  interest_auto_on: ({ member }) => inLanguage("{0} otomatik faiz kaydını açtı.", member),
  interest_auto_off: ({ member }) => inLanguage("{0} otomatik faiz kaydını kapattı.", member),
  interest_auto_post: ({ member }) => inLanguage("{0} için onaylı otomatik faiz kaydedildi.", member)
};
const SECURITY_WARNINGS = new Set(["lockout", "new_device", "admin_reset", "second_factor_off", "second_factor_reset", "backup_code_used", "encryption_off", "recovery_key_used"]);
const SECURITY_FIRST = 10;
let securityAll = false;

// Sunucu saati evrensel saatle yazar; ekranda cihazın saati görünür.
function securityTime(value) {
  const moment = new Date(value);
  const two = (number) => String(number).padStart(2, "0");
  return `${two(moment.getDate())}/${two(moment.getMonth() + 1)}/${moment.getFullYear()} ${two(moment.getHours())}:${two(moment.getMinutes())}`;
}

const securityText = (event) => SECURITY_EVENTS[event.kind]?.({ ...event, member: event.member || "Bir üye" }) || "";

async function loadSecurityEvents() {
  const list = byId("security-rows");
  const allowed = () => !settings.demo && viewerId() !== null && isAdmin();
  byId("security-panel").hidden = !allowed();
  if (!allowed()) { list.replaceChildren(); return; }
  try {
    const events = (await sessionRequest("GET", "api/security-events")).filter((event) => SECURITY_EVENTS[event.kind]);
    if (!allowed()) { list.replaceChildren(); return; }
    byId("security-empty").hidden = events.length > 0;
    byId("security-more-row").hidden = securityAll || events.length <= SECURITY_FIRST;
    list.replaceChildren(...events.slice(0, securityAll ? events.length : SECURITY_FIRST).map((event) => {
      const row = document.createElement("li");
      const text = makeElement("span", "toggle-text", securityText(event));
      const small = makeElement("small", "card-muted");
      small.append(makeElement("span", "", securityTime(event.happened_at)));
      if (event.device) small.append(" · ", makeElement("span", "", event.device));
      if (event.actor) small.append(" · ", makeElement("span", "", `Yapan: ${event.actor}`));
      text.append(small);
      row.append(text);
      if (SECURITY_WARNINGS.has(event.kind)) row.append(makeElement("span", "status-tag", "Önemli"));
      return row;
    }));
  } catch (error) {
    list.replaceChildren(makeElement("li", "muted-cell", error.message));
  }
}

// Yanlış giriş denemesi ve kayıt uyuşmazlığı, yönetici Ayarlar'ı açmasa da görünsün.
function securityNotices() {
  const notices = [];
  if (settings.lockout) {
    const notice = makeElement("div", "notice danger notice-action");
    notice.append(makeElement("span", "", settings.lockout.member
      ? `${settings.lockout.member} için çok sayıda yanlış giriş denendi (${securityTime(settings.lockout.happened_at)}). Deneyen aileden biri değilse şifreyi değiştirin.`
      : `Şifreli kayıtların kilidinde çok sayıda yanlış deneme yapıldı (${securityTime(settings.lockout.happened_at)}).`));
    notice.append(actionButton("Güvenlik kaydı", "Güvenlik kaydını aç", () => {
      showPage("settings");
      byId("security-panel").scrollIntoView({ block: "start" });
    }, "btn btn-sm"));
    notices.push(notice);
  }
  return notices;
}

byId("security-more").addEventListener("click", () => {
  securityAll = true;
  loadSecurityEvents();
});
