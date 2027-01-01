# Aile Bütçesi 3.0

Gelir, gider, kart borcu ve birikimlerinizi tek yerde izleyin. Kayıtlar uygulamayı çalıştırdığınız cihazda kalır.
İşlemleri elle girebilir ve düzenli ödemeler için tekrar kuralı tanımlayabilirsiniz. Uygulama banka hesabınıza bağlanmaz.
Windows paketi varsayılan olarak çevrimdışı çalışır. [İnternet ve ev ağı seçenekleri](deployment/windows/README.md) birbirinden bağımsızdır.

[Windows sürümünü indir](https://github.com/trkenankement/aile-butcesi/releases/latest) · [Kullanım kılavuzu](docs/kullanim-kilavuzu.md) · [Sürüm notları](CHANGELOG.md)

[Code signing policy](docs/code-signing.md) · [Gizlilik politikası / Privacy policy](docs/privacy.md)

3.0.1 Windows kurulum dosyası imzasızdır. Gelecek sürümlerin imzalanması için SignPath Foundation programına başvuruyoruz.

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
2. Paket dijital imza taşımıyor. GitHub sürüm sayfasındaki SHA-256 özetiyle indirdiğiniz dosyayı doğrulayabilirsiniz.
3. Uygulama bir pencere açar ve tarayıcıda görünür. Pencereyi kapatmak uygulamayı kapatır.

Telefondan erişim, kayıtların yeri ve güncelleme: [Windows belgesi](https://github.com/trkenankement/aile-butcesi/blob/main/deployment/windows/README.md).

## İlk kullanım

1. Adınızı ve yönetici şifrenizi belirleyin. Aile adını, dili ve para birimini seçin.
2. Aile üyelerini ve düzenli aylık gelirlerini ekleyin. Geliri olmayan üyelerde tutarı boş bırakabilirsiniz.
3. Hesaplarınızı ve kartlarınızı tanımlayın. Bakiye takibi için açılış tutarlarını girin.
4. **Yıllık Plan** sayfasında kategori paylarını kontrol edin. **İşlem ekle** ile ilk gelirinizi veya harcamanızı kaydedin.

**Genel Bakış** ay içinde ne kadar harcayabileceğinizi gösterir. **Aile Kasası** ortak katkıları ve birikim paylarını izler.
Kart ödemeleri, taksitler, hedefler ve raporlar için [kullanım kılavuzuna](docs/kullanim-kilavuzu.md) bakın.

## Kullanıcılar, roller ve paylaşım

Herkes aile üyesidir ve kendi adıyla girer. **Yönetici** ayrı bir hesap değil, bir üyeye verilen roldür; iki kişide birden olabilir (örneğin eşler).

- **İlk yönetici:** uygulamayı ilk açan kişi adını ve 6-64 karakterli şifresini yazar; o adla aile üyesi olur ve yönetici rolünü alır.
- **İkinci yönetici:** yönetici, "Aile ve Hesaplar" sayfasında üyeyi düzenleyip "Yönetici" rolünü seçer ve o kişiye bir şifre belirler. Rolü yalnız yöneticiler verip alabilir; en az bir yönetici kalır.
- **Yöneticinin yetkisi:** paylaşım seçiminden bağımsız bütün kayıtları görür; kendi girişi olan üyenin hesap ve kart tanımını değiştirmez; rolleri belirler, katılma isteklerini onaylar, üye PIN'lerini sıfırlar, yedek alır, dışa aktarır ve geri yükler. İki yönetici birbirinin kayıtlarını da görür.
- **Diğer üyeler:** 4-8 rakamlı PIN ile girer. PIN'i olmayan üye ilk girişte, yöneticinin Aile ve Hesaplar sayfasındaki "Giriş kodu ver" düğmesiyle verdiği 6 haneli kodu yazıp (ya da karekodu telefonuyla okutup) PIN'ini belirler. Yeni biri giriş ekranındaki "Katılma isteği" ile ad ve PIN yazar; yönetici rolünü seçip onaylayınca girer. Banka ya da kart PIN'inizi kullanmayın.

### Roller

Kimin neyi göreceğini yönetici "Aile ve Hesaplar > Roller" bölümünden belirler. Herkes kendi kayıtlarını her zaman görür. Rol şu izinleri ayrı ayrı açar:

| İzin | Açtığı |
|---|---|
| Aile bütçesi ve gelirler | Genel Bakış, Yıllık Plan, Raporlar, Senaryolar, aile harcamaları, gelirler ve üyelerin paylaştığı kayıtlar |
| Aile kasası ve ortak hesaplar | Aile Kasası sayfası, ortak hesap bakiyeleri, birikim kutuları, aile hedefleri |
| Aile yatırımları | Ailenin yatırımları |
| Aile ayarlarını ve ortak parayı yönetme | Kategoriler, bütçe oranları, ortak hesaplar, senaryolar, döviz kuru, yıl kapanışı, ortak paradan aktarma, başkasının adına kayıt. Diğer üç izni de gerektirir |

Hazır gelen roller:

- **Yönetici:** her şeyi görür ve yönetir (yukarıda). Adı ve izinleri değiştirilemez.
- **Tam yetkili:** dört izin de açık; başkalarının paylaşmadığı kayıtları görmez.
- **Üye:** her şeyi görür, ayarları ve ortak parayı yönetemez. Yöneticinin eklediği üye bu rolle başlar; katılma isteği onaylanırken de bu rol seçili gelir.
- **Sınırlı üye:** yalnız kendi kayıtlarını ve harcama sınırını görür (örneğin çocuk); gelir, maaş, oran ve aile kategorilerini görmez. Yönetici isterse sınırını sabit bir tutar olarak yazar. Aileye ait sayfalar menüsünde yoktur.

Yönetici yeni rol açabilir, adını ve izinlerini değiştirebilir, kullanılmayanı siler ("Yönetici" ve "Üye" silinmez).

Ayarları yönetemeyen üye yalnız kendi adına kayıt girer ve kendi adına yazılmış kayıtlarını değiştirir. Ortak hesaptan ve kasadan kendi adına harcama yazabilir, düzeltebilir ve silebilir (kasayı görmese de), ama oradan para aktaramaz ve birikim hesaplarından harcama yazamaz.

### Paylaşım

Her üye ayrıca tek bir seçim yapar: **paylaşıyorum** ya da **paylaşmıyorum**. Paylaşmayanın harcama satırları, hesapları, kartları, birikim, yatırım ve hedefleri diğer üyelere görünmez; bütçeyi görenler yalnız ay içinde kategori başına ne kadar harcadığını görür. Aile harcamaları, gelirler ve aile kasası paylaşımdan etkilenmez; onları rol belirler. Kişisel yatırımları, paylaşım açık olsa da yalnız sahibi ve yönetici görür.

Yönetici şifresi unutulursa: Windows paketinde **Yönetici şifresini sıfırla**, Docker ve Home Assistant'ta kendi belgelerindeki adım, kaynak koddan çalıştırırken `python app/src/server/server.py --yonetici-sifirla`. Kayıtlar silinmez; ekrana (Home Assistant'ta eklenti günlüğüne) 6 haneli bir kod yazılır, yönetici giriş ekranında adına dokunup bu kodla yeni şifre belirler. Üye PIN'i için `python app/src/server/server.py --pin-sifirla "Ad"`.

Bu gizlilik uygulama içindir: şifreleme kapalıyken bilgisayardaki veritabanını ve yedekleri açabilen kişi her şeyi okuyabilir.

### Şifreleme (isteğe bağlı)

**Ayarlar > Şifreleme** kayıt dosyasını ve yedekleri AES-256 ile şifreler; kurulumda kapalıdır. Veriyi rastgele bir anahtar şifreler. Bu anahtarı yönetici şifreleri ve bir kez gösterilen **kurtarma anahtarı** korur.

- Uygulama yeniden başlayınca kayıtlar kilitlidir; bir yönetici şifresini yazınca herkese açılır. İstenirse "kendiliğinden açılsın" seçilir; o zaman anahtar cihazda durur ve cihazı ele geçiren kişi kayıtları okuyabilir.
- **Bütün yönetici şifreleri ve kurtarma anahtarı kaybolursa kayıtları ve yedekleri kimse açamaz.** Kurtarma anahtarını cihazın dışında saklayın.
- Yönetici şifresi unutulursa uygulamayı yeniden başlatın, kilit ekranında kurtarma anahtarını yazıp "Yönetici şifresini unuttum" kutusunu işaretleyin.
- Şifreli yedek (`.aile-yedek`) tek dosyadır; başka kurulumda da alındığı günkü yönetici şifresi ya da kurtarma anahtarıyla geri yüklenir.
- Dışa aktarılan JSON, CSV ve XLSX dosyaları şifrelenmez. Şifrelemeden önce başka yere kopyaladığınız yedekler ve Home Assistant'ın eski yedekleri de şifresiz kalır.
- Kaynak koddan çalıştırırken önce `python -m pip install --only-binary=:all: --require-hashes -r app/requirements.txt` gerekir; hazır paketlerde kitaplıklar vardır.

## Kayıtlar

Kayıt dosyası açılamazsa uygulama yedekleri gösteren bir kurtarma sayfası açar. Home Assistant'ta ve ağa açık kurulumda (Docker, ağ kipi) bir yedeğe dönmek için günlüğe yazılan kurtarma kodu da istenir; Home Assistant'ta günlük, eklentinin **Günlük** sekmesindedir.

Home Assistant ve Docker'da kayıtlar uygulamanın `/data` diskindeki SQLite dosyasındadır; Windows paketinde
`%LOCALAPPDATA%\AileButcesi` klasöründe; kaynak koddan çalıştırınca `local-data/aile-butcesi.sqlite3` dosyasında. Uygulama açılışta, açık kaldığı sürece her gün ve şema
güncellemesinden önce yedek alır (en yeni 30 otomatik yedek tutulur). "Ayarlar > Veri ve yedek" bölümünden
elle yedek alınır, JSON olarak dışa aktarılır ve geri yüklenir. Yedeği ara sıra başka bir yere de kopyalayın.
Ayarlar > **Excel indir (XLSX)** tüm mali kayıtları tek çalışma kitabında ayrı sayfalara verir. Excel dosyası analiz içindir; geri yükleme için JSON veya SQLite yedeğini kullanın. Dosya şifresizdir ve giriş bilgisi içermez.

Kaynak koddan çalıştırıyorsanız veri klasörünü bulut eşitlemesinin dışında tutmak için `AILE_BUTCESI_DATA_DIR` ayarını kullanın.

## Geliştirme ve test

Python 3.11 veya üzeriyle proje kökünde `python app/src/server/server.py` komutunu çalıştırıp
`http://127.0.0.1:8765` adresini açın. Varsayılan bağlantı yalnız bu bilgisayara açıktır.

Örnek aileyle denemek için `python app/src/server/demo.py` komutunu çalıştırıp `http://127.0.0.1:8766` adresini açın.
Windows'ta `DENE.bat` aynı denemeyi başlatır. Örnek kayıtlar ayrı bir klasörde tutulur.

```sh
python -m unittest discover -s app/tests
node --test app/tests/web.test.mjs
npm ci --ignore-scripts --prefix app/tests/ekran
npm test --prefix app/tests/ekran
```

| Dizin | İçerik |
|---|---|
| `app/src` | Python sunucusu ve tarayıcı arayüzü |
| `app/migrations` | Veritabanı şeması ve güncelleme adımları |
| `app/tests` | Otomatik testler ve örnek veriler |
| `deployment` | Windows, Docker ve Home Assistant kurulumları |
| `.github` | Test ve yayın iş akışı ile yardımcı betikleri |
| `docs` | [Kullanım kılavuzu](docs/kullanim-kilavuzu.md) ve [mimari](docs/mimari-ve-veri-modeli.md) |

## Arayüz bileşenleri

Arayüz [Tabler](https://github.com/tabler/tabler) (MIT) üzerine kuruludur; simgeler [Tabler Icons](https://github.com/tabler/tabler-icons) (MIT), yazı tipi [Source Sans 3](https://github.com/adobe-fonts/source-sans) (OFL). Dosyalar `app/src/web/` içinde durur, internet gerekmez; lisans metinleri `app/src/web/vendor/` klasöründedir.

## Lisans

[MIT](https://github.com/trkenankement/aile-butcesi/blob/main/LICENSE): kodu serbestçe kullanabilir, değiştirebilir ve dağıtabilirsiniz; garanti verilmez. Paketlere giren diğer yazılımlar kendi lisanslarıyla gelir: Tabler ve Tabler Icons (MIT), Source Sans 3 (OFL), Windows paketindeki Python (PSF); şifreleme kitaplıklarının bildirimleri `app/src/UCUNCU-TARAF.txt` dosyasındadır.
