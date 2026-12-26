# Aile Bütçesi 2.1

Aile bütçesini kendi cihazınızda, bankaya ve buluta bağlanmadan tutan uygulama. Home Assistant eklentisi, Linux'ta
Docker servisi ya da Windows programı olarak çalışır; telefondan ve bilgisayardan tarayıcıyla açılır. Arayüz
Arayüzü Türkçe ve İngilizcedir; para birimi Türk lirası, ABD doları, euro ya da sterlin olabilir.
Tüm işlemler elle girilir; internet yalnız döviz kuru ve fiyat almak için kullanılır.

## Kurulum

### Home Assistant

Home Assistant OS üzerinde, 64 bit ARM ya da x86-64 cihazda çalışır (Raspberry Pi, Home Assistant Green ve Yellow,
mini bilgisayar, sanal makine).

1. **Ayarlar → Apps (Eklentiler) → App store** sayfasında sağ üst menüden **Repositories** deyin.
2. Şu adresi ekleyin:

   ```
   https://github.com/trkenankement/aile-butcesi
   ```

3. Listeden **Aile Bütçesi → Install → Start**. İlk kurulumda imaj cihazınızda derlenir, birkaç dakika sürebilir.

Uygulama yan menüden açılır, kayıtlar cihazda kalır ve Home Assistant yedeklerine girer. İlk açan kişi yönetici olur.
Ayrıntılar ve dosya kopyalayarak kurulum: [Home Assistant kurulum belgesi](https://github.com/trkenankement/aile-butcesi/blob/main/deployment/home-assistant-addon/README.md).

### Linux (Docker)

Home Assistant kullanmayan bir Linux sunucusunda ya da NAS'ta, makine açılınca kendiliğinden başlayan servis olarak:

```bash
git clone https://github.com/trkenankement/aile-butcesi.git
```

```bash
cd aile-butcesi/deployment/docker
```

```bash
docker compose up -d --build
```

Ev ağındaki cihazlardan `http://SUNUCUNUN-IP-ADRESI:8765` adresiyle açılır. HTTPS ile kurulum, hazır imaj, ayarlar, güncelleme ve yedek:
[Docker belgesi](https://github.com/trkenankement/aile-butcesi/blob/main/deployment/docker/README.md).

### Windows

Windows 10 ya da 11 (64 bit). Python ya da başka bir program kurmak gerekmez.

1. [Sürümler sayfasından](https://github.com/trkenankement/aile-butcesi/releases) `aile-butcesi-…-windows-kurulum.exe` dosyasını indirip çalıştırın.
   Kurmadan kullanmak isterseniz `…-windows.zip` dosyasını bir klasöre açıp **Aile Butcesi** dosyasına çift tıklayın.
2. Windows "bilgisayarınızı korudu" derse **Ek bilgi → Yine de çalıştır** deyin (paket dijital olarak imzalı değil).
3. Uygulama bir pencere açar ve tarayıcıda görünür. Pencereyi kapatmak uygulamayı kapatır.

Telefondan erişim, kayıtların yeri ve güncelleme: [Windows belgesi](https://github.com/trkenankement/aile-butcesi/blob/main/deployment/windows/README.md).

## Neler var

- **Genel Bakış:** ayın bütçesi, kalan tutar, harcama akışı grafiği (bu ay, geçen ay, bütçe), kim nereye harcadı tablosu, kategori çubukları, hesap bakiyeleri, vadesi gelen tekrar eden işlemler ve kart ödemeleri, gelir düşüşü senaryosunun özeti.
- **İşlemler:** açıklama, hesap ya da kart, kişi, kategori, tür, tarih ve tutara göre arama ve filtre; gelir, gider, hesap transferi ve iade; silineni geri alma; bir ödemeyi birden çok kategoriye bölme; aylık, haftalık ya da yıllık tekrar (hiçbir zaman kendiliğinden kaydedilmez, onay bekler).
- **Kartlar:** kart başına hesap kesim dönemine göre harcama, son ekstrenin ödenme durumu, limit ve kullanılabilir tutar, altı dönemlik grafik, kategori ve kişi kırılımı, süren taksitler.
- **Taksitli alışveriş:** toplam tutar ve taksit sayısı girilir; her ayın taksiti o ayın harcamasıdır, kalan taksitler kart limitinden düşer.
- **Aile Kasası:** kasa sayılan hesapların bakiyesi, kimin ne kadar yatırdığı (isteğe bağlı beklenen tutarla), kasadan nereye gittiği ve son altı ayın dökümü. Sağlık, yatırım ve hedef birikimlerinin güncel tutarı, plana göre bu ay ayrılan ve "Kalanı dağıt" ile bu hesaplara aktarma.
- **Hedefler:** aile ve kişisel birikim hedefleri; tutar, hedef tarihi ve ayda ayrılması gereken; ulaşılan hedef "Tamamlandı" ile kapatılır. İlerleme elle girilen birikimlerden ya da bağlanan hesabın bakiyesinden (yatırım hesabında varlıkların değeriyle birlikte) okunur ve her hedefte hangisi olduğu yazar. Kişinin "Özel Hedefler" payı, harcadığı ve kişisel hedeflerinin bu ay istediği tutar birlikte gösterilir.
- **Benim Sayfam:** giriş yapanın geliri, kişisel harcaması, kişisel kategorilerdeki harcama sınırı ve kalanı, aileye katkısı, hesapları ve yatırımları, kartları, hedefleri, paylaşım tercihi ve PIN'i. Diğer üyeler yalnız paylaştıkları kadar görünür. Aile harcaması kişisel harcamaya ikinci kez yazılmaz.
- **Yıllık Plan:** "Yıl ekle" ile yılın oranlarını ve kategorilerini birlikte girme (oranlar yalnız o yılındır), kategori ve grup düzenleme, kişi başına düşen pay; beklenen ve gerçekleşen gelir; yıl kapanışı (harcanmayan para sorularak o yılın yatırımına aktarılır, sonraki yıla tutar geçmez, kapalı yıl kilitlenir).
- **Yatırımlar:** varlık ilk alımıyla birlikte eklenir; alım, bağlı hesabın (yatırım birikimi) bakiyesinden düşer; sonraki alım, satım, temettü ve masraf; Merkez Bankası'ndan günlük döviz kuru; fon fiyatı TEFAS'tan, hisse ve ETF Yahoo Finance'ten, kripto CoinGecko'dan, altın elle; ortalama maliyet ve kâr/zarar.
- **Aile ve Hesaplar:** katılma istekleri, üyeler, roller ve gelir geçmişi, hesaplar, kartlar (kesim günü, ödeme günü, limit, borç), aile ayarları.
- **Ayarlar** (yalnız yönetici): menüde görünen sayfalar, oturum süresi, günlük kur ve fiyat alma, demo verisi, yedek ve geri yükleme.
- **Raporlar:** yıllık gelir-gider, aylık grafik, kategori bazında plan ve önceki yılla karşılaştırma, üyeler, en büyük harcamalar, CSV indirme.
- **Senaryolar:** ailenin ya da tek bir üyenin geliri düşerse hangi kategorilerin korunacağı, kısılacağı ya da duracağı; birikimin kaç ay yeteceği. Devreye alınan senaryoda bu ayın harcaması sınırla karşılaştırılır.

Tutarlar arayüzün diline göre girilir (Türkçede `1.234,56`, İngilizcede `1,234.56`). Kredi kartı ekstre ödemesi ve hesaplar arası aktarım "Hesap transferi" ile girilir; gider olarak iki kez sayılmaz.

## Kullanıcılar, roller ve paylaşım

Herkes aile üyesidir ve kendi adıyla girer. **Yönetici** ayrı bir hesap değil, bir üyeye verilen roldür; iki kişide birden olabilir (örneğin eşler).

- **İlk yönetici:** uygulamayı ilk açan kişi adını ve 6-64 karakterli şifresini yazar; o adla aile üyesi olur ve yönetici rolünü alır.
- **İkinci yönetici:** yönetici, "Aile ve Hesaplar" sayfasında üyeyi düzenleyip "Yönetici" rolünü seçer ve o kişiye bir şifre belirler. Rolü yalnız yöneticiler verip alabilir; en az bir yönetici kalır.
- **Yöneticinin yetkisi:** paylaşım seçiminden bağımsız bütün kayıtları görür; kendi girişi olan üyenin hesap ve kart tanımını değiştirmez; rolleri belirler, katılma isteklerini onaylar, üye PIN'lerini sıfırlar, yedek alır, dışa aktarır ve geri yükler. İki yönetici birbirinin kayıtlarını da görür.
- **Diğer üyeler:** 4-8 rakamlı PIN ile girer. PIN'i olmayan üye ilk girişte, yöneticinin Aile ve Hesaplar sayfasındaki "Giriş kodu ver" düğmesiyle verdiği 6 haneli kodu yazıp (ya da karekodu telefonuyla okutup) PIN'ini belirler. Yeni biri giriş ekranındaki "Katılma isteği" ile ad ve PIN yazar; yönetici rolünü seçip onaylayınca girer. Banka ya da kart PIN'inizi kullanmayın.

1.13 ve öncesinden güncelleyenlerde aile üyesi olmayan eski yönetici hesabı çalışmaya devam eder. O hesapla girip kendinize "Yönetici" rolünü verin, sonra "Ayarlar > Ayrı yönetici hesabı" bölümünden eskisini kaldırın.

### Roller

Kimin neyi göreceğini yönetici "Aile ve Hesaplar > Roller" bölümünden belirler. Herkes kendi kayıtlarını her zaman görür. Rol şu izinleri ayrı ayrı açar:

| İzin | Açtığı |
|---|---|
| Aile bütçesi ve gelirler | Genel Bakış, Yıllık Plan, Raporlar, Senaryolar, aile harcamaları, gelirler ve üyelerin paylaştığı kayıtlar |
| Aile kasası ve ortak hesaplar | Aile Kasası sayfası, ortak hesap bakiyeleri, birikim kutuları, aile hedefleri |
| Aile yatırımları | Ailenin yatırımları ve üyelerin paylaştığı yatırımlar |
| Aile ayarlarını ve ortak parayı yönetme | Kategoriler, bütçe oranları, ortak hesaplar, senaryolar, döviz kuru, yıl kapanışı, ortak paradan aktarma, başkasının adına kayıt. Diğer üç izni de gerektirir |

Hazır gelen roller:

- **Yönetici:** her şeyi görür ve yönetir (yukarıda). Adı ve izinleri değiştirilemez.
- **Tam yetkili:** dört izin de açık; başkalarının paylaşmadığı kayıtları görmez.
- **Üye:** her şeyi görür, ayarları ve ortak parayı yönetemez. Yöneticinin eklediği üye bu rolle başlar; katılma isteği onaylanırken de bu rol seçili gelir.
- **Sınırlı üye:** yalnız kendi kayıtlarını ve harcama sınırını görür (örneğin çocuk); gelir, maaş, oran ve aile kategorilerini görmez. Yönetici isterse sınırını sabit bir tutar olarak yazar. Aileye ait sayfalar menüsünde yoktur.

Yönetici yeni rol açabilir, adını ve izinlerini değiştirebilir, kullanılmayanı siler ("Yönetici" ve "Üye" silinmez).

Ayarları yönetemeyen üye yalnız kendi adına kayıt girer ve kendi adına yazılmış kayıtlarını değiştirir. Ortak hesaptan ve kasadan kendi adına harcama yazabilir, düzeltebilir ve silebilir (kasayı görmese de), ama oradan para aktaramaz ve birikim hesaplarından harcama yazamaz.

### Paylaşım

Her üye ayrıca tek bir seçim yapar: **paylaşıyorum** ya da **paylaşmıyorum**. Paylaşmayanın harcama satırları, hesapları, kartları, birikim, yatırım ve hedefleri diğer üyelere görünmez; bütçeyi görenler yalnız ay içinde kategori başına ne kadar harcadığını görür. Aile harcamaları, gelirler ve aile kasası paylaşımdan etkilenmez; onları rol belirler.

Yönetici şifresi unutulursa: Windows paketinde **Yönetici şifresini sıfırla**, Docker ve Home Assistant'ta kendi belgelerindeki adım, kaynak koddan çalıştırırken `python app/src/server/server.py --yonetici-sifirla`. Kayıtlar silinmez; ekrana (Home Assistant'ta eklenti günlüğüne) 6 haneli bir kod yazılır, yönetici giriş ekranında adına dokunup bu kodla yeni şifre belirler. Üye PIN'i için `python app/src/server/server.py --pin-sifirla "Ad"`.

Bu gizlilik uygulama içindir: şifreleme kapalıyken bilgisayardaki veritabanını ve yedekleri açabilen kişi her şeyi okuyabilir.

### Şifreleme (isteğe bağlı)

**Ayarlar > Şifreleme** kayıt dosyasını ve yedekleri AES-256 ile şifreler; kurulumda kapalıdır. Çalışma biçimi Bitwarden'daki gibidir: veriyi rastgele bir anahtar şifreler, o anahtarı da yönetici şifreleri ve bir kez gösterilen **kurtarma anahtarı** korur.

- Uygulama yeniden başlayınca kayıtlar kilitlidir; bir yönetici şifresini yazınca herkese açılır. İstenirse "kendiliğinden açılsın" seçilir; o zaman anahtar cihazda durur ve cihazı ele geçiren kişi kayıtları okuyabilir.
- **Bütün yönetici şifreleri ve kurtarma anahtarı kaybolursa kayıtları ve yedekleri kimse açamaz.** Kurtarma anahtarını cihazın dışında saklayın.
- Yönetici şifresi unutulursa uygulamayı yeniden başlatın, kilit ekranında kurtarma anahtarını yazıp "Yönetici şifresini unuttum" kutusunu işaretleyin.
- Şifreli yedek (`.aile-yedek`) tek dosyadır; başka kurulumda da alındığı günkü yönetici şifresi ya da kurtarma anahtarıyla geri yüklenir.
- Dışa aktarılan JSON ve CSV dosyaları şifrelenmez. Şifrelemeden önce başka yere kopyaladığınız yedekler ve Home Assistant'ın eski yedekleri de şifresiz kalır.
- Kaynak koddan çalıştırırken önce `python -m pip install --only-binary=:all: --require-hashes -r app/requirements.txt` gerekir; hazır paketlerde kitaplıklar vardır.

## Kayıtlar

Kayıt dosyası açılamazsa uygulama yedekleri gösteren bir kurtarma sayfası açar. Ağa açık kurulumda (Docker, ağ kipi) bir yedeğe dönmek için sunucu günlüğüne yazılan kurtarma kodu da istenir.

Home Assistant ve Docker'da kayıtlar uygulamanın `/data` diskindeki SQLite dosyasındadır; Windows paketinde
`%LOCALAPPDATA%\AileButcesi` klasöründe; kaynak koddan çalıştırınca `local-data/aile-butcesi.sqlite3` dosyasında. Uygulama açılışta, açık kaldığı sürece her gün ve şema
güncellemesinden önce yedek alır (en yeni 30 otomatik yedek tutulur). "Ayarlar > Veri ve yedek" bölümünden
elle yedek alınır, JSON olarak dışa aktarılır ve geri yüklenir. Yedeği ara sıra başka bir yere de kopyalayın.

## Güvenlik

Bilgisayarda (Windows paketinde de) sunucu yalnız `127.0.0.1` üzerinde dinler; Windows'ta "telefondan da aç" seçilirse ev ağına açılır ve giriş yapmadan veri vermez (Home Assistant eklentisinde yalnız Home Assistant'ın ara sunucusunu kabul eder; Docker servisinde ev ağına açılır ve giriş yapmadan veri vermez), başka bir siteden gelen yazma isteklerini reddeder ve tutar ya da açıklama loglamaz. Gerçek finansal veri kaynak koduna ve test verisine eklenmez; `local-data/` ve `*.sqlite3` depoya alınmaz.

## Deneme: uydurma bir aileyle

Gerçek kayıtlarınıza dokunmadan denemek için proje kökünde:

```bash
python app/src/server/demo.py
```

`http://127.0.0.1:8766` adresinde üç yıllık kaydı olan örnek bir aile açılır: iki çalışan ve bir çocuk, maaş ve ortak hesaplar, iki kredi kartı, taksitli alışverişler, tatil ve sigorta gibi mevsimlik harcamalar, kapatılmış iki yıl, birikim hedefleri, tekrar eden ödemeler, yatırımlar, senaryolar ve bekleyen bir katılma isteği. Tarihler bugüne göre üretilir; adlar, tutarlar ve fiyatlar uydurmadır.

| Kullanıcı | Giriş | Rol |
|---|---|---|
| Elif | şifre `aile1234` | Yönetici |
| Mert | şifre `aile1234` | Yönetici |
| Deniz | PIN `3333` | Sınırlı üye |

Kayıtlar `local-data/deneme/` klasöründe durur. Baştan kurmak, ya da eski bir deneme klasörünü yeni örnek aileyle değiştirmek için sunucuyu durdurup `--yenile` ekleyin (denemede girdikleriniz silinir).

Windows'ta komut yazmadan denemek için proje klasöründeki `DENE.bat` dosyasına çift tıklayın; tarayıcı kendiliğinden açılır.

## Bilgisayarda çalıştırma ve test

Python 3.11 ya da üstü kuruluysa proje kökünde `python app/src/server/server.py` (Windows'ta `powershell -ExecutionPolicy Bypass -File run-local.ps1`)
çalıştırın ve `http://127.0.0.1:8765` adresini açın. Port `AILE_BUTCESI_PORT` ortam değişkeniyle değiştirilir. Boş
veritabanında ilk açılışta yönetici adını ve şifresini yazar, ardından 4 adımlı kurulum gelir: aile adı, üyeler ve
aylık gelirleri, hesaplar ve kartlar, bütçe oranları.

Testler: `python -m unittest discover -s app/tests`. Her değişiklikte GitHub Actions bu testleri Linux ve Windows'ta
çalıştırır, Windows kurulum programını kurup dener, Docker ve Home Assistant (64 bit ARM ve x86-64) imajlarını derleyip
açar ([iş akışı](https://github.com/trkenankement/aile-butcesi/actions)). Elle yapılan test sonuçları [QA test senaryoları](https://github.com/trkenankement/aile-butcesi/blob/main/docs/qa-test-senaryolari.md)
belgesinde, değişiklikler [CHANGELOG](https://github.com/trkenankement/aile-butcesi/blob/main/CHANGELOG.md) dosyasındadır.

## Arayüz bileşenleri

Arayüz [Tabler](https://github.com/tabler/tabler) (MIT) üzerine kuruludur; simgeler [Tabler Icons](https://github.com/tabler/tabler-icons) (MIT), yazı tipi [Source Sans 3](https://github.com/adobe-fonts/source-sans) (OFL). Dosyalar `app/src/web/` içinde durur, internet gerekmez; lisans metinleri `app/src/web/vendor/` klasöründedir.

## Lisans

[MIT](https://github.com/trkenankement/aile-butcesi/blob/main/LICENSE): kodu serbestçe kullanabilir, değiştirebilir ve dağıtabilirsiniz; garanti verilmez. Paketlere giren diğer yazılımlar kendi lisanslarıyla gelir: Tabler ve Tabler Icons (MIT), Source Sans 3 (OFL), Windows paketindeki Python (PSF); şifreleme kitaplıklarının bildirimleri `app/src/UCUNCU-TARAF.txt` dosyasındadır.

## Klasör yapısı

```text
Aile Bütçesi/
├── README.md
├── CHANGELOG.md
├── repository.yaml, config.yaml, Dockerfile, DOCS.md, translations/, icon.png
│                                 # Home Assistant eklentisi (depo kökünde olmak zorunda)
├── run-local.ps1                 # kaynak koddan Windows'ta başlatma betiği
├── .github/workflows/            # her değişiklikte çalışan testler ve paketler
├── docs/                         # gereksinimler, mimari, iş akışları, kararlar, QA sonuçları
├── app/
│   ├── src/server/               # server.py (giriş noktası), web.py (HTTP), access.py (giriş ve görünürlük),
│   │                             # db, ledger, records, plan, investments, market ... (konu modülleri), demo.py
│   ├── src/web/                  # index.html, js/ (sayfa sayfa), session.js, i18n.js ve en.js (İngilizce), styles.css, icons.js, vendor/
│   ├── migrations/               # 001-038 şema dosyaları
│   └── tests/                    # birim, API ve paket testleri; smoke.py çalışan kurulumu dener
├── local-data/                   # Yerel veritabanı ve yedekler; depoya alınmaz
├── sample-data/                  # Yalnız sentetik test verisi
└── deployment/
    ├── home-assistant-addon/     # Home Assistant kurulum belgesi ve paketleme betiği
    ├── docker/                   # Dockerfile, compose.yaml ve kurulum belgesi
    └── windows/                  # başlatıcı, paketleme betiği ve kurulum programı tanımı
```

## Belgeler

- [Kullanım kılavuzu](https://github.com/trkenankement/aile-butcesi/blob/main/docs/kullanim-kilavuzu.md)
- [Yol haritası](https://github.com/trkenankement/aile-butcesi/blob/main/docs/yol-haritasi.md)
- [Gereksinimler](https://github.com/trkenankement/aile-butcesi/blob/main/docs/gereksinimler.md)
- [Mimari ve veri modeli](https://github.com/trkenankement/aile-butcesi/blob/main/docs/mimari-ve-veri-modeli.md)
- [İş akışları](https://github.com/trkenankement/aile-butcesi/blob/main/docs/is-akislari.md)
- [Karar listesi](https://github.com/trkenankement/aile-butcesi/blob/main/docs/karar-listesi.md)
- [QA test senaryoları ve sonuçları](https://github.com/trkenankement/aile-butcesi/blob/main/docs/qa-test-senaryolari.md)

## Sonraki aşamalar

Eksikler ve yapılacaklar [yol haritasındadır](https://github.com/trkenankement/aile-butcesi/blob/main/docs/yol-haritasi.md).

Kaynak koddan çalıştırınca kayıtlar proje klasöründeki `local-data` içindedir. Proje Masaüstü ya da Belgeler'deyse ve OneDrive bu klasörleri eşitliyorsa kayıtlar buluta da gider; projeyi başka bir klasöre koyun ya da `AILE_BUTCESI_DATA_DIR` ortam değişkeniyle kayıtlara başka bir yer gösterin.
