# Kullanım kılavuzu

Uygulamanın her sayfası ne işe yarar, neyi nereden yaparsınız. Uygulama içinde aynı bilgilerin kısası, sağ üstteki
"i" düğmesiyle her sayfada açılır.

## Paranın yolu

```mermaid
flowchart LR
  G[Maaş ve ek gelir] --> P[Yıllık Plan: yüzdeler]
  P --> A[Aile kategorileri]
  P --> K[Kişisel kategoriler<br/>üyelere eşit ya da sabit tutar]
  P --> S[Sağlık ve yatırım payı]
  A --> I[İşlemler]
  K --> I
  S --> T[Birikim ve yatırım hesapları]
  T --> Y[Yatırımlar]
  T --> H[Hedefler]
  I --> O[Genel Bakış ve Raporlar]
  O --> C[Yıl kapanışı:<br/>kalan, o yılın yatırımına]
  C --> T
```

Her şey iki sorudan çıkar: **ne kadar gelir geldi** ve **bu para nereye gitti**. Uygulama bankaya bağlanmaz; kayıtları
siz girersiniz ve gerçek para transferini bankanızdan ayrıca yaparsınız.

## İlk kurulum

| Sıra | Yapılacak | Nerede |
|---|---|---|
| 1 | Adınızı ve şifrenizi yazın; ilk açan kişi yönetici olur | İlk açılış ekranı |
| 2 | Aile üyelerini ekleyin | Kurulum penceresi ya da Aile ve Hesaplar |
| 3 | Banka hesaplarını, nakdi ve kredi kartlarını bugünkü tutarlarıyla ekleyin | Kurulum penceresi ya da Aile ve Hesaplar |
| 4 | Üyelerin maaşlarını yazın | Aile ve Hesaplar, üyeyi düzenle |
| 5 | Hazır yüzdeleri kendi ailenize göre değiştirin | Yıllık Plan |
| 6 | İlk harcamayı girin | "İşlem ekle" düğmesi |
| 7 | Diğer üyelere giriş kodu verin; kodu kopyalayıp gönderin ya da karekodu telefonuna okutun | Aile ve Hesaplar, "Giriş kodu ver" |

Yönetici bu listeyi Genel Bakış'ta görür; biten adım işaretlenir. Önce denemek isterseniz **Ayarlar > Demo verisi** ile
uydurma bir aile yükleyin; kendi kayıtlarınıza karışmaz.

## Sayfalar

### Genel Bakış
- **Ne gösterir:** seçili ayın geliri, harcaması, kalan bütçesi, kategori çubukları, yaklaşan ödemeler.
- **Ne yapılır:** ay değiştirilir; yaklaşan ödeme için "Kaydet" ya da "Atla" denir.
- **Neye bağlı:** İşlemler ve Yıllık Plan. Buraya elle rakam yazılmaz.

### Benim Sayfam
- **Ne gösterir:** kendi harcamanız, kişisel harcama sınırınız ve kalanı, hesaplarınız, kartlarınız, hedefleriniz.
- **Ne yapılır:** kayıtların aileyle paylaşılıp paylaşılmayacağı seçilir, PIN ya da şifre değiştirilir.
- **Neye bağlı:** kişisel kategorilerin payı Yıllık Plan'dan gelir. Aile harcamaları kişisel sınırdan düşmez.
- **Görünüm:** açık, koyu ya da cihazın ayarına uyan renkler seçilir. Seçim yalnız o cihazda geçerlidir.
- **Dil:** uygulama Türkçe ve İngilizce kullanılır. Dil giriş ekranından, kurulumun ilk adımından ya da Ayarlar'dan seçilir;
  her cihaz kendi dilini hatırlar. Sizin yazdığınız adlar ve açıklamalar çevrilmez.

### İşlemler
- **Ne gösterir:** bütün para hareketleri; arama ve filtre.
- **Ne yapılır:** "İşlem ekle" ile kayıt girilir. Silinen işlem, ekrandaki "Geri al" ile geri gelir (kısa süre).

| Durum | Seçilecek tür |
|---|---|
| Market, fatura, kira | Harcama |
| Maaş | Gelir |
| Büyük ve tek seferlik para (ikramiye, miras, satış) | Gelir, "Bütçeye katma" işaretli |
| Kredi kartı borcunu ödeme | Kartlar sayfasında "Borcu ödedim" |
| Aile kasasına para koyma | Hesap transferi (kendi hesabınızdan ortak hesaba) |
| Sağlık ya da yatırım için para ayırma | Birikime / yatırıma ayır |
| Geri gelen ürün parası | İade |

- **"Bütçeye katma" ne demek:** para hesaba girer ve raporlarda görünür ama kategorilere dağıtılmaz; kimsenin aylık sınırı
  büyümez. Nereye gideceğine siz karar verirsiniz: biriktirecekseniz ayrıca "Birikime / yatırıma ayır" girin.

### Kartlar
- **Ne gösterir:** kartın bu dönemki harcaması, son ekstrenin durumu, borç, kalan limit, süren taksitler.
- **Ne yapılır:** kesim ve ödeme günü kartın tanımına yazılır. Bankanıza ödeme yapınca "Borcu ödedim" denir.
- **Neye bağlı:** karttan yapılan harcama o ayın bütçesinden düşer; ekstre ödemesi ikinci kez harcama sayılmaz.
- **Gecikme faizi:** kartın tanımında "Faiz tahmini göster" işaretlenirse tahmin kartın altında görünür. Ayrıntısı
  [Faiz](#faiz) bölümündedir.

### Ödeme Takvimi
- **Ne gösterir:** seçili ayın faturaları, kirası, kart ödemeleri, taksitleri ve beklenen geliri; kalan ödemelere paranın yetip yetmediği.
- **Ne yapılır:** vadesi gelen ödeme için "Kaydet" ya da "Atla", kart için "Borcu ödedim" denir.
- **Neye bağlı:** "İşlem ekle"de "Tekrarla" seçilen ödemelere ve kartın son ödeme gününe. Henüz kesilmemiş kart ekstresi, şimdiden
  yazılı harcamalarla hesaplanan bir tahmindir; kesimden önce yaptığınız ödeme bu tahminden düşer. Kartla yapılan harcama
  ayrıca toplanmaz; parası kart ödemesiyle çıkar.

### Aile Kasası
- **Ne gösterir:** ortak hesaplardaki para, kimin ne kadar yatırdığı, sağlık ve yatırım birikimi.
- **Ne yapılır:** ay sonunda "Kalanı dağıt" ile ayrılacak paylar birikim hesaplarına aktarılır.
- **Neye bağlı:** hesabın "Aile kasası sayılır" işaretine. Üyeden beklenen aylık katkı değişirse önceki aylar eski tutarla karşılaştırılır.

### Yatırımlar
- **Ne gösterir:** varlıkların maliyeti, bugünkü değeri, kâr ya da zararı.
- **Ne yapılır:** varlık ilk alımıyla eklenir; sonra alım, satım, temettü girilir.
- Windows paketinde kur ve fiyatları **Fiyat / kur gir** ile yazın. [İnternet iznini](../deployment/windows/README.md) ayrıca verebilirsiniz.
- İnternet izni varsa fon fiyatı TEFAS'tan, hisse ve ETF Yahoo Finance'ten, kripto CoinGecko'dan, döviz Merkez Bankası'ndan gelir.
  Altının (Altın S1 sertifikası dahil) otomatik fiyatı yoktur; "Fiyat / kur gir" ile yazılır.
- **Neye bağlı:** varlığın bağlı olduğu hesaptan alımda para düşer, satışta para girer.
- **Satış parasını almak:** satışı ya da temettüyü girerken "Para nereye geçsin" kutusundan hesabı seçin; ayrıca transfer girmeyin.
  Satışı düzeltir ya da silerseniz aktarma da onunla değişir.

### Hedefler
- **Ne gösterir:** birikim hedefleri ve her ay ayrılması gereken tutar.
- **Ne yapılır:** hedef eklenir, bir hesaba bağlanır ya da birikim elle yazılır. Ulaşılan hedef "Tamamlandı" ile kapatılır.
- **Neye bağlı:** hesaba bağlı hedefte ilerleme, hesabın bakiyesidir.

### Yıllık Plan
- **Ne gösterir:** gelirin yüzde kaçının hangi kategoriye ayrıldığı.
- **Ne yapılır:** "Yıl ekle" ile yeni yıl açılır, oranlar ve kategoriler düzenlenir, biten yıl kapatılır.
- **Kişisel kategori:** bütçesi üyelere eşit bölünür. Yönetici bir üyeye sabit tutar yazarsa kalan ötekilere bölünür.
- **Yıl kapanışı:** harcanmayan ve yatırıma ayrılmamış para sorulur, onaylanırsa 31 Aralık tarihiyle o yılın birikimine
  aktarılır. Otomatik aktarım için kaynak hesabın bakiyesi izlenmeli; kapanış günü ve bugünkü bakiye, seçilen tüm tutarları karşılamalıdır.
  Yetersiz veya bilinmeyen bakiye varsa aktarım yapmadan yılı kapatabilir ya da geçerli bir kaynak seçebilirsiniz.
  Sonraki yıla bütçe tutarı geçmez; taksitler ve tekrar eden ödemeler sürer. Kapalı yıl gerekirse yeniden açılır.

### Senaryolar
- **Ne gösterir:** gelir düşerse hangi kategorinin kısılacağı ve birikimin kaç ay yeteceği.
- **"Devrede" ne demek:** Genel Bakış, bu ayın harcamasını senaryodaki sınırla karşılaştırır. Bütçe ve kayıtlar değişmez.
- **Maaşı da değiştirirseniz:** senaryo eski gelirle karşılaştırmayı sürdürür; düşüş iki kez sayılmaz.
- **Sabit harcama sınırı:** senaryo onu kısmaz, yalnız uyarır. Gerekirse sınırı Aile ve Hesaplar'dan düşürün.

### Raporlar
- **Ne gösterir:** yılın gelir ve gideri, önceki yılla karşılaştırma, en büyük harcamalar.
- **Ne yapılır:** seçili yıl CSV olarak indirilir. Bütün kayıtları tek Excel dosyasında almak için yönetici
  **Ayarlar > Veri ve yedek** bölümünden "Excel indir (XLSX)" der.
- **Net varlık grafiği:** ay sonlarında hesaplardaki para ve yatırımlar, eksi kart borcu. Yalnız bakiyesi izlenen hesaplar sayılır;
  hesap, izlenmeye başladığı aydan önce görünmez.
- **Enflasyon:** yönetici ya da tam yetkili üye yılın ortalama enflasyonunu yazarsa (TÜİK, "on iki aylık ortalamalara göre"),
  önceki yılın tutarları bu yılın parasına çevrilir. Harcama %40, enflasyon %32 arttıysa gerçek artış yaklaşık %6'dır.

### Aile ve Hesaplar
- **Ne gösterir:** üyeler, roller, hesaplar, kartlar.
- **Ne yapılır:** üye ve hesap eklenir, maaş yazılır, giriş kodu verilir, kişiye özel harcama sınırı belirlenir.
- **Neye bağlı:** başka her sayfa buradaki üye ve hesapları kullanır.

| Gelirinizin durumu | Ne yaparsınız |
|---|---|
| Her ay aynı | Üyeyi düzenleyip "Düzenli aylık gelir" yazın |
| Zam geldi | Aynı yerde yeni tutarı ve geçerli olduğu ayı yazın |
| Net maaş aydan aya değişiyor | "Aylık gelirler" ile 12 ayı ayrı ayrı yazın ya da Excel'deki tutarları kopyalayıp Ocak kutusuna yapıştırın |
| İşsiz kaldınız, ödenek alıyorsunuz | "Aylık gelirler"de başlangıç ayını, ödenek tutarını ve kaç ay süreceğini yazın; sonrası 0 olur |
| Gelir tamamen kesildi | Aynı yerde yalnız ayı seçin, tutarı boş bırakın |

Bunlar beklenen tutarlardır. Maaş hesaba gelip gelir olarak girilince o ayın bütçesi gelen tutarla hesaplanır.

#### Döviz hesabı

Bir kişiye ait ve bakiyesi izlenen banka ya da nakit hesabı TRY, USD, EUR veya GBP olarak açılabilir. Döviz hesabı sıfır
bakiyeyle açılır; para, gelir ya da transfer olarak girilir. İşlemde hesaptaki tutarı ve kuru siz yazarsınız; sonradan
değişen kur eski kaydı değiştirmez. Kur yoksa tutarın yerinde "Kur eksik" yazar. Döviz hesabında kredi kartı, aile kasası, taksit, iade, tekrar eden
ödeme ve ileri tarihli kayıt desteklenmez. Yanlış döviz kaydını düzenlemek yerine silip yeniden girin.

Döviz alıp satarken iki hesap da aynı kişiye ait olmalı ve bakiyeleri izlenmelidir. Bir hedefin ya da yatırımın bağlı olduğu
hesap listede çıkmaz; tekrar eden ödemesi olan hesap kullanılabilir. Bankadaki iki tutarı aynen yazın. Transfer kuru en fazla
6 ondalıktır: 42.300 TL ile 1.000 dolar aldıysanız 1.000 ÷ 42.300 = 0,023641 yazın. Kurun yuvarlanmasından doğan kuruş farkı
sorun olmaz.

#### Faiz

Vadeli hesabın ya da kartın tanımında "Faiz tahmini göster" işaretlenip anapara, yıllık oran, tarihler ve gün esası yazılır.
Oranı siz belirlersiniz; uygulama banka oranı bilmez ve bileşik faiz hesaplamaz.

- Tahmin bakiyeyi değiştirmez. "Faizi kaydet" o güne kadar işleyen faizi yazar ve dönemi kapatır; bu yüzden dönem bitince
  kullanın. Kaydedilen faiz düzenlenemez ve silinemez; önce "Faizi önizle" ile tutarı kontrol edin.
- Hesabın sahibi "Otomatik faiz"i açarsa aynı kayıt dönem bitince kendiliğinden yazılır. Onay yalnız o dönem içindir. Uygulama o gün
  kapalı ya da kilitliyse 7 gün içinde açıldığında o günün tarihiyle yazar; daha geç açılırsa yazmaz.
- Uygulamadan yedek geri yüklemek otomatik faiz onayını kapatır. Home Assistant yedeğini ya da veri klasörünün kopyasını geri
  koyduysanız onay o günkü haliyle döner; "Otomatik faiz" durumunu yeniden kontrol edin.

### Ayarlar (yalnız yönetici)

**Gizlilik ve yedekleme** bölümünde bir kutuyu seçerek ilgili ayara gidin. Ortak bilgisayarda 15 dakikalık oturum süresini seçebilirsiniz. Süre dolduğunda açık ekran kapanır. Kaydedilmemiş senaryo değişikliklerini kaybetmemek için bilgisayardan ayrılmadan önce kaydedin.

İndirdiğiniz CSV, JSON ve Excel dosyaları şifresizdir. Şifreli yedek almak için **Şifreleme** bölümünde şifrelemeyi açın, kurtarma anahtarını ayrı ve güvenli bir yerde saklayın. Ardından **Veri ve yedek** bölümünden yeni bir yedek alıp başka bir diske kopyalayın.

- **Ne yapılır:** kullanılmayan sayfalar gizlenir, oturum süresi seçilir, yedek alınır, şifreleme açılır, demo verisi yüklenir ya da silinir.
- **Para birimi:** Türk lirası, ABD doları, euro ya da sterlin. Parasal kayıtlar yokken seçilebilir; kayıtlar girdikten sonra mevcut tutarları ve kurları korumak için kilitlenir. Otomatik yeniden değerleme yapılmaz. Merkez Bankası kurları
  seçilen birime göre hesaplanır. Kurulumda doğru seçin.

## Kim neyi görür

| Rol | Gördüğü | Değiştirebildiği |
|---|---|---|
| Yönetici | Her şey, paylaşılmayan kayıtlar dahil | Her şey |
| Tam yetkili | Aile bütçesi, kasa, yatırımlar ve paylaşılan kayıtlar | Aile ayarları ve ortak para |
| Üye | Aile bütçesi, kasa, yatırımlar ve paylaşılan kayıtlar | Yalnız kendi kayıtları |
| Sınırlı üye | Yalnız kendi kayıtları ve harcama sınırı; gelir, maaş ve yüzdeleri görmez | Yalnız kendi kayıtları |

Kaydını paylaşmayan üyenin satırları ötekilere görünmez; bütçeyi görenler yalnız kategori toplamını görür.

## Yedek ve güvenlik

- Uygulama her gün kendisi yedek alır. Ara sıra **Ayarlar > Veri ve yedek** bölümünden bir yedeği başka bir cihaza kopyalayın.
- **Ayarlar > Şifreleme** açılırsa kayıtlar ve yedekler şifrelenir. Kurtarma anahtarını cihazın dışında saklayın; bütün
  yönetici şifreleri ve bu anahtar kaybolursa kayıtlar açılamaz.
- **Benim Sayfam > İki adımlı giriş** açılırsa şifre ya da PIN'den sonra telefondaki doğrulama uygulamasının kodu da istenir.
  Yedek kodları telefondan ayrı saklayın. Ayrıntılar: [İki adımlı giriş](iki-adimli-giris.md).
- Telefona simge eklemek için tarayıcının menüsünden **Ana ekrana ekle** deyin.

## Terimler

| Terim | Anlamı |
|---|---|
| Bütçe / pay | Gelirden bir kategoriye ayrılan tutar |
| Aile kasası | Ailenin ortak hesapları |
| Hesap transferi | Kendi hesaplarınız arasında aktarma; harcama sayılmaz |
| Beklenen gelir | Üyenin tanımındaki maaş; gerçek maaş girilene kadar bütçe bununla hesaplanır |
| Ek gelir | İkramiye, satış gibi düzenli olmayan gelir |
| Aile kategorisi | Bütün ailenin gideri (kira, mutfak) |
| Kişisel kategori | Kişinin kendi gideri (harçlık, hobi) |
| Devrede | Seçili senaryonun sınırlarıyla karşılaştırma açık |
| Kapalı yıl | Kayıt eklenemeyen, oranları dondurulmuş yıl |

### Yerel kayıt sağlığı

Yönetici Genel Bakış ve Ayarlar sayfalarında kayıtlardaki tutarsızlıkların yalnızca toplam sayısını görür. Denetim açılışta ve uygulama açık kaldığında günde bir yapılır; hiçbir mali kaydı değiştirmez. Geri yüklemeden sonra eski sonuç temizlenir. Yedekleme, geri yükleme ve şifreleme gibi büyük yazma işlemleri önceden boş disk alanını denetler ve alan yetersizse işleme başlamadan uyarır. Bu kontroller yereldir; dışarıya telemetri göndermez.
