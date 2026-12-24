# Kurulum, sürüm ve belgeler

Windows, Docker, Home Assistant, otomatik denemeler, belgeler. 17 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| D-01 | Yüksek | Kesin | Depo gizli olunca belgedeki önerilen kurulum yolları çalışmıyor; gizli depo adımları belgeden silinmiş | Sürüyor |
| D-02 | Orta | Kesin | Gizli depoda otomatik denemeler ücretsiz kotayı hızla yer; paketler 90 gün saklandığı için depolama daha önce dolar | Sürüyor |
| D-03 | Orta | Kesin | Docker belgesindeki gibi portu ya da adı değiştiren kişi ilk güncellemede `git pull` hatası alır | Sürüyor |
| D-04 | Orta | Kesin | Home Assistant'taki "Yönetici hesabını sıfırla" açıklaması yanlış yolu anlatıyor ve riski söylemiyor | Sürüyor |
| D-05 | Orta | Muhtemel | Bilgisayarda kaynak koddan kullanan kişi Windows paketine geçince boş uygulama görür; belgede taşıma adımı yok | Sürüyor |
| D-06 | Düşük | Kesin | Docker servisi durdurma komutunu dinlemiyor; her durdurma 10 saniye bekleyip zorla kapatmayla bitiyor | Sürüyor |
| D-07 | Düşük | Kesin | `run-local.ps1` Windows PowerShell'de bozuk Türkçe yazar; bazı bilgisayarlarda hiç başlamaz | Sürüyor |
| D-08 | Düşük | Kesin | Windows'ta uygulama çöküp yeniden açılınca hatanın günlüğü silinir | Sürüyor |
| D-09 | Düşük | Kesin | Docker günlüğü sınırsız büyür ve sağlık denetimi satırlarıyla dolar | Sürüyor |
| D-10 | Düşük | Kesin | Docker imajına deneme verisi üreticisi giriyor | Kısmen |
| D-11 | Düşük | Kesin | `DENE.bat` ikinci kez açılınca Python hata dökümü gösteriyor | Sürüyor |
| D-12 | Düşük | Kesin | Belgelerde kodla uyuşmayan ve "henüz yok" diyen satırlar var | Sürüyor |
| D-13 | Düşük | Kesin | Depoda lisans yok, geçici dosyalar ve birleşmiş 16 dal duruyor | Sürüyor |
| D-14 | Düşük | Muhtemel | Kurulum programı yeniden çalıştırılıp "açılışta başlasın" kutusu kaldırılınca uygulama açılışta başlamaya devam edebilir | Sürüyor |
| D-15 | Düşük | Muhtemel | Zip açılmadan "Aile Butcesi"ne çift tıklanırsa pencere bir an görünüp kapanır | Sürüyor |
| D-16 | Düşük | Muhtemel | Proje klasörü Masaüstündeyse aile kayıtları OneDrive ile buluta gidebilir | Sürüyor |
| D-17 | Düşük | Görüş | Eylemler ve temel imajlar değişebilir etiketlerle çekiliyor | Sürüyor |

## Yüksek önem

### D-01: Depo gizli olunca belgedeki önerilen kurulum yolları çalışmıyor; gizli depo adımları belgeden silinmiş

**Yüksek** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Home Assistant'a depo adresi eklenince GitHub oturumsuz isteğe 404 döner, eklenti listelenmez. Depo açıkken eklenmişse kurulu uygulama çalışır, güncelleme gelmez. `git clone` ve `git pull` GitHub girişi ister. Sürümler sayfası, README bağlantıları ve Actions bağlantısı, depoya eklenmemiş aile üyesi için 404'tür (rozet kullanılmıyor).

**Neden:** Belge depoyu herkese açık varsayıyor. Anahtarlı (`x-access-token`) adım 1581dce'de vardı, 5627869 ve cf009f2 belge düzeltmelerinde kalktı. `docs/is-listesi.md:48` de "Depo herkese açık" diyor.

**Nerede:** README.md:15-25, 31-33, 50, 153-156; deployment/home-assistant-addon/README.md:6-19; deployment/docker/README.md:10-12; deployment/windows/README.md:8; docs/is-listesi.md:48; docs/yol-haritasi.md "Yerelde deneme"

**Nasıl denendi:** Depo gizliyken girişsiz istek 404 aldı; eski anahtarlı adımlar 1.14.0'ın ilk hâlinde duruyor. Home Assistant'ın kendi hata iletisi görülmedi.

**Öneri:** Gizli kalacaksa README'de "Dosya kopyalayarak" (paketle.py zip'i, denendi: 76 dosya) yolunu öne al; anahtarlı yolu yalnız "Contents: Read-only, tek depo" uyarısıyla geri yaz (anahtar Home Assistant'ta okunabilir; adres değişince eklenti ayrı ve boş sayılır). Docker için `gh auth login` ya da salt okunur deploy anahtarını, Windows için dosyayı elden vermeyi anlat. Açık/gizli kararını belgelerde tek yerde yaz.

**İş listesi:** listede yok (madde 23'teki hazır imaj da paket gizli kalırsa giriş ister).

## Orta önem

### D-02: Gizli depoda otomatik denemeler ücretsiz kotayı hızla yer; paketler 90 gün saklandığı için depolama daha önce dolar

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kota bitince ödeme yöntemi yoksa işler çalışmaz; paket yüklenemezse sürüme paket ekleyen iş de çalışmaz. O zaman sürüm yayımlanır ama indirilecek dosya olmaz.

**Neden:** Her gönderimde 7+1 iş çalışıyor, ikisi Windows. `claude/**` dalında PR açıkken aynı değişiklik `push` ve `pull_request` için iki kez denenir. Yeni gönderimde eskisini iptal eden `concurrency` yok. Her çalışma yaklaşık 20,9 MB "paketler" dosyasını 90 gün saklıyor.

**Nerede:** .github/workflows/surum.yml:5-11 (tetikleyiciler), 118-124 (upload-artifact, `retention-days` yok); .github/workflows/gecici-canli.yml

**Nasıl denendi:** Bu depodaki çalışmaların süreleri ve dosyaları okundu: iş başına 15-185 saniye, çalışma başına 20,9 MB paket, 90 gün saklama. GitHub belgesindeki ücretsiz plan sınırlarına (500 MB depolama) göre depolama yaklaşık 24 paketle dolar. Hesabın planı bilinmiyor.

**Öneri:** `retention-days: 7`; paketleri yalnız main, sürüm ve elle çalıştırmada sakla; `concurrency` + `cancel-in-progress`; `pull_request` ya da `claude/**` tetikleyicisinden birini kaldır; yalnız belge değişince çalıştırma.

**İş listesi:** listede yok (gecici-canli.yml için madde 24).

**Yayındaki 1.14.0:** etkilenmiyor (ilgili dosya o sürümde yok).

### D-03: Docker belgesindeki gibi portu ya da adı değiştiren kişi ilk güncellemede `git pull` hatası alır

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Belge `ports`, `TZ` ve `AILE_BUTCESI_ALLOWED_HOSTS` için `compose.yaml`'ı düzenletiyor, sonra `git pull` dedirtiyor. Git "Your local changes ... would be overwritten by merge ... Aborting" der ve güncelleme olmaz.

**Neden:** `image: aile-butcesi:1.15.0` satırı artık her sürümde aynı dosyada değişiyor. Bu, 1.15.0 ile gelen bir gerileme: önceki satır sürümsüzdü.

**Nerede:** deployment/docker/README.md:25-41; deployment/docker/compose.yaml:10

**Nasıl denendi:** 1.14.0 kopyasında port değiştirilip 1.15.0 çekildi: git "Aborting" dedi, imaj satırı eski kaldı.

**Öneri:** Ayarları depoya girmeyen `.env` (`${PORT:-8765}`, `${ALLOWED_HOSTS:-}`) ya da `compose.override.yaml` ile verdir. `.env` zaten `.gitignore`'da.

**İş listesi:** listede yok (madde 20 ve 23 aynı dosyalara dokunuyor).

**Yayındaki 1.14.0:** etkilenmiyor (kurulu sürümden 1.15.0'a geçerken çıkar).

### D-04: Home Assistant'taki "Yönetici hesabını sıfırla" açıklaması yanlış yolu anlatıyor ve riski söylemiyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Ayarın altında "İlk eklenen üye PIN'iyle girince yeni yönetici kurulumu açılır" yazıyor. Gerçekte üye PIN'iyle girer ama kurulum açılmaz; yönetici olan üye kendi adına dokunup yeni şifre belirler. Aradaki sürede giriş ekranını gören herkes bu adı seçip yönetici olabilir. DOCS "bunu hemen yapın" der, ayar metni demez.

**Neden:** 1.14.0'da yönetici üye rolü oldu, çeviri metni eski kaldı. Metin yalnız 1.13 öncesinden kalan yöneticisiz kurulumda geçerli.

**Nerede:** translations/tr.yaml:4-6, translations/en.yaml:4-6 (doğrusu DOCS.md:239-243)

**Nasıl denendi:** Home Assistant'ın bağlantı biçimi taklit edilerek denendi: ayar açıkken üye PIN'iyle girdi, yönetici kurulumu açılmadı; yönetici üyenin adına dokunan yeni şifre belirleyebildi.

**Öneri:** İki metni DOCS ile eşitle, "hemen yapın, sonra ayarı kapatın" ekle. Daha sağlamı: sıfırlamada eklenti günlüğüne tek kullanımlık kod yazıp yeni şifreyi onunla istemek (görüş).

### D-05: Bilgisayarda kaynak koddan kullanan kişi Windows paketine geçince boş uygulama görür; belgede taşıma adımı yok

**Orta** · Muhtemel · Yeni kodda: **Sürüyor**

**Ne oluyor:** `run-local.ps1` kayıtları proje klasöründeki `local-data`'da, paket `%LOCALAPPDATA%\AileButcesi`'de tutar. Paket ilk açılışta kurulum ekranını gösterir; kişi kayıtlarının silindiğini sanabilir. Eski kopya 8765'te açıksa paket "zaten açık" der ve eski kayıtları gösterir; o kapanınca kayıtlar kaybolmuş gibi olur.

**Neden:** Home Assistant (DOCS.md:214) ve Docker belgesinde "Dışa aktar → Dosyadan geri yükle" adımı var, Windows belgesinde yok.

**Nerede:** deployment/windows/README.md:25-31, BENIOKU.txt:17-24; deployment/windows/baslat.py:29-34; app/src/server/config.py:19

**Nasıl denendi:** Windows belgelerinde taşımaya dair satır yok; iki kurulumun veri klasörü kodda karşılaştırıldı. Windows'ta denenmedi.

**Öneri:** Windows README ve BENIOKU'ya aynı iki adımı ekle; ilk kurulum ekranına "Başka yerde kayıtlarınız varsa" notu koy.

**Yayındaki 1.14.0:** etkilenmiyor (ilgili dosya o sürümde yok).

## Düşük önem

### D-06: Docker servisi durdurma komutunu dinlemiyor; her durdurma 10 saniye bekleyip zorla kapatmayla bitiyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** `docker compose down`, `restart` ve güncelleme fazladan yaklaşık 10 sn sürer; `finally` (sunucuyu kapatma) çalışmaz. SQLite işlemleri korunur, veri kaybı beklenmez.

**Neden:** Python kapta PID 1'dir, SIGTERM işleyicisi yok; çekirdek PID 1'e işleyicisiz sinyali iletmez. Home Assistant imajında s6 başlatıcısı olduğundan geçerli değil.

**Nerede:** deployment/docker/Dockerfile:21, deployment/docker/compose.yaml; app/src/server/server.py:135-154

**Nasıl denendi:** Kaptaki durum Linux'ta benzetildi: durdurma sinyalinden 10 saniye sonra uygulama hâlâ yanıt veriyordu. Gerçek Docker'da denenmedi.

**Öneri:** compose'a `init: true` ya da Dockerfile'a `STOPSIGNAL SIGINT`.

### D-07: `run-local.ps1` Windows PowerShell'de bozuk Türkçe yazar; bazı bilgisayarlarda hiç başlamaz

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** (a) "Aile BÃ¼tÃ§esi" yazar, hata iletisi de bozuk çıkar. (b) Windows istemcisinin varsayılan betik ilkesi (Restricted) `.\run-local.ps1`'i engeller; README söylemez. (c) Python yalnız `py` ile kuruluysa `Get-Command python` Microsoft Store kısayolunu bulur, `py` denenmez ve "Python 3.11 gerekli" der. `DENE.bat` doğru sırayı (önce `py -3`) kullanıyor.

**Neden:** Dosyada BOM yok; PowerShell 5.1 BOM'suz dosyayı ANSI okur. `.github/windows-dene.ps1` ve BENIOKU'da BOM var, burada unutulmuş. Bozulan baytlar tırnağa dönüşmediği için betik çalışır.

**Nerede:** run-local.ps1:6-27; README.md:148

**Nasıl denendi:** Dosya Windows PowerShell'in okuduğu biçimde çözüldü: başlık "Aile BÃ¼tÃ§esi" çıktı. Betik ilkesi ve `py` durumu Windows'ta denenmedi.

**Öneri:** UTF-8 BOM ile kaydet; önce `py -3`; README'ye `powershell -ExecutionPolicy Bypass -File run-local.ps1`. Ya da dosyayı kaldırıp Windows paketine yönlendir.

### D-08: Windows'ta uygulama çöküp yeniden açılınca hatanın günlüğü silinir

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** `gunluk.log` her açılışta baştan yazılır. Kişi yardım istemek için yeniden açtığında kanıt gitmiş olur. Uygulama günlerce açık kalırsa dosyanın üst sınırı da yok.

**Neden:** `open(log_path, "w")`.

**Nerede:** deployment/windows/baslat.py:156

**Nasıl denendi:** Aynı başlatıcı Linux'ta iki kez açıldı: önceki günlük silindi.

**Öneri:** Açılışta eskisini `gunluk-onceki.log` yap.

**Yayındaki 1.14.0:** etkilenmiyor (ilgili dosya o sürümde yok).

### D-09: Docker günlüğü sınırsız büyür ve sağlık denetimi satırlarıyla dolar

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Her 30 sn'de bir "GET /api/session 200" yazılır, günde 2.880 satır. Docker'ın varsayılan json-file günlüğünde yılda yaklaşık 120 MB olur ve gerçek hatalar arada kaybolur.

**Neden:** Bütün başarılı istekler yazılıyor, döndürme ayarı yok.

**Nerede:** deployment/docker/Dockerfile:20, compose.yaml (`logging` yok); app/src/server/web.py:742-744

**Nasıl denendi:** Satır boyu ölçüldü, yıllık boyut hesaplandı.

**Öneri:** compose'a `logging: {options: {max-size: "5m", max-file: "3"}}`; döngü adresinden gelen başarılı `/api/session` isteğini yazma.

### D-10: Docker imajına deneme verisi üreticisi giriyor

**Düşük** · Kesin · Yeni kodda: **Kısmen**

**Ne oluyor:** "Deneme verisi üreticisi kurulu uygulamaya girmez" kuralı Docker'da uygulanmıyor. Zararı yok (ağdan çağrılamaz) ama paketler farklı.

**Neden:** Dışlama listesinde `demo.py` ve `seed_demo_data.py` yok; paket testi yalnız Windows'a bakıyor.

**Nerede:** deployment/docker/Dockerfile.dockerignore:1-4 (karşılaştır: .dockerignore:10-12, windows/paketle.py `LEFT_OUT`)

**Nasıl denendi:** Üç paketin dışlama listeleri karşılaştırıldı; imaj derlenmedi.

**Öneri:** İki satır ekle, `test_platform.py`'ye üç paketin aynı dosyaları taşıdığını denetleyen test yaz.

**İş listesi:** listede yok (madde 18 demo'yu içeri almak isterse birlikte ele alınmalı).

**Yeni kodda:** Deneme verisi artık uygulamanın parçası, imajda olması doğru; yalnız `demo.py` fazlalık.

### D-11: `DENE.bat` ikinci kez açılınca Python hata dökümü gösteriyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Deneme açıkken yeniden tıklanınca pencerede `OSError: Address already in use` dökümü çıkar. Tarayıcıyı açan zamanlayıcı sunucudan önce kurulduğundan 8766'daki başka bir program da açılabilir.

**Neden:** `demo.py` hatayı yakalamıyor; `baslat.py`'de bu durum çözülmüş.

**Nerede:** app/src/server/demo.py:219-239; DENE.bat:22

**Nasıl denendi:** Aynı portta deneme iki kez açıldı; `.bat` dosyası Windows'ta denenmedi.

**Öneri:** `OSError`'ı yakalayıp "Deneme zaten açık" de; tarayıcıyı sunucu yanıt verince aç.

### D-12: Belgelerde kodla uyuşmayan ve "henüz yok" diyen satırlar var

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Mimari ve iş akışı belgeleri 1.0 öncesini anlatan cümlelerle yenilerini yan yana taşıyor; okuyan (kodlama aracı da) yanlış kurala uyabilir. `karar-listesi.md` başında "güncellenmiyor" yazdığı için dışarıda bırakıldı.

| Belge | Yazan | Gerçek |
|---|---|---|
| mimari:53 | en çok 20 bekleyen katılma isteği | 10 (`config.MAX_JOIN_REQUESTS`; denendi: 10 kabul, sonra 429) |
| README:80, mimari:48 | yönetici bütün kayıtları görür **ve değiştirir** | 1.15.0'da girişi olan üyenin hesabını ve kartını değiştiremez (403); CHANGELOG doğru, bu ikisi eski |
| mimari:114 | TEFAS'ta önce YAT, sonra EMK aranır | Tek adres, tür ayrımı yok (`market.price_from_tefas`) |
| mimari:73 | "Uygulanan veri modeli (şema sürümü 13)" | Şema 25 (aynı bölüm sonraki sütunları da içeriyor) |
| mimari:88 | fiyat ve kur "elle girilir" | TCMB, TEFAS, Yahoo ve CoinGecko'dan da alınır (aynı belge 114, 116) |
| mimari:77, 78 | `household` ve `members` alan listesi | `auto_fx`; `role_id`, `has_password`, `sharing`, `kasa_expected_*` eksik |
| mimari:12 | sunucu yalnız 127.0.0.1 dinler, telefondan erişim ileride | Docker ve Windows `--ag` kipinde ağa açık (aynı belge 62) |
| mimari:8, 17-19, 163, 168 | Home Assistant ve Docker kullanılmaz, HA klasörü "şu an kullanılmaz", taşıma ileride | Üçü de hazır ve belgeli |
| mimari:27 | `src/domain/`: finans kuralları | Boş (`.gitkeep`); kurallar `src/server` içinde |
| mimari:122 | yedek "her gün ilk açılışta" | Açık kaldıkça saatte bir de bakılır (README:118 doğru) |
| mimari:123 | dışa aktarma "tüm tabloları" indirir | `join_requests` girmez (bilinçli olabilir; yazılmalı) |
| mimari:149, 166 | ilk aday Twelve Data; API anahtarları gizli ayarda | Anahtarsız dört kaynak seçildi; anahtar yok |
| gereksinimler:5 | HA OS üzerinde kurulmayacak | Eklenti hazır |
| gereksinimler "Yatırım ve raporlar" | her fiyatta çekilme zamanı ve EOD/gecikme durumu saklanır | `asset_prices`: tarih, fiyat, kaynak; bu alanlar yok |
| gereksinimler "Yatırım ve raporlar" | net varlık ve yatırım dağılımı raporu | Yok (yol haritası 15, 16) |
| is-akislari:3 | HA, Docker ve GitHub bu aşamanın parçası değil | Üçü de kullanılıyor |
| is-akislari:8 | kurulumda temel para birimi belirlenir | Sorulmaz, TL sabit |
| yol-haritasi "Durum" | 6 Telefonlardan erişim: sonra | HA, Docker ve Windows `--ag` ile var |
| qa "Sonraki Testler" | MKT-01..04 ve DATA-04 "Uygulama yok" | Hepsi uygulandı |
| is-listesi:48 | depo herkese açık | Gizli |
| translations tr/en | sıfırlama adımı | D-04 |

**Neden:** Yeni bölümler eklenmiş, eskileri kaldırılmamış.

**Nasıl denendi:** Belgelerdeki sayılar ve kurallar kodla ve denemeyle karşılaştırıldı.

**Öneri:** Mimariyi "Şu an / Kurulumlar / Veri modeli" olarak yeniden yaz, tarihsel paragrafları karar listesine taşı; sayıları (`MAX_JOIN_REQUESTS` gibi) belgeyle karşılaştıran küçük bir test ekle.

**İş listesi:** listede yok (madde 17 yalnız kullanım kılavuzu).

### D-13: Depoda lisans yok, geçici dosyalar ve birleşmiş 16 dal duruyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Lisans olmadığı için başkası kodu yasal olarak kullanamaz (gizli kaldıkça önemsiz). Geçici iş her `claude/**` gönderiminde dakika harcar. `gelistirme/*`, `duzeltme/*` ve `surum-1-0` dalları kalmış. HA `paketle.py` hedefsiz çalışınca kökte `git status`'ta görünen bir zip bırakır.

**Nerede:** depo kökü; .github/canli.py; .github/workflows/gecici-canli.yml; .gitignore

**Nasıl denendi:** Depo bilgisi ve dal listesi okundu.

**Öneri:** 24 ve 31'i yap; dalları sil (sahibin kararı); HA zip'ini varsayılan olarak `dist/`'e yaz.

**İş listesi:** planlı madde 24 ve 31; dallar ve zip listede yok.

### D-14: Kurulum programı yeniden çalıştırılıp "açılışta başlasın" kutusu kaldırılınca uygulama açılışta başlamaya devam edebilir

**Düşük** · Muhtemel · Yeni kodda: **Sürüyor**

**Ne oluyor:** İlk kurulumda "acilista" ve "evagi" seçilip güncellemede kaldırılırsa eski kısayol (gerekirse `--ag` ile) kalır; uygulama ev ağına açık biçimde kendiliğinden başlamayı sürdürür. Masaüstü kısayolu için de aynı.

**Neden:** Inno Setup, seçilmeyen görevin önceki kurulumda oluşturduğu simgeyi silmez; `[InstallDelete]` yalnız `app` ve `python` klasörlerini siliyor.

**Nerede:** deployment/windows/kurulum.iss:44-47, 53-58

**Nasıl denendi:** Betik okundu; `windows-dene.ps1` iki kurulumda da aynı görevleri seçtiği için otomatik deneme bunu görmez.

**Öneri:** `[InstallDelete]` içine `{userstartup}` ve `{autodesktop}` kısayollarını ekle; `[Icons]` seçilenleri yeniden kurar. Denemeye görevsiz ikinci kurulum ekle.

**Yayındaki 1.14.0:** etkilenmiyor (ilgili dosya o sürümde yok).

### D-15: Zip açılmadan "Aile Butcesi"ne çift tıklanırsa pencere bir an görünüp kapanır

**Düşük** · Muhtemel · Yeni kodda: **Sürüyor**

**Ne oluyor:** Zip penceresinin içinden tıklanınca Windows yalnız `.cmd`'yi geçici klasöre çıkarır, `python\python.exe` bulunamaz ve pencere okunmadan kapanır. Virüs koruması python.exe'yi karantinaya alırsa da aynı.

**Neden:** `wait_for_key` Python'un içinde; Python başlamazsa `.cmd`'de `pause` yok.

**Nerede:** deployment/windows/Aile Butcesi.cmd:4 (öteki iki .cmd de)

**Nasıl denendi:** Dosyalar okundu.

**Öneri:** Başa `if not exist "python\python.exe"` denetimi ve ASCII ileti + `pause` ("Once zip dosyasini bir klasore cikarin"); BENIOKU ilk adımına aynı cümle.

**Yayındaki 1.14.0:** etkilenmiyor (ilgili dosya o sürümde yok).

### D-16: Proje klasörü Masaüstündeyse aile kayıtları OneDrive ile buluta gidebilir

**Düşük** · Muhtemel · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kaynak koddan çalıştırınca veritabanı ve yedekler proje klasöründedir. Masaüstü OneDrive'a yedekleniyorsa dosyalar buluta yüklenir, eşitleme veritabanını kilitleyebilir. README "buluta bağlanmadan" diyor.

**Neden:** Windows paketi doğru yeri (`%LOCALAPPDATA%`) kullanıyor, kaynak kod kipi kullanmıyor.

**Nerede:** app/src/server/config.py:19 (`local-data` proje içinde); README.md:115-120, 146-151; docs/mimari-ve-veri-modeli.md:5

**Nasıl denendi:** Yol koddan okundu; OneDrive denenmedi.

**Öneri:** README'ye uyarı ve `AILE_BUTCESI_DATA_DIR` örneği. D-05'daki geçiş bunu da çözer.

### D-17: Eylemler ve temel imajlar değişebilir etiketlerle çekiliyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Aynı sürüm farklı günlerde farklı içerikle derlenebilir. Windows'taki Python ise özetle (SHA-256) sabitlenmiş; iyi örnek o.

**Neden:** Yalnız GitHub'ın kendi eylemleri ve bilinen imajlar kullanıldığı için risk düşük.

**Nerede:** .github/workflows/surum.yml (`checkout@v5`, `setup-python@v6`, `upload-artifact@v6`, `download-artifact@v7`); deployment/docker/Dockerfile:2; Dockerfile:3

**Öneri:** `contents: write` yetkili işteki eylemi commit özetine sabitle; güncellemeyi Dependabot'a bırak.
