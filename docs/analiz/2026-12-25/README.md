# Aile Bütçesi: kapsamlı inceleme (25 Aralık 2026)

Bu klasör yalnız inceleme notudur. Uygulamanın koduna dokunulmadı; örneklerdeki bütün adlar ve tutarlar uydurmadır.

## Kısa sonuç

Uygulamanın temeli sağlam: rastgele üretilen 60 defterde bakiye, ekstre, kasa, rapor ve CSV rakamları bağımsız bir hesapla kuruşu kuruşuna tuttu, eski sürümlerden göç ve yedekten dönüş veri kaybettirmedi. Sorunlar kenarlarda: aynı düğmeye iki kez basınca, iki kişi aynı anda çalışınca, bir ayar sonradan değişince ve telefonda hata çıkınca.

Tekrarlar birleştirilince **132 bulgu** kaldı:

| Önem | Kesin | Muhtemel | Görüş | Toplam |
|---|---|---|---|---|
| Yüksek | 7 | 0 | 0 | 7 |
| Orta | 45 | 2 | 4 | 51 |
| Düşük | 59 | 4 | 11 | 74 |
| **Toplam** | **111** | **6** | **15** | **132** |

Sonradan yapılan **iki yıllık simülasyon**da bunlardan ayrı **55 yeni bulgu** daha çıktı (3 yüksek, 28 orta, 24 düşük): [11-iki-yillik-simulasyon.md](11-iki-yillik-simulasyon.md).

"Kritik" (herkeste veri kaybı ya da dışarıdan erişim) bulgu yok.

- **Kesin:** hata çalıştırılarak görüldü ya da dosyada açıkça okunuyor.
- **Muhtemel:** koddan anlaşılıyor ama gereken cihaz (Windows, iPhone, Firefox) burada yoktu.
- **Görüş:** hata değil; bilinçli bir kararın yan etkisi ya da öneri.

## En önemli yedi bulgu

1. **P-01: aynı ödeme iki kez yazılıyor.** Yaklaşan kirada "Kaydet"e iki kez dokununca ya da eşinizin açık ekranından bir daha basılınca gelecek ayın kirası da yazılıyor. İleti yine "kaydedildi" diyor.
2. **P-02: kurulumda sizin geliriniz eksik sayılıyor.** Sihirbazda yazılan yönetici geliri yalnız bu aydan başlıyor. 60.000 + 40.000 TL gelirli ailede yıllık plan 1.200.000 yerine 540.000 TL çıkıyor.
3. **P-03: maaş bütçeye iki kez giriyor.** "Düzenli gelir" türünün adı değiştirilince ya da maaş başka adla girilince bütçe şişiyor. Yeni kodda kapanmış.
4. **Y-01: fon ve ucuz kripto gerçek fiyatıyla girilemiyor.** Alış fiyatı en çok iki ondalık alıyor; 0,034567 TL'lik fon 0,03 yazılınca olmayan kâr ve yanlış hesap bakiyesi çıkıyor.
5. **E-01: telefonda hata iletisi görünmüyor.** İleti açık pencerenin arkasında kalıyor; "Kaydet" bozukmuş gibi duruyor.
6. **G-01: ev ağındaki bir cihaz başkasının girişini alabiliyor.** Yalnız ağa açık kurulumda. Yeni kodda üyeler için kapanmış, yönetici şifresi sıfırlandığındaki kısa süre için açık.
7. **D-01: depo gizliyken belgedeki kurulum adımları çalışmıyor.** Home Assistant depo adresini açamıyor, kurulu eklentiye güncelleme gelmiyor.

## İki yıllık simülasyondan en önemliler

Uydurma, beş kişilik bir aile uygulamayı 25 Aralık 2026'dan 31 Aralık 2028'e kadar gün gün kullandı. Toplama, bakiye ve ekstre hesapları iki yıl boyunca kuruşu kuruşuna tuttu, onaylanan kayıtlar kaybolmadı. Çıkanların en önemlileri:

1. **S-01: para yanlış aya yazılıyor.** Eski bir kaydı düzeltince uygulama o aya geçiyor; ardından girilen kasa katkısı ve dağıtım aylar öncesine yazılıyor.
2. **S-02: ayrılan üyenin geliri bütçede kalıyor.** Üyeyi "Pasifleştir" düğmesiyle çıkarınca plan şişik kalıyor; "Etkin" kutusuyla çıkarınca doğru.
3. **S-03: kapatılan hesaptan kira ödenmeye devam ediyor.** Hesap değişince kural eski hesapta kalıyor ve hesabı ekrandan değiştirilemiyor.
4. **S-11, S-12: aynı para iki kez yazılıyor.** Biri kirayı işledikten sonra öteki, yenilenmemiş ekranından kuralı düzenlerse kira yeniden isteniyor. İki yönetici dağıtım yaparsa ikisi de yazılıyor.
5. **S-05: 1.15.0 ile gelen hata.** Dolar ve euro işlemi düzenlenirken birim fiyat siliniyor.

## Nerede incelendi, "yeni kodda" ne demek

- **Ana dal:** 1.14.0 (`cf009f2`), yayındaki sürüm.
- **Asıl inceleme:** 1.15.0 hazırlığı (`d5fead2`). Dosya ve satır numaraları bu sürüme göredir.
- **Yeni kod:** inceleme sürerken gelen son değişiklikler (`01625bf` ve onu düzelten `be396cc`: yıl ekleme, kişisel sınırlar, Ayarlar, demo verisi, giriş kodu). Denemeler bu kodla yeniden çalıştırıldı. "Sürüyor": deneme aynı sonucu verdi ya da ilgili kod değişmemiş. Bu değişikliklere yalnız bulgular açısından bakıldı; getirdikleri yeni ekranlar baştan incelenmedi.

> **Güncelleme:** Bu tablolar hazırlandıktan sonra geliştirme dalına 132 bulgunun düzeltmeleri geldi (`113ba9b` ile `e536279` arası). Aşağıdaki "Yeni kodda" sütunu o düzeltmelerden **öncesini** gösterir ve bulgular tek tek yeniden denenmedi. Simülasyon sırasında görülenler: P-01, P-03, P-06, P-20, Y-01, Y-04, Y-06, G-03 ve E-05 düzelmiş. P-07 kapalı yılın tablosunda sürüyor (en yeni kodda da denendi). S bulguları en yeni kodda (`dbf3190`) yeniden denendi.

Bulguların neredeyse hepsi 1.14.0'da da var. Yalnız 1.15.0'da olanlar: D-02, D-03, D-05, D-08, D-14, D-15.

Yeni kodda **5 bulgu kapanmış** (P-03, P-22, G-05, G-10, G-15), **6 bulgu kısmen düzelmiş** (G-01, G-02, E-05, E-17, A-14, D-10). İnceleme sırasında bu kodda çıkan bir hata (Home Assistant imajı açılmıyordu, çünkü demo verisi dosyası imaja girmiyordu) kısa süre sonra gelen `be396cc` ile düzeltilmiş.

## Dosyalar

- [1-para-hesaplari.md](1-para-hesaplari.md): Bütçe, gelir, tekrar eden ödemeler, iade, senaryo, hedef, yıl kapanışı.
- [2-yatirim.md](2-yatirim.md): Varlıklar, alım satım, fiyat ve kur kaynakları.
- [3-guvenlik-gizlilik.md](3-guvenlik-gizlilik.md): Giriş, yetkiler, paylaşım, ağdaki başka cihazlar.
- [4-veri-ve-yedek.md](4-veri-ve-yedek.md): Göç, yedek, geri yükleme, iki kişinin aynı anda çalışması.
- [5-ekranlar.md](5-ekranlar.md): Sayfalar, pencereler, iletiler, kurulum sihirbazı.
- [6-erisilebilirlik-telefon.md](6-erisilebilirlik-telefon.md): Klavye, ekran okuyucu, dar ekran, renk karşıtlığı, yazdırma.
- [7-kod-ve-hiz.md](7-kod-ve-hiz.md): Testler, hatalı istekler, büyük veride hız, bakım.
- [8-kurulum-ve-belgeler.md](8-kurulum-ve-belgeler.md): Windows, Docker, Home Assistant, otomatik denemeler, belgeler.
- [9-denenenler.md](9-denenenler.md): sayfa sayfa hangi düğme ve alan kiminle denendi; ilk kurulum ve ilk hafta senaryosu; yetki tablosu.
- [10-saglam-ve-bakilmayanlar.md](10-saglam-ve-bakilmayanlar.md): iyi çalıştığı denenenler, bakılamayanlar, hata sanılıp elenenler.
- [11-iki-yillik-simulasyon.md](11-iki-yillik-simulasyon.md): beş kişinin iki yıllık kullanımı; 55 yeni bulgu, sağlam çıkanlar, denenemeyenler.

## Önerilen düzeltme sırası

Sıra, etkisine ve işin küçüklüğüne göre bir öneridir; istediğinizi kod numarasıyla seçebilirsiniz.

**Önce simülasyondan çıkanlar** (132 bulgunun düzeltmeleri geliştirme dalında zaten yazılmış):

- **1.15.0 yayımlanmadan:** S-05 (küçük, yeni gelen hata), S-06, S-07, S-08, S-09, S-10.
- **Yanlış rakam yazanlar:** S-01, S-02, S-03, S-11, S-12, S-14, S-15.
- **2027 kapanışından önce:** S-13, S-16 ve sizin kararınızı bekleyen S-26, S-27.
- **Gizlilik:** S-21, S-22, S-23, S-24.

**İlk incelemenin sırası:**

1. **1.15.0 yayımlanmadan:** V-04 (eski sürüm yeni veritabanını açıyor), P-07 (kategori türü değişince yıl sonu kayıyor; yeni kod Özel Hedefler'in anlamını zaten değiştiriyor), D-03 (Docker güncellemesi duruyor).
2. **Yanlış rakam yazan küçük hatalar:** P-01, E-04 (iki kez basma), P-02 (kurulumda gelir), Y-02 (0.016 → 16), P-06 (ayın 31'i), P-05 (iade bağı), P-04 (tekrar eden ödemenin kilitlenmesi), P-12 (gelecek aya dağıtım), P-13 (açılış bakiyesi).
3. **Telefonda her gün hissedilenler:** E-01 (hata iletisi görünmüyor), E-02 (seçim kendiliğinden değişiyor), E-03 (kaydettiği hâlde "kaydedilemedi" demesi), E-05 (oturum düşünce form gidiyor), E-06 (kurulumda sıkışan kutular), A-01 (+ düğmesinin adı yok).
4. **Yedek güvencesi:** V-02, V-03, V-06, V-05, V-07. Beşi aynı yerde ve birlikte yapılırsa az iş.
5. **Ağa açık kurulum ve gizlilik:** G-01 kalan parça, G-02 kalan parça, G-03, G-04, G-07, G-08, G-09, G-06.
6. **Yatırım:** Y-01 (göç ister), Y-04, Y-05, Y-07, Y-03, Y-06.
7. **İki kişi aynı kaydı açınca:** V-01.
8. **Kurulum belgeleri:** D-01 (depo gizli kalacaksa), D-02, D-04, D-05.
9. Kalan orta ve düşük bulgular.

Formların hepsi için ortak bir "düğmeyi kapat, kaydet, tazele" yardımcısı E-04, E-03, K-07 ve P-01'nin ekran tarafını birlikte çözer.

## İş listesiyle ilişkisi

`docs/is-listesi.md` yalnız karşılaştırma için kullanıldı, maddeleri yapılmadı. Bulguların büyük bölümü listede yok. Bir maddeyle birlikte ele alınması kolay olanlar:

| Madde | Birlikte bakılacak bulgular |
|---|---|
| 8, 9, 10, 11, 12 (yıllar, kategoriler) | P-07, P-15, A-13, V-05 |
| 15 (altın sertifikası) | Y-18, Y-15 |
| 18 (demo verisi) | D-10 |
| 19 (oturum ve güvenlik) | G-01, G-08, G-07, G-09, K-06, G-14, E-05 |
| 20, 23 (Docker, hazır imaj) | D-03, D-01 |
| 21 (liste parça parça) | K-01, P-05 |
| 24, 31 (geçici dosyalar, lisans) | D-13, D-02 |
| 30 (şifreleme) | G-02, G-13 |
| 32 (yatırım akışı) | P-08, Y-03 |

Listede "bitti" görünen 13 numara (kişisel yatırımın gizliliği) hesap **adlarını** kapsamıyor: G-03.

## Bütün bulgular

### İki yıllık simülasyon ([ayrıntı](11-iki-yillik-simulasyon.md))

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

### Para hesapları ([ayrıntı](1-para-hesaplari.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| P-01 | Yüksek | Kesin | Tekrar eden ödemede "Kaydet"e iki kez basılınca gelecek ayın ödemesi de yazılıyor | Sürüyor | — |
| P-02 | Yüksek | Kesin | Kurulum sihirbazında yöneticinin geliri yalnız bu aydan sayılıyor, yıllık plan çok düşük çıkıyor | Sürüyor | — |
| P-03 | Yüksek | Kesin | "Düzenli gelir" türünün adı değişince maaş bütçeye iki kez giriyor | Kapandı | madde 4, 9 |
| P-04 | Orta | Kesin | İadesi olan bir harcama, ilgisiz bir tekrar eden ödemeyi kilitliyor | Sürüyor | — |
| P-05 | Orta | Kesin | Son 60 harcamadan eskisine iade bağlanamıyor; eski iade düzenlenince bağı sessizce kopuyor | Sürüyor | — |
| P-06 | Orta | Kesin | Ayın 31'indeki tekrar eden ödeme Şubat'ta düzenlenince kalıcı olarak 28'ine kayıyor | Sürüyor | — |
| P-07 | Orta | Kesin | Kategori harcamadan birikime çevrilince geçmiş harcaması yıl sonu hesabından siliniyor | Sürüyor | ilgili: 11, 12 |
| P-08 | Orta | Kesin | Geçen yıldan devreden yatırım tutarını yalnız Yıllık Plan biliyor; öteki ekranlar başka rakam gösteriyor | Sürüyor | ilgili: 32 |
| P-09 | Orta | Kesin | Sonradan eklenen üyenin geliri geçmiş aylara ve kapalı yıllara da yazılıyor | Sürüyor | — |
| P-10 | Orta | Kesin | İleri tarihli zammı olan üye pasifleştirilince geliri zam ayında geri geliyor | Sürüyor | — |
| P-11 | Orta | Kesin | Senaryo sonucu üstte seçili aya göre değişiyor | Sürüyor | — |
| P-12 | Orta | Kesin | Gelecek ay seçiliyken "Kalanı dağıt" parayı bu aya yazıyor | Sürüyor | — |
| P-13 | Orta | Kesin | "Bakiyeyi izle" kapatılıp açılınca açılış bakiyesi kayboluyor | Sürüyor | — |
| P-14 | Orta | Görüş | Maaş girilmeden yalnız ek gelir girilen ayın bütçesi, ay bitince çöküyor | Sürüyor | — |
| P-15 | Orta | Görüş | Ocak'ta kategori pasifleştirmek, kapatılmamış geçen yılın kalanını değiştiriyor | Sürüyor | ilgili: 8 |
| P-16 | Düşük | Kesin | İçinde para olan hesap pasifleştirilince toplamlar uyarısız düşüyor, Aile Kasası ise saymaya devam ediyor | Sürüyor | — |
| P-17 | Düşük | Kesin | Eski birikim kaydı silinince hedefin birikeni eksiye düşüyor | Sürüyor | — |
| P-18 | Düşük | Kesin | Bütçe kuruşu kuruşuna harcanınca bazen kırmızı "₺0,00 aşıldı" yazıyor | Sürüyor | — |
| P-19 | Düşük | Kesin | Tamamı iade edilen taksitli alışveriş "en büyük harcamalar"da kalıyor | Sürüyor | — |
| P-20 | Düşük | Kesin | Yıl sonu dağıtımı yuvarlama yüzünden geliri 1 kuruş aşabiliyor | Sürüyor | — |
| P-21 | Düşük | Kesin | Noktası yanlış yerde olan tutar kabul ediliyor | Sürüyor | — |
| P-22 | Düşük | Kesin | "Ayrıldı" sözcüğü iki sayfada iki ayrı şey demek | Kapandı | ilgili: 32 |
| P-23 | Düşük | Görüş | Maaşın ilk yarısı girilince bütçe geçici olarak küçülüyor | Sürüyor | — |

### Yatırım ([ayrıntı](2-yatirim.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| Y-01 | Yüksek | Kesin | Fon ve ucuz kripto alımı gerçek fiyatıyla girilemiyor (en çok 2 ondalık) | Sürüyor | — |
| Y-02 | Orta | Kesin | Noktayla yazılan üç ondalıklı sayı 1000 katı kaydediliyor (0.016 → 16) | Sürüyor | — |
| Y-03 | Orta | Kesin | İleri tarihli alım ya da satış portföye hemen, hesaba günü gelince yansıyor | Sürüyor | ilgili: 32 |
| Y-04 | Orta | Kesin | Yanlış girilen yatırım işlemi düzeltilemiyor; sonrasında satış varsa silinemiyor da | Sürüyor | — |
| Y-05 | Orta | Kesin | Pasifleştirilen varlık listeden kayboluyor, geri açılamıyor, adı yeniden kullanılamıyor | Sürüyor | — |
| Y-06 | Orta | Kesin | Bedelsiz ve hisse bölünmesi işlenemiyor; portföy zararda görünüyor | Sürüyor | — |
| Y-07 | Orta | Kesin | Sahibi ya da hesabı pasif olan varlık düzenlenince sahibi siliniyor ya da kayıt hep reddediliyor | Sürüyor | — |
| Y-08 | Orta | Kesin | "Üye" ve "Sınırlı üye" kendi varlığını eklerken yanıltıcı bir yetki hatası alıyor | Sürüyor | ilgili: 13 |
| Y-09 | Düşük | Kesin | Kasadaki döviz sürekli "fiyat eski" diyor; kuru eski olan varlıkta da hangisinin eski olduğu yazmıyor | Sürüyor | — |
| Y-10 | Düşük | Kesin | Fiyat alınırken bir varlık silinirse o turdaki bütün fiyatlar kayboluyor ve "veritabanı meşgul" deniyor | Sürüyor | — |
| Y-11 | Düşük | Kesin | Yavaş bir fiyat kaynağı bütün fiyatları sıraya sokuyor; toplam süre sınırı yok | Sürüyor | — |
| Y-12 | Düşük | Kesin | TEFAS, CoinGecko ve Merkez Bankası isteği reddedince "ulaşılamadı, interneti kontrol edin" deniyor; eksik bültende hiç uyarı yok | Sürüyor | — |
| Y-13 | Düşük | Kesin | Yeni eklenen varlığın fiyatı 3 saate kadar gelmiyor | Sürüyor | — |
| Y-14 | Düşük | Kesin | Aynı gün alım ve satışta sonuç, hangi kaydın önce yazıldığına bağlı | Sürüyor | — |
| Y-15 | Düşük | Kesin | Yahoo kod önerisi parite ve sınıflı hisselerde yanlış kod dolduruyor | Sürüyor | ilgili: 15 |
| Y-16 | Düşük | Kesin | Yetkisiz üyede "Her gün kendiliğinden al" kutusu açık duruyor ama hep hata veriyor | Sürüyor | — |
| Y-17 | Düşük | Kesin | Yatırımlar yüklenemeyince "Henüz varlık yok" yazıyor | Sürüyor | — |
| Y-18 | Düşük | Görüş | Gram ve çeyrek altın için fiyat kaynağı yok; altın sertifikası kendiliğinden önerilmiyor | Sürüyor | madde 15 |

### Güvenlik ve gizlilik ([ayrıntı](3-guvenlik-gizlilik.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| G-01 | Yüksek | Kesin | PIN'i olmayan üyeyi (sıfırlama sonrası yöneticiyi de) ağdaki herhangi bir cihaz ele geçirebiliyor | Kısmen | madde 19 |
| G-02 | Orta | Kesin | Yedek ve dışa aktarma dosyasındaki PIN özetleri kırılabilir | Kısmen | madde 30 |
| G-03 | Orta | Kesin | Paylaşmayan üyenin hesaplarının adı, türü ve sahibi diğer üyelere görünüyor | Sürüyor | ilgili: 13 |
| G-04 | Orta | Kesin | Yetkisiz üye kendi adına "ortak" hesap açarak aile kasasına hesap ekleyebiliyor | Sürüyor | ilgili: 33 |
| G-05 | Orta | Kesin | "Aile harcaması" kapatılıp bölünen harcama yine aileye açık kaydediliyor | Kapandı | ilgili: 29 |
| G-06 | Orta | Kesin | Oynanmış bir .sqlite3 yedeği geri yüklenince içindeki gizli kural çalışmaya devam ediyor | Sürüyor | ilgili: 30 |
| G-07 | Orta | Kesin | Ağdaki bir cihaz giriş yapmadan herkesin kaydını durdurabiliyor | Sürüyor | madde 19 |
| G-08 | Orta | Kesin | Beş yanlış denemeyle herhangi bir üye, yönetici dahil, dışarıda bırakılabiliyor | Sürüyor | madde 19 |
| G-09 | Orta | Kesin | Aynı adresteki başka bir uygulamanın çerezi girişi sonsuz döngüye sokabiliyor | Sürüyor | — |
| G-10 | Düşük | Kesin | Tarayıcıya güvenlik başlıkları gönderilmiyor | Kapandı | madde 19 |
| G-11 | Düşük | Kesin | Bir üyenin kasa sayılan hesabından sunucu harcama kabul ediyor, ekran hesabı göstermiyor | Sürüyor | — |
| G-12 | Düşük | Kesin | Yetkisiz üye göremediği kaydın kimliğini deneyerek varlığını öğrenebiliyor (403/404 ayrımı) | Sürüyor | — |
| G-13 | Düşük | Kesin | Kayıt ve yedek dosyalarını Linux'ta aynı bilgisayardaki her kullanıcı okuyabilir | Sürüyor | ilgili: 30 |
| G-14 | Düşük | Görüş | Kaynağını söylemeyen yazma istekleri kabul ediliyor | Sürüyor | madde 19 |
| G-15 | Düşük | Görüş | Oturumların süresi yok; güvenli bağlantıda çerez yalnız ona özel değil | Kapandı | madde 19 |
| G-16 | Düşük | Görüş | Gizli bir üyenin bir kategori-ayda tek harcaması varsa, "gizli harcamalar" toplamı tam tutarı açık ediyor | Sürüyor | — |

### Veri ve yedek ([ayrıntı](4-veri-ve-yedek.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| V-01 | Orta | Kesin | İki kişi aynı kaydı açarsa sonra kaydeden ötekinin düzeltmesini sessizce siler | Sürüyor | — |
| V-02 | Orta | Kesin | Yarım kalan günlük yedek geçerli yedek gibi listelenir ve o gün bir daha yedek alınmaz | Sürüyor | — |
| V-03 | Orta | Kesin | Günlük yedek alınamazsa uygulama hiç açılmaz | Sürüyor | — |
| V-04 | Orta | Kesin | Eski sürüm, yeni sürümün veritabanını uyarmadan açar | Sürüyor | — |
| V-05 | Orta | Kesin | Güncelleme her açılışta hata verirse yeniden denemeler günlük yedekleri siler | Sürüyor | ilgili: 10 |
| V-06 | Orta | Kesin | Veritabanı bozulursa günlük yedek bunu fark etmez; 30 gün sonra sağlam yedek kalmaz | Sürüyor | — |
| V-07 | Orta | Kesin | Kayıt dosyası bozulunca uygulama açılmaz, kaybolunca ilk kurulum ekranı gelir; yedeklerden söz edilmez | Sürüyor | — |
| V-08 | Orta | Kesin | Tabloları eksik bir JSON dosyası uyarısız kabul edilir ve eksik kayıtlar silinir | Sürüyor | — |
| V-09 | Düşük | Kesin | Takvimde olmayan tarih geri yüklemeden geçer ve ayarları açılmaz hale getirir | Sürüyor | — |
| V-10 | Düşük | Kesin | Geri yükleme anında kaydedilen işlem ne yeni veride ne güvenlik yedeğinde kalır | Sürüyor | — |
| V-11 | Düşük | Kesin | Dışa aktarma sırasında kayıt girilirse dosya kendi içinde tutarsız olabilir ve geri yüklenemez | Sürüyor | — |
| V-12 | Düşük | Kesin | Bilgisayarın saati geriyse geri yükleme öncesi güvenlik yedeği alınır alınmaz silinir | Sürüyor | — |
| V-13 | Düşük | Kesin | JSON geri yükleme bekleyen katılma isteklerini siler | Sürüyor | — |
| V-14 | Düşük | Kesin | Gece 00.00-03.00 arasında yıl kapanışı ve katılma isteği bir gün önceki tarihle yazılıyor | Sürüyor | — |
| V-15 | Düşük | Görüş | Bazı kurallar yalnız uygulama kodunda; veritabanı onları kendisi korumuyor | Sürüyor | — |

### Ekranlar ve kullanım ([ayrıntı](5-ekranlar.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| E-01 | Yüksek | Kesin | Telefonda hata iletisi pencerenin arkasında kalır; "Kaydet" hiçbir şey yapmıyor gibi görünür | Sürüyor | — |
| E-02 | Orta | Kesin | Arka arkaya hızlı girişte seçilen kategori ve üye kendiliğinden değişir | Sürüyor | — |
| E-03 | Orta | Kesin | Kayıt yapılmışken "Kaydedilemedi, bilgiler formda korundu" denebilir | Sürüyor | — |
| E-04 | Orta | Kesin | "Kaydet"e çift basınca birikim ve yatırım alımı iki kez yazılıyor | Sürüyor | — |
| E-05 | Orta | Kesin | Oturum düşünce giriş ekranı açılmaz; sunucu kapalıyken İngilizce "Failed to fetch" çıkar | Kısmen | ilgili: 19 |
| E-06 | Orta | Kesin | Kurulum sihirbazında bazı alanlar 32 piksele sıkışıyor, yazılan ve seçilen görünmüyor | Sürüyor | — |
| E-07 | Orta | Görüş | Geri tuşu uygulamadan çıkarır, yenileme Genel Bakış'a döndürür, yarım form uyarısız gider | Sürüyor | — |
| E-08 | Orta | Görüş | Kategori ve hesap hazır seçili; unutulan seçim "Kira ve Aidat / Nakit" olur | Sürüyor | — |
| E-09 | Düşük | Kesin | Kaydı olmayan yılda rapor grafiğinin çizgileri üstteki kartların üzerine taşıyor | Sürüyor | — |
| E-10 | Düşük | Kesin | Kapalı yılın kaydı silinemeyince nedeni söylenmez | Sürüyor | — |
| E-11 | Düşük | Kesin | Peş peşe bildirimde ikincisi yarım saniyede kapanabilir | Sürüyor | — |
| E-12 | Düşük | Kesin | Sınırlı üyeye görmediği "Genel Bakış" söylenir; onay düğmesi telefonda ekran dışında | Sürüyor | — |
| E-13 | Düşük | Kesin | Ay kutusundan ay seçmek "Bütün aylar" listesini değiştirmez | Sürüyor | — |
| E-14 | Düşük | Kesin | Sihirbaz kapatılınca o adımda yazılanlar sormadan siliniyor | Sürüyor | — |
| E-15 | Düşük | Kesin | "Ömer" ve "ömer" iki ayrı üye olabiliyor | Sürüyor | — |
| E-16 | Düşük | Kesin | Kaydedilmemiş senaryo varken "Değiştir"e basıp sayfada kalınca oturum kapanmış oluyor | Sürüyor | — |
| E-17 | Düşük | Kesin | Küçük metin ve yerleşim hataları | Kısmen | ilgili: 7 |
| E-18 | Düşük | Görüş | Küçük kullanım önerileri | Sürüyor | — |

### Erişilebilirlik ve telefon ([ayrıntı](6-erisilebilirlik-telefon.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| A-01 | Orta | Kesin | Telefonda "İşlem ekle" (+) düğmesinin ekran okuyucuda adı yok | Sürüyor | — |
| A-02 | Orta | Kesin | Klavyeyle silince, kaydedince ya da sayfa içi bağlantıya basınca odak kayboluyor | Sürüyor | — |
| A-03 | Orta | Muhtemel | Ay kutusunu desteklemeyen tarayıcıda elle ay yazmak ekranı kilitliyor | Sürüyor | madde 7 |
| A-04 | Düşük | Kesin | Hangi sayfada olduğunuz tarayıcı sekmesinde yazmıyor | Sürüyor | — |
| A-05 | Düşük | Kesin | Klavyeyle gezerken seçili öge alttaki sabit çubuğun arkasında kalabiliyor | Sürüyor | — |
| A-06 | Düşük | Kesin | Sayılara gelen Türkçe ekler yanlış: "Her ay 3'inde", "2025'den devreden" | Sürüyor | — |
| A-07 | Düşük | Kesin | Telefonda bazı tablolarda asıl rakam ekran dışında ve kaydırılabildiği belli değil | Sürüyor | — |
| A-08 | Düşük | Kesin | Alan kenarları ve bazı grafik renkleri fazla soluk | Sürüyor | — |
| A-09 | Düşük | Kesin | Rapor yazdırılınca alt menü bir satırın üstüne basılıyor, grafiğin renk anahtarı kayboluyor | Sürüyor | — |
| A-10 | Düşük | Kesin | Sesle komutta bazı düğmeler ekranda yazan adla bulunamıyor | Sürüyor | — |
| A-11 | Düşük | Kesin | Harcama akışındaki günlük değerler yalnız fareyle görülüyor | Sürüyor | — |
| A-12 | Düşük | Kesin | Kur hatasında kullanıcıya "(URLError)" yazıyor | Sürüyor | — |
| A-13 | Düşük | Kesin | Hazır kategori adı yanlış yazılmış: "Dışarda Yemek" | Sürüyor | ilgili: 9, 10 |
| A-14 | Düşük | Kesin | Telefonda üst düğme satırı kartların 8 piksel soluna taşıyor, 320 px'te "Korunur" kesiliyor | Kısmen | — |
| A-15 | Düşük | Muhtemel | iPhone'da pencerelerdeki alanlara dokununca sayfa yakınlaşabilir | Sürüyor | — |
| A-16 | Düşük | Görüş | Aynı kart borcu üç ayrı biçimde yazılıyor | Sürüyor | — |
| A-17 | Düşük | Görüş | Klavyeyle içeriğe ulaşmak için yan menüyü ve bütün hesapları geçmek gerekiyor | Sürüyor | — |

### Kod sağlamlığı ve hız ([ayrıntı](7-kod-ve-hiz.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| K-01 | Orta | Kesin | Her küçük kayıttan sonra bütün geçmiş yeniden indiriliyor | Sürüyor | madde 21 |
| K-02 | Orta | Kesin | Arayüzün otomatik testi yok; sunucuda da bazı kurallar bozulsa testler fark etmiyor | Sürüyor | — |
| K-03 | Düşük | Kesin | Bakiye hesapları kayıt sayısıyla orantısız yavaşlıyor; bir dizin eksik | Sürüyor | — |
| K-04 | Düşük | Kesin | Sayfa her açılışta 1,1 MB'lık arayüz dosyasını baştan indiriyor | Sürüyor | — |
| K-05 | Düşük | Kesin | Birkaç bozuk istek 400 yerine 500 dönüyor; adlara görünmez karakter girebiliyor | Sürüyor | — |
| K-06 | Düşük | Kesin | Yarım kalan bağlantılar sunucuda süresiz bekliyor | Sürüyor | madde 19 |
| K-07 | Düşük | Kesin | Geç gelen eski yanıt yeni listeyi ezebiliyor | Sürüyor | — |
| K-08 | Düşük | Görüş | Aynı kural sunucuda ve arayüzde ayrı ayrı yazılı; büyük işlevler değişikliği zorlaştırıyor | Sürüyor | — |

### Kurulum, sürüm ve belgeler ([ayrıntı](8-kurulum-ve-belgeler.md))

| Kod | Önem | Durum | Bulgu | Yeni kodda | İş listesi |
|---|---|---|---|---|---|
| D-01 | Yüksek | Kesin | Depo gizli olunca belgedeki önerilen kurulum yolları çalışmıyor; gizli depo adımları belgeden silinmiş | Sürüyor | ilgili: 23 |
| D-02 | Orta | Kesin | Gizli depoda otomatik denemeler ücretsiz kotayı hızla yer; paketler 90 gün saklandığı için depolama daha önce dolar | Sürüyor | ilgili: 24 |
| D-03 | Orta | Kesin | Docker belgesindeki gibi portu ya da adı değiştiren kişi ilk güncellemede `git pull` hatası alır | Sürüyor | ilgili: 20, 23 |
| D-04 | Orta | Kesin | Home Assistant'taki "Yönetici hesabını sıfırla" açıklaması yanlış yolu anlatıyor ve riski söylemiyor | Sürüyor | — |
| D-05 | Orta | Muhtemel | Bilgisayarda kaynak koddan kullanan kişi Windows paketine geçince boş uygulama görür; belgede taşıma adımı yok | Sürüyor | — |
| D-06 | Düşük | Kesin | Docker servisi durdurma komutunu dinlemiyor; her durdurma 10 saniye bekleyip zorla kapatmayla bitiyor | Sürüyor | — |
| D-07 | Düşük | Kesin | `run-local.ps1` Windows PowerShell'de bozuk Türkçe yazar; bazı bilgisayarlarda hiç başlamaz | Sürüyor | — |
| D-08 | Düşük | Kesin | Windows'ta uygulama çöküp yeniden açılınca hatanın günlüğü silinir | Sürüyor | — |
| D-09 | Düşük | Kesin | Docker günlüğü sınırsız büyür ve sağlık denetimi satırlarıyla dolar | Sürüyor | — |
| D-10 | Düşük | Kesin | Docker imajına deneme verisi üreticisi giriyor | Kısmen | ilgili: 18 |
| D-11 | Düşük | Kesin | `DENE.bat` ikinci kez açılınca Python hata dökümü gösteriyor | Sürüyor | — |
| D-12 | Düşük | Kesin | Belgelerde kodla uyuşmayan ve "henüz yok" diyen satırlar var | Sürüyor | ilgili: 17 |
| D-13 | Düşük | Kesin | Depoda lisans yok, geçici dosyalar ve birleşmiş 16 dal duruyor | Sürüyor | madde 24, 31 |
| D-14 | Düşük | Muhtemel | Kurulum programı yeniden çalıştırılıp "açılışta başlasın" kutusu kaldırılınca uygulama açılışta başlamaya devam edebilir | Sürüyor | — |
| D-15 | Düşük | Muhtemel | Zip açılmadan "Aile Butcesi"ne çift tıklanırsa pencere bir an görünüp kapanır | Sürüyor | — |
| D-16 | Düşük | Muhtemel | Proje klasörü Masaüstündeyse aile kayıtları OneDrive ile buluta gidebilir | Sürüyor | — |
| D-17 | Düşük | Görüş | Eylemler ve temel imajlar değişebilir etiketlerle çekiliyor | Sürüyor | — |

## Nasıl yapıldı

- İş on alana bölündü ve her alanı ayrı bir alt ajan inceledi: hesaplar, yatırım, güvenlik, gizlilik, veri, ekranlar (iki parça), erişilebilirlik ve telefon, kod ve hız, kurulum ve belgeler.
- 165 ham bulgu tek tek kodda okundu, kanıt denemeleri yeniden çalıştırıldı, aynı olanlar birleştirildi, bazılarının önemi değiştirildi.
- Denemeler uydurma verili ayrı kurulumlarda yapıldı: gerçek tarayıcı (Chromium; masaüstü ve telefon genişliği) ve sunucuya doğrudan istek.
- Simülasyon altı ayrı işe bölündü: para, ekranlar, yatırım, hayat olayları, işletim, birlikte kullanım ve gizlilik. 59 ham bulgu birleştirilip 55'e indi; en yeni kodda da kanıt denemeleri çalıştırıldı.
- Depodaki testler: 1.14.0'da 99 testin 2'si gece yarısına yakın saatte düşüyor (saat dilimine bağlı; yeni kodda düzeltilmiş), 1.15.0 hazırlığında 108/108, yeni kodda 122/122 geçiyor. `e536279` sürümünde 177 testten 166'sı geçti, 11'i bu ortamda atlandı.

## Doğrulanamayanlar

Bu ortamda olmadığı için denenemedi: gerçek TCMB, TEFAS, Yahoo ve CoinGecko yanıtları; Windows'ta kurulum ve başlatıcılar; gerçek Docker ve Home Assistant; gerçek telefon, Safari, Firefox ve ekran okuyucu; Raspberry Pi'de hız; gerçek elektrik kesintisi; Ayarlar'dan açılan şifreleme (gereken kitaplık burada kurulu değil). Ayrıntısı [10-saglam-ve-bakilmayanlar.md](10-saglam-ve-bakilmayanlar.md) içinde.
