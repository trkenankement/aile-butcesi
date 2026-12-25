# İki yıllık simülasyon: beş kişi, 25 Aralık 2026 - 31 Aralık 2028

Uydurma, beş kişilik bir aile uygulamayı iki yıl boyunca gün gün kullandı. Amaç, tek denemede görünmeyen; zamanla, yıl dönerken, biri ayrılınca ya da birkaç kişi birlikte çalışınca çıkan sorunları bulmaktı. Adlar ve tutarlar uydurmadır; uygulamanın koduna dokunulmadı.

## Kısa sonuç

- **Hesaplar sağlam.** 25 ay sonunda ve aradaki her gün, bakiye, kart ekstresi, kasa, rapor ve yıl kapanışı bağımsız bir hesapla karşılaştırıldı: fark yok.
- **Kayıt kaybolmadı.** Beş kişi aynı anda 4.577 kayıt girdi; elektrik kesintisi de denendi. Tek istisna yedekten dönüş anında girilen kayıtlar (bilinen V-10).
- **Hız yeterli.** İki yılda 4.710 kayıtla sayfa masaüstünde 0,34 sn, 4 kat yavaşlatılmış telefonda 1 sn civarında açılıyor.
- **Sorunlar değişikliklerde.** Biri ayrılınca, hesap ya da kart değişince, yıl dönünce ve eski kalmış bir ekrandan iş yapılınca rakamlar yanlış yere yazılıyor.

İlk incelemedeki 132 bulgudan ayrı **55 yeni bulgu** var:

| Önem | Kesin | Görüş | Toplam |
|---|---|---|---|
| Yüksek | 3 | 0 | 3 |
| Orta | 26 | 2 | 28 |
| Düşük | 20 | 4 | 24 |
| **Toplam** | **49** | **6** | **55** |

- **Kesin:** hata çalıştırılarak görüldü. **Görüş:** bilinçli bir kararın yan etkisi ya da öneri.
- "En yeni kodda" sütunu geliştirme dalının `dbf3190` sürümüdür: **48 bulgu sürüyor, 3 kısmen düzelmiş, 4 kapanmış.** Simülasyon `2db318b` sürümünde yapıldı; bulguların kanıt denemeleri `e536279` sürümünde yeniden çalıştırıldı, büyük bölümü `dbf3190` gelince bir kez daha koşuldu (S-39, S-45, S-51 ve S-54 yalnız `e536279` ile denendi).
- "Var (kod okunarak)": 1.14.0'da çalıştırılmadı, aynı kod orada da duruyor.

## Aile

| Kişi | Rolü | Nasıl kullandı |
|---|---|---|
| Elif | Yönetici | Bilgisayardan; kasa, dağıtım, yıl açma ve kapatma |
| Mert | Yönetici | Yalnız telefondan; kart ağırlıklı |
| Can | Tam yetkili | Telefondan; bir ara evden ayrılıp döndü, hisse ve kripto aldı |
| Ayşe | Üye | Tabletten; kayıtlarını paylaşmıyor, altın ve döviz tutuyor |
| Deniz | Sınırlı üye | Küçük telefondan; harçlıkla geçiniyor |

## Bütün bulgular

| Kod | Önem | Durum | Konu | Bulgu | En yeni kodda | 1.14.0'da |
|---|---|---|---|---|---|---|
| S-01 | Yüksek | Kesin | Kasa | Eski bir kaydı düzeltince uygulama o aya geçiyor; sonraki "Katkı ekle" ve "Kalanı dağıt" parayı aylar öncesine yazıyor | Sürüyor | Var (kod okunarak) |
| S-02 | Yüksek | Kesin | Üyeler | "Pasifleştir" düğmesiyle ayrılan üyenin geliri bütçede sayılmaya devam ediyor | Sürüyor | Var (kod okunarak) |
| S-03 | Yüksek | Kesin | Hesaplar | Kapatılan hesaba bağlı kira her ay o hesaptan yazılmaya devam ediyor; kuralın hesabı ekrandan değiştirilemiyor | Sürüyor | Var |
| S-04 | Orta | Kesin | Ekran | "Hesap ekle" düğmesinin yazısı siliniyordu; birikimden ödeme uyarısı da formda görünmüyordu | Kapandı | Yok, 1.15.0 ile geldi |
| S-05 | Orta | Kesin | Yatırım | Dolar ve euro işlemi düzenlenirken birim fiyat kendiliğinden siliniyor | Sürüyor | Yok, 1.15.0 ile geldi |
| S-06 | Orta | Kesin | Giriş | Aynı tarayıcıda unutulan sekme, kullanılan sekmenin oturumunu kapatıyor | Sürüyor | Yok, 1.15.0 ile geldi |
| S-07 | Orta | Kesin | Bütçe | Üye eklenince ya da ayrılınca kapalı yıllar dahil geçmiş ayların kişisel sınırları değişiyor | Sürüyor | Yok, 1.15.0 ile geldi |
| S-08 | Orta | Kesin | Gizlilik | "Sınırlı üye" kendi harçlık sınırından ailenin aylık gelirini hesaplayabiliyor | Sürüyor | Yok, 1.15.0 ile geldi |
| S-09 | Orta | Kesin | Yıl kapanışı | Geçen yıl kaldırılan kategoriyi geri açmak, kapatılmamış geçen yılın kalanını değiştiriyor ve geri alınamıyor | Sürüyor | Kısmen (orada geri alınabiliyor) |
| S-10 | Orta | Kesin | Genel Bakış | "Sağlık ve yatırıma ayrılacak" tutarı geçen yıldan devredeni saymıyor | Sürüyor | Yok (orada iki rakam da devredeni saymıyor) |
| S-11 | Orta | Kesin | Birlikte kullanım | Yenilenmemiş ekrandan tekrar eden ödeme düzenlenince ödenmiş ay geri geliyor, kira iki kez yazılıyor | Sürüyor | Var |
| S-12 | Orta | Kesin | Birlikte kullanım | İki yönetici "Kalanı dağıt" yapınca dağıtım iki kez yazılıyor | Sürüyor | Var |
| S-13 | Orta | Kesin | Yıl kapanışı | Kapatılmayan yılı hiçbir ekran hatırlatmıyor; sırası bozulursa kalan para açık yıla ulaşmıyor | Sürüyor | Var |
| S-14 | Orta | Kesin | Kartlar | Değiştirilen eski kartın borcu ödenemiyor ve toplamlardan çıkıyor | Sürüyor | Var |
| S-15 | Orta | Kesin | Kartlar | Uygulamaya borcuyla eklenen kartın ilk ödemesi "ödenecek 0" görünüyor, hatırlatma bir ay geç geliyor | Sürüyor | Var |
| S-16 | Orta | Kesin | Yıl kapanışı | Yatırım kategorisi değiştirilince geçen yıldan devreden, Aile Kasası'ndan ve "Kalanı dağıt"tan kayboluyor | Sürüyor | Muhtemelen (kod okunarak) |
| S-17 | Orta | Kesin | Yatırım | "Alım / satım gir" penceresi hesapta olmayan parayı uyarmıyor | Sürüyor | Bakılmadı |
| S-18 | Orta | Kesin | Yatırım | Bedelsiz ya da bölünme birkaç gün geç girilince değer yarıya iniyor | Sürüyor | Yok (bedelsiz orada yok) |
| S-19 | Orta | Kesin | Yatırım | Bitcoin adedi 8 haneyle girilemiyor, küçük alımlar yuvarlanıyor | Sürüyor | Var (kod okunarak) |
| S-20 | Orta | Kesin | Senaryolar | Aynı senaryoda "birikim kaç ay yeter" kişiye göre değişiyor | Sürüyor | Var (kod okunarak) |
| S-21 | Orta | Kesin | Gizlilik | Kişisele çevrilen kategorideki eski tekrar kuralı, paylaşmayan üyenin harcamasını göstermeye devam ediyor | Sürüyor | Var |
| S-22 | Orta | Kesin | Gizlilik | Aile hedefi kişisel hesaba bağlanınca o hesabın gizli bakiyesi başkalarına açılıyor | Sürüyor | Var |
| S-23 | Orta | Kesin | Gizlilik | Gizli toplama her gün bakan kişi harcamaların gününü ve tutarını bulabiliyor | Sürüyor | Var |
| S-24 | Orta | Kesin | Yedek | Eski yedeğe dönünce kapatılmış paylaşım açılıyor, eski PIN geçerli oluyor; haber verilmiyor | Sürüyor | Bakılmadı |
| S-25 | Orta | Kesin | Yedek | Kayıt dosyasının bir köşesi bozulunca uygulama boş aile gösteriyor, yedek listesi de boş görünüyor | Sürüyor | Bakılmadı |
| S-26 | Orta | Görüş | Yılbaşı | Kişilerin biriken "Özel Hedefler" payı 1 Ocak'ta sıfırlanıyor | Sürüyor | Yok (yeni özellik) |
| S-27 | Orta | Görüş | Yıl kapanışı | Yatırıma ayrılması planlanan ama ayrılmayan para sonraki yıla geçmiyor | Sürüyor | Var (kod okunarak) |
| S-28 | Orta | Kesin | Ay dönümü | Gece açık kalan sayfa yeni aya geçmiyor; ocak katkısı aralığa yazılıyor | Kısmen | Var (kod okunarak) |
| S-29 | Orta | Kesin | Birlikte kullanım | Yenilenmemiş ekrandan üye düzenlemek, geri alınan yetkiyi ve pasifleştirmeyi geri veriyordu | Kısmen | Var |
| S-30 | Orta | Kesin | Giriş | Oturum kapanmışken ya da uygulama yeniden başlamışken "Kaydet" formu siliyordu | Kapandı | Yok (orada E-05 vardı) |
| S-31 | Orta | Kesin | Telefon | Telefonda geciken kira ve kart uyarısı dört ekran aşağıda kalıyordu | Kapandı | Bakılmadı |
| S-32 | Düşük | Görüş | Taksit | Aralık'ta başlayan taksitli alışveriş, yıl kapanınca yeni yıldaki taksitleriyle birlikte kilitleniyor | Sürüyor | Muhtemelen |
| S-33 | Düşük | Kesin | Kartlar | Ödenmeyen kart borcunun "Gecikti" uyarısı yeni ekstre kesilince kayboluyor | Sürüyor | Bakılmadı |
| S-34 | Düşük | Kesin | Birikim | Hesabın bağlı olduğu birikim değişince kapalı yılların birikimi de öteki kategoriye taşınıyor | Sürüyor | Bakılmadı |
| S-35 | Düşük | Kesin | Yıl kapanışı | Kapalı yıla geriye dönük gelir girilebiliyor, o yılın planı değişiyor | Sürüyor | Bakılmadı |
| S-36 | Düşük | Kesin | Kasa | Beklenen kasa katkısı değişince geçmişteki beklenti siliniyor; dönen üyeye yokken geçen aylar "eksik" yazılıyor | Sürüyor | Muhtemelen |
| S-37 | Düşük | Kesin | Giriş | Kilitlenen üyeye yöneticinin verdiği yeni PIN kodu, bekleme bitene kadar çalışmıyor | Sürüyor | Bakılmadı |
| S-38 | Düşük | Görüş | Hedefler | Hedefe ulaşılıp para harcanınca hedef "Süresi geçti, %0" oluyor | Sürüyor | Var |
| S-39 | Düşük | Kesin | Senaryolar | Senaryolar sayfası menüden kaldırılınca devredeki senaryo Genel Bakış'tan kapatılamıyor | Sürüyor | Bakılmadı |
| S-40 | Düşük | Kesin | Demo | Biri demoyu açınca evdeki ötekiler nedenini görmeden "Şifre yanlış" alıyor | Sürüyor | Yok, 1.15.0 ile geldi |
| S-41 | Düşük | Kesin | Yatırım | Elde adet varken pasifleştirilen varlığın fiyatı donuyor ama toplamda sayılıyor | Sürüyor | Muhtemelen |
| S-42 | Düşük | Kesin | Yatırım | Borsadan çıkan hisse sıfır değerle kapatılamıyor; elde kalmasa da hata iletisi sürüyor | Sürüyor | Var (0 fiyat; kod okunarak) |
| S-43 | Düşük | Kesin | Raporlar | "En büyük 5 harcama" yıl boyunca beş kez "Kira" yazıyor | Sürüyor | Var (kod okunarak) |
| S-44 | Düşük | Kesin | Benim Sayfam | Harçlıkla geçinen Deniz'in "Gelirden kalan" rakamı her ay kırmızı eksi | Sürüyor | Var (kod okunarak) |
| S-45 | Düşük | Kesin | Hız | İki yıllık listeyi sonuna kadar açmak telefonda iki dakikaya yakın sürüyor | Sürüyor | Bakılmadı |
| S-46 | Düşük | Kesin | İşlemler | Kapalı yılın kaydı düzenlenebilir gibi açılıyor, kapalı olduğu ancak "Kaydet"te söyleniyordu | Kapandı | Bakılmadı |
| S-47 | Düşük | Kesin | Gizlilik | Yanlışlıkla paylaşmayan üye adına yazılan harcamayı, yazan kişi göremiyor ve düzeltemiyor | Sürüyor | Var |
| S-48 | Düşük | Kesin | Gizlilik | Gizli varlığın adı "zaten var" iletisiyle belli oluyor | Sürüyor | Var |
| S-49 | Düşük | Kesin | Gizlilik | "Tam yetkili" üye, kategoriyi aileye çevirerek başkasının yeni harcamalarını görebiliyor | Sürüyor | Var |
| S-50 | Düşük | Kesin | Giriş | Kullanılmayan giriş kodu yıllarca geçerli kalıyor | Sürüyor | Yok, 1.15.0 ile geldi |
| S-51 | Düşük | Kesin | Giriş | Ortak tablette önceki kişinin sekmesi açık kalıyor | Kısmen | Bakılmadı |
| S-52 | Düşük | Görüş | Gizlilik | Paylaşımı bir kez açıp kapatan üyenin bakiyesi sonradan da hesaplanabiliyor | Sürüyor | Bakılmadı |
| S-53 | Düşük | Kesin | Giriş | "7 gün" oturum süresi seçilse bile tarayıcı kapanınca yeniden şifre isteniyor | Sürüyor | Yok, 1.15.0 ile geldi |
| S-54 | Düşük | Kesin | İşletim | Cihazın saati bir kez ileri gidip düzelirse kur ve fiyat alımı sessizce duruyor | Sürüyor | Bakılmadı |
| S-55 | Düşük | Görüş | Yedek | Kendiliğinden alınan günlük yedeklerle 30 günden eskiye dönülemiyor | Sürüyor | Var |

## Yüksek önem

### S-01: Eski bir kaydı düzeltince uygulama o aya geçiyor; sonraki "Katkı ekle" ve "Kalanı dağıt" parayı aylar öncesine yazıyor

**Yüksek** · Kesin · Kasa · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** Mert Eylül 2027'de, Ocak'taki bir sinema kaydını düzeltti. Kaydedince üstteki ay sessizce Ocak'a döndü. Ardından "Katkı ekle" 01/01/2027 tarihiyle, "Kalanı dağıt" 31/01/2027 tarihiyle açıldı: 20.000 TL katkı ve 32.043,01 TL dağıtım Ocak'a yazıldı. Eylül'de Mert hâlâ "20.000 bekleniyor" görünüyor. Hesap bakiyeleri doğru, ama katkı ve birikim yanlış ayda.

**Neden:** Her kayıttan sonra seçili ay kaydın ayına çevriliyor; kasa düğmeleri de tarihi bugünden değil seçili aydan alıyor.

**Öneri:** Düzenlemeden sonra seçili ay değişmesin. Seçili ay bu ay değilse pencerede "Ocak 2027'ye yazılacak" yazsın.

**Yer:** `app/src/web/js/navigation.js` (kayıt sonrası `selectedMonth`), `kasa.js` (`addContribution`, dağıtım tarihi)

### S-02: "Pasifleştir" düğmesiyle ayrılan üyenin geliri bütçede sayılmaya devam ediyor

**Yüksek** · Kesin · Üyeler · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** Aynı pencerede üyeyi çıkarmanın iki yolu var ve iki ayrı sonuç veriyor. "Etkin" kutusunu kaldırınca Can'ın geliri gelecek aydan 0 oluyor: 2028 yıllık planı 2.175.600 TL. Kırmızı "Pasifleştir" düğmesine basınca gelir kalıyor: plan 2.641.200 TL, yani 465.600 TL fazla. Bütün kategori bütçeleri de buna göre büyük çıkıyor.

**Neden:** Düğme üyeyi doğrudan pasif yapıyor; geliri sıfırlayan adım yalnız kutu yolunda çalışıyor.

**Öneri:** Düğme de aynı adımı çalıştırsın; önceden düğmeyle ayrılmış üyeler bir kez düzeltilsin. O zamana kadar üyeyi kutuyla pasifleştirin.

**Yer:** `app/src/server/writes.py` (`DELETE` ile pasifleştirme), `records.py` `sync_member_income`

### S-03: Kapatılan hesaba bağlı kira her ay o hesaptan yazılmaya devam ediyor; kuralın hesabı ekrandan değiştirilemiyor

**Yüksek** · Kesin · Hesaplar · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Kasa hesabı Kasım 2027'de değişti ve eskisi pasifleştirildi. Kira ve aidat 14 ay boyunca eski kasadan yazıldı; eski kasa iki yılın sonunda −352.100 TL oldu. Pasif hesap toplama girmediği için Genel Bakış ve "Kasadaki para" olduğundan yüksek görünüyor. Elle kayıtta pasif hesap reddediliyor, "Kaydet" düğmesinde reddedilmiyor.

**Neden:** Tekrar eden kural eski hesabını koruyor; düzenleme penceresinde hesap alanı yok. Hesap pasifleştirilirken bağlı kurallardan söz edilmiyor.

**Öneri:** Kural penceresine hesap seçimi konsun; pasifleştirirken bağlı kurallar sayılıp yeni hesap sorulsun.

**Yer:** `app/src/server/ledger.py` `post_recurring`, `app/src/web/js/settings.js` (kural penceresi)

## Orta önem

### S-04: "Hesap ekle" düğmesinin yazısı siliniyordu; birikimden ödeme uyarısı da formda görünmüyordu

**Orta** · Kesin · Ekran · En yeni kodda: **Kapandı** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Aile ve Hesaplar sayfasında "Hesap ekle" yerine boş bir kutu duruyor. Acil durum hesabından gider girilince çıkması gereken "Bu hesapta 54.000,00 nakit var" uyarısı da formda değil, arkadaki bu düğmenin üstünde yazıyor.

**Neden:** Sayfada iki ayrı ögeye aynı kimlik (`account-note`) verilmişti. Not yazılırken gelen `dbf3190` ile düzeltildi; düğme yeniden denendi.

**Öneri:** Testlere "aynı kimlik iki kez yok" denetimi eklenebilir.

**Yer:** `app/src/web/index.html` (`account-note` iki yerde), `app/src/web/js/entry.js`

### S-05: Dolar ve euro işlemi düzenlenirken birim fiyat kendiliğinden siliniyor

**Orta** · Kesin · Yatırım · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Ayşe'nin 34 döviz kaydının 34'ünde "Düzenle"ye basınca adet ve kur dolu, birim fiyat boş geliyor. Yalnız not eklemek isteyen bile kaydedemiyor. Oraya 1 yerine kuru yazan kişide tutar kur kadar katlanır.

**Neden:** Nakitten kalan "1"i temizleyen satır, gerçekten 1 olan döviz fiyatını da siliyor.

**Öneri:** Alan yalnız az önce nakit seçiliyken doldurulduysa temizlensin.

**Yer:** `app/src/web/js/invest.js` `applyTradeType`

### S-06: Aynı tarayıcıda unutulan sekme, kullanılan sekmenin oturumunu kapatıyor

**Orta** · Kesin · Giriş · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Elif akşam bir sekmeyi açık unuttu, sabah öteki sekmede çalışıyor. Unutulan sekme 12 saati doldurunca kendiliğinden "çıkış" gönderdi; Elif "Kaydet"e basınca giriş ekranına düştü. Ortak tablette başkasının oturumunu da kapatıyor.

**Neden:** Her sekme yalnız kendi tıklamalarını sayıyor ve süre dolunca ortak oturumu siliyor.

**Öneri:** Sekme önce sunucuya oturumun kullanılıp kullanılmadığını sorsun; kullanılıyorsa kapatmasın.

**Yer:** `app/src/web/js/preferences.js` (süre denetimi), `app/src/web/session.js`

### S-07: Üye eklenince ya da ayrılınca kapalı yıllar dahil geçmiş ayların kişisel sınırları değişiyor

**Orta** · Kesin · Bütçe · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Aileye bebek eklenince, kapatılmış Mayıs 2027'nin Harçlık sınırı 1.320,60'tan 1.100,50 TL'ye indi; o ay "kaldı" yazan satır "aşıldı" oldu. Can ayrılınca aynı sınır 1.650,75'e çıktı. Biriken "Özel Hedefler" payı da geriye dönük değişiyor.

**Neden:** Her ayın payı, o ayki kişi sayısına değil bugünkü etkin üye sayısına bölünüyor.

**Öneri:** Üyenin katıldığı ve ayrıldığı ay tutulsun; en azından kapalı yılda kişi sayısı oranlarla birlikte dondurulsun.

**Yer:** `app/src/server/plan.py` `personal_limits`

### S-08: "Sınırlı üye" kendi harçlık sınırından ailenin aylık gelirini hesaplayabiliyor

**Orta** · Kesin · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Deniz'e gelirler ve raporlar kapalı, ama "sınırınız 1.320,60 TL" yazıyor. Harçlık oranını (hazır değeri %3) ve kişi sayısını bilen 1.320,60 × 5 ÷ 0,03 ile ailenin gelirini buluyor. 24 ayın 24'ünde tuttu.

**Neden:** Sınır bütün gelirin sabit bir yüzdesi ve role bakılmadan herkese gönderiliyor.

**Öneri:** Bütçeyi görmeyen rolde yuvarlanmış sınır ya da yöneticinin yazdığı bir harçlık tutarı gösterilsin.

**Yer:** `app/src/server/plan.py` `personal_limits`, `family.py`

### S-09: Geçen yıl kaldırılan kategoriyi geri açmak, kapatılmamış geçen yılın kalanını değiştiriyor ve geri alınamıyor

**Orta** · Kesin · Yıl kapanışı · En yeni kodda: **Sürüyor** · 1.14.0'da: Kısmen (orada geri alınabiliyor)

**Ne oluyor:** 2027'de kaldırılan kategori 2028'de yeniden etkinleştirilince 2027'den devredecek tutar 434.171,47'den 480.355,43 TL'ye çıktı. Yanlışlıkla açıldığını görüp yeniden kaldırınca da 480.355,43'te kaldı. Kapalı yıl, yeniden açılmadıkça etkilenmiyor.

**Neden:** P-15'in düzeltmesi pasifliğin başladığı yılı tek alanda tutuyor; geri açınca bu bilgi siliniyor.

**Öneri:** Etkin olduğu yıllar ayrı ayrı saklansın ya da geri açarken "2027 açık, kalanı değişecek" densin.

**Yer:** `app/src/server/records.py`, `plan.py` `in_use` (`inactive_from`)

### S-10: "Sağlık ve yatırıma ayrılacak" tutarı geçen yıldan devredeni saymıyor

**Orta** · Kesin · Genel Bakış · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok (orada iki rakam da devredeni saymıyor)

**Ne oluyor:** Şubat 2028'de aynı kartta üstte 56.320,00 TL, altta aynı iki kategorinin toplamı 125.443,64 TL yazıyor. Fark yılın her ayı 69.123,64 TL.

**Neden:** P-08 ile kategori satırlarına devreden eklendi, üstteki toplama eklenmedi.

**Öneri:** Üstteki toplam da satırlarla aynı hesabı kullansın.

**Yer:** `app/src/web/js/budget.js` `reservedAllocated`, `scenarios.js`

### S-11: Yenilenmemiş ekrandan tekrar eden ödeme düzenlenince ödenmiş ay geri geliyor, kira iki kez yazılıyor

**Orta** · Kesin · Birlikte kullanım · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Elif 1 Mart'ta kirayı işledi. Mert, daha önce açtığı sayfada yalnız tutarı düzeltti. Kira yeniden "bekliyor" oldu, "Kaydet"e basınca Mart'a iki kira yazıldı (24.500 + 26.000).

**Neden:** Pencere, değişmese de eski "Sonraki tarih"i gönderiyor. En yeni koddaki çakışma denetimi bunu yakalamıyor, çünkü ödemeyi işlemek kuralın sürümünü artırmıyor (sürüm gönderilerek de denendi).

**Öneri:** Ödeme işlenince kuralın sürümü artsın; sunucu, işlenmiş vadeye geri dönmeyi reddetsin.

**Yer:** `app/src/server/ledger.py` `post_recurring`, `advance_recurring`

### S-12: İki yönetici "Kalanı dağıt" yapınca dağıtım iki kez yazılıyor

**Orta** · Kesin · Birlikte kullanım · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Elif 45.043,01 TL'yi dağıttı. Mert'in daha önce açılmış sayfası hâlâ "ayrılan 0,00" gösteriyordu, o da dağıttı. Aile Kasası 90.413,79'dan 327,77 TL'ye indi. 25 ayın 25'inde iki istek de kabul edildi.

**Neden:** Sunucu o ay ne kadar ayrıldığına bakmıyor, pencere açılırken veri yenilenmiyor.

**Öneri:** Pencere açılınca veri yenilensin; o ay dağıtım yapılmışsa "Elif bu ay 45.043 ayırmış" diye sorulsun.

**Yer:** `app/src/server/writes.py` `distribute_savings`, `app/src/web/js/kasa.js`

### S-13: Kapatılmayan yılı hiçbir ekran hatırlatmıyor; sırası bozulursa kalan para açık yıla ulaşmıyor

**Orta** · Kesin · Yıl kapanışı · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** 2028 eklenince uyarı kayboluyor; Haziran 2028'de yedi sayfanın hiçbirinde "2027 kapatılmadı" yazmıyor. 2027 açıkken 2028 de uyarısız kapatılabiliyor. Sonra 2027 kapatılınca kalanı artık kilitli olan 2028'e yazılıyor, 2029 bunu görmüyor. Simülasyondaki ailede bu 829.483,63 TL'lik bütçe payı.

**Neden:** Yıl açarken sıra denetleniyor, kapatırken denetlenmiyor. Genel Bakış yalnız eksik yılı ve bekleyen yatırımı kontrol ediyor.

**Öneri:** Ocak'tan başlayarak "2027 kapatılmadı" uyarısı çıksın; önceki yıl açıksa kapatma durdurulsun. Olduysa çözümü: sonraki yılı yeniden açıp sırayla kapatmak.

**Yer:** `app/src/server/plan.py` `close_year`, `app/src/web/js/scenarios.js` (uyarılar)

### S-14: Değiştirilen eski kartın borcu ödenemiyor ve toplamlardan çıkıyor

**Orta** · Kesin · Kartlar · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Eski kart, üstünde borç ve süren taksit varken pasifleştirildi. Ödeme 20 ay üst üste "Hedef hesap pasif" diye reddedildi, taksitler karta işlenmeye devam etti. Borç Genel Bakış'tan çıktığı için aile daha zengin görünüyor; Benim Sayfam ise borcu saymayı sürdürüyor. P-16'nın kart tarafı; ödemenin reddi yeni.

**Neden:** Pasif hesap kuralı, borcu olan kartla boş hesabı ayırmıyor.

**Öneri:** Borcu ya da gelecek taksiti olan kart "harcamaya kapalı, ödemeye açık" olabilsin. Geçici çözüm: kartı etkinleştirip ödemek.

**Yer:** `app/src/server/ledger.py` (hedef hesap denetimi), `app/src/web/js/overview.js`, `me.js`

### S-15: Uygulamaya borcuyla eklenen kartın ilk ödemesi "ödenecek 0" görünüyor, hatırlatma bir ay geç geliyor

**Orta** · Kesin · Kartlar · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Kesimi 15, son ödemesi 5 olan kart 25 Aralık'ta 5.000 TL borçla eklendi. Gerçek son ödeme günü 5 Ocak. Uygulama 16 Ocak'a kadar "ödenecek 0,00" diyor, sonra aynı borcu 5 Şubat vadesiyle gösteriyor.

**Neden:** Son kesim açılış tarihinden önceyse ekstre yalnız uygulamadaki harcamalardan hesaplanıyor.

**Öneri:** Açılış borcu ilk ekstre sayılsın ya da "Bunun ne kadarı son ekstrenizde?" diye sorulsun.

**Yer:** `app/src/server/balances.py` `card_summary`

### S-16: Yatırım kategorisi değiştirilince geçen yıldan devreden, Aile Kasası'ndan ve "Kalanı dağıt"tan kayboluyor

**Orta** · Kesin · Yıl kapanışı · En yeni kodda: **Sürüyor** · 1.14.0'da: Muhtemelen (kod okunarak)

**Ne oluyor:** 2027'den 829.483,63 TL devretmişti. "Yatırım" kaldırılıp yerine "Fonlar" açılınca kasa ayda 95.535,64 yerine 26.412 TL öneriyor. Yıllık Plan devredeni pasif satırda göstermeye devam ediyor. Kategorinin yalnız adını değiştirmek sorunsuz.

**Neden:** Devreden, kapanıştaki kategoriye bağlı kalıyor; kasa ise yalnız etkin kategorileri listeliyor.

**Öneri:** Kategori kaldırılırken devredenin nereye geçeceği sorulsun.

**Yer:** `app/src/web/js/kasa.js` `savingCategories`, `app/src/server/plan.py`

### S-17: "Alım / satım gir" penceresi hesapta olmayan parayı uyarmıyor

**Orta** · Kesin · Yatırım · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Bakiyeyi aşan 214.000 TL'lik alım uyarısız kaydoldu; kart "Yatırılmayı bekleyen −202.509,85" gösterdi, nedenini yazmadı. Aynı alım "Varlık ekle" penceresinde yapılsa uyarı çıkıyor.

**Neden:** Uyarı yalnız ilk alım penceresine yazılmış.

**Öneri:** Aynı uyarı bu pencereye de konsun; eksi bakiyede kısa bir açıklama olsun.

**Yer:** `app/src/web/js/invest.js` `updateTradeSummary`

### S-18: Bedelsiz ya da bölünme birkaç gün geç girilince değer yarıya iniyor

**Orta** · Kesin · Yatırım · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok (bedelsiz orada yok)

**Ne oluyor:** 100 hisse 200 TL iken %100 bedelsiz oldu, fiyat 100'e indi. Paylar iki gün sonra bugünün tarihiyle girilince 20.000 yerine 10.000 TL ve 10.000 TL zarar göründü. 10'a 1 birleştirmede değer 10 katına çıkıyor. Tarih borsadaki güne çekilince düzeliyor.

**Neden:** Girilen tarihten eski fiyat, bölünmeden önceki fiyat sanılıp bir kez daha düzeltiliyor.

**Öneri:** Pencereye "Tarih olarak borsada bölündüğü günü yazın" eklensin.

**Yer:** `app/src/server/investments.py` `portfolio`, `app/src/web/js/invest.js`

### S-19: Bitcoin adedi 8 haneyle girilemiyor, küçük alımlar yuvarlanıyor

**Orta** · Kesin · Yatırım · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** 0,00026937 yazınca "en çok 6 hane" deniyor. 1.000 TL'lik 22 alımda toplam 283,54 TL sapma birikti; en kötüsü tek alımda %2,8. Uygulamadaki adet ve nakit, borsa hesabıyla tutmuyor.

**Neden:** Fiyatın hanesi artırıldı (Y-01), adedinki artırılmadı.

**Öneri:** Adette 8 hane saklansın.

**Yer:** `app/src/web/js/invest.js` `toMicro`, veritabanında `quantity_micro`

### S-20: Aynı senaryoda "birikim kaç ay yeter" kişiye göre değişiyor

**Orta** · Kesin · Senaryolar · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** Aralık 2028'de "İşsizlik" senaryosu Elif'e 38, Can'a 16, Ayşe'ye 14 ay diyor. Gelir, harcama ve açık üçünde de aynı. Birikime yalnız bakan kişinin görebildiği hesaplar giriyor, ekran bunu söylemiyor.

**Neden:** Açık bütün ailenin, birikim yalnız görünen hesapların toplamı.

**Öneri:** Görünmeyen hesap varsa ay sayısı yerine "yalnız gördüğünüz hesaplarla" yazsın.

**Yer:** `app/src/web/js/scenarios.js`

### S-21: Kişisele çevrilen kategorideki eski tekrar kuralı, paylaşmayan üyenin harcamasını göstermeye devam ediyor

**Orta** · Kesin · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Ayşe paylaşmıyor. Kategori aileden kişisele çevrildikten sonra elle girdiği harcama gizli, ama aynı kategorideki aylık ödeme adı ve tutarıyla Can'a görünüyor.

**Neden:** "Aile harcaması" işareti kuralın içinde ilk günkü haliyle saklı kalıyor.

**Öneri:** Kategorinin işareti değişince bağlı kurallar da güncellensin.

**Yer:** `app/src/server/ledger.py` `post_recurring`

### S-22: Aile hedefi kişisel hesaba bağlanınca o hesabın gizli bakiyesi başkalarına açılıyor

**Orta** · Kesin · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Yönetici aile hedefini Ayşe'nin hesabına bağlayabiliyor, uyarı çıkmıyor. Can, Ayşe'nin bakiyesini hesap listesinde görmüyor, ama hedefin "birikeni" olarak kuruşuna kadar görüyor.

**Neden:** Aile hedefi herkese açık; bağlı hesabın gizli olup olmadığına yalnız kişisel hedefte bakılıyor.

**Öneri:** Aile hedefine yalnız aile hesabı bağlanabilsin ya da hesabın sahibi onaylasın.

**Yer:** `app/src/server/access.py` (`goals` süzgeci)

### S-23: Gizli toplama her gün bakan kişi harcamaların gününü ve tutarını bulabiliyor

**Orta** · Kesin · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Can üç ay boyunca günde bir kez toplama baktı ve Ayşe'nin 20 gizli harcamasının 18'ini günü, kategorisi ve tutarıyla çıkardı. G-16 yalnız ayda tek harcama durumunu söylüyordu.

**Neden:** Toplam her kayıttan sonra hemen ve kuruşuna kadar güncelleniyor.

**Öneri:** Kişi adı gizlenip toplam aile düzeyinde verilsin ya da kişi kırılımı ay bitince gösterilsin. En azından metin bunu söylesin.

**Yer:** `app/src/server/access.py` `hidden_totals`

### S-24: Eski yedeğe dönünce kapatılmış paylaşım açılıyor, eski PIN geçerli oluyor; haber verilmiyor

**Orta** · Kesin · Yedek · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Ayşe paylaşımı kapatıp PIN'ini değiştirdi; Elif bir önceki yedeğe döndü. Can, Ayşe'nin 19 kişisel harcamasını ve bakiyesini yeniden gördü. Ayşe'nin yeni PIN'i yanlış, eskisi geçerli oldu.

**Neden:** Yedek her şeyi o güne götürüyor; onay sorusu yalnız kayıt sayılarını yazıyor.

**Öneri:** Dönüşte paylaşım tercihinin daha gizli olanı korunsun; onayda "PIN'ler ve paylaşım tercihleri de eskiye döner" densin.

**Yer:** `app/src/server/backup.py`, `app/src/web/js/data.js`

### S-25: Kayıt dosyasının bir köşesi bozulunca uygulama boş aile gösteriyor, yedek listesi de boş görünüyor

**Orta** · Kesin · Yedek · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** İşlemler tablosunun tek sayfası bozulunca giriş yapılıyor, ama ekranda "0 kayıt, 0 üye" ve bütün tutarlar 0,00 çıkıyor. Yedek listesi de boş görünüyor; oysa sunucuda yedekler duruyor. V-07'den farkı: orada uygulama açılmıyor, burada açılıp yanlış şey gösteriyor.

**Neden:** Sayfa önce ayarları yüklüyor; o adım hata verince gerisi hiç yüklenmiyor ve boş değerler çiziliyor.

**Öneri:** Ayarlar okunamazsa boş sayfa yerine yedekleri listeleyen kurtarma sayfası açılsın.

**Yer:** `app/src/web/js/core.js` `loadSettings`, `data.js`

### S-26: Kişilerin biriken "Özel Hedefler" payı 1 Ocak'ta sıfırlanıyor

**Orta** · Görüş · Yılbaşı · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok (yeni özellik)

**Ne oluyor:** 31 Aralık 2027'de kişi başı 31.679,59 TL pay birikmişti; 2 Ocak'ta 2.641,20 görünüyor. Ailenin harcamadığı 158.397,93 TL'lik pay ne kişiye ne yatırıma geçiyor. Hesaptaki para duruyor, kaybolan bütçe hakkı.

**Neden:** Birikme her ocakta baştan başlıyor; yıl kapanışı bu payı bilerek dışarıda bırakıyor.

**Öneri:** Karar sizin: kişiye devretmek, yatırıma katmak ya da sıfırlamak. Hangisi olursa yıl sonu ekranında yazsın.

**Yer:** `app/src/web/js/plan.js`, `app/src/server/plan.py` `year_summary`

### S-27: Yatırıma ayrılması planlanan ama ayrılmayan para sonraki yıla geçmiyor

**Orta** · Görüş · Yıl kapanışı · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** 2027'den devreden 829.483,63 TL ile 2028 yatırım planı 1.234.839,48 oldu. Aile yalnız 108.000 ayırdı. Kapanışta geriye kalan 1.126.839,48 için satır ya da uyarı yok; 2029'a yalnız harcama kalanı geçti.

**Neden:** Kapanış yalnız harcama kategorilerinin kalanına bakıyor; belgede de böyle yazıyor.

**Öneri:** Yıl sonu tablosuna "planlanan / ayrılan / ayrılmayan" satırı eklensin, devretmek seçenek olarak sorulsun.

**Yer:** `app/src/server/plan.py` `year_summary`, `close_year`

### S-28: Gece açık kalan sayfa yeni aya geçmiyor; ocak katkısı aralığa yazılıyor

**Orta** · Kesin · Ay dönümü · En yeni kodda: **Kısmen** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** Elif'in sayfası yılbaşı gecesi açık kaldı. Sabah "Katkı ekle" 01/12/2027 tarihiyle açıldı ve 25.000 TL Aralık'a yazıldı; Ocak'ta "bekleniyor" görünmeye devam etti. En yeni kodda sayfa yenilenince doğru ay geliyor, yenilenmeden aynı sonuç sürüyor.

**Neden:** Sayfa gün değişimini izlemiyor; seçili ay yalnız sayfa açılırken belirleniyor.

**Öneri:** Sayfa öne gelince ve gün değişince kayıtlar yenilensin; seçili ay "bu ay" idiyse yeni aya geçsin.

**Yer:** `app/src/web/js/forms.js`, `core.js`, `kasa.js`

### S-29: Yenilenmemiş ekrandan üye düzenlemek, geri alınan yetkiyi ve pasifleştirmeyi geri veriyordu

**Orta** · Kesin · Birlikte kullanım · En yeni kodda: **Kısmen** · 1.14.0'da: Var

**Ne oluyor:** Elif Can'ı "Sınırlı üye" yaptı; Mert eski sayfasından yalnız katkıyı kaydedince Can yeniden "Tam yetkili" oldu. En yeni kod bunu "başkası değiştirdi" diye durduruyor. Kalan parça: pasifleştirilip yeniden etkinleştirilen üyenin eski oturumu, yeniden giriş istemeden çalışmaya devam ediyor.

**Neden:** Pasifleştirme oturumları silmiyor, yalnız geçici olarak geçersiz sayıyor.

**Öneri:** Pasifleştirme o üyenin bütün oturumlarını silsin.

**Yer:** `app/src/server/access.py` (oturumlar), `writes.py`

### S-30: Oturum kapanmışken ya da uygulama yeniden başlamışken "Kaydet" formu siliyordu

**Orta** · Kesin · Giriş · En yeni kodda: **Kapandı** · 1.14.0'da: Yok (orada E-05 vardı)

**Ne oluyor:** 2db318b sürümünde yazılan kayıt iletisiz kayboluyordu. En yeni kodda aynı kişi girince form "Oturumunuz sona ermişti; yazdıklarınız duruyor" iletisiyle geri geliyor ve kaydoluyor (gerçek tarayıcıda denendi).

**Neden:** Oturum düşünce sayfa hemen yenileniyordu.

**Öneri:** Yalnız işlem formu korunuyor; yatırım ve ayar pencereleri için de düşünülebilir.

**Yer:** `app/src/web/js/entry.js` `keepDraft`, `restoreDraft`

### S-31: Telefonda geciken kira ve kart uyarısı dört ekran aşağıda kalıyordu

**Orta** · Kesin · Telefon · En yeni kodda: **Kapandı** · 1.14.0'da: Bakılmadı

**Ne oluyor:** "Yaklaşan ödemeler" telefonda sayfanın 3.370. pikselindeydi; en yeni kodda 484. pikselde, ilk ekranda görünüyor.

**Neden:** Dar ekranda sağ sütun en alta iniyordu.

**Öneri:** Yapılacak bir şey yok.

**Yer:** `app/src/web/styles.css`

## Düşük önem

### S-32: Aralık'ta başlayan taksitli alışveriş, yıl kapanınca yeni yıldaki taksitleriyle birlikte kilitleniyor

**Düşük** · Görüş · Taksit · En yeni kodda: **Sürüyor** · 1.14.0'da: Muhtemelen

**Ne oluyor:** Yanlış kategori düzeltilemiyor, kalan taksitler silinemiyor. İleti yalnız "2027 kapatıldı" diyor; kayıt 2028 tarihli göründüğü için anlaşılmıyor.

**Neden:** Taksit grubu bütün olarak düzenleniyor ve ilk taksiti kapalı yılda.

**Öneri:** İletiye "ilk taksiti 2027'de" eklensin. Geçici çözüm: iade girmek ya da yılı yeniden açmak.

**Yer:** `app/src/server/ledger.py` `save_installments`

### S-33: Ödenmeyen kart borcunun "Gecikti" uyarısı yeni ekstre kesilince kayboluyor

**Düşük** · Kesin · Kartlar · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** 25 Nisan'da ödenmesi gereken 9.209,95 TL 15 Mayıs'a kadar "Gecikti" görünüyor; 16 Mayıs'ta yeni ekstreye karışıp son ödemesi 25 Mayıs oluyor, gecikme yazmıyor.

**Neden:** Yalnız son ekstrenin son ödeme günü izleniyor.

**Öneri:** Yeni ekstrede "bunun X lirası gecikmiş" satırı gösterilsin.

**Yer:** `app/src/server/balances.py` `card_summary`

### S-34: Hesabın bağlı olduğu birikim değişince kapalı yılların birikimi de öteki kategoriye taşınıyor

**Düşük** · Kesin · Birikim · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** "Acil durum" hesabı "Yatırım"a bağlanınca kapalı 2027'de 48.000 / 108.000 olan dağılım 0 / 156.000 oluyor. Geri bağlayınca düzeliyor.

**Neden:** Geçmiş aktarmalar hesabın bugünkü bağına göre sayılıyor.

**Öneri:** Bağ değişirken "geçmiş aylar da değişecek" densin.

**Yer:** `app/src/server/balances.py` `savings_summary`

### S-35: Kapalı yıla geriye dönük gelir girilebiliyor, o yılın planı değişiyor

**Düşük** · Kesin · Yıl kapanışı · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Kapalı 2027'nin oranı değiştirilemiyor, ama gelir "Mart 2027'den itibaren" diye girilebiliyor; yıllık beklenen gelir 2.641.200'den 3.243.200'e çıkıyor. Kapanışta kaydedilen rakamlar değişmiyor. P-09'un başka giriş yolu.

**Neden:** Gelir tarihinde kapalı yıl denetimi yok.

**Öneri:** Orandaki ileti burada da verilsin.

**Yer:** `app/src/server/records.py` `income_from`

### S-36: Beklenen kasa katkısı değişince geçmişteki beklenti siliniyor; dönen üyeye yokken geçen aylar "eksik" yazılıyor

**Düşük** · Kesin · Kasa · En yeni kodda: **Sürüyor** · 1.14.0'da: Muhtemelen

**Ne oluyor:** Elif'in katkısı 25.000'den 30.000'e çıkınca önceki ayların beklentisi 0 oldu. Can aradan sonra dönünce evde olmadığı aylar için "5.000 eksik" yazıyor.

**Neden:** Tek tutar ve tek başlangıç ayı saklanıyor.

**Öneri:** Katkı da gelir gibi ay ay saklansın.

**Yer:** `app/src/server/records.py`, `app/src/web/js/kasa.js`

### S-37: Kilitlenen üyeye yöneticinin verdiği yeni PIN kodu, bekleme bitene kadar çalışmıyor

**Düşük** · Kesin · Giriş · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** 20 yanlış denemeden sonra bekleme 60 dakika. Yönetici sıfırlayıp kod veriyor, üye yine "60 dakika sonra" iletisini alıyor.

**Neden:** Sıfırlama, yanlış deneme sayacını temizlemiyor.

**Öneri:** Yönetici sıfırlayınca sayaç da sıfırlansın.

**Yer:** `app/src/server/access.py`

### S-38: Hedefe ulaşılıp para harcanınca hedef "Süresi geçti, %0" oluyor

**Düşük** · Görüş · Hedefler · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Tatil için biriken 120.000 TL harcanınca hedef "0 / 120.000, süresi geçti" görünüyor ve toplamdaki "kaldı" rakamında durmaya devam ediyor.

**Neden:** "Gerçekleşti" durumu yok.

**Öneri:** "Hedefi kullandım" düğmesi hedefi tamamlandı diye arşivlesin.

**Yer:** `app/src/web/js/goals.js`

### S-39: Senaryolar sayfası menüden kaldırılınca devredeki senaryo Genel Bakış'tan kapatılamıyor

**Düşük** · Kesin · Senaryolar · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Kutu "senaryoyu devreden çıkarın" diyor, ama yanındaki düğme de gizli. Sayfayı Ayarlar'dan geri getirmek gerekiyor.

**Neden:** Kutu, sayfanın gizli olduğuna bakmıyor.

**Öneri:** Kutuya "Devreden çıkar" düğmesi konsun.

**Yer:** `app/src/web/js/scenarios.js`

### S-40: Biri demoyu açınca evdeki ötekiler nedenini görmeden "Şifre yanlış" alıyor

**Düşük** · Kesin · Demo · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Herkes dışarı atılıyor; Mert kendi şifresiyle giremiyor. Giriş ekranında demo olduğu yazmıyor.

**Neden:** Giriş ekranına giden yanıtta demo bilgisi yok.

**Öneri:** Giriş ekranına "Demo verisi açık; kendi kayıtlarınız duruyor" yazılsın.

**Yer:** `app/src/server/demo_mode.py`, `web.py`

### S-41: Elde adet varken pasifleştirilen varlığın fiyatı donuyor ama toplamda sayılıyor

**Düşük** · Kesin · Yatırım · En yeni kodda: **Sürüyor** · 1.14.0'da: Muhtemelen

**Ne oluyor:** Piyasa 41.000'den 80.000 TL'ye çıkarken uygulama 11 ay 41.000 gösterdi; satış da reddediliyor.

**Neden:** Fiyat yalnız etkin varlıklar için alınıyor.

**Öneri:** Elde adet varsa onay sorusu bunu söylesin ya da önce satış istensin.

**Yer:** `app/src/server/market.py` `fetch_prices`

### S-42: Borsadan çıkan hisse sıfır değerle kapatılamıyor; elde kalmasa da hata iletisi sürüyor

**Düşük** · Kesin · Yatırım · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (0 fiyat; kod okunarak)

**Ne oluyor:** 0 TL ile satış ve 0 fiyat reddediliyor, 0,01 gibi uydurma fiyat gerekiyor. Öyle satıldıktan beş ay sonra bile "fiyat alınamadı" çıkıyor.

**Neden:** Sıfır fiyat kabul edilmiyor; eldeki adede bakılmadan fiyat soruluyor.

**Öneri:** Satışta 0 kabul edilsin; adedi 0 olan varlığın hatası gösterilmesin.

**Yer:** `app/src/server/investments.py` `validate_trade`, `market.py`

### S-43: "En büyük 5 harcama" yıl boyunca beş kez "Kira" yazıyor

**Düşük** · Kesin · Raporlar · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** 2028 raporunda listenin tamamı kira; büyük tek seferlik harcamalar hiç görünmüyor.

**Neden:** Tekrar eden ödemenin her ayı ayrı harcama sayılıyor.

**Öneri:** "Kira, 12 ay" diye tek satırda toplansın.

**Yer:** `app/src/server/plan.py` (yıllık rapor)

### S-44: Harçlıkla geçinen Deniz'in "Gelirden kalan" rakamı her ay kırmızı eksi

**Düşük** · Kesin · Benim Sayfam · En yeni kodda: **Sürüyor** · 1.14.0'da: Var (kod okunarak)

**Ne oluyor:** Deniz ayda 900 TL harçlık alıyor, ama sayfa gelirini 0 sayıyor. Bakılan dört ayın dördünde eksi; aynı sayfada "sınırdan 9.693,13 kaldı" yazıyor.

**Neden:** Yalnız kasadan alınan para sayılıyor, başka üyenin hesabından gelen sayılmıyor.

**Öneri:** Başka üyeden gelen para "Aileden alınan" diye eklensin.

**Yer:** `app/src/web/js/me.js`

### S-45: İki yıllık listeyi sonuna kadar açmak telefonda iki dakikaya yakın sürüyor

**Düşük** · Kesin · Hız · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** 4.710 kayıtta 23 kez "daha fazla göster": en yeni kodda masaüstünde 26 sn, 4 kat yavaşlatılmış telefonda 114 sn. Günlük kullanımı etkilemiyor.

**Neden:** Her basışta liste baştan çiziliyor.

**Öneri:** Yeni satırlar alta eklensin; yıl süzgeci konsun.

**Yer:** `app/src/web/js/transactions.js`

### S-46: Kapalı yılın kaydı düzenlenebilir gibi açılıyor, kapalı olduğu ancak "Kaydet"te söyleniyordu

**Düşük** · Kesin · İşlemler · En yeni kodda: **Kapandı** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Kalem düğmesi ve form olağan açılıyor, değişiklik yapıldıktan sonra reddediliyordu. En yeni kodda satırda düğme yerine "Kapalı yıl" yazıyor.

**Neden:** Listede ve formda kapalı yıl denetimi yoktu.

**Öneri:** Yapılacak bir şey yok.

**Yer:** `app/src/web/js/transactions.js`

### S-47: Yanlışlıkla paylaşmayan üye adına yazılan harcamayı, yazan kişi göremiyor ve düzeltemiyor

**Düşük** · Kesin · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Can ortak nakitten harcama girerken Üye kutusunda Ayşe'yi seçti. "Kaydedildi" dendi, kayıt listede yok; düzeltmek isteyince "Kayıt bulunamadı" çıkıyor.

**Neden:** Görünürlük, kaydı girene değil adına yazılana bakıyor.

**Öneri:** Formda "Ayşe adına yazılacak, sonra göremezsiniz" uyarısı çıksın.

**Yer:** `app/src/server/access.py`

### S-48: Gizli varlığın adı "zaten var" iletisiyle belli oluyor

**Düşük** · Kesin · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Ayşe'nin gizli "Gram altın"ı Can'ın listesinde yok; Can aynı adı yazınca "Bu adla bir varlık zaten var" deniyor.

**Neden:** Ad bütün ailede tek olmak zorunda.

**Öneri:** Ad aynı sahip içinde tek olsun.

**Yer:** `app/src/server/investments.py`

### S-49: "Tam yetkili" üye, kategoriyi aileye çevirerek başkasının yeni harcamalarını görebiliyor

**Düşük** · Kesin · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** Can "Kişisel Bakım"ı aile kategorisi yapınca Ayşe'nin sonraki kayıtları ona açılıyor; kategori geri çevrilse de o kayıtlar açık kalıyor.

**Neden:** "Aile harcaması mı" bilgisi kayıt anında kategoriden alınıyor.

**Öneri:** Bu işareti yalnız yönetici değiştirsin; paylaşmayan üyenin formunda "aileye görünür" yazsın.

**Yer:** `app/src/server/ledger.py`

### S-50: Kullanılmayan giriş kodu yıllarca geçerli kalıyor

**Düşük** · Kesin · Giriş · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Mart 2027'de verilen kodla 22 ay sonra yeni PIN belirlenip girildi.

**Neden:** Kodun verildiği zaman saklanmıyor.

**Öneri:** Kod birkaç gün geçerli olsun ve pencerede yazsın.

**Yer:** `app/src/server/access.py` `new_login_code`

### S-51: Ortak tablette önceki kişinin sekmesi açık kalıyor

**Düşük** · Kesin · Giriş · En yeni kodda: **Kısmen** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Öteki sekmede Can girince Elif'in sekmesi Elif'in adını ve maaş hesabını göstermeye devam ediyor. Önceki kodda oradan girilen harcama Elif adına yazılıyordu; en yeni koddaki denemede "başka bir üyeye ait" diye reddedildi.

**Neden:** Kişinin değiştiği ancak ayarlar yeniden okununca fark ediliyor.

**Öneri:** Kişi değişince öteki sekmeler de yenilensin.

**Yer:** `app/src/web/js/core.js`

### S-52: Paylaşımı bir kez açıp kapatan üyenin bakiyesi sonradan da hesaplanabiliyor

**Düşük** · Görüş · Gizlilik · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Gelirler, kategori toplamları ve kasa katkısı açık olduğu için Ayşe'nin aylık para değişimi 25 ayın 25'inde bulundu. Bir kez görülen bakiyeye eklenince bugünkü bakiye çıkıyor.

**Neden:** Belgedeki kurala uygun; toplamlar bütçe için açık.

**Öneri:** Paylaşım anahtarının altında kapalıyken nelerin göründüğü yazsın.

**Yer:** `app/src/server/access.py`

### S-53: "7 gün" oturum süresi seçilse bile tarayıcı kapanınca yeniden şifre isteniyor

**Düşük** · Kesin · Giriş · En yeni kodda: **Sürüyor** · 1.14.0'da: Yok, 1.15.0 ile geldi

**Ne oluyor:** Masaüstü tarayıcıda 5 dakika sonra bile giriş ekranı geldi. Telefonda denenmedi.

**Neden:** Giriş çerezi bitiş tarihi olmadan veriliyor.

**Öneri:** Çerez seçilen süre kadar yaşasın ya da ayarın altında bu yazsın.

**Yer:** `app/src/server/web.py` `session_cookie`

### S-54: Cihazın saati bir kez ileri gidip düzelirse kur ve fiyat alımı sessizce duruyor

**Düşük** · Kesin · İşletim · En yeni kodda: **Sürüyor** · 1.14.0'da: Bakılmadı

**Ne oluyor:** Saat bir yıl ileri gidip düzelince, izlenen 40 günün 40'ında kur alınmadı; yeniden başlatınca düzeldi. İleri tarihli yedek de listenin başında kalıp yanıltıyor.

**Neden:** Son deneme takvim saatiyle tutuluyor.

**Öneri:** Gelecekte görünen son deneme yok sayılsın.

**Yer:** `app/src/server/market.py`, `db.py`

### S-55: Kendiliğinden alınan günlük yedeklerle 30 günden eskiye dönülemiyor

**Düşük** · Görüş · Yedek · En yeni kodda: **Sürüyor** · 1.14.0'da: Var

**Ne oluyor:** İki yılın sonunda en eski günlük yedek 2 Aralık 2028'di. Bir aydan geç fark edilen yanlış için dönecek yedek yok. Bir yedek yaklaşık 1 MB.

**Neden:** Yalnız en yeni 30 günlük yedek tutuluyor (belgede yazılı).

**Öneri:** Her ayın ilk yedeği 24 ay saklansın; yaklaşık 15 MB tutar.

**Yer:** `app/src/server/config.py` `AUTO_BACKUP_KEEP`

## Ne simüle edildi

- **Temel iki yıl:** maaş, zam, kasa katkısı, dağıtım, tekrar eden ödemeler, taksit, bölme, iade, kart ödemesi, iki yıl kapanışı; 4.710 kayıt. Ay sonlarında 19.463, gün gün 627.264 rakam bağımsız hesapla karşılaştırıldı.
- **Sert kullanım, iki ayrı koşu:** 6.703 kayıt; geriye ve ileriye tarihli giriş, düzeltme, silme, eksik ve fazla kart ödemesi, Aralık'ta 12 taksit, geç eklenen yıl.
- **Hayat olayları:** 33 olay; ayrılan ve dönen üye, altıncı kişi, rol ve paylaşım değişikliği, unutulan PIN, kart, banka ve kasa değişimi, kategori değişiklikleri, kapalı yılı yeniden açma, açık unutulan senaryo, demo.
- **Yatırım:** üç ayrı koşu, her birinde 16 varlık ve 380'den fazla kayıt; her gün değişen fiyat ve kur, kaynak arızası, bedelsiz, birleştirme, borsadan çıkan hisse, kurda %20 sıçrama. Ayrıca 900 rastgele istek.
- **Ekranlar:** beş kişinin olağan işleri gerçek tarayıcıda, beş ayrı ay sonunda, formlardan.
- **Birlikte kullanım:** 25 ay boyunca aynı anda 9.233 istek; aynı kaydı düzenleme, silme, yıl kapatma, dağıtım, geri yükleme. Her ay sonunda beş kişinin yanıtları gizli bilgi için tarandı.
- **İşletim:** iki yıl kapanmayan sunucu; ayrıca 20 aylık haftalık yeniden başlatma ve kayıt sırasında 20 ani kapatma; 1.14.0'dan geçiş; bozulan dosya; başka cihaza taşıma; yanlış saat.

## Sağlam çıkanlar

- Hesap bakiyeleri, kesim ve ödeme günleri, kısa aylar ve 29 Şubat, taksit kuruşları, yıl aşan taksitler.
- Kapalı yıla dokunan 279 denemenin hepsi reddedildi; yılı yeniden açıp düzeltince devreden doğru güncellendi.
- Aynı ödemeye üç kişi basınca 25 kerenin 25'inde tek kayıt oluştu.
- Yatırımda adet ve hesap nakdi kuruşuna, maliyet ve kâr en çok 1 kuruş farkla tuttu.
- Ani kapatmalarda onaylanmış 573 kaydın 573'ü yerindeydi.
- 1.14.0'dan geçişte işlemler, bakiyeler ve rapor toplamları değişmedi; `.sqlite3` yedeğiyle yeni cihaza taşımada fark çıkmadı.
- Demo açılıp silinince gerçek kayıtlara bir şey karışmadı.
- Üç ay hiç girilmeyen ödemeler tek tek ve doğru tarihle ilerledi; uyarılar yığılmadı.

## İki yılda sayılarla

| | Aralık 2026 | Aralık 2027 | Aralık 2028 |
|---|---|---|---|
| Kayıt sayısı | 39 | 2.415 | 4.710 |
| Veritabanı | 0,2 MB | 0,6 MB | 1,0 MB |
| Yedek klasörü | 1 MB | 23 MB | 45 MB |
| Sunucunun belleği | 39 MB | 50 MB | 71 MB |

Geri yükleme sınırı (50 MB) bu hızla yaklaşık 35 yıl uzakta. Başlangıçtaki 12 saatlik oturum süresiyle, günde bir kez açan kişi her seferinde şifre yazıyor; 7 gün seçilince bu sayı belirgin düşüyor (S-53'teki sınırla).

## İlk incelemedeki bulguların iki yıldaki etkisi

Bunlar `2db318b` sürümünde görüldü. V ve G bulgularının düzeltmeleri sonradan geldi; burada yeniden denenmedi.

- **P-14:** Bir kişinin maaşı girilip ötekilerinki girilmezse ay bitince bütçe küçülüyor. Ay ortasında başlayan ailede ilk ayın kişisel Harçlık sınırı 1.056'dan 186 TL'ye indi.
- **P-07:** Açık yılda düzelmiş. Kapalı yılın tablosunda üstteki kalanla satırların toplamı hâlâ ayrı (829.483,63 ve 750.284,67); `dbf3190` sürümünde de aynı.
- **V-01:** İki kişi aynı kaydı açınca 150 çakışmanın 150'sinde birinin düzeltmesi kayboldu. En yeni kod işlem, üye ve hesaplarda bunu durduruyor; tekrar eden ödemede açık kalan yer S-11.
- **V-06:** Dosya bozulduktan sonra 30 yedekten sağlam kalan: 1. günde 28, 20. günde 9, 29. günde 0.
- **V-10:** Dört geri yükleme sırasında onaylanan 43 kaydın hiçbiri yeni veride yoktu.

## Denenemeyenler

- Ayarlar'dan açılan şifreleme: gereken kitaplık bu ortamda kurulu değil. Yalnız "kitaplık yok" iletisi görüldü.
- Gerçek telefon, Safari, Raspberry Pi, Home Assistant, Docker ve gerçek ev ağı.
- Gerçek fiyat kaynakları; fiyat ve kurlar uydurma bir kaynaktan verildi.
- Haftalık yeniden başlatma koşusu Ağustos 2028'de bitti; kapanmayan sunucu koşusu iki yılı tamamladı.
- Güncellemenin tam ortasında kesinti az örneklendi: 40 kesintinin çoğu geçiş bittikten sonraya denk geldi.
- Düzeltme dalında 132 bulgunun kapandığı tek tek denetlenmedi.

## Hata sanılıp elenenler

- Deniz'in cüzdanının eksiye düşmesi: simülasyon harçlıktan fazla harcattı.
- Sert koşudaki 84 fark: bağımsız hesap, sonradan eklenen yılın zammını önceden biliyordu; uygulama doğruydu.
- Kapalı yıla düşen tekrar eden ödemenin reddi, kayıtlı yılın silinememesi: bilinçli kurallar.
- Haziran'da değişen oranın Ocak'tan beri geçerli olması: oran yıla aittir ve ekranda yazıyor.
- Belleğin artması: kayıt sayısıyla birlikte büyüyor, sızıntı görülmedi.
