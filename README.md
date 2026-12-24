# Aile Bütçesi 1.13

Aile bütçesini bilgisayarda, internete ve bankaya bağlanmadan tutan yerel uygulama. Arayüz tarayıcıda `http://127.0.0.1:8765` adresinde açılır; kayıtlar bu bilgisayardaki SQLite dosyasında durur. Tüm işlemler elle girilir.

## Çalıştırma

Python 3.11 ya da üstü kuruluysa proje kökünde PowerShell ile `.\run-local.ps1` çalıştırın (ya da `python app/src/server/server.py`) ve tarayıcıda `http://127.0.0.1:8765` adresini açın. Port varsayılan olarak 8765'tir; `AILE_BUTCESI_PORT` ortam değişkeniyle değiştirilir. Boş veritabanında ilk açılışta önce yönetici hesabı kurulur, ardından 4 adımlı kurulum gelir: aile adı, üyeler ve aylık gelirleri, hesaplar ve kartlar, bütçe oranları.

## Home Assistant'ta çalıştırma

Uygulama Home Assistant OS (Raspberry Pi 5 dahil) üzerinde eklenti olarak da çalışır ve yan menüden açılır. Kurulum: [deployment/home-assistant-addon](deployment/home-assistant-addon/README.md).

## Kullanıcılar, roller ve paylaşım

İki tür hesap vardır:

- **Yönetici:** kurulumu yapan kişinin ayrı hesabıdır, aile üyesi değildir ve 6-64 karakterli şifreyle girer. Rol ve paylaşım seçiminden bağımsız bütün kayıtları görür ve değiştirir; rolleri belirler, katılma isteklerini onaylar, üye PIN'lerini sıfırlar, yedek alır, dışa aktarır ve geri yükler.
- **Aile üyesi:** kendi adı ve 4-8 rakamlı PIN'iyle girer. PIN'i olmayan üye ilk girişte belirler. Yeni biri giriş ekranındaki "Katılma isteği" ile ad ve PIN yazar; yönetici rolünü seçip onaylayınca girer. Banka ya da kart PIN'inizi kullanmayın.

### Roller

Kimin neyi göreceğini yönetici "Aile ve Hesaplar > Roller" bölümünden belirler. Herkes kendi kayıtlarını her zaman görür. Rol şu izinleri ayrı ayrı açar:

| İzin | Açtığı |
|---|---|
| Aile bütçesi ve gelirler | Genel Bakış, Yıllık Plan, Raporlar, Senaryolar, aile harcamaları, gelirler ve üyelerin paylaştığı kayıtlar |
| Aile kasası ve ortak hesaplar | Aile Kasası sayfası, ortak hesap bakiyeleri, birikim kutuları, aile hedefleri |
| Aile yatırımları | Ailenin yatırımları ve üyelerin paylaştığı yatırımlar |
| Aile ayarlarını ve ortak parayı yönetme | Kategoriler, bütçe oranları, ortak hesaplar, senaryolar, döviz kuru, yıl kapanışı, ortak paradan aktarma, başkasının adına kayıt. Diğer üç izni de gerektirir |

Hazır gelen üç rol:

- **Tam yetkili:** dört izin de açık. Yöneticinin eklediği üye bu rolle başlar.
- **Üye:** her şeyi görür, ayarları ve ortak parayı yönetemez. Katılma isteği onaylanırken bu rol seçili gelir.
- **Sınırlı üye:** yalnız kendi kayıtlarını görür (örneğin çocuk). Aileye ait sayfalar menüsünde yoktur.

Yönetici yeni rol açabilir, adını ve izinlerini değiştirebilir, kullanılmayanı siler ("Tam yetkili" ve "Üye" silinmez).

Ayarları yönetemeyen üye yalnız kendi adına kayıt girer ve kendi adına yazılmış kayıtlarını değiştirir. Ortak hesaptan ve kasadan kendi adına harcama yazabilir, düzeltebilir ve silebilir (kasayı görmese de), ama oradan para aktaramaz ve birikim hesaplarından harcama yazamaz.

### Paylaşım

Her üye ayrıca tek bir seçim yapar: **paylaşıyorum** ya da **paylaşmıyorum**. Paylaşmayanın harcama satırları, hesapları, kartları, birikim, yatırım ve hedefleri diğer üyelere görünmez; bütçeyi görenler yalnız ay içinde kategori başına ne kadar harcadığını görür. Aile harcamaları, gelirler ve aile kasası paylaşımdan etkilenmez; onları rol belirler.

Yönetici şifresi unutulursa sunucunun çalıştığı bilgisayarda `python app/src/server/server.py --yonetici-sifirla` (kayıtlar silinmez, açılışta yönetici yeniden kurulur), üye PIN'i için `python app/src/server/server.py --pin-sifirla "Ad"`.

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
| Yönetici | şifre `aile1234` | her şeyi görür ve yönetir |
| Elif | PIN `1111` | Tam yetkili |
| Mert | PIN `2222` | Tam yetkili |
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
- **Aile ve Hesaplar:** katılma istekleri, üyeler, roller ve gelir geçmişi, hesaplar, kartlar (kesim günü, ödeme günü, limit, borç), aile ayarları, yönetici hesabı, yedek ve geri yükleme.
- **Raporlar:** yıllık gelir-gider, aylık grafik, kategori bazında plan ve önceki yılla karşılaştırma, üyeler, en büyük harcamalar, CSV indirme.
- **Senaryolar:** ailenin ya da tek bir üyenin geliri düşerse hangi kategorilerin korunacağı, kısılacağı ya da duracağı; birikimin kaç ay yeteceği. Devreye alınan senaryoda bu ayın harcaması sınırla karşılaştırılır.

Tutarlar Türkçe biçimde girilir (`1.234,56`). Kredi kartı ekstre ödemesi ve hesaplar arası aktarım "Hesap transferi" ile girilir; gider olarak iki kez sayılmaz.

## Güvenlik

Bilgisayarda sunucu yalnız `127.0.0.1` üzerinde dinler (Home Assistant eklentisinde yalnız Home Assistant'ın ara sunucusunu kabul eder), başka bir siteden gelen yazma isteklerini reddeder ve tutar ya da açıklama loglamaz. Gerçek finansal veri kaynak koduna ve test verisine eklenmez; `local-data/` ve `*.sqlite3` depoya alınmaz.

## Test

Proje kökünde `python -m unittest discover -s app/tests`. Tarayıcı testlerinin sonuçları [QA test senaryoları](docs/qa-test-senaryolari.md) belgesindedir. Değişiklik geçmişi [CHANGELOG.md](CHANGELOG.md) dosyasındadır.

## Arayüz bileşenleri

Arayüz [Tabler](https://github.com/tabler/tabler) (MIT) üzerine kuruludur; simgeler [Tabler Icons](https://github.com/tabler/tabler-icons) (MIT), yazı tipi [Source Sans 3](https://github.com/adobe-fonts/source-sans) (OFL). Dosyalar `app/src/web/` içinde durur, internet gerekmez; lisans metinleri `app/src/web/vendor/` klasöründedir.

## Klasör yapısı

```text
Aile Bütçesi/
├── README.md
├── CHANGELOG.md
├── run-local.ps1                 # Windows'ta başlatma betiği
├── docs/                         # gereksinimler, mimari, iş akışları, kararlar, QA sonuçları
├── app/
│   ├── src/server/               # server.py (giriş noktası), web.py (HTTP), access.py (giriş ve görünürlük),
│   │                             # db, ledger, records, plan, investments, market ... (konu modülleri), demo.py
│   ├── src/web/                  # index.html, js/ (sayfa sayfa), session.js, styles.css, icons.js, vendor/
│   ├── migrations/               # 001-024 şema dosyaları
│   └── tests/                    # birim ve API testleri
├── local-data/                   # Yerel veritabanı ve yedekler; depoya alınmaz
├── sample-data/                  # Yalnız sentetik test verisi
└── deployment/
    └── home-assistant-addon/     # Home Assistant eklentisi ve paketleme betiği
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
