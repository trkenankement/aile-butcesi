# Ekranlar ve kullanım

Sayfalar, pencereler, iletiler, kurulum sihirbazı. 18 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| E-01 | Yüksek | Kesin | Telefonda hata iletisi pencerenin arkasında kalır; "Kaydet" hiçbir şey yapmıyor gibi görünür | Sürüyor |
| E-02 | Orta | Kesin | Arka arkaya hızlı girişte seçilen kategori ve üye kendiliğinden değişir | Sürüyor |
| E-03 | Orta | Kesin | Kayıt yapılmışken "Kaydedilemedi, bilgiler formda korundu" denebilir | Sürüyor |
| E-04 | Orta | Kesin | "Kaydet"e çift basınca birikim ve yatırım alımı iki kez yazılıyor | Sürüyor |
| E-05 | Orta | Kesin | Oturum düşünce giriş ekranı açılmaz; sunucu kapalıyken İngilizce "Failed to fetch" çıkar | Kısmen |
| E-06 | Orta | Kesin | Kurulum sihirbazında bazı alanlar 32 piksele sıkışıyor, yazılan ve seçilen görünmüyor | Sürüyor |
| E-07 | Orta | Görüş | Geri tuşu uygulamadan çıkarır, yenileme Genel Bakış'a döndürür, yarım form uyarısız gider | Sürüyor |
| E-08 | Orta | Görüş | Kategori ve hesap hazır seçili; unutulan seçim "Kira ve Aidat / Nakit" olur | Sürüyor |
| E-09 | Düşük | Kesin | Kaydı olmayan yılda rapor grafiğinin çizgileri üstteki kartların üzerine taşıyor | Sürüyor |
| E-10 | Düşük | Kesin | Kapalı yılın kaydı silinemeyince nedeni söylenmez | Sürüyor |
| E-11 | Düşük | Kesin | Peş peşe bildirimde ikincisi yarım saniyede kapanabilir | Sürüyor |
| E-12 | Düşük | Kesin | Sınırlı üyeye görmediği "Genel Bakış" söylenir; onay düğmesi telefonda ekran dışında | Sürüyor |
| E-13 | Düşük | Kesin | Ay kutusundan ay seçmek "Bütün aylar" listesini değiştirmez | Sürüyor |
| E-14 | Düşük | Kesin | Sihirbaz kapatılınca o adımda yazılanlar sormadan siliniyor | Sürüyor |
| E-15 | Düşük | Kesin | "Ömer" ve "ömer" iki ayrı üye olabiliyor | Sürüyor |
| E-16 | Düşük | Kesin | Kaydedilmemiş senaryo varken "Değiştir"e basıp sayfada kalınca oturum kapanmış oluyor | Sürüyor |
| E-17 | Düşük | Kesin | Küçük metin ve yerleşim hataları | Kısmen |
| E-18 | Düşük | Görüş | Küçük kullanım önerileri | Sürüyor |

## Yüksek önem

### E-01: Telefonda hata iletisi pencerenin arkasında kalır; "Kaydet" hiçbir şey yapmıyor gibi görünür

**Yüksek** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Telefonda işlem, hesap ya da dağıtım penceresinde kayıt reddedilirse hiçbir şey olmamış gibi durur: "Parçaların toplamı eşit olmalı", "2025 yılı kapatıldı", "Bu adla bir kayıt zaten var", "Önce giriş yapın" iletilerinin hiçbiri görünmez. Kullanıcı nedenini öğrenemeden düğmeye basıp durur. Masaüstünde ileti sağ altta, pencerenin dışında kaldığı için görünür.

**Neden:** Pencereler `showModal()` ile tarayıcının en üst katmanında açılır; bildirim sıradan bir `div` olduğundan `z-index` ne olursa olsun altta kalır. 390 piksel genişlikte pencere bildirimin yerini tamamen kaplar.

**Nerede:** app/src/web/styles.css:489 ve 566 (`.app-toast`), app/src/web/index.html:739, app/src/web/js/charts.js:208; çağıranlar navigation.js:131, 135, 167, settings.js (kaydet), kasa.js:331, 350

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi (telefon genişliği): bölme hatası, kapalı yıl, aynı adlı hesap ve boş dağıtım iletilerinin dördü de pencerenin arkasında kaldı; ekran görüntüleri gözle de bakıldı.

**Öneri:** Hata iletisini pencerenin içinde, düğmelerin üstünde göster (yatırım penceresindeki `invest-error` gibi). Ya da bildirimi `popover` yapıp üst katmana al.

## Orta önem

### E-02: Arka arkaya hızlı girişte seçilen kategori ve üye kendiliğinden değişir

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kaydet'ten sonra pencere hemen kapanır, veriler arkadan yenilenir. Kullanıcı bu sırada ikinci kaydı açıp "Eğitim, Deniz" seçerse, yenileme bitince form sessizce "Kira ve Aidat, Elif" olur ve öyle kaydedilir. Tutar ve açıklama kalır, bu yüzden fark edilmez.

**Neden:** `loadSettings()` pencere açık olsa da form listelerini sıfırdan kurar; üye oturum sahibine, kategori ilk sıraya döner. Transferde hedef hesap da boşalır (koddan).

**Nerede:** app/src/web/js/core.js:185 (`loadSettings` → `populateFormOptions`), entry.js:336-350, navigation.js:159-161

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi, yanıt 2 saniye geciktirilerek: seçilen "Eğitim, Deniz" iki saniye sonra "Kira ve Aidat, Elif" oldu ve öyle kaydedildi. Aynısı bir kaydı **düzenlerken** de oluyor. Hızlı bilgisayarda yanıt 51 ms sürdüğünden görülmez; yavaş cihaz ya da zayıf Wi-Fi'da olasıdır (gerçek cihazda ölçülmedi).

**Öneri:** Pencere açıkken form listelerine dokunma ya da seçili değerleri koruyarak yenile.

### E-03: Kayıt yapılmışken "Kaydedilemedi, bilgiler formda korundu" denebilir

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kayıt sunucuya yazıldıktan sonra bağlantı bir an koparsa ekranda "Kaydedilemedi: Failed to fetch Bilgiler formda korundu." çıkar. Oysa kayıt vardır, pencere kapanmış ve form boşalmıştır. Kullanıcı yeniden girer, harcama iki kez yazılır.

**Neden:** Kayıt isteğiyle ardından gelen iki yenileme isteği aynı `catch`'e düşüyor.

**Nerede:** app/src/web/js/navigation.js:148-167 (aynı `try` içinde kayıt ve yenileme); aynı desen overview.js:111-121, settings.js kaydet, kasa.js:336-350, entry.js:315-333

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi, kayıttan hemen sonra bağlantı kesilerek: ekran "Kaydedilemedi" dedi, kayıt sunucudaydı.

**Öneri:** Kayıt başarısını yenilemeden ayır; yenileme düşerse "Kaydedildi, liste yenilenemedi" de.

### E-04: "Kaydet"e çift basınca birikim ve yatırım alımı iki kez yazılıyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Hedef birikimi, yatırım işlemi ve hedef ekleme pencerelerinde çift basış iki kayıt açar; alımda hesap bakiyesi de iki kez düşer.

**Neden:** İşlem ve dağıtım pencereleri düğmeyi istek sürerken kapatıyor (navigation.js:146, kasa.js:335), bu üçü kapatmıyor. Sunucuda da yinelenen isteği tanıyan bir şey yok.

**Nerede:** app/src/web/js/settings.js:312-425 ve 461-480; js/invest.js:458-529

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi (0,4 saniyelik gecikmeyle): hedef birikimi 2 kayıt, yatırım alımı 2 kayıt.

**Öneri:** Bütün formlar için tek "gönder" yardımcısı: düğmeyi kapat, yaz, tazele, aç.

### E-05: Oturum düşünce giriş ekranı açılmaz; sunucu kapalıyken İngilizce "Failed to fetch" çıkar

**Orta** · Kesin · Yeni kodda: **Kısmen**

**Ne oluyor:** Sunucu her yeniden başladığında (güncelleme, elektrik kesintisi) açık sayfadaki herkes düşer. Kullanıcı formu doldurup kaydedince "Kaydedilemedi: Önce giriş yapın Bilgiler formda korundu." görür ama girebileceği bir yer yoktur; sayfayı yenilemesi gerekir ve form gider. Telefonda ileti de görünmez (E-01). Sunucu kapalıysa ileti "Failed to fetch"tir.

**Neden:** 401 yalnız `loadSettings` içinde ele alınıyor; yazma isteklerinde alınmıyor. Ağ hatası tarayıcının İngilizce metniyle gösteriliyor.

**Nerede:** app/src/web/js/navigation.js:155-167, overview.js:110-123, entry.js:316, settings.js:301-309, kasa.js:337; oturumların bellekte durması app/src/server/access.py:89-90 (bilinçli)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: oturum düşürülerek, ağ kesilerek ve sunucu gerçekten kapatılıp açılarak.

**Öneri:** Bütün istekler tek yardımcıdan geçsin: 401'de giriş ekranını formun üstünde aç, girişten sonra form dursun (ya da form `sessionStorage`'a yazılsın). Ağ hatası "Sunucuya ulaşılamıyor; uygulamanın açık olduğunu denetleyin." desin.

**İş listesi:** madde 19 (oturum sertleştirmesi) genel başlığına yakın; bu davranış orada yazmıyor.

**Yeni kodda:** Giriş ekranı artık açılıyor, ama formda yazılanlar sorulmadan siliniyor (denendi). Oturum süresi 15 dakikaya indirilebildiği için bu daha sık yaşanabilir. Sunucu kapalıyken İngilizce "Failed to fetch" sürüyor.

### E-06: Kurulum sihirbazında bazı alanlar 32 piksele sıkışıyor, yazılan ve seçilen görünmüyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 320-360 px telefonda "Aylık gelir", "Tür" ve "Bugünkü bakiye" kutuları 32 px. 390-430 px'te "Sahibi" 32 px. Kredi kartı seçilince **masaüstünde de** "Kart ödeme günü" 32 px (768 ve 1366 px'te ölçüldü). Kutunun içi okunmuyor, etiketi alana taşıyor, sil düğmesi başka satıra düşüyor. (WCAG 1.4.10, 1.4.4)

**Neden:** Izgaranın son sütunu sil düğmesi için sabit 32 px. Alan sayısı satıra sığmayınca sıradaki **alan** bu sütuna yerleşiyor. Sütun sayısı 2, 4 ya da 5 alana göre ayarlanmamış.

**Nerede:** app/src/web/styles.css:481 (`.setup-row`), app/src/web/js/setup.js:49 (`setupRow`)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: alan genişlikleri 320 ile 1366 piksel arasında ölçüldü, ekran görüntüsünde de görüldü.

**Öneri:** Alanları kendi iç ızgarasına (`auto-fit, minmax(min(100%,140px),1fr)`) koyun, sil düğmesini bu ızgaranın dışında tutun.

### E-07: Geri tuşu uygulamadan çıkarır, yenileme Genel Bakış'a döndürür, yarım form uyarısız gider

**Orta** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kartlar > Kasa > geri tuşu uygulamadan çıkar (`about:blank`). Telefonda geri hareketi alışkanlıktır. Kartlar'dayken yenileyince Genel Bakış ve bugünkü ay açılır. Açık formda Esc, sayfa yenileme ve geri tuşu yazılanları sormadan siler. Dışına tıklamak ise kapatmaz; bu iyi.

**Neden:** Sayfa adı adrese yazılmıyor; `beforeunload` uyarısı yalnız senaryolarda var.

**Nerede:** app/src/web/js/navigation.js:3-21 (`showPage`), 56-61

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: geri tuşu boş sayfaya çıktı; Esc ve yenileme yazılanı sormadan sildi.

**Öneri:** Sayfayı ve ayı `#islemler/2026-12` gibi adrese yaz, `popstate` ile geri dön; pencere açıkken geri tuşu pencereyi kapatsın. Dolu formda Esc'e "Yazdıklarınız silinsin mi?" sorusu.

### E-08: Kategori ve hesap hazır seçili; unutulan seçim "Kira ve Aidat / Nakit" olur

**Orta** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Tutarı yazıp Kaydet'e basan herkesin kaydı "Kira ve Aidat, Nakit" olur; bildirim yalnız "Harcama kaydedildi" der. İnceleme sırasında da bir "Ekmek" kaydı böyle kiraya yazıldı. Sınırlı üyede ilk hesap kendi cüzdanı değil ortak Nakit'tir. Gelirde hazır gelen tür "Düzenli gelir"dir; harçlık gibi tek seferlik para maaş sayılıp gelir kontrolünde "fazla" görünür.

**Neden:** Listelerin ilk sırası seçili geliyor.

**Nerede:** app/src/web/js/entry.js:111-139, 336-350

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: pencere açılınca hiçbir şey seçilmeden "Kira ve Aidat" ve "Nakit" hazır geldi.

**Öneri:** Kategori "Seçin" ile boş başlasın ve zorunlu olsun; hesap olarak kişinin son kullandığı ya da kendi hesabı gelsin. Bildirimde kategori ve hesap yazsın ("850,50 TL Mutfak, Elif kart").

**Yeni kodda:** "Aile harcaması" kutusu kalktı; hazır seçili kategori ve hesap aynı.

## Düşük önem

### E-09: Kaydı olmayan yılda rapor grafiğinin çizgileri üstteki kartların üzerine taşıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yeni kurulan her ailede Raporlar ilk açılışta bozuk: "₺0" yazıları ve çizgiler başlığın, Gelir ve Gider kutularının üstüne biniyor.

**Neden:** En büyük değer 1 kuruş varsayılınca adım 0,25 oluyor; döngü `value <= ceiling + 1` olduğundan eksen iki kat uzuyor ve SVG taşmayı kesmiyor.

**Nerede:** app/src/web/js/reports.js:124-139

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: boş yılın grafiği ekran görüntüsünde kartların üstüne taşıyor.

**Öneri:** Kayıt yoksa grafik yerine "Bu yıl kayıt yok"; döngü sınırı `ceiling + step / 2`.

### E-10: Kapalı yılın kaydı silinemeyince nedeni söylenmez

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 2025 kapalıyken bir kayıt silinince yalnız "İşlem silinemedi; kayıt listede korundu." çıkar. Aynı kaydı düzenlemek ise nedeni ve çözümü yazar. Satırdaki düzenle ve sil düğmeleri de kapalı yılda açık durur.

**Neden:** Silmede sunucunun iletisi okunmuyor. Oturum düştüğünde de aynı genel ileti çıkar.

**Nerede:** app/src/web/js/entry.js:323 ve 330-333

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: ekran genel iletiyi, sunucu ise "2025 yılı kapatıldı… önce yılı yeniden açın" iletisini verdi.

**Öneri:** Sunucu iletisini göster; kapalı yılın satırlarında düğmeleri gizle ya da kilit simgesi koy.

### E-11: Peş peşe bildirimde ikincisi yarım saniyede kapanabilir

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Bir bildirimden iki saniye sonra çıkan hata, öncekinin süresi dolunca kapanır. Ayrıca 15-20 sözcüklük iletiler de 2,6 saniye durur; okumaya yetmez ve geri getirilemez.

**Neden:** Önceki zamanlayıcı iptal edilmiyor.

**Nerede:** app/src/web/js/charts.js:208-213

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: ikinci bildirim 2,6 saniye yerine 0,4 saniye kaldı.

**Öneri:** `clearTimeout`; süreyi ileti uzunluğuna göre ayarla, hata iletilerini kullanıcı kapatana kadar tut.

### E-12: Sınırlı üyeye görmediği "Genel Bakış" söylenir; onay düğmesi telefonda ekran dışında

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Deniz haftalık bir harcama kaydedince "Vadesi gelince Genel Bakış'ta onayınızı bekler" denir; menüsünde o sayfa yoktur. Doğru yer olan İşlemler'deki tabloda "Kaydet" ve "Atla" en sağ sütundadır ve telefonda görünmez; yana kaydırılacağını belli eden bir işaret de yoktur.

**Neden:** Metin sabit (aynı sayfadaki tablo başlığı role göre değişiyor). Tablo dar ekranda kart görünümüne geçmiyor; kesik görünen boş durum yazısı da aynı nedenle.

**Nerede:** app/src/web/js/navigation.js:162; overview.js:99-105 ve index.html tekrar eden işlemler tablosu

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: 390 piksellik ekranda düğmenin sol kenarı 634. pikselde.

**Öneri:** Metni `sees("budget")` ile seç. Tabloyu telefonda satır içi karta çevir ya da vadesi gelenleri Benim Sayfam'da da göster.

### E-13: Ay kutusundan ay seçmek "Bütün aylar" listesini değiştirmez

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** İşlemler "Bütün aylar"dayken ay kutusundan Mayıs seçilince liste aynı kalır; yandaki oklar ise listeyi o aya döndürür. Aynı denetimin iki parçası farklı davranır.

**Neden:** Oklar `selectMonth` ile kapsamı sıfırlıyor, kutu `selectedMonth`'u doğrudan değiştiriyor.

**Nerede:** app/src/web/js/data.js:316-324 (karşılaştır navigation.js:44-50)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: ay kutusuyla liste "Bütün aylar"da kaldı, okla seçilen aya döndü.

**Öneri:** Kutu da `selectMonth`'u çağırsın.

### E-14: Sihirbaz kapatılınca o adımda yazılanlar sormadan siliniyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Üye ya da hesap satırları doluyken Esc, X ya da "Sonra" soru sormadan kapatıyor; "Kurulumu tamamla" 1. adımdan ve boş satırlarla başlıyor. "Geri" ise yazılanı koruyor; önceki adımlarda kaydedilenler de duruyor.

**Neden:** `openSetup` satırları temizliyor; kapatmada dolu satır denetimi yok.

**Nerede:** app/src/web/js/data.js:302-309, setup.js openSetup

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: Esc'ten sonra soru çıkmadı, yeniden açınca satırlar boştu.

**Öneri:** Dolu satır varsa sorulsun ya da satırlar oturum boyunca korunsun; eksik kalan adımdan devam edilsin.

### E-15: "Ömer" ve "ömer" iki ayrı üye olabiliyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Baş harfi Türkçe olan aynı ad üye, hesap ve kategoride iki kez eklenir; kayıtlar ikiye bölünür. Varlık ve senaryoda doğru davranır.

**Neden:** SQLite `NOCASE` yalnız ASCII harfleri tanır; `turkish_fold` denetimi yalnız varlık, senaryo ve katılma isteğinde var.

**Nerede:** app/migrations/003 (`COLLATE NOCASE`), app/src/server/records.py:17-44, 176-238, 241-290

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: "Ömer" ve "ömer", "İş kartı" ve "iş kartı" birlikte eklendi; "Kart" ve "KART" ile varlık adları doğru reddedildi.

**Öneri:** Aynı `turkish_fold` denetimi ortak bir işlevle bütün adlara uygulansın.

### E-16: Kaydedilmemiş senaryo varken "Değiştir"e basıp sayfada kalınca oturum kapanmış oluyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Tarayıcı "sayfadan ayrılınsın mı" diye soruyor; kalmayı seçince "Kararları kaydet" "Önce giriş yapın" diyor, taslak kayboluyor.

**Neden:** Oturum önce siliniyor, soru sonra geliyor.

**Nerede:** app/src/web/session.js:59-62

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi.

**Öneri:** `leaveSession` önce `confirmDiscardScenario()` çağırsın.

### E-17: Küçük metin ve yerleşim hataları

**Düşük** · Kesin · Yeni kodda: **Kısmen**

**Ne oluyor:**

- data.js:36: Yıl sonu kutusu "rakamlar bugüne kadarki kayıtlardan" diyor, ama yılın ileri tarihli taksitleri de sayılıyor (2 Ocak 2027'de harcanan ₺47.822,20, kalan eksi).
- market.py:150: "Merkez Bankası kurları alınamadı (URLError)": program terimi ekranda.
- data.js restoreData: "…dışa aktarma dosyası değil Mevcut veriler değişmedi." (arada nokta yok).
- investments.py check_positions: "2026-12-25 tarihindeki satış" (tarih biçimi; madde 7 ile ilgili).
- scenarios.js runwayText: gelirsiz ailede "Senaryo geliri harcamayı karşılıyor; her ay ₺0,00 artar"; "önce gelir girin" denmeli.
- styles.css:80: 40 harflik ad giriş ekranındaki düğmeden taşıyor.
- Telefonda Yatırımlar tablolarında değer, fark, TL etkisi ve sil düğmesi ekranın sağında; yana kaydırılacağı belli değil.

**Nasıl denendi:** Ekranlar tek tek gezilirken görüldü.

**Öneri:** Metinler düzeltilsin; ad için `overflow-wrap`; telefonda varlıklar kart görünümünde.

**İş listesi:** tarih biçimi madde 7, ötekiler listede yok.

**Yeni kodda:** Satış iletisindeki tarih biçimi düzeldi; ötekiler sürüyor.

### E-18: Küçük kullanım önerileri

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:**

1. Telefonda "Yaklaşan ödemeler" Genel Bakış'ın çok altında (4.884 piksellik sayfada yaklaşık 3.350. piksel). En sık işlem bu; yukarı alınabilir.
2. Vadesi gelen faturada tutar değiştirilemiyor; elektrik gibi değişken faturada önce Kaydet, sonra işlemi bulup düzeltmek gerekiyor. Sunucu `amount_minor` ve `transaction_date` alanlarını zaten kabul ediyor (ledger.py:324-326).
3. İleti birleşimi noktasız: "...üst sınırı aşıyor Bilgiler formda korundu." (navigation.js:167).
4. "Her ay 3'inde", "26'inde" yazım yanlışı; ek sayıya göre değişmeli ya da "Her ayın 3. günü" denmeli (family.js:138).
5. Yeni işlem penceresinde ilk odak "Kapat" düğmesinde; tutarda olsa bir dokunuş azalır.
6. Tutara göre filtrede "abc" sessizce yok sayılır; ters tarih aralığı açıklamasız "0 kayıt" verir.
7. İadesi olan harcama silinirken iadenin bağımsız kalacağı onayda söylenmiyor (davranış bilinçli, ledger.py:141).
8. Kasımdaki taksitli alışverişi Aralık'ta düzenleyince görünüm ilk taksitin ayına atlıyor (navigation.js:158).
9. Yeni kurulumda kart borcu girilip kesim günü sorulmuyor; Kartlar "Son ekstre: Borç yok" diyor, ödeme günü üç gün sonra olsa da hatırlatma çıkmıyor. Sihirbaz kesim günü ve limiti de sorabilir.
10. "Kartı düzenle" düğmesi "Hesabı düzenle" başlıklı pencere açıyor.

**Nasıl denendi:** Ekranda görüldü (1, 3, 4, 5, 6, 8, 9, 10) ya da denendi (7); 2 numara koddan.
