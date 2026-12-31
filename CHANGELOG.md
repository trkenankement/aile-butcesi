# Sürüm notları

## 2.4.0 (31 Aralık 2026)

- Aile üyeleri için isteğe bağlı iki adımlı giriş, tek kullanımlık yedek kodlar ve yöneticiye özel yerel güvenlik olayları eklendi. Eski ayrı yönetici hesabı yerine yönetici rolündeki aile üyesi iki adımlı giriş kullanabilir. Kimlik doğrulama bilgileri veri dışa aktarmalarının dışında kalır; oturum anahtarları diske kalıcı yazılmaz.
- Mali kayıtlar tek Excel çalışma kitabında dışa aktarılabilir. Hesap hareket geçmişi, faiz kayıtları, yerel para birimi ve raporlama tutarları ayrı alanlarla birlikte aktarılır. Excel veri içe aktarma biçimi değildir.
- Kart gecikme ve vadeli hesap faizi tahmini sabit anapara ve kullanıcının belirlediği oranla hesaplanır. İlkeler gereği yalnız açık onayla tek kayıt işlenir; kendiliğinden veya çakışan dönemlerde yinelenen kayıt oluşturulmaz.
- Kişisel, bakiyesi izlenen banka ve nakit hesaplarına TRY, USD, EUR ve GBP desteği eklendi. Tekil gelir/gider ve aynı üyeye ait hesaplar arasında transferlerde yerel tutarlar, açık işlem kuru ve tarihli raporlama kuru saklanır. Tarihsel rapor tutarları sonradan değişen kurlarla yeniden yazılmaz; kur eksikse değer bilinmiyor olarak gösterilir.
- Yabancı hesapların güvenli başlangıç koşulu sıfır açılış bakiyesidir. Yabancı kredi kartı, ortak kasa, bağlı hedef veya yatırımlar, faiz kuralı, farklı üyeler arası döviz transferi, iade, taksit, bölme, tekrarlayan ve ileri tarihli hareketler bu ilk kapsamda desteklenmez. Yabancı işlemler yerinde düzenlenmez; güvenli silme ve geri alma korunur. Baz para birimi mali kayıtlar varken salt etiket değişikliğiyle değiştirilemez.
- Kasa katkısı, kart ödemesi ve otomatik yıl kapanışında uygun kaynak hesabı, bakiye, tarih ve tutar sınırları doğrulanır; yetersiz veya bilinmeyen bakiye otomatik aktarımı engeller.
- Yatırım değerlemesi ve pasif hesapların tarihsel görünümü iyileştirildi. Yıllık plan, senaryo, dil değiştirme, taslak ve onay pencerelerindeki sorunlar giderildi.
- Yerel kayıt sağlığı denetimi, büyük dosya işlemlerinde boş disk kontrolü, aynı veri klasöründe ikinci süreç koruması ve güvenli kapanış eklendi. Tanılama yereldir; gereksiz telemetri gönderilmez.
- Şema sürümü 46. Güncellemeden önce **Ayarlar → Veri ve yedek** bölümünden yedek alın.

## 2.3.2 (30 Aralık 2026)

- Ayarlar bölümünde şifreleme, oturum süresi, son yedek ve internetten piyasa verisi alma durumuna tek yerden ulaşabilirsiniz. Yedek listesi alınamazsa yeniden deneyebilirsiniz.
- İlk kurulumda oturumun ne kadar süre kullanılmadığında kapanacağını seçebilirsiniz. Boş ailede önerilen süre 1 saattir. Mevcut kurulumların tercihleri korunur.
- Uyku veya bekleme sonrasında süresi dolan oturumun ekranı kapanır. Bağlantı kesilmişse veriler gizli kalır ve oturumu kapatmayı yeniden deneyebilirsiniz.
- Şifresiz yedek, JSON ve CSV dosyalarını indirirken onay istenir.
- Aynı gün aynı işlemi tekrar girerseniz kaydetmeden önce uyarı görürsünüz. Hızlı çift tıklama ikinci bir kayıt oluşturmaz.
- Bozuk bir işlem taslağı uygulamanın açılmasını engellemez.

## 2.2.0 (30 Aralık 2026)

- Windows paketi ilk açılışta yalnız bu bilgisayardan erişilebilir. Kur, yatırım fiyatı ve enflasyon için internet bağlantısı varsayılan olarak kapalıdır. Elle veri girişi çalışır.
- Banka ekstresi dosyası yükleme kaldırıldı. Mevcut işlemler, kart borcu takibi, yedekten geri yükleme ve CSV raporları korunur.
- Aylık bütçe, yıllık plan ve birikim paylarında kalan kuruşlar tutarlı dağıtılır. Net varlık geçmişi daha az sorguyla hesaplanır.
- Home Assistant yedekleme sırasında açık kalır. Kurtarma için günlükteki kod gerekir. Yönetici elle aldığı yedekleri silebilir.
- Veritabanı biçimi değişmedi. Güncellemeden önce **Ayarlar → Veri ve yedek** bölümünden yedek alın.

## 2.1.8 (27 Aralık 2026)

- Kurulum ve kullanım belgeleri sadeleştirildi. Windows paketleme komutu sürüm numarasını uygulamadan okuyor.
- Otomatik testler ana dala yapılan gönderimlerde, çekme isteklerinde ve sürüm yayımlanırken çalışıyor.
- Yalnızca testlerde kullanılan örnek veriler uygulama paketinden ayrıldı.
- Kayıt biçimi değişmedi. Güncellemeden önce **Ayarlar → Veri ve yedek** bölümünden yedek alabilirsiniz.
