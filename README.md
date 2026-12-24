# Aile Bütçesi 1.14

Aile bütçesini kendi cihazınızda, bankaya ve buluta bağlanmadan tutan uygulama: bilgisayarda, ev sunucusunda (Docker) ya da Home Assistant'ta çalışır. Kayıtlar uygulamanın çalıştığı cihazdaki SQLite dosyasında durur. Tüm işlemler elle girilir; internet yalnız döviz kuru ve fiyat almak için kullanılır.

## Çalıştırma

Python 3.11 ya da üstü kuruluysa proje kökünde PowerShell ile `.\run-local.ps1` çalıştırın (ya da `python app/src/server/server.py`) ve tarayıcıda `http://127.0.0.1:8765` adresini açın. Port varsayılan olarak 8765'tir; `AILE_BUTCESI_PORT` ortam değişkeniyle değiştirilir. Boş veritabanında ilk açılışta yönetici adını ve şifresini yazar, ardından 4 adımlı kurulum gelir: aile adı, üyeler ve aylık gelirleri, hesaplar ve kartlar, bütçe oranları.

## Home Assistant'ta çalıştırma

Uygulama Home Assistant OS (Raspberry Pi 5 dahil) üzerinde eklenti olarak da çalışır ve yan menüden açılır. Depo adresini Home Assistant'a ekleyerek ya da dosya kopyalayarak kurulur: [deployment/home-assistant-addon](deployment/home-assistant-addon/README.md).

## Docker ile servis olarak çalıştırma

Ev sunucusunda ya da NAS'ta, makine açıldığında kendiliğinden başlayan bir servis olarak çalışır ve ev ağındaki cihazlardan açılır:

```bash
cd deployment/docker
docker compose up -d --build
```

Ayarlar, güncelleme ve yedek: [deployment/docker](deployment/docker/README.md).

## Kullanıcılar, roller ve paylaşım

Herkes aile üyesidir ve kendi adıyla girer. **Yönetici** ayrı bir hesap değil, bir üyeye verilen roldür; iki kişide birden olabilir (örneğin eşler).

- **İlk yönetici:** uygulamayı ilk açan kişi adını ve 6-64 karakterli şifresini yazar; o adla aile üyesi olur ve yönetici rolünü alır.
- **İkinci yönetici:** yönetici, "Aile ve Hesaplar" sayfasında üyeyi düzenleyip "Yönetici" rolünü seçer ve o kişiye bir şifre belirler. Rolü yalnız yöneticiler verip alabilir; en az bir yönetici kalır.
- **Yöneticinin yetkisi:** paylaşım seçiminden bağımsız bütün kayıtları görür ve değiştirir; rolleri belirler, katılma isteklerini onaylar, üye PIN'lerini sıfırlar, yedek alır, dışa aktarır ve geri yükler. İki yönetici birbirinin kayıtlarını da görür.
- **Diğer üyeler:** 4-8 rakamlı PIN ile girer. PIN'i olmayan üye ilk girişte belirler. Yeni biri giriş ekranındaki "Katılma isteği" ile ad ve PIN yazar; yönetici rolünü seçip onaylayınca girer. Banka ya da kart PIN'inizi kullanmayın.

1.13 ve öncesinden güncelleyenlerde aile üyesi olmayan eski yönetici hesabı çalışmaya devam eder. O hesapla girip kendinize "Yönetici" rolünü verin, sonra "Aile ve Hesaplar > Ayrı yönetici hesabı" bölümünden eskisini kaldırın.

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
- **Sınırlı üye:** yalnız kendi kayıtlarını görür (örneğin çocuk). Aileye ait sayfalar menüsünde yoktur.

Yönetici yeni rol açabilir, adını ve izinlerini değiştirebilir, kullanılmayanı siler ("Yönetici" ve "Üye" silinmez).

Ayarları yönetemeyen üye yalnız kendi adına kayıt girer ve kendi adına yazılmış kayıtlarını değiştirir. Ortak hesaptan ve kasadan kendi adına harcama yazabilir, düzeltebilir ve silebilir (kasayı görmese de), ama oradan para aktaramaz ve birikim hesaplarından harcama yazamaz.

### Paylaşım

Her üye ayrıca tek bir seçim yapar: **paylaşıyorum** ya da **paylaşmıyorum**. Paylaşmayanın harcama satırları, hesapları, kartları, birikim, yatırım ve hedefleri diğer üyelere görünmez; bütçeyi görenler yalnız ay içinde kategori başına ne kadar harcadığını görür. Aile harcamaları, gelirler ve aile kasası paylaşımdan etkilenmez; onları rol belirler.

Yönetici şifresi unutulursa sunucunun çalıştığı bilgisayarda `python app/src/server/server.py --yonetici-sifirla` çalıştırın: kayıtlar silinmez; yönetici üyeler giriş ekranında adlarına dokunup yeni şifre belirler (bunu hemen yapın). Üye PIN'i için `python app/src/server/server.py --pin-sifirla "Ad"`.

Bu gizlilik uygulama içindir: bilgisayardaki veritabanı, yedek ve dışa aktarılan dosyaları açabilen kişi her şeyi okuyabilir.

## Kayıtlar

Kayıtlar `local-data/aile-butcesi.sqlite3` dosyasındadır. Uygulama açılışta, açık kaldığı sürece her gün ve şema güncellemesinden önce `local-data/yedekler/` klasörüne yedek alır (en yeni 30 otomatik yedek tutulur). "Aile ve Hesaplar > Veri ve yedek" bölümünden elle yedek alınır, JSON olarak dışa aktarılır ve geri yüklenir. Bu klasörü ara sıra başka bir diske ya da buluta kopyalayın.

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

## Neler var

- **Genel Bakış:** ayın bütçesi, kalan tutar, harcama akışı grafiği (bu ay, geçen ay, bütçe), kim nereye harcadı tablosu, kategori çubukları, hesap bakiyeleri, vadesi gelen tekrar eden işlemler ve kart ödemeleri, gelir düşüşü senaryosunun özeti.
- **İşlemler:** açıklama, hesap ya da kart, kişi, kategori, tür, tarih ve tutara göre arama ve filtre; gelir, gider, hesap transferi ve iade; bir ödemeyi birden çok kategoriye bölme; aylık, haftalık ya da yıllık tekrar (hiçbir zaman kendiliğinden kaydedilmez, onay bekler).
- **Kartlar:** kart başına hesap kesim dönemine göre harcama, son ekstrenin ödenme durumu, limit ve kullanılabilir tutar, altı dönemlik grafik, kategori ve kişi kırılımı, süren taksitler.
- **Taksitli alışveriş:** toplam tutar ve taksit sayısı girilir; her ayın taksiti o ayın harcamasıdır, kalan taksitler kart limitinden düşer.
- **Aile Kasası:** kasa sayılan hesapların bakiyesi, kimin ne kadar yatırdığı (isteğe bağlı beklenen tutarla), kasadan nereye gittiği ve son altı ayın dökümü. Sağlık, yatırım ve hedef birikimlerinin güncel tutarı, plana göre bu ay ayrılan ve "Kalanı dağıt" ile bu hesaplara aktarma.
- **Hedefler:** aile ve kişisel birikim hedefleri; tutar, hedef tarihi ve ayda ayrılması gereken. İlerleme elle girilen birikimlerden ya da bağlanan hesabın bakiyesinden okunur ve her hedefte hangisi olduğu yazar. Bütçedeki "Özel Hedefler" payı hedeflerin bu ay istediği tutarla karşılaştırılır.
- **Benim Sayfam:** giriş yapanın geliri, kişisel harcaması, aileye katkısı, hesapları ve yatırımları, kartları, hedefleri, paylaşım tercihi ve PIN'i. Diğer üyeler yalnız paylaştıkları kadar görünür. Aile harcaması kişisel harcamaya ikinci kez yazılmaz.
- **Yıllık Plan:** yıl seçip gelirin kategorilere yüzdelerle dağıtılması (oranlar yıla özel, önceki yıllar değişmez); beklenen ve gerçekleşen gelir; yıl kapanışı (kalan tutar sonraki yılın yatırım payına eklenir, kapalı yıl kilitlenir).
- **Yatırımlar:** varlık ilk alımıyla birlikte eklenir; alım, bağlı hesabın (yatırım birikimi) bakiyesinden düşer; sonraki alım, satım, temettü ve masraf; Merkez Bankası'ndan günlük döviz kuru; fon fiyatı TEFAS'tan, hisse ve ETF Yahoo Finance'ten, kripto CoinGecko'dan; ortalama maliyet ve kâr/zarar.
- **Aile ve Hesaplar:** katılma istekleri, üyeler, roller ve gelir geçmişi, hesaplar, kartlar (kesim günü, ödeme günü, limit, borç), aile ayarları, yedek ve geri yükleme.
- **Raporlar:** yıllık gelir-gider, aylık grafik, kategori bazında plan ve önceki yılla karşılaştırma, üyeler, en büyük harcamalar, CSV indirme.
- **Senaryolar:** ailenin ya da tek bir üyenin geliri düşerse hangi kategorilerin korunacağı, kısılacağı ya da duracağı; birikimin kaç ay yeteceği. Devreye alınan senaryoda bu ayın harcaması sınırla karşılaştırılır.

Tutarlar Türkçe biçimde girilir (`1.234,56`). Kredi kartı ekstre ödemesi ve hesaplar arası aktarım "Hesap transferi" ile girilir; gider olarak iki kez sayılmaz.

## Güvenlik

Bilgisayarda sunucu yalnız `127.0.0.1` üzerinde dinler (Home Assistant eklentisinde yalnız Home Assistant'ın ara sunucusunu kabul eder; Docker servisinde ev ağına açılır ve giriş yapmadan veri vermez), başka bir siteden gelen yazma isteklerini reddeder ve tutar ya da açıklama loglamaz. Gerçek finansal veri kaynak koduna ve test verisine eklenmez; `local-data/` ve `*.sqlite3` depoya alınmaz.

## Test

Proje kökünde `python -m unittest discover -s app/tests`. Tarayıcı testlerinin sonuçları [QA test senaryoları](docs/qa-test-senaryolari.md) belgesindedir. Değişiklik geçmişi [CHANGELOG.md](CHANGELOG.md) dosyasındadır.

## Arayüz bileşenleri

Arayüz [Tabler](https://github.com/tabler/tabler) (MIT) üzerine kuruludur; simgeler [Tabler Icons](https://github.com/tabler/tabler-icons) (MIT), yazı tipi [Source Sans 3](https://github.com/adobe-fonts/source-sans) (OFL). Dosyalar `app/src/web/` içinde durur, internet gerekmez; lisans metinleri `app/src/web/vendor/` klasöründedir.

## Klasör yapısı

```text
Aile Bütçesi/
├── README.md
├── CHANGELOG.md
├── repository.yaml, config.yaml, Dockerfile, DOCS.md, translations/, icon.png
│                                 # Home Assistant eklentisi (depo kökünde olmak zorunda)
├── run-local.ps1                 # Windows'ta başlatma betiği
├── docs/                         # gereksinimler, mimari, iş akışları, kararlar, QA sonuçları
├── app/
│   ├── src/server/               # server.py (giriş noktası), web.py (HTTP), access.py (giriş ve görünürlük),
│   │                             # db, ledger, records, plan, investments, market ... (konu modülleri), demo.py
│   ├── src/web/                  # index.html, js/ (sayfa sayfa), session.js, styles.css, icons.js, vendor/
│   ├── migrations/               # 001-025 şema dosyaları
│   └── tests/                    # birim ve API testleri
├── local-data/                   # Yerel veritabanı ve yedekler; depoya alınmaz
├── sample-data/                  # Yalnız sentetik test verisi
└── deployment/
    ├── home-assistant-addon/     # Home Assistant kurulum belgesi ve paketleme betiği
    └── docker/                   # Dockerfile, compose.yaml ve kurulum belgesi
```

## Belgeler

- [Yol haritası (onay bekliyor)](docs/yol-haritasi.md)
- [Gereksinimler](docs/gereksinimler.md)
- [Mimari ve veri modeli](docs/mimari-ve-veri-modeli.md)
- [İş akışları](docs/is-akislari.md)
- [Karar listesi](docs/karar-listesi.md)
- [QA test senaryolari ve sonuclari](docs/qa-test-senaryolari.md)
- [Değişiklik geçmişi](CHANGELOG.md)

## Sonraki aşamalar

1. Home Assistant eklentisini gerçek Raspberry Pi üzerinde denemek.
