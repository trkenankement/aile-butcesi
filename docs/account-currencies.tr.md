# Hesap para birimi: desteklenen kapsam

[English](account-currencies.md) | [Türkçe](account-currencies.tr.md)

Tek para birimi kullanan ailelerin kayıtları aynen korunur;
göç uygulama açılırken kendiliğinden yapılır.

## Desteklenenler

- Kişiye ait, bakiyesi izlenen banka/nakit hesabı TRY, USD, EUR, GBP olabilir.
  Yabancı yeni hesap sıfır açılış bakiyesiyle açılır; para girişi açık hareketler
  ile yazılır. Hesabın para birimi, sahibi, türü ve açılış tarihi değiştirilemez.
- Döviz transferi geçmişi olan aile para birimindeki hesabın da sahibi, türü, açılış
  bakiyesi ve tarihi kilitlidir. Bakiyesi tutmuyorsa "Hesapta bugün gerçekten olan para"
  alanıyla düzeltilir: yalnız açılış bakiyesi aradaki fark kadar kayar, işlemler ve kurlar değişmez.
- Transferde iki tutar yazılınca kur alanları kendiliğinden dolar; elle yazılan kur korunur.
- Tekil gelir/gider, kişiye ait aynı birimde veya farklı birimde iki hesabın
  transferi. Kaynak ve hedefin gerçek tutarı, açık işlem kuru ve tarihli
  raporlama kuru saklanır. Kaynak için yetersiz yerel bakiye, geçmişte herhangi
  bir sonraki günün eksiye düşmesi, geçersiz veya ileri tarihli kur, sıfıra yuvarlanan
  rapor tutarı ve uyuşmayan hedef tutarı reddedilir.
- Hareket silme ve geri alma iki bacağı birlikte etkiler. Silme/geri alma mevcut
  bakiyeyi eksiye düşürecekse işlem reddedilir. Döviz hareketleri yerinde düzenlenmez.
- Hesap listesindeki yerel tutar ve ailenin para biriminde rapor karşılığı ayrı
  gösterilir. Ailenin gelir/gider raporları gerçekleştiği gündeki raporlamayı
  kullanır. Transfer baz toplamı gelir veya gider değildir. Kaynak ve hedef
  rapor tutarları farklıysa kur/yuvarlama farkı ayrıca gösterilir.
- Net varlık hesapları tarihli kurlarla değerlenir. Sonraki kur değişimi eski
  gelir/gider tutarını yeniden yazmaz. Bilinen son kur yalnız ilgili tarihten
  önceki ya da o gündeki kayıttır. Kur eksikse toplam bilinmiyor olarak
  gösterilir; 0 veya 1 varsayılmaz.
- JSON/SQLite geri yüklemesi işlem ve hesap birimlerini, sahiplik, iki bacak
  tutarlarını, tarihli kurları ve yabancı hesapların negatif bakiye sınırını
  doğrular. Eski tek-baz dosyasındaki tüm eski sayılar aynen korunur.

## Bu kapsamda desteklenmeyenler

Yabancı kredi kartı/ortak kasa/bağlı hedef/bağlı yatırım/faiz kuralı;
farklı üyeler arasında döviz transferi; iade, taksit, bölme, tekrarlayan ve ileri
tarihli hareket. Bunlar arayüzden engellenir ve API ile denenirse reddedilir.
Eski baz-birim kart, hedef, kasa, yatırım, faiz ve bütün diğer akışlar devam eder.
Hane rapor para birimi ayrı bir yeniden bazlama işlemi gerektirir; parasal
kayıtlar varken mevcut ayar değiştirilerek yeniden etiketlenmez.

## Göç ve alanlar

Göç SQL'i mevcut hesap para birimini hane para biriminden alır; yeni işlem
alanları eski tutarları birebir kopyalar. Eski baz işlemlerin yeni metadata
alanları yeni oluşturma/düzenlemede boş kalabilir; yalnız aynı baz-birim kayıt olarak yorumlanır.
Excel dışa aktarımı bu kayıtların baz birimini açıkça gösterir; yerel ve raporlama
tutarları ayrı sütunlardadır. Kur eksikse rapor değeri boş, yerel bakiye korunur.
İşlem kaydındaki amount_minor her zaman kaynak rapor tutarıdır; source_native_minor,
target_native_minor ve target_reporting_minor farklı anlam taşır. Kur alanları
milyonda ölçekli ve ISO tarihli, tutarlar küçük birimde tam sayıdır.
