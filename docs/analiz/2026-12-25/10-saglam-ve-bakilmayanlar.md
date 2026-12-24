# Sağlam olanlar ve bakılmayanlar

## İyi çalıştığı denenenler

### Para

- Rastgele üretilen 60 defterde (taksit, iade, bölme, kasa, kart, gelecek tarih karışık) hesap bakiyesi, kart ekstresi, kasa, rapor ve CSV bağımsız yazılmış bir hesapla kuruşu kuruşuna tuttu; 25 yeni defterle yinelendi, yine fark yok.
- Taksitte ayın 31'i doğru kayıyor, kuruş artığı ilk taksitte kalıyor. İade üst sınırı bağlı iadede korunuyor. Kapalı yıla yazma ve aynı hesaba aktarma engelleniyor.
- İşlem, taksit, bölme ve dağıtım pencerelerinde çift tıklama ve çift Enter tek kayıt açıyor.
- Yıl kapanışı ve yeniden açma tutarlı; %100 üstü oran reddediliyor.

### Yatırım

- Ortalama maliyet ve kâr hesabı, rastgele alım satım dizileriyle bağımsız bir hesapla karşılaştırıldı; fark çıkmadı.
- Fiyat ve kur indirilirken veritabanı kilitlenmiyor, başka kayıtlar beklemiyor. Eldekinden fazla satış reddediliyor.

### Veri

- Git geçmişindeki 17 sürümün kendi sunucusu açılıp iki yıllık uydurma veri girildi; hepsi güncel şemaya eksiksiz taşındı. Göç dosyaları geçmişte hiç değiştirilmemiş.
- Göç ve geri yükleme ortasında program zorla kapatıldı (geri yüklemede 25 kez): canlı veri ya tamamen eski ya tamamen yeni kaldı, bozuk ya da karışık hiç olmadı.
- Yedek alıp geri yükleyince 2.025 işlemli örnek ailenin bütün tabloları aynı kaldı (JSON yolunda yalnız bekleyen katılma istekleri dışında: V-13).
- Bozuk, kırpık, boş, başka uygulamaya ait ya da daha yeni sürümden dosyalar reddedildi, canlı veri değişmedi.

### Güvenlik ve gizlilik

- Girişsiz veri isteği 401, başka sitenin yazma isteği 403, bilinmeyen adla gelen istek 421. Web klasörünün dışındaki dosyalara ulaşılamıyor.
- Yanlış PIN sayacı aynı anda gelen 60 denemede de aşılmadı. Her girişte yeni oturum anahtarı üretiliyor.
- Yaklaşık 80 yazma isteği her rolle denendi: başkasının kaydını değiştirme, gizli kayda iade bağlama, kendi rolünü yükseltme gibi yollar kapalı. Sapmalar yalnız G-03 ve G-04.
- Sunucu günlüğüne tutar ve açıklama yazılmıyor.
- Git geçmişinde (bütün dallar) parola, anahtar, IBAN ya da veritabanı bulunmadı. Test verisinde kalmış bir kişi adı eski kayıtlarda duruyor, bugünkü dosyalarda yok; geçmişi yeniden yazmaya değmez.

### Ekranlar ve erişilebilirlik

- 320 ile 1920 piksel arasında hiçbir sayfa yana taşmıyor (tablolar kendi içinde kayıyor); trilyonluk tutar ve 40 harflik adla da denendi.
- On bir sayfa, 15 pencere durumu, giriş ve kurulum otomatik erişilebilirlik denetiminden geçirildi: pencerelerde ihlal yok, sayfalarda yalnız 6 numaralı dosyadakiler.
- Pencerelerde klavye odağı dışarı kaçmıyor, Esc kapatıyor, vazgeçince odak geri dönüyor.
- Gezinirken beklenmeyen tarayıcı hatası çıkmadı.

### Kod, kurulum

- Yazma adreslerine 6.357 bozuk istek gönderildi: hiçbiri saçma bir kayıt oluşturmadı, sonrasında bütün sayfalar açıldı.
- Rapor, portföy ve yıl özeti 50.000 işlemde 0,1 saniyenin altında.
- Windows paketi ve başlatıcısı (Linux'ta çalıştırılabildiği kadar), Türkçe harfli klasör, ikinci kopya ve dolu port durumları doğru. Home Assistant bağlantı biçimi taklit edildiğinde kurulum, oturum ve yönetici sıfırlama çalıştı.
- Otomatik denemelerin yetkileri dar; sürüm ve etiket uyuşmazsa paket eklenmiyor.

## Bakılmayanlar ya da kanıtlanamayanlar

- **Fiyat ve kur:** TCMB, TEFAS, Yahoo ve CoinGecko'ya bu ortamdan ulaşılamadı; yalnız örnek yanıtlarla denendi. Emeklilik fonlarının yeni TEFAS adresinden gelip gelmediği bilinmiyor.
- **Windows:** hiçbir dosya Windows'ta çalıştırılmadı (SmartScreen, güvenlik duvarı, kurulum programı, OneDrive). GitHub'daki Windows işi geçiyor.
- **Docker ve Home Assistant:** imajlar burada derlenip kurulmadı. GitHub'daki derleme işlerinin sonucuna bakıldı.
- **Cihazlar:** gerçek iPhone ve Android, Safari, Firefox, ekran okuyucu yok; ekran okuyucu bulguları tarayıcının erişilebilirlik bilgisinden. Raspberry Pi'de hız ölçülmedi, tahmindir.
- **Kesinti:** gerçek elektrik kesintisi yok, yalnız program zorla kapatıldı.
- **Ekranda tıklanmayanlar:** "Tam yetkili" rolüyle tam tur, 1.13'ten kalan ayrı yönetici hesabı, temettü kaydı, kasasız ailenin boş sayfası, gece yarısı ve yılbaşında açık kalan sayfa.
- **En yeni kod:** yıl ekleme, kişisel sınırlar, nakit varlık, Ayarlar ve demo verisi baştan incelenmedi; yalnız eski bulgular o kodda yeniden denendi.
- **GitHub kotası:** hesabın planı ve bu ayki kullanımı görülemedi; D-02 ücretsiz plan varsayımıyla yazıldı.
- **Şifreleme (madde 30):** henüz kodda yok, incelenmedi.

## Hata sanılıp elenenler

Bunlar bilinçli karar ya da doğru davranış; yeniden bildirilmesin diye yazıldı.

- Harcama silinince iadesinin bağımsız kalması; yıl sonunda beklenen değil girilen gelirin kullanılması.
- Bakiyesi izlenmeyen kartta kesimden önceki ödemenin ekstreden düşmemesi; fazla ödenen kartta limitin aşılmaması.
- Kapalı yıla vadesi gelen tekrarın yalnız "Atla" ile geçilmesi; 2025 açıkken 2026'nın kapatılabilmesi.
- Yöneticinin girişi olan üyenin hesabını ve kartını değiştirememesi.
- Sunucu yeniden başlayınca ve geri yüklemeden sonra herkesin yeniden girmesi (ekranın bunu karşılaması ayrı konu: E-05).
- Kasadan yapılan harcamanın bütçeyi görenlere de görünmesi.
- Alım günü internet fiyatı yerine işlem fiyatının kullanılması; masrafın kârdan ayrı gösterilmesi; eldeki adet bittikten sonra temettü girilebilmesi.
- Pencere dışına tıklayınca pencerenin kapanmaması (yazılanı koruyor).
- "database is locked" hatası: yalnız 20 istemcili zorlamada bir kez görüldü, kayıt yazılmadığı doğru söylendi.
- Elle yedek alınan gün günlük yedeğin alınmaması; elle alınanların 30 sınırıyla silinmemesi.
