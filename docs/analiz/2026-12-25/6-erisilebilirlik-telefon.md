# Erişilebilirlik ve telefon

Klavye, ekran okuyucu, dar ekran, renk karşıtlığı, yazdırma. 17 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| A-01 | Orta | Kesin | Telefonda "İşlem ekle" (+) düğmesinin ekran okuyucuda adı yok | Sürüyor |
| A-02 | Orta | Kesin | Klavyeyle silince, kaydedince ya da sayfa içi bağlantıya basınca odak kayboluyor | Sürüyor |
| A-03 | Orta | Muhtemel | Ay kutusunu desteklemeyen tarayıcıda elle ay yazmak ekranı kilitliyor | Sürüyor |
| A-04 | Düşük | Kesin | Hangi sayfada olduğunuz tarayıcı sekmesinde yazmıyor | Sürüyor |
| A-05 | Düşük | Kesin | Klavyeyle gezerken seçili öge alttaki sabit çubuğun arkasında kalabiliyor | Sürüyor |
| A-06 | Düşük | Kesin | Sayılara gelen Türkçe ekler yanlış: "Her ay 3'inde", "2025'den devreden" | Sürüyor |
| A-07 | Düşük | Kesin | Telefonda bazı tablolarda asıl rakam ekran dışında ve kaydırılabildiği belli değil | Sürüyor |
| A-08 | Düşük | Kesin | Alan kenarları ve bazı grafik renkleri fazla soluk | Sürüyor |
| A-09 | Düşük | Kesin | Rapor yazdırılınca alt menü bir satırın üstüne basılıyor, grafiğin renk anahtarı kayboluyor | Sürüyor |
| A-10 | Düşük | Kesin | Sesle komutta bazı düğmeler ekranda yazan adla bulunamıyor | Sürüyor |
| A-11 | Düşük | Kesin | Harcama akışındaki günlük değerler yalnız fareyle görülüyor | Sürüyor |
| A-12 | Düşük | Kesin | Kur hatasında kullanıcıya "(URLError)" yazıyor | Sürüyor |
| A-13 | Düşük | Kesin | Hazır kategori adı yanlış yazılmış: "Dışarda Yemek" | Sürüyor |
| A-14 | Düşük | Kesin | Telefonda üst düğme satırı kartların 8 piksel soluna taşıyor, 320 px'te "Korunur" kesiliyor | Kısmen |
| A-15 | Düşük | Muhtemel | iPhone'da pencerelerdeki alanlara dokununca sayfa yakınlaşabilir | Sürüyor |
| A-16 | Düşük | Görüş | Aynı kart borcu üç ayrı biçimde yazılıyor | Sürüyor |
| A-17 | Düşük | Görüş | Klavyeyle içeriğe ulaşmak için yan menüyü ve bütün hesapları geçmek gerekiyor | Sürüyor |

## Orta önem

### A-01: Telefonda "İşlem ekle" (+) düğmesinin ekran okuyucuda adı yok

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 480 px ve altında 11 sayfanın hepsinde ana düğme yalnız "düğme" diye okunur; sesle komut da adını bulamaz. axe: `button-name`, kritik. (WCAG 4.1.2, 1.1.1)

**Neden:** Yazı `display:none` ile gizleniyor, `aria-label` yok; simge süs olarak işaretli.

**Nerede:** app/src/web/index.html:112, app/src/web/styles.css:587 (`.add-label { display: none; }`)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: 480 piksel ve altında düğmenin adı boş, 481 pikselde "İşlem ekle".

**Öneri:** Dar ekranda `.add-label`'ı `visually-hidden` biçimiyle gizleyin ya da düğmeye `aria-label="İşlem ekle"` verin.

### A-02: Klavyeyle silince, kaydedince ya da sayfa içi bağlantıya basınca odak kayboluyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** "Tümünü gör", kategori bağlantısı, "Atla", işlem silme ve işlem düzenleyip kaydetme sonrası odak sayfanın gövdesine düşer. Kurulumun 4. adımına geçişte de aynısı görüldü. Ekran okuyucu nerede olduğunu söylemez. (WCAG 2.4.3)

**Neden:** Odaktaki öge gizleniyor ya da yeniden çizilirken siliniyor; kart ve üye seçicide yapılan "odağı geri ver" adımı buralarda yok.

**Nerede:** app/src/web/js/navigation.js:3 (`showPage`), entry.js `deleteTransaction`, overview.js `postRecurring`, transactions.js (liste baştan çiziliyor), setup.js `showSetupStep`

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: dört işlemden sonra da odak sayfanın gövdesindeydi.

**Öneri:** Sayfa değişince odağı `#page-title`'a (`tabindex="-1"`) verin. Silme ve kaydetmeden sonra aynı satıra, yoksa komşu satıra ya da liste başlığına odaklanın.

### A-03: Ay kutusunu desteklemeyen tarayıcıda elle ay yazmak ekranı kilitliyor

**Orta** · Muhtemel · Yeni kodda: **Sürüyor**

**Ne oluyor:** Masaüstü Firefox ve Safari `type="month"` yerine düz yazı kutusu gösterir ("2026-12"). "Kasım 2026" yazan kullanıcıda gelir ve harcama ₺0,00 olur, Önceki/Sonraki ay düğmeleri de çalışmaz. Sayfayı yenileyince düzelir. Üye penceresindeki "Bu gelir hangi aydan geçerli" kutusu da aynı türden.

**Neden:** Girilen değer `YYYY-AA` biçimine göre denetlenmeden `selectedMonth` oluyor.

**Nerede:** app/src/web/index.html:109, app/src/web/js/data.js:316-325

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi, ay kutusu düz yazı kutusuna çevrilerek: "Kasım 2026" yazılınca sayfa hata verdi ve ay düğmeleri çalışmadı. Firefox ve Safari'nin kendisinde denenmedi.

**Öneri:** Değeri `^\d{4}-\d{2}$` ile denetleyin, uymuyorsa eskisine dönün. Kalıcı çözüm: ay adı ve yıl için iki liste.

**İş listesi:** kısmen planlı: madde 7 (tarihler gün/ay/yıl); ay kutusu orada anılmıyor.

## Düşük önem

### A-04: Hangi sayfada olduğunuz tarayıcı sekmesinde yazmıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 11 sayfanın hepsinde sekme adı aynı ("Yılmaz Ailesi · Aile Bütçesi"); menüden sayfa değişince ekran okuyucuya bir değişiklik bildirilmez. (WCAG 2.4.2)

**Neden:** `showPage` yalnız ekrandaki başlığı değiştiriyor.

**Nerede:** app/src/web/js/setup.js:37 (`document.title`), navigation.js:3

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: farklı sayfalarda sekme adı aynı kaldı.

**Öneri:** Başlığı "İşlemler · Yılmaz Ailesi" biçiminde güncelleyin.

### A-05: Klavyeyle gezerken seçili öge alttaki sabit çubuğun arkasında kalabiliyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 1366×650'de yan menüdeki "Elif kredi kartı", 360×640'ta "Kim nereye harcadı" tablosundaki "Eğitim" ve "Ev İçi Diğer Giderler" odaklanınca örtülü kalır. (WCAG 2.4.11)

**Neden:** Kaydırılan alanda sabit çubuk kadar `scroll-padding-bottom` yok.

**Nerede:** app/src/web/styles.css:67 (`.side-foot`), telefon alt menüsü `.sidebar { position: fixed }` (800 px altı)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: odaklanan ögenin üstünün örtülü olup olmadığı ölçüldü.

**Öneri:** 800 px altında `html { scroll-padding-bottom: 72px }`, yan menüde `.sidebar { scroll-padding-bottom: 56px }`.

### A-06: Sayılara gelen Türkçe ekler yanlış: "Her ay 3'inde", "2025'den devreden"

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Tekrar eden işlemlerde "3'inde" (doğrusu 3'ünde), "26'inde" (26'sında) yazıyor; ayın 31 gününden 21'inde ek yanlış. Yıllık planda "2025'den" (2025'ten) yazıyor; 2026'da "2026'den" (2026'dan) olacak.

**Neden:** Ek metne sabit yazılmış.

**Nerede:** app/src/web/js/family.js:138, app/src/web/js/transactions.js:309

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: 31 günün 21'inde ek yanlış çıktı.

**Öneri:** Eki kaldıran söyleyiş: "Her ayın 3. günü", "2025 yılından devreden". Uygulamanın geri kalanı adlarda bu yolu izliyor.

### A-07: Telefonda bazı tablolarda asıl rakam ekran dışında ve kaydırılabildiği belli değil

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 360 px'te Varlıklar tablosunda Adet, Maliyet, Son değer, Fark; tekrar edenlerde Sıklık, Sonraki tarih, Tutar ve düzenle düğmesi görünmez. "Kim nereye harcadı"da Toplam da dışarıda. Yana kaydırınca açılır, ama bunu söyleyen bir işaret yok.

**Neden:** Yıllık plan ve hesap tablolarında yapılan "telefonda az önemli sütunu gizle" düzeni bu tablolara uygulanmamış.

**Nerede:** app/src/web/index.html:386 (varlıklar), yatırım işlemleri, tekrar eden işlemler; app/src/web/styles.css 800 px bölümü

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi, 360 piksel genişlikte: bu sütunlar görünür alanın dışında.

**Öneri:** Telefonda iki satırlı düzen (ad ve hesap altta, değer ve fark sağda) ya da en azından sağ kenarda gölge.

### A-08: Alan kenarları ve bazı grafik renkleri fazla soluk

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Az gören biri kutunun sınırını, önceki ay çizgisini ve kapalı anahtarı seçmekte zorlanır. Alt sınır 3:1. (WCAG 1.4.11)

**Neden:** Ölçümler: pencere alanı kenarı 1.40, arama ve giriş kutusu 1.26, kapalı anahtar 1.48, önceki ay çizgisi 2.49, gider sütunu 2.88, sarı uyarı çubuğu ile izi arası 1.88. Tutarlar yazıyla da verildiği için grafikteki etki sınırlı.

**Nerede:** app/src/web/styles.css:26 (`--context`), 338 (`.bar-fill.warn`), 461; `--series-2`; Tabler alan kenarları

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: renk karşıtlıkları ölçüldü. Yazıların karşıtlığı geçer (en düşük 4,58).

**Öneri:** Alan kenarı için yaklaşık #8590a2, önceki ay çizgisi için #7d899c, gider için biraz koyu turuncu. Sarı çubukta tutar yanına "%89" gibi yazı ekleyin.

### A-09: Rapor yazdırılınca alt menü bir satırın üstüne basılıyor, grafiğin renk anahtarı kayboluyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** A4'te Raporlar'ın ilk sayfasında telefon menüsü "Kedi" satırının rakamlarını kesiyor. Gelir/Gider renk kareleri basılmadığından hangi sütunun hangisi olduğu anlaşılmıyor.

**Neden:** `@media print` yok; A4 genişliği telefon düzenine giriyor ve tarayıcı arka plan rengini basmıyor.

**Nerede:** app/src/web/styles.css (yazdırma kuralı yok)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: A4 PDF çıktısına gözle bakıldı.

**Öneri:** Yazdırmada menü, düğme ve ay seçiciyi gizleyin; `.swatch` için `print-color-adjust: exact`; Aylık tabloyu açık basın.

### A-10: Sesle komutta bazı düğmeler ekranda yazan adla bulunamıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Ekranda "Ödemeyi gir" yazan düğmenin okunan adı "Mert kredi kartı ekstre ödemesini gir". "Ödemeyi gir'e tıkla" komutu eşleşmez. Bir de "Elif kredi kartı kartını düzenle" gibi yineleme var. (WCAG 2.5.3)

**Neden:** `aria-label` görünen yazıyı içermiyor.

**Nerede:** app/src/web/js/overview.js:53, cards.js:30, 40, 167, 168

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: ekrandaki yazı ile okunan ad karşılaştırıldı.

**Öneri:** Görünen yazıyla başlayın: "Ödemeyi gir: Mert kredi kartı".

### A-11: Harcama akışındaki günlük değerler yalnız fareyle görülüyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** "11. gün, Aralık ₺62.197,44" bilgisi klavyeyle ve ekran okuyucuyla alınamaz. Özet cümle ay toplamını okur. (WCAG 2.1.1)

**Neden:** Değerler yalnız `pointermove` ile açılıyor. Raporlar'daki grafiğin "Aylık tablo"su var, bunun yok.

**Nerede:** app/src/web/js/charts.js:169-198

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: grafikte klavyeyle ulaşılan öge yok.

**Öneri:** Aynı biçimde açılır "Günlük tablo" ekleyin.

### A-12: Kur hatasında kullanıcıya "(URLError)" yazıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** "Merkez Bankası kurları alınamadı (URLError)." İletinin devamı anlaşılır, parantez içi değil.

**Neden:** Python hata sınıfının adı iletiye konuyor.

**Nerede:** app/src/server/market.py:150

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi, dış ağ kapalıyken: ileti yukarıdaki gibi çıktı.

**Öneri:** Teknik adı yalnız sunucu günlüğüne yazın.

### A-13: Hazır kategori adı yanlış yazılmış: "Dışarda Yemek"

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Doğru yazım "Dışarıda". Her yeni kurulumda çıkıyor.

**Neden:** İlk veride yazım hatası.

**Nerede:** app/migrations/003_members_accounts_categories.sql:44, 009_scenarios.sql:28; app/src/server/seed_demo_data.py; sample-data/demo-household.json

**Nasıl denendi:** Hazır kategori listesinde ve boş kurulumun Genel Bakış ekranında görüldü.

**Öneri:** Madde 9 (kategorileri kullanıcı tanımlar) yapılırken düzeltin. Eski göç dosyasını değil, yeni göçü kullanın ve kullanıcının değiştirdiği ada dokunmayın.

**İş listesi:** listede yok (madde 9 ve 10 ile birlikte yapılabilir).

### A-14: Telefonda üst düğme satırı kartların 8 piksel soluna taşıyor, 320 px'te "Korunur" kesiliyor

**Düşük** · Kesin · Yeni kodda: **Kısmen**

**Ne oluyor:** Yatırımlar, Aile ve Hesaplar, Yıllık Plan ve Senaryolar'da düğmeler hizadan kaçık. En dar ekranda karar listesi "Korunu" görünüyor.

**Neden:** Tabler'ın `.toolbar` yan boşlukları (-8 / +8 px) kısmen eziliyor.

**Nerede:** app/src/web/styles.css:248-251 (`.toolbar`, `.toolbar-actions`), 800 px altındaki `.scenario-row`

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: düğme satırı 4, kart 12. pikselden başlıyor.

**Öneri:** `.toolbar { margin-left: 0; margin-right: 0 }` ve çocuklarında yan boşluk 0; karar sütununu 320 px'te genişletin.

**Yeni kodda:** Aile ve Hesaplar'da düzeldi; Yatırımlar, Yıllık Plan ve Senaryolar'da sürüyor.

### A-15: iPhone'da pencerelerdeki alanlara dokununca sayfa yakınlaşabilir

**Düşük** · Muhtemel · Yeni kodda: **Sürüyor**

**Ne oluyor:** iOS Safari, yazısı 16 px'ten küçük alana dokununca sayfayı yakınlaştırır; kullanıcı her seferinde geri küçültür.

**Neden:** Yedi pencerenin bütün alanları 14.5 px. Sayfa üstündeki arama ve ay kutuları 16 px, onlarda sorun yok.

**Nerede:** app/src/web/styles.css:461

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: yazı boyları ölçüldü. iPhone'da denenmedi.

**Öneri:** 800 px altında pencere alanlarına `font-size: 16px`.

### A-16: Aynı kart borcu üç ayrı biçimde yazılıyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yan menüde "-₺40.695", Aile ve Hesaplar'da "−₺40.694,93" ve satırda "Borç ₺17.759,68".

**Neden:** Yan menü eksi işaretini tarayıcının para biçimine bırakıyor, diğer yerler elle ekliyor.

**Nerede:** app/src/web/js/charts.js:15, 35, 51 (kısa tire); data.js:5 (`formatMoneySigned`, uzun eksi)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: üç yazım yan yana okundu.

**Öneri:** Yuvarlak tutar için de işaretli tek bir biçim işlevi kullanın.

### A-17: Klavyeyle içeriğe ulaşmak için yan menüyü ve bütün hesapları geçmek gerekiyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Örnek ailede masaüstünde içeriğin üst çubuğundan önce 25 Tab durağı var (11 menü, 13 hesap, "Değiştir"); hesap arttıkça uzuyor.

**Neden:** "İçeriğe geç" bağlantısı yok.

**Nerede:** app/src/web/index.html, `<body>` başı

**Nasıl denendi:** Tab sırası 1366 piksel genişlikte Genel Bakış'ta tek tek kaydedildi.

**Öneri:** İlk öge olarak yalnız odaklanınca görünen "İçeriğe geç" bağlantısı.
