# Para hesapları

Bütçe, gelir, tekrar eden ödemeler, iade, senaryo, hedef, yıl kapanışı. 23 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| P-01 | Yüksek | Kesin | Tekrar eden ödemede "Kaydet"e iki kez basılınca gelecek ayın ödemesi de yazılıyor | Sürüyor |
| P-02 | Yüksek | Kesin | Kurulum sihirbazında yöneticinin geliri yalnız bu aydan sayılıyor, yıllık plan çok düşük çıkıyor | Sürüyor |
| P-03 | Yüksek | Kesin | "Düzenli gelir" türünün adı değişince maaş bütçeye iki kez giriyor | Kapandı |
| P-04 | Orta | Kesin | İadesi olan bir harcama, ilgisiz bir tekrar eden ödemeyi kilitliyor | Sürüyor |
| P-05 | Orta | Kesin | Son 60 harcamadan eskisine iade bağlanamıyor; eski iade düzenlenince bağı sessizce kopuyor | Sürüyor |
| P-06 | Orta | Kesin | Ayın 31'indeki tekrar eden ödeme Şubat'ta düzenlenince kalıcı olarak 28'ine kayıyor | Sürüyor |
| P-07 | Orta | Kesin | Kategori harcamadan birikime çevrilince geçmiş harcaması yıl sonu hesabından siliniyor | Sürüyor |
| P-08 | Orta | Kesin | Geçen yıldan devreden yatırım tutarını yalnız Yıllık Plan biliyor; öteki ekranlar başka rakam gösteriyor | Sürüyor |
| P-09 | Orta | Kesin | Sonradan eklenen üyenin geliri geçmiş aylara ve kapalı yıllara da yazılıyor | Sürüyor |
| P-10 | Orta | Kesin | İleri tarihli zammı olan üye pasifleştirilince geliri zam ayında geri geliyor | Sürüyor |
| P-11 | Orta | Kesin | Senaryo sonucu üstte seçili aya göre değişiyor | Sürüyor |
| P-12 | Orta | Kesin | Gelecek ay seçiliyken "Kalanı dağıt" parayı bu aya yazıyor | Sürüyor |
| P-13 | Orta | Kesin | "Bakiyeyi izle" kapatılıp açılınca açılış bakiyesi kayboluyor | Sürüyor |
| P-14 | Orta | Görüş | Maaş girilmeden yalnız ek gelir girilen ayın bütçesi, ay bitince çöküyor | Sürüyor |
| P-15 | Orta | Görüş | Ocak'ta kategori pasifleştirmek, kapatılmamış geçen yılın kalanını değiştiriyor | Sürüyor |
| P-16 | Düşük | Kesin | İçinde para olan hesap pasifleştirilince toplamlar uyarısız düşüyor, Aile Kasası ise saymaya devam ediyor | Sürüyor |
| P-17 | Düşük | Kesin | Eski birikim kaydı silinince hedefin birikeni eksiye düşüyor | Sürüyor |
| P-18 | Düşük | Kesin | Bütçe kuruşu kuruşuna harcanınca bazen kırmızı "₺0,00 aşıldı" yazıyor | Sürüyor |
| P-19 | Düşük | Kesin | Tamamı iade edilen taksitli alışveriş "en büyük harcamalar"da kalıyor | Sürüyor |
| P-20 | Düşük | Kesin | Yıl sonu dağıtımı yuvarlama yüzünden geliri 1 kuruş aşabiliyor | Sürüyor |
| P-21 | Düşük | Kesin | Noktası yanlış yerde olan tutar kabul ediliyor | Sürüyor |
| P-22 | Düşük | Kesin | "Ayrıldı" sözcüğü iki sayfada iki ayrı şey demek | Kapandı |
| P-23 | Düşük | Görüş | Maaşın ilk yarısı girilince bütçe geçici olarak küçülüyor | Sürüyor |

## Yüksek önem

### P-01: Tekrar eden ödemede "Kaydet"e iki kez basılınca gelecek ayın ödemesi de yazılıyor

**Yüksek** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Elif sabah "Kira → Kaydet" der. Mert'in açık kalmış ekranında kira hâlâ "Kaydet" ile durur; o da basınca gelecek ayın kirası da yazılır ve ikinci bildirim yine "kaydedildi" der. Çift dokunmada da aynısı olur.

**Neden:** İstek hangi vadeyi onayladığını söylemiyor; sunucu her istekte "sıradaki" vadeyi işliyor. Düğme istek sürerken kapatılmıyor, açık sayfa kendini tazelemiyor.

**Nerede:** app/src/server/ledger.py:314-335; app/src/web/js/overview.js:68-69, 110-123

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: iki ayrı oturumdan art arda "Kaydet" 25/12/2026 ve 25/01/2027 tarihli iki kira yazdı. Tek tarayıcıda çift dokunma ve aynı anda gelen iki istek de aynı sonucu verdi.

**Öneri:** Arayüz gösterdiği vadeyi göndersin (`occurrence`), sunucu kuralın `next_date` değeriyle aynı değilse 409 "bu vade zaten işlendi" dönsün. "Atla" için de geçerli. Düğme istek bitene kadar kapalı kalsın.

### P-02: Kurulum sihirbazında yöneticinin geliri yalnız bu aydan sayılıyor, yıllık plan çok düşük çıkıyor

**Yüksek** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Elif 60.000, Mert 40.000 TL yazıyor. Yıllık Plan "Beklenen yıllık gelir ₺540.000" gösteriyor; olması gereken ₺1.200.000. Bütün kategori hedefleri de aynı oranda düşük. Aralık'ta kurulumda etki en büyük, Ocak'ta yok. Geçmiş ayların beklenen geliri de eksik kalıyor.

**Neden:** Yönetici üyesi 0 gelirle önceden oluşturuluyor (geçmiş: 2000-01 = 0). Sihirbaz geliri `income_from` vermeden PUT ile yazıyor; sunucu düzenlemede "bu ay"ı varsayıyor. Aynı ekranda eklenen eş POST ile gidiyor ve bütün geçmişe yazılıyor. Onaylanan katılma isteğinde de üye 0 gelirle doğuyor; orada ay alanı görünüyor ama varsayılanı yine bu ay.

**Nerede:** app/src/web/js/setup.js:195-223 (saveSetupMembers), app/src/server/records.py:39

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: kurulumdan sonra yöneticinin gelir geçmişi "2000-01: 0, 2026-12: 60.000", eşinki "2000-01: 40.000"; yıllık plan 540.000 TL gösterdi.

**Öneri:** Sihirbaz PUT'unda `income_from: "2000-01"` gönderilsin (üyenin tek kaydı başlangıç 0 ise). Katılma onayından sonraki ilk gelir girişinde de aynı varsayılan düşünülmeli.

### P-03: "Düzenli gelir" türünün adı değişince maaş bütçeye iki kez giriyor

**Yüksek** · Kesin · Yeni kodda: **Kapandı**

**Ne oluyor:** İki üye 50.000'er bekleniyor, Elif'in 50.000 maaşı girilmiş. Bütçe tabanı 100.000 (Mutfak hedefi 12.000). Yıllık Plan'daki "Düzenle" ile türün adı "Maaş" yapılınca taban **150.000**, Mutfak **18.000**, harcamaya ayrılan **111.000** (doğrusu 74.000) olur; Gelir kontrolü "Girilmedi" der. Uyarı yok. Kullanıcı "Maaş" adlı yeni bir gelir türü açıp maaşı onunla girince de aynı koda girilir.

**Neden:** `isRegular` kategoriyi tam "Düzenli gelir" adıyla tanıyor. Ad tutmayınca maaş "ek gelir" sayılıp eklenir, üyenin beklenen maaşı da ayrıca eklenir.

**Nerede:** app/src/web/js/core.js:140, 150-170; app/src/web/js/navigation.js:209-210

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: tür adı değişmeden önce Mutfak hedefi 12.000 TL, değiştikten sonra 18.000 TL. Değişmemesi gerekirdi.

**Öneri:** Gelir türüne "düzenli" işareti (sütun) ekleyip kimlikle tanımak; o güne kadar bu türün adını ve davranışını değiştirmeyi engellemek.

**İş listesi:** planlı madde 4 ve 9 (ek ihtiyaçlar: "gelir türü ada değil işarete bağlansın"). Listede bütçeyi iki kat sayma etkisi yazmıyor.

**Yeni kodda:** Maaş türü artık adıyla değil işaretiyle tanınıyor; ad değişince rakamlar değişmiyor.

## Orta önem

### P-04: İadesi olan bir harcama, ilgisiz bir tekrar eden ödemeyi kilitliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kullanıcı "Kira"da Kaydet dediğinde ya da kuralı düzenlediğinde ("Etkin" kutusunu kapatmak dahil) "Bu harcamaya girilmiş iadeler var; tarihi ilk iadeden sonraya taşınamaz" hatası alır. Kirada iade yoktur, ileti hiçbir ipucu vermez. Kural o halde kaldıkça her ay tekrarlanır.

**Neden:** `validate_transaction(connection, tx, rule)` tekrar kuralını "düzenlenen işlem" (`existing`) sanıyor ve `ensure_refunds_fit(existing["id"])` ile **işlem** tablosunda aynı numaralı kaydın iadelerini arıyor. 1 numaralı kural, 1 numaralı işlemin iadesine takılıyor. Ön koşul: kural numarasıyla aynı numaralı işlemin iadesi olması; numaralar küçük olduğu için ilk haftalarda girilen harcamalar etkilenir.

**Nerede:** app/src/server/ledger.py:103-104 (çağıranlar :284 ve :327), denetim :139-149

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: 1 numaralı işleme iade, 1 numaralı tekrar kuralı varken "Kaydet", düzenleme ve pasifleştirme 409 verdi; "Atla" çalıştı. Geçici çözüm: "Sil/Pasifleştir" düğmesi bu denetimden geçmez, kural silinip yeniden kurulabilir.

**Öneri:** `existing` iki işe birden kullanılmasın: pasif kayıtlara izin veren kimlikler ayrı bir parametreyle verilsin, `ensure_refunds_fit` ve iade toplamı sorguları yalnız gerçek bir işlem düzenlenirken çalışsın. Aynı numaralı kural ve iadeli işlem için test eklensin.

### P-05: Son 60 harcamadan eskisine iade bağlanamıyor; eski iade düzenlenince bağı sessizce kopuyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Örnek ailede liste yalnız 18 Kasım'a kadar iniyor, yani beş haftadan eski alışveriş seçilemiyor. 5 Ekim harcamasında "İade gir" deyince pencere "Bağımsız iade" ve boş tutarla açılıyor. 3.000 TL'lik harcamaya 9.000 TL iade kabul ediliyor, çünkü üst sınır denetimi bağla çalışıyor. Daha kötüsü: doğru bağlanmış eski bir iadenin yalnız açıklaması düzeltilince bağı siliniyor.

**Neden:** Liste en yeni 60 harcamayla kesiliyor; `selectedId` listede olsa da kesmeden sonra düşebiliyor ve seçim boşa dönüyor. Kaydederken boş seçim `refund_of: null` olarak gidiyor.

**Nerede:** app/src/web/js/entry.js:278-289 (`.slice(0, 60)` satır 286, boş değer satır 288), navigation.js:87-94 ve 126

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: eski harcamadan "İade gir" deyince "Bağımsız iade" ve boş tutar geldi, 9.000 TL kabul edildi. Bağlı eski iadenin yalnız açıklaması değiştirilince bağı boşaldı.

**Öneri:** `selectedId` olan harcamayı her zaman listeye koy (kesmeden önce ayır). Listeyi uzun tut ya da aramalı yap.

### P-06: Ayın 31'indeki tekrar eden ödeme Şubat'ta düzenlenince kalıcı olarak 28'ine kayıyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** "Her ay 31'inde" kira kuralının sıradaki tarihi 28 Şubat iken yalnız tutar değiştirilir. Kural "Her ay 28'inde" olur; sonraki kayıt **28 Mart** (beklenen 31 Mart). 30 çeken aylarda da 30'una kayar. 29 Şubat yıllık kuralı da aynı koddan geçer.

**Neden:** Form `next_date` alanını her zaman gönderir; sunucu alan gelmişse, değeri değişmemiş olsa bile, sabit günü o tarihten yeniden alır.

**Nerede:** app/src/server/ledger.py:288-291; app/src/web/js/settings.js:387

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: yalnız tutar değiştirildi; kural "her ay 28'inde" oldu, sonraki kayıt 28 Mart'a yazıldı.

**Öneri:** `next_date` şimdiki değerle aynıysa `anchor_day` korunmalı.

### P-07: Kategori harcamadan birikime çevrilince geçmiş harcaması yıl sonu hesabından siliniyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Gelir 100.000; Mutfak 20.000, Eğitim 10.000 harcanmış. Eğitim'in davranışı "Tasarruf rezervi" yapılınca yıl sonu "harcanan" 30.000'den **20.000**'e, "kalan" 44.000'den **52.000**'e çıkar; kapatılınca 52.000 devreder. Aynı anda Genel Bakış ve Rapor 30.000 gösterir; Genel Bakış'ta kategori satırlarının toplamı 20.000'dir. Beklenen harcanan her yerde 30.000. Kapalı yılda da tablonun satırları başlıktaki donmuş toplamı tutmaz (sunucuda 3.000.000'a karşı 2.000.000 kuruş).

**Neden:** `year_summary` yalnız bugün harcama/bağış olan kategorileri toplar. Rapor bu durumu "Diğer / kategorisiz" satırıyla çözmüş, yıl özeti ve Genel Bakış çözmemiş. Kategorisiz eski giderler de aynı sorgunun dışında kalır.

**Nerede:** app/src/server/plan.py:60-76 (sorgu 65); app/src/web/js/budget.js `renderBudget`

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: yukarıdaki rakamlar ekrandan okundu; yıl kapatılınca 52.000 TL devretti.

**Öneri:** Yıl özeti ve Genel Bakış'a rapordaki "Diğer" satırını eklemek; kullanılmış kategoride davranış değişikliğinde uyarmak.

**İş listesi:** listede yok. Madde 11 ve 12 kategorilerin türünü göçle değiştirecekse bu hata bütün kurulumlarda görünür; önce düzeltilmeli.

### P-08: Geçen yıldan devreden yatırım tutarını yalnız Yıllık Plan biliyor; öteki ekranlar başka rakam gösteriyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 888.000 devreden yılda Yatırım için Yıllık Plan "aylık **86.000**", Genel Bakış ve Aile Kasası "plan **12.000**" der. Kasa kutusu aynı kartta aylık 12.000 ile yıllık 1.032.000'i yan yana yazar (12 × 12.000 = 144.000). Dağıtım önerisi de 12.000 olduğundan, önerilere uyan aile yıl sonunda devreden 888.000'i hiç ayırmamış olur. Örnek ailede fark: 34.974 / 16.080.

**Neden:** `carriedInFor` aylık plana eklenmiyor.

**Nerede:** app/src/web/js/kasa.js:158 (`monthPlan`), 216 (`yearPlan`); app/src/web/js/budget.js `renderBudget`; transactions.js `renderPlan`

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: dört ekrandaki rakam yan yana okundu.

**Öneri:** Tek tanım seçip dört yerde kullanmak: ya aylığa devredenin 1/12'si eklensin ya da devreden her yerde ayrı satır olarak gösterilip dağıtımda sunulsun.

**İş listesi:** listede yok (madde 32 ile birlikte ele alınmalı).

### P-09: Sonradan eklenen üyenin geliri geçmiş aylara ve kapalı yıllara da yazılıyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Aralık 2026'da 40.000 gelirli Deniz eklenir. 2026 yıllık geliri 1.200.000'den **1.680.000**'e, kapatılmış 2025 yılının planı da 1.200.000'den **1.680.000**'e çıkar; gelir girilmemiş geçmiş ayların hedefleri büyür (Haziran 2025: 100.000 → 140.000). Kapanışta kaydedilen rakamlar değişmez, yalnız plan ve ay ekranları değişir.

**Neden:** Yeni üyede `income_from` varsayılanı 2000-01 ve form "geçerli olduğu ay" alanını yeni üyede gizliyor. Belgedeki "geçmiş aylar yeni kurallar yüzünden sessizce değişmez" kuralına aykırı. İlk kurulum için doğru, sonradan ekleme için yanlış. Geçici çözüm: üyeyi sonra düzenleyip 2000-01 gelirini 0 yapmak (ekranda denenmedi).

**Nerede:** app/src/server/records.py:39; app/src/web/js/settings.js:82

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: üye eklenmeden önceki ve sonraki plan rakamları karşılaştırıldı.

**Öneri:** İlk kurulum dışında alanı göstermek ve varsayılanı bu ay yapmak.

### P-10: İleri tarihli zammı olan üye pasifleştirilince geliri zam ayında geri geliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Mert'e Mart 2027'den geçerli 60.000 girilmiş, Aralık 2026'da pasifleştirilmiş. Ocak ve Şubat doğru (50.000), Mart 2027'den sonra ailenin beklenen geliri **110.000** (doğrusu 50.000). Yeniden etkinleştirilince 60.000 hemen Aralık 2026'dan başlar (doğrusu 50.000).

**Neden:** Pasifleştirme yalnız sonraki aya 0 yazar, daha ileri satırlara dokunmaz. Etkinleştirme "en son pozitif gelir"i ararken ileri tarihli satırı da alır.

**Nerede:** app/src/server/records.py:159-168

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: Mart 2027'nin beklenen geliri 110.000 çıktı.

**Öneri:** Pasif üyede sonraki aydan sonraki satırları etkisiz saymak; etkinleştirmede yalnız bu aya kadarki son geliri kullanmak.

### P-11: Senaryo sonucu üstte seçili aya göre değişiyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Oranlar yıldan yıla farklıysa ay kutusunda geçmiş bir ay seçmek aylık açığı ve "kaç ay yeter" sonucunu değiştirir. Örnek ailede Aralık 2026: açık 44.220, **20 ay**; Haziran 2025 seçilince açık 45.560, **19 ay**. Küçük örnekte 23.000 yerine 33.000. Genel Bakış'taki senaryo kutusu da aynı hesabı kullanır.

**Neden:** Gelir bugünün ayından alınıyor ama `rateFor(category)` yıl verilmeden çağrıldığı için seçili ayın yılını kullanıyor. Belge: "kategorinin güncel oranı (seçili aydan bağımsız)".

**Nerede:** app/src/web/js/scenarios.js:51-52

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: aynı senaryo, ay kutusu değiştirilerek iki kez okundu.

**Öneri:** `rateFor(category, Number(scenarioMonth().slice(0, 4)))`.

**İş listesi:** listede yok (listedeki "senaryo kutusu bugünü kullanıyor" notu bu yönüyle doğru değil).

### P-12: Gelecek ay seçiliyken "Kalanı dağıt" parayı bu aya yazıyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Şubat 2027 seçiliyken pencere "Şubat planı 10.720, ayrılan 0" der ve bu tutarı önerir, ama tarih alanında bugün (25 Aralık 2026) durur. Kaydedilince Aralık'ın ayrılanı ikinci kez artar, Şubat 0 kalır; kasadan plansız para çıkmış görünür.

**Neden:** Tarih yalnız geçmiş ay için seçili aya çekiliyor, gelecek ayda bugün alınıyor. Plan ve "ayrılan" ise seçili aydan okunuyor. (Koddaki açıklama "Dağıtım seçili aya yazılır" diyor.)

**Nerede:** app/src/web/js/kasa.js:228-233 (`distributeDate`), 276-297

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: Şubat 2027 seçiliyken yapılan dağıtım Aralık 2026'ya yazıldı, Şubat 0 kaldı.

**Öneri:** Gelecek ayda düğmeyi kapat ("Bu ay henüz başlamadı") ya da tarihi o ayın 1'i yap. "Katkı ekle" gelecek ayda zaten ayın 1'ini kullanıyor. Tarih değişince plan satırlarını da o aya göre yenile.

### P-13: "Bakiyeyi izle" kapatılıp açılınca açılış bakiyesi kayboluyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yatırım hesabı ₺370.417,97 iken izleme kapatılıp yeniden açılınca ₺340.417,97 görünüyor; ₺30.000 açılış bakiyesi kayboldu. Tarih alanı eski değeriyle dolu geldiği için eksik fark edilmiyor.

**Neden:** Kapalı hesapta sunucu açılış bakiyesini saklıyor, ama pencere `track_balance` kapalıysa alanı boş gösteriyor; boş alan 0 olarak kaydediliyor.

**Nerede:** app/src/web/js/settings.js:104

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: izleme kapatılıp açılınca açılış bakiyesi 30.000'den 0'a düştü.

**Öneri:** Saklanan açılış bakiyesi (tarih varsa) alana yazılsın.

### P-14: Maaş girilmeden yalnız ek gelir girilen ayın bütçesi, ay bitince çöküyor

**Orta** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Aralık'ta yalnız 5.000 prim girilmiş, 10.000 harcanmış. 31 Aralık'ta harcamaya ayrılan 77.700, kalan **+67.700**. 1 Ocak'ta aynı ay için ayrılan 3.700, kalan **−6.300**, Mutfak "9.400 aşıldı". Hiç gelir girilmeseydi 74.000 olacaktı. Bir üyenin maaşı girilip diğerininki unutulduğunda da aynı kural işler.

**Neden:** Geçmiş ayda tek bir gelir kaydı bile varsa beklenen gelir tamamen bırakılıyor.

**Nerede:** app/src/web/js/core.js:150-156

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: uygulamanın saati 31 Aralık ve 1 Ocak'a alınarak aynı ay iki kez okundu.

**Öneri:** Geçmiş ayda da üye bazında "maaşı girildiyse girilen, yoksa beklenen" kuralını kullanıp "maaş girilmedi" diye işaretlemek.

### P-15: Ocak'ta kategori pasifleştirmek, kapatılmamış geçen yılın kalanını değiştiriyor

**Orta** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** 2026 geliri 1.200.000, Eğitim %2. Ocak 2027'de Eğitim pasifleştirilince 2026'nın kalanı 868.000'den **844.000**'e düşer. Yıl zaten çoğunlukla Ocak'ta kapatıldığı için bu sıra olağandır.

**Neden:** Pasiflik tarihsiz; oranlar yıla özelken etkinlik değil. Üyede bu sorun ay kaydıyla çözülmüş.

**Nerede:** app/src/server/plan.py:68; app/src/web/js/budget.js:16-20

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi. Yeni kodda 2027 plana eklenerek yeniden denendi; sonuç aynı.

**Öneri:** Pasifleştirmeyi o yıldan itibaren oran 0 olarak yazmak; geçmiş yıllarda eski oranı korumak.

**İş listesi:** listede yok (madde 8 yılları ayrı tanımlarken çözülebilir).

**Yeni kodda:** Yıllar ayrı ayrı açılıyor ama pasifleştirme hâlâ tarihsiz.

## Düşük önem

### P-16: İçinde para olan hesap pasifleştirilince toplamlar uyarısız düşüyor, Aile Kasası ise saymaya devam ediyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** İçinde 6.900 olan pasif kasa hesabıyla Aile Kasası **56.900** ("2 hesapta"), Genel Bakış ve Net varlık **50.000** gösterir.

**Neden:** Kasa sayfası `active` süzmüyor, diğerleri süzüyor. Pasifleştirirken kalan bakiye için uyarı yok.

**Nerede:** app/src/web/js/kasa.js:105-114; overview.js:128; charts.js `renderSideAccounts`

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: iki sayfanın toplamı karşılaştırıldı.

**Öneri:** Bakiyesi sıfır olmayan hesabı pasifleştirirken uyarmak; tek kural kullanmak.

### P-17: Eski birikim kaydı silinince hedefin birikeni eksiye düşüyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Birikim geri alındıktan sonra eski bir ekleme silinince hedef "−₺3.000,00 / ₺18.000,00" oluyor ve toplam birikene eksi giriyor.

**Neden:** Eklerken "Hedefte bu kadar birikim yok" denetimi var, silerken yok.

**Nerede:** app/src/server/writes.py:96-103 (goal_entries silmede denetim yok), records.py validate_goal_entry

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: eski ekleme silinince hedef eksiye düştü.

**Öneri:** Silmede de kalan toplam denetlensin.

### P-18: Bütçe kuruşu kuruşuna harcanınca bazen kırmızı "₺0,00 aşıldı" yazıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 21.000 × %1,4 = 294,00; harcanan 294,00 → kırmızı çubuk, "Bütçe ₺0,00 aşıldı". 53.576 yuvarlak gelir/oran çiftinin 2.403'ünde (%4,5) tam eşitlikte olur.

**Neden:** Kayan noktalı sayılar doğrudan karşılaştırılıyor (293,99999999999994 < 294). Senaryo ekranı 0,005 pay bırakıyor, burada yok.

**Nerede:** app/src/web/js/budget.js:76

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: "294,00 / 294,00" yanında kırmızı "₺0,00 aşıldı" çıktı.

**Öneri:** Hedefi kuruşa yuvarlayıp tam sayıyla karşılaştırmak.

### P-19: Tamamı iade edilen taksitli alışveriş "en büyük harcamalar"da kalıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 12.000 TL, 3 taksit, tamamı iade. Yıl gideri 0 ama listede iki kez "Laptop 4.000". Beklenen boş liste.

**Neden:** İade ilk taksitten düşülüyor (4.000 − 12.000), diğer taksitler ayrı harcama sayılıyor.

**Nerede:** app/src/server/plan.py:170-177

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: yıl gideri 0 iken listede iki "Laptop 4.000" kaldı.

**Öneri:** Listeyi `installment_group` bazında toplamak.

### P-20: Yıl sonu dağıtımı yuvarlama yüzünden geliri 1 kuruş aşabiliyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 100.000,05 gelir, %30 + %30 + %40 → tahsis 100.000,06. Belge "toplam tahsis geliri aşmaz, fark raporlanır" diyor. Etki kategori başına en çok yarım kuruş.

**Neden:** Her kategori ayrı `round()` ediliyor; artık dağıtılmıyor. Ayrıca `round` yarımı çifte yuvarlar, uygulamanın kendi `div_round`'u yarımı yukarı alır.

**Nerede:** app/src/server/plan.py:72

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: tahsis toplamı gelirden 1 kuruş fazla çıktı.

**Öneri:** Artığı en büyük kesirli kategoriye veren dağıtım; `div_round` kullanmak.

### P-21: Noktası yanlış yerde olan tutar kabul ediliyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** "1.23,45" → 123,45; "12.50,00" → 1.250,00 olarak kaydedilir. Eksik ya da fazla basılan rakam fark edilmez.

**Neden:** Virgül varsa bütün noktalar koşulsuz siliniyor; noktasız yazımda üçlü gruplama denetleniyor, virgüllüde denetlenmiyor.

**Nerede:** app/src/web/js/entry.js:84-91

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: "1.23,45" yazılınca 123,45 kaydoldu.

**Öneri:** Virgülden önceki kısım nokta içeriyorsa `^\d{1,3}(\.\d{3})+$` istemek.

### P-22: "Ayrıldı" sözcüğü iki sayfada iki ayrı şey demek

**Düşük** · Kesin · Yeni kodda: **Kapandı**

**Ne oluyor:** Aynı ayda Genel Bakış "Özel Hedefler ₺8.052,00 ayrıldı" der ve çubuk doludur; Aile Kasası "Özel Hedefler: ₺0,00 ayrıldı" der. İlki plan, ikincisi gerçekten aktarılandır. Kullanıcı parayı ayırdığını sanır.

**Neden:** Genel Bakış planlanan payı yazıyor, gerçek aktarmaya bakmıyor.

**Nerede:** app/src/web/js/budget.js:86-90, kasa.js:205

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: iki sayfadaki yazı yan yana okundu.

**Öneri:** Genel Bakış'ta "0 / 8.052 ayrıldı" biçimi ve gerçek orana göre çubuk; en azından sözcük "ayrılacak" ya da "plan" olsun.

**İş listesi:** listede yok (madde 32 aynı alana dokunuyor).

**Yeni kodda:** Genel Bakış "ayrılan / plan" biçimine geçti, Özel Hedefler kişisel harcama oldu.

### P-23: Maaşın ilk yarısı girilince bütçe geçici olarak küçülüyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Beklenen 50.000'in 25.000'i (avans) girilince harcamaya ayrılan 74.000'den 55.500'e düşer, kalan yarı girilince 74.000'e döner.

**Neden:** Girilen tutar sıfırdan büyükse beklenen tamamen bırakılıyor.

**Nerede:** app/src/web/js/core.js:162-166

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: aynı ay üç ayrı tutarla okundu.

**Öneri:** İçinde bulunulan ayda büyük olanı kullanmak ya da kullanıcıya "kısmi ödeme" işareti sunmak.
