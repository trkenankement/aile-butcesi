# Sürüm notları

## 3.0.1 (1 Ocak 2027)

Ekran ve kayıt işlemlerinde bulunan hatalar düzeltildi.

- Başka bir sekmede yedek geri yüklenir ya da demo verisi açılıp silinirse, açık kalan eski sekme artık yanlış aileye kayıt yazamaz ve başka bir kaydın üzerine yazamaz. Sekme yenilenir ve nedenini söyler.
- Döviz alış ve satışları bankadaki gerçek tutarıyla kaydedilir. Kurun altıncı ondalıkta yuvarlanmasından doğan kuruş farkı artık kaydı engellemez; yanlış kur yine reddedilir.
- Tekrar eden ödemesi olan hesapla döviz alınıp satılabilir. Önce hesap listeden sessizce kayboluyordu.
- Döviz varlığında sonraki alım ve satımda da birim fiyat 1 dolu gelir.
- Kart limiti uyarısı gelecek aylara kalan taksitleri de sayar.
- Yarım kalan formda art arda Escape'e basılınca form sormadan kapanmaz. Oturum süresi doldu ekranı da Escape ile kapanmaz.
- Şifreleme açıkken şifre değiştirip eski bir yedeğe dönünce, kimse giriş yapmadan uygulama yeniden başlasa da kilidi yedekteki şifre açar. Önce yalnız kurtarma anahtarı açıyordu.
- Şifreleme kapatılırken bilgisayar kapanırsa geride kalan şifresiz geçici kopya, sonraki açılışta silinir.
- Eski kalmış bir sekmeden hesap, hedef, kategori ya da üye silinirken, arada değiştirilmiş kayıt korunur ve uyarı çıkar.
- Yönetici, üyenin maaşını ya da adını değiştirince üyenin otomatik faiz onayı iptal olmaz. 3.0.0'da verilmiş onay güncellemeden sonra bir kez yenilenmelidir.
- Ödeme Takvimi, ekstre kesilmeden yapılan kart ödemesini sıradaki ekstre tahmininden düşer.
- Döviz hesabına kayıt, o günün kuru olmadığı için reddedilince kuru kimin, nereden gireceği yazılır.
- Üye, Senaryolar'da değiştiremeyeceği kesinti yüzdesini açık görmez; "Ortak hesap" açıklaması üyeye hesabının aile kasası sayılacağını söylemez.
- Rolün yetkileri değişince, yedek alınınca ve silinince güvenlik kaydına yazılır.
- Dosyadan geri yüklerken sorulan soru, şifre ve PIN'lere ne olacağını dosyanın içeriğine göre söyler.
- İki sekmede sayfa gizlenirken önceki seçim silinmez.
- Aile Kasası'ndaki "Hesap ekle" ve Aile ayarları'ndaki demo bağlantısı yalnız kullanabilen kişilere görünür.
- Excel'deki bir sütun başlığı, oran uyarısındaki ondalık ayırıcı ve İngilizcede Türkçe kalan yazılar düzeltildi.
- Şema sürümü değişmedi (47).

## 3.0.0 (1 Ocak 2027)

Bu sürüm kayıtların, hesapların ve raporların doğruluğuna odaklanır.

- Vadeli hesap ve kart gecikme faizi için isteğe bağlı otomatik kayıt eklendi. Hazır gelen ayar kapalıdır. Hesabın sahibi tek bir faiz dönemi için açar; kayıt dönem bitince bir kez, en fazla 7 gün gecikmeyle yazılır. Uygulamadan yedek geri yüklemek bu onayı kapatır.
- Kart gecikme faizi hesaplanırken, henüz ödeme günü gelmemiş ekstredeki önceki faiz anaparadan düşülmez.
- Yıl kapanışı ve raporlarda geç gelen eski yanıt, seçtiğiniz yılın yerine geçmez. CSV her zaman ekrandaki yılı indirir; rapor yüklenirken yanlış yıla enflasyon yazılmaz.
- Aile ayarlarında yalnız değiştirdiğiniz alan kaydedilir. Başka bir sekmede değişmiş bilginin üzerine eski hali yazılmaz.
- Eski kalmış bir sekmeden işlem silinirken ya da tekrar eden ödeme kaydedilirken güncel kayıt denetlenir. Silinen kasa katkısı ya da kart ödemesi geri alınırken hesap, kart ve kasa tutarları yeniden denetlenir.
- Rolü düştüğü ya da hesap başkasına geçtiği için bir kaydı artık değiştiremeyen üye, önceden sildiği o kaydı "Geri al" ile de geri yazamaz.
- Excel ile dışa aktarma da güvenlik kaydında görünür.
- Bir hedefe yazılan katkı başka hedefe taşınırken ilk hedefin birikimi eksiye düşmez.
- Döviz hesabı işlemlerinde desteklenmeyen iade ve tekrar bağlantıları engellenir. Kuru bilinmeyen değerler raporda ve Excel dosyasında sıfır yerine eksik olarak gösterilir.
- Dövizli yatırımda masraf girilmişse yıl raporu, hesap ve portföyle aynı kuruşu gösterir.
- Yedekten geri yüklemede mali kayıtların tutarlılığı daha sıkı denetlenir. Geçersiz dosya mevcut kayıtların üzerine yazılmaz; eski sürümlerin yedekleri yüklenmeyi sürdürür. Yalnız bir hedefin birikimi eksiye düşmüşse ya da bir döviz işlemi iadeye bağlıysa dosya reddedilir; önce o kayıt düzeltilmelidir.
- 50 MB'tan büyük yedek dosyası seçilince sunucuya ulaşılamadığı değil, dosyanın büyük olduğu söylenir.
- Windows kurulumunda seçmediğiniz masaüstü ve başlangıç kısayolları kaldırılır. Kaldırılamayan kısayol olursa kurulum bunu bildirir. Windows kurulum dosyası imzasızdır.
- Kullanım kılavuzuna faiz, döviz hesabı, Excel ve iki adımlı giriş eklendi.
- Docker belgesindeki yönetici şifresi sıfırlama adımları düzeltildi; eski komut uygulama açıkken çalışmıyordu.
- Şema sürümü 47. Güncellemeden önce **Ayarlar → Veri ve yedek** bölümünden yedek alın; eski sürüme dönmek isterseniz bu yedek gerekir.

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
