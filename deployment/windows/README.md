# Windows paketi

Windows 10 ya da 11 (64 bit). Python ya da başka bir program kurmak gerekmez; paket kendi Python'unu taşır.
Yönetici izni istemez, yalnız kuran kullanıcıya kurulur.

Aile Bütçesi ile gelir, gider, kart borcu ve birikimlerinizi bilgisayarınızda takip edebilirsiniz.

[Code signing policy](../../docs/code-signing.md) · [Gizlilik politikası](../../docs/privacy.md)

## Kurulum

[Sürümler sayfasından](https://github.com/trkenankement/aile-butcesi/releases) iki dosyadan birini indirin (dosyayı başka birine USB bellekle de verebilirsiniz):

| Dosya | Ne yapar |
|---|---|
| `aile-butcesi-…-windows-kurulum.exe` | Başlat menüsüne ve masaüstüne kısayol koyar; isterseniz telefondan erişimi ve açılışta başlamayı ayarlar; "Uygulamalar" sayfasından kaldırılır |
| `aile-butcesi-…-windows.zip` | Kurulum yok: zip'in tamamını bir klasöre çıkarın, **Aile Butcesi** dosyasına çift tıklayın |

3.0.0 Windows kurulum dosyası imzasızdır. Gelecek sürümlerin imzalanması için SignPath Foundation programına başvuruyoruz. İndirdiğiniz dosyanın SHA-256 özetini GitHub sürüm sayfasındaki değerle karşılaştırın.

## Çevrimdışı kullanım

Standart kısayol yalnız bu bilgisayarda, `127.0.0.1` adresinde çalışır. Uygulama kur, fiyat ve enflasyon sorgusu göndermez.
Aile ayarlarınızda günlük yenileme daha önce açılmış olsa da bu tercih korunur. Değerleri elle girebilirsiniz.
**Telefondan erişim** ayrı bir seçenektir ve piyasa verisi izni vermez.

Yalnız internetten piyasa verisi almak istediğinizde açık uygulamayı kapatıp program klasöründe
`.\python\python.exe -I -B -X utf8 baslat.py --piyasa` komutunu çalıştırın.
Bu izin o çalıştırma boyunca geçerlidir. Günlük yenileme açıksa girişten sonra döviz kurları ve seçilen
varlık fiyatları istenir. Yönetici enflasyonu rapor ekranından isteyebilir. TCMB, TEFAS, Yahoo Finance ve
CoinGecko sorguları kaynağa göre tarih, varlık kodu ve para birimi içerebilir. Banka bilgileri, işlem listesi
ve bakiyeler bu sorgulara eklenmez.

## Kullanım

- Açınca bir pencere ve tarayıcı gelir. Pencere açık kaldığı sürece uygulama çalışır; kapatınca durur.
- İkinci kez açarsanız yeni bir kopya başlamaz, var olan tarayıcıda gösterilir.
- **Telefondan erişim:** kurulumda ilgili kutuyu işaretleyin ya da zip'te **Aile Butcesi - telefondan da ac** dosyasını
  kullanın. Pencerede telefona yazılacak adres görünür. Güvenlik duvarı sorarsa yalnız **Özel ağlar** için izin verin.
  Bu modda giriş yapmadan veri verilmez; bağlantı düz HTTP olduğu için yalnız ev ağında kullanın.

## Güncelleme ve kaldırma öncesi

Kurulum programı güncelleme ve kaldırma sırasında program klasöründen çalışan uygulamayı durdurur. Önce açık formları kaydedin ve uygulamayı kapatın.

## Kaldırma

Windows **Ayarlar → Uygulamalar** bölümünde **Aile Bütçesi → Kaldır** seçeneğini kullanın.
Kurulumsuz ZIP paketinde yalnızca programı çıkardığınız klasörü kaldırabilirsiniz. İki yöntemde de bütçe kayıtları ve yedekleri korunur.

## Eski kayıtları taşımak

Kaynak koddan (`run-local.ps1` ya da `server.py`) kullandığınız kayıtlar başka yerdedir; paket ilk açılışta boş görünür, eski
kayıtlarınız silinmez. Taşımak için eski uygulamada yönetici olarak **Ayarlar > Dışa aktar (JSON)** deyin ve eskisini
kapatın; pakette ilk kurulumdan sonra **Ayarlar > Dosyadan geri yükle** ile o dosyayı seçin.

## Kayıtlar, yedek, güncelleme

- Kayıtlar `%LOCALAPPDATA%\AileButcesi` klasöründedir (Dosya Gezgini'nin adres çubuğuna yazın). Güncelleme ve kaldırma
  bu klasöre dokunmaz.
- Uygulama her gün yedek alır. Bu klasörü ya da uygulamadan **Dışa aktar (JSON)** dosyasını başka bir yere de kopyalayın.
- Güncellemek için yeni kurulum programını çalıştırın (açık uygulama kendiliğinden kapatılır) ya da yeni zip'i açın.
- Unutulan yönetici şifresi: Başlat menüsünde (zip'te klasörde) **yönetici şifresini sıfırla**. Pencerede 6 haneli bir kod
  yazar; giriş ekranında yönetici adına dokunup kodu yazın ve yeni şifre belirleyin. Kayıtlar silinmez.

## Paketi kendiniz hazırlamak

Python 3.11+ ve internet gerekir; kurulum programı için ayrıca [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```bash
python deployment/windows/paketle.py
```

Kurulum programını oluşturmak için proje kökünde PowerShell'i açın ve şu komutları çalıştırın.

```powershell
$surum = python -c "import sys; sys.path.insert(0, 'app/src/server'); import config; print(config.APP_VERSION)"
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" "/DSurum=$surum" "/DKaynak=$PWD\dist\windows\AileButcesi" "/O$PWD\dist" deployment\windows\kurulum.iss
```

Paketteki Python, Python Software Foundation'ın NuGet'teki resmi paketidir; sürümü ve özeti `paketle.py` içinde sabittir.
