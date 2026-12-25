// Sayfa rehberi: her sayfada ilk açılışta ne işe yaradığını ve ne yapılacağını anlatır; Genel Bakış'ta ilk kurulum adımları.

// [ne işe yarar, yapılacaklar]. Rolün açmadığı bir işten söz eden satır, sees/canManage denetimiyle listeden çıkar.
const GUIDES = {
  overview: () => ["Seçili ayın özeti: ne kadar gelir geldi, ne harcandı, bütçeden ne kaldı.", [
    "Ayı üstteki oklarla değiştirin; bütün rakamlar o aya göre yenilenir.",
    "Kategori çubuğu kırmızıysa o kategoride bütçe aşılmıştır. Üstüne dokununca o kategorinin işlemleri açılır.",
    "\"Yaklaşan ödemeler\" kendiliğinden kaydedilmez: ödediyseniz Kaydet, o ay yoksa Atla deyin."]],
  me: () => ["Yalnız size ait bilgiler: harcamanız, sınırınız, hesaplarınız ve hedefleriniz.", [
    "\"Harcama sınırım\" bu ay kendiniz için ne kadar harcayabileceğinizi gösterir. Aile harcamaları bu sınırdan düşmez.",
    "Kayıtlarınızı ailenizle paylaşıp paylaşmayacağınızı sayfanın altından seçersiniz.",
    "PIN'inizi ya da şifrenizi buradan değiştirirsiniz."]],
  transactions: () => ["Para hareketlerinin tamamı: harcama, gelir, hesaplar arası aktarma ve iade.", [
    "Yeni kayıt için üstteki \"İşlem ekle\" düğmesini kullanın.",
    "Bankadan indirdiğiniz CSV ya da Excel dosyasını \"Ekstre aktar\" ile topluca alabilirsiniz; daha önce girilenler işaretsiz gelir.",
    "Kredi kartı borcunu Kartlar sayfasındaki \"Borcu ödedim\" ile girin; harcama olarak girerseniz aynı para iki kez sayılır.",
    "Her ay yinelenen ödemede \"Tekrarla\" alanını doldurun; günü gelince onayınız istenir."]],
  cards: () => ["Kredi kartlarınızın bu dönemki harcaması, borcu ve kalan limiti.", [
    "Hesap kesim ve son ödeme gününü kartın tanımına yazın; dönemler buna göre ayrılır.",
    "Bankanıza ödemeyi yapınca \"Borcu ödedim\" deyin; borç düşer, harcama ikinci kez sayılmaz.",
    "Taksitli alışverişte her ayın taksiti o ayın harcamasıdır."]],
  calendar: () => ["Seçili ayda ödenecekler: fatura, kira, kart ödemesi ve taksit.", [
    "Fatura ve kira gibi ödemeleri \"İşlem ekle\"de \"Tekrarla\" seçerek girin; sonraki aylarda kendiliğinden görünür.",
    "Ödediğinizde \"Kaydet\" ya da kart için \"Borcu ödedim\" deyin; tutar ödenenlere geçer.",
    "Kartla yapılan harcama ve taksitler ayrıca toplanmaz; paraları kart ödemesiyle çıkar."]],
  kasa: () => ["Ailenin ortak parası: kim ne kadar yatırdı, nereye harcandı, ne birikti.", [
    "Kasaya katkı, kişinin hesabından ortak hesaba yapılan \"Hesap transferi\"dir.",
    canManage() && "Ay sonunda \"Kalanı dağıt\" ile sağlık ve yatırım paylarını birikim hesaplarına aktarın.",
    "Uygulama bankanıza bağlı değildir; gerçek transferi bankanızdan ayrıca yapın."]],
  investments: () => ["Fon, hisse, altın, döviz ve kripto varlıklarınızın bugünkü değeri ve kazancı.", [
    "Varlığı ilk alımıyla birlikte ekleyin; sonraki alım, satım ve temettüyü \"Alım gir\" ile yazın.",
    "Fon, hisse, ETF ve kripto fiyatı internetten alınır. Altın fiyatını siz girersiniz.",
    "Varlığı bir hesaba bağlarsanız alım parası o hesaptan düşer; aynı para iki kez sayılmaz."]],
  goals: () => ["Tatil, araba, acil durum gibi birikim hedefleri.", [
    "Hedefe tutar ve tarih yazın; her ay ne kadar ayırmanız gerektiği hesaplanır.",
    "Hedefi bir birikim hesabına bağlarsanız ilerleme o hesabın bakiyesinden okunur. Bağlamazsanız biriken tutarı siz yazarsınız.",
    "Hedefe ulaşınca \"Tamamlandı\" deyin; geçmişte kalır."]],
  plan: () => ["Yılın bütçesi: gelirin yüzde kaçı hangi kategoriye ayrılacak.", [
    canManage() && "Yeni yıl için \"Yıl ekle\" deyin ve oranları girin. Oranlar yalnız o yıl için geçerlidir.",
    "Kişisel kategorilerin bütçesi üyelere eşit bölünür. Üyeye sabit tutar yazılırsa kalan ötekilere bölünür.",
    canManage() && "Yıl bitince yılı kapatın: harcanmayan para sorulur ve o yılın yatırımına aktarılır."]],
  scenarios: () => ["\"Gelirimiz düşerse ne yaparız?\" sorusunun hesabı.", [
    "Gelirin ne kadar düşeceğini ve hangi kategorilerin kısılacağını seçin; birikimin kaç ay yeteceği görünür.",
    "Senaryo bütçeyi değiştirmez. Devreye alırsanız Genel Bakış, harcamanızı senaryodaki sınırla karşılaştırır."]],
  reports: () => ["Yılın dökümü: aylara, kategorilere ve üyelere göre gelir ve gider.", [
    "Yılı üstten seçin; önceki yılla karşılaştırma aynı tabloda yer alır.",
    canManage() && "Yılın enflasyonunu yazarsanız gerçek artış da görünür.",
    "Tabloyu Excel'de açmak için CSV olarak indirin."]],
  members: () => ["Aile üyeleri, hesaplar ve kartlar.", [
    canManage() ? "Önce üyeleri, sonra banka hesaplarını, nakdi ve kredi kartlarını ekleyin." : "Kendi hesabınızı ve kartınızı buradan ekleyin.",
    canManage() && "Net maaşı aydan aya değişen ya da geliri kesilen üye için \"Aylık gelirler\" ile her ayı ayrı yazın; Excel'den yapıştırabilirsiniz.",
    isAdmin() && "Üyenin telefondan girebilmesi için \"Giriş kodu ver\" deyin; kişi bu kodla PIN'ini belirler.",
    isAdmin() && "Kimin neyi göreceğini Roller bölümünden belirleyin.",
    "Hesaptaki tutar gerçekle uyuşmuyorsa hesabı düzenleyip bugünkü gerçek tutarı yazın."]],
  settings: () => ["Uygulamanın genel ayarları; bu sayfayı yalnız yöneticiler görür.", [
    "Kullanmadığınız sayfaları menüden kaldırabilirsiniz; kayıtlar silinmez.",
    "Yedek her gün kendiliğinden alınır. Ara sıra bir yedeği başka bir cihaza da kopyalayın.",
    "Denemek için demo verisi yükleyebilirsiniz; kendi kayıtlarınıza karışmaz."]]
};

const guideKey = () => `rehber-${viewerId() ?? "kurulum"}`;
let guideOpen = null;  // düğmeyle yeniden açılan sayfa

// Hangi sayfaların rehberi kapatıldı; tarayıcı saklamaya izin vermezse yalnız bu oturumda hatırlanır.
let guideMemory = null;
function closedGuides() {
  if (guideMemory) return guideMemory;
  try {
    guideMemory = JSON.parse(localStorage.getItem(`aile-butcesi-${guideKey()}`)) || [];
  } catch {
    guideMemory = [];
  }
  return guideMemory;
}
function closeGuides(names) {
  guideMemory = [...new Set([...closedGuides(), ...names])];
  shareTab(guideKey(), JSON.stringify(guideMemory));
  guideOpen = null;
  renderGuide();
  byId("guide-open").focus();
}

function renderGuide() {
  if (!transactionsLoaded) return;
  const name = activePage();
  const closed = closedGuides();
  const shown = guideOpen === name || (!closed.includes(name) && !closed.includes("hepsi"));
  byId("guide-open").setAttribute("aria-expanded", String(shown));
  document.querySelectorAll(".guide").forEach((box) => box.remove());
  const page = byId(`page-${name}`);
  const steps = name === "overview" && !closed.includes("adimlar") ? setupChecklist() : null;
  if (shown) page.prepend(guidePanel(name));
  if (steps) page.prepend(steps);
}

function guidePanel(name) {
  const [purpose, todo] = GUIDES[name]();
  const box = makeElement("section", "guide");
  box.setAttribute("aria-label", "Sayfa rehberi");
  const list = makeElement("ul");
  list.append(...todo.filter(Boolean).map((text) => makeElement("li", "", text)));
  const actions = makeElement("div", "guide-actions");
  actions.append(actionButton("Anladım", "Rehberi kapat", () => closeGuides([name]), "btn btn-sm btn-primary"),
    actionButton("Hiçbir sayfada gösterme", "Rehberi bütün sayfalarda kapat", () => closeGuides(["hepsi"]), "btn btn-sm btn-link"));
  box.append(makeElement("p", "guide-title", purpose), list, actions);
  return box;
}

// İlk kurulumdan sonra sırayla yapılacaklar; hepsi bitince kendiliğinden kalkar.
function setupChecklist() {
  if (!isAdmin() || settings.demo) return null;
  const active = (rows) => (rows || []).filter((row) => row.active);
  const year = Number((settings.today || currentDateValue()).slice(0, 4));
  const steps = [
    ["Aile üyelerini ekleyin", "Tek başınıza kullanacaksanız bu adımı atlayın.", active(settings.members).length > 1, "members"],
    ["Hesapları ve kartları ekleyin", "Banka, nakit, kredi kartı; bugünkü tutarlarıyla.", active(settings.accounts).length > 0, "members"],
    ["Düzenli gelirleri yazın", "Üyeyi düzenleyip maaşını girin; bütçe buna göre hesaplanır.", active(settings.members).some((m) => m.monthly_income_minor > 0), "members"],
    ["Yıllık planı gözden geçirin", "Hazır oranları kendi ailenize göre değiştirin.", planYears().includes(year) && closedGuides().includes("plan-acildi"), "plan"],
    ["İlk işlemi girin", "Bugünkü bir harcamayı yazarak başlayın.", transactions.length > 0, null]
  ];
  if (steps.every(([, , done]) => done) || steps[4][2]) return null;
  const box = makeElement("section", "guide guide-steps");
  box.setAttribute("aria-label", "İlk kurulum adımları");
  const list = makeElement("ol");
  list.append(...steps.map(([title, note, done, page]) => {
    const item = makeElement("li", done ? "done" : "");
    const text = makeElement("span");
    text.append(makeElement("strong", "", title), makeElement("small", "", done ? "Tamamlandı" : note));
    item.append(text);
    if (!done) item.append(actionButton("Aç", `${title}: aç`, () => (page ? showPage(page) : openDialog()), "btn btn-sm"));
    return item;
  }));
  const actions = makeElement("div", "guide-actions");
  actions.append(actionButton("Bu listeyi kaldır", "İlk kurulum adımlarını kaldır", () => closeGuides(["adimlar"]), "btn btn-sm btn-link"));
  box.append(makeElement("p", "guide-title", "Başlarken sırayla yapılacaklar"), list, actions);
  return box;
}

byId("guide-open").addEventListener("click", () => {
  const name = activePage();
  if (byId("guide-open").getAttribute("aria-expanded") === "true") {
    closeGuides([name]);
    return;
  }
  guideOpen = name;
  renderGuide();
  document.querySelector(".guide:not(.guide-steps) button").focus();
});
