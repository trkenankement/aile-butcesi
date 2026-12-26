# Ürün gereksinimleri

## Hedef

Ailenin kendi cihazında (Home Assistant, Docker ya da Windows) çalışan, tarayıcıdan açılan ve telefon ekranına da uyumlu aile finans uygulaması. Gelir, gider, tasarruf ve portföy işlemleri elle kaydedilir. ABD, Avrupa, BIST ve kripto varlıklarının değerlemesi için güvenilir piyasa verisi kaynaklarından fiyat alınır; banka bağlantısı ve otomatik alım-satım yoktur.

## Kesinleşmiş kurallar

- Üyelerin düzenli aylık gelirleri ve aya özel ek gelirleri ayrı tutulur.
- Yıllık kategori oranları yıllık toplam aile gelirine uygulanır.
- Yıllık temel kategori hedefi 12 aya eşit bölünür.
- Ek gelir aynı kategori oranlarıyla ilgili ayın tahsisini artırır.
- Sonraki yıla hiçbir bütçe tutarı geçmez; yıl kapatılırken harcanmayan ve ayrılmamış para sorularak o yılın yatırımına aktarılır. Taksitler ve tekrar eden ödemeler sürer.
- Burs, kişiye/kuruma verilen bir giderdir.
- Sağlık ve Acil Durum, kullanıcıya göre yapılandırılan likit tasarruf rezervidir.
- Özel Hedefler kişinin kendisi için yaptığı giderdir; Yatırım ailenin yatırım payıdır.
- Kart ödeme günü saklanabilir; kart borç bakiyesi zorunlu değildir.
- Kategori tipi ve davranışı kullanıcı/kişi bazında değişebilir.
- Tasarruf tahsisi, hesap transferi ve yatırım alımı tüketim gideri sayılmaz.
- Aile üyeleri arasındaki veri görünürlüğü ayarlanabilir.

## Başlangıç kategorileri

| Grup | Kategoriler |
|---|---|
| Temel ihtiyaçlar | Kira ve Aidat, Mutfak, Ev İçi Diğer Giderler, Faturalar, Ulaşım ve Araç, Eğitim, Evcil Hayvan, Harçlık |
| İstekler | Kişisel Bakım, Tatil ve Eğlence, Dışarıda Yemek, Hobi/Spor Aktiviteleri, Burs, Özel Hedefler |
| Yatırım | Sağlık ve Acil Durum, Yatırım |

Kategoriler düzenlenebilir, yeni kategori eklenebilir. Kullanılmış kategori silinmek yerine pasifleştirilir.

## Kategori davranışları

- `expense`: Tüketim harcaması, gider raporuna dahil.
- `donation`: Burs gibi kişiye/kuruma verilen gider.
- `reserve`: Acil durum gibi likit tasarruf hedefi; tahsis gider değildir.
- `investment_allocation`: Yatırım için ayrılan bütçe; gerçek varlık alımı ayrı kayıttır.
- `personal_goal`: Üyeye ait yatırım/hedef tahsisi.

Tip ve sahiplik kategori bazında düzenlenebilir. Acil durum rezervi ile gerçek sağlık harcaması farklı kategoriler/işlem tipleri olabilir.

## Gelir ve bütçe hesabı

Örnek: Aylık A geliri 50, B geliri 50 ise aylık gelir 100 ve yıllık gelir 1.200 olur. Yatırım oranı %10 ise yıllık hedef 120, temel aylık hedef 10 olur. Bir ayda 40 ek gelir girilirse, bunun %10'u olan 4 de o ay yatırım tahsisine eklenir; diğer kategoriler de kendi oranlarına göre artar.

- Planlanan: Düzenli gelir tahmininden hesaplanan yıllık bütçe ve aylık temel hedef.
- Gerçekleşen tahsis: Gerçekten girilen her gelir × kategori oranı.
- Yıl sonu kalan kategori miktarı yatırım bütçesine aktarım olarak kapatılır; otomatik hisse/fon alımı yapılmaz.

## Kasa

Önerilen varsayılan, **sanal Aile Bütçe Havuzu**: üyelerin gelirleri ortak bütçede toplanmış görünür, kategori oranları uygulanır ve harcamada ödeyen üye ile kart/nakit seçilir. Havuz banka bakiyesi değildir; “kullanılabilir bütçe”dir.

Gerçek ortak banka hesabı ayrıca tanımlanabilir. Hesaplar arası transfer gelir/gider sayılmaz. Böylece gelir ve kasa hareketi iki defa sayılmaz.

## Hesap ve işlem tipleri

- Hesaplar: nakit, banka, ortak hesap, yatırım hesabı.
- Kartlar: sahibi, kart türü ve ödeme günü. Bakiye zorunlu değildir.
- İşlemler: gelir, gider, transfer, rezerv tahsisi, yatırım alımı/satımı, temettü, yatırım masrafı.
- Kredi kartıyla alışveriş giderdir; ekstre ödemesi transferdir.
- Kart borcu izlenmiyorsa uygulama kartın güncel borcunu/net varlığı hesapladığını iddia etmez.
- Tutarlar kuruş hassasiyetiyle saklanır.

## Yatırım ve raporlar

- Üyeye ait yatırım hesabı/portföy.
- Elle girilen alım, satım, temettü, ücret ve güncel fiyat.
- ABD, Avrupa ve BIST varlıkları ile kripto için seçilmiş sağlayıcıdan fiyat çekilebilir; borsa kapsamı ve veri kullanım lisansı kullanımdan önce doğrulanır.
- Her kotasyonda varlık, borsa veya kripto işlem çifti, fiyat, para birimi, sağlayıcı, fiyatın tarihi ve kaynağı saklanır. (Çekme zamanı ve gecikme durumu uygulanmadı.)
- İlk sürümde hisseler için günlük kapanış (EOD) ve kullanıcı isteğiyle yenileme yeterlidir; kripto yenileme sıklığı sağlayıcı kotasına göre belirlenir.
- USD/EUR cinsinden varlıkların TRY karşılığı, ayrı ve zaman damgalı bir kur kotasyonuyla hesaplanır; kur kaynağı ve zamanı gösterilir.
- Sağlayıcı yanıt vermezse son başarılı fiyat korunur ve eski olduğu açıkça gösterilir; sıfır veya yeniymiş gibi sunulan fiyat yazılmaz.
- API anahtarları sunucu tarafında ve yerel gizli ayarda tutulur; kaynak koduna, tarayıcıya veya test verisine konmaz. Sağlayıcının kişisel kullanım ve görüntüleme koşulları izlenir.
- Varlık türü/sembolü, adet, alış fiyatı, masraf, para birimi ve fiyat tarihi.
- Portföy değeri ve maliyet farkı hesaplanır; eski fiyat tarihi görünür.
- Aylık/yıllık gelir-gider, kişi/kategori bazında plan-gerçekleşen, senaryo raporları. (Net varlık grafiği vardır; yatırım dağılımı yol haritasındadır.)
- Otomatik fiyat akışı yalnız portföy değerlemesi içindir; yatırım tavsiyesi ve otomatik işlem kapsam dışıdır.

## Görünürlük ve veri güvenliği

- Her üye tek bir seçim yapar: kayıtlarını ailesiyle paylaşır ya da paylaşmaz. Paylaşmayanın yalnız aylık kategori toplamları görünür.
- Kimin aile bütçesini, kasayı ve yatırımları göreceğini ve ayarları değiştireceğini yönetici rollerle belirler. Ayrı bir çocuk görünümü yoktur; herkes bir üyedir.
- Yönetici, aile üyesine verilen bir roldür; iki kişide olabilir ve bütün kayıtları görür.

Masaüstü denemesinde SQLite verisi `local-data/` dizininde tutulur ve kaynak kontrolünden hariç tutulur. Gerçek kayıtlar kod deposuna veya sentetik test verisine eklenmez. Home Assistant eklentisinde ve Docker servisinde veri dizini kalıcı `/data` alanıdır.
