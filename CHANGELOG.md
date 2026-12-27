# Değişiklik geçmişi

## 2.1.7 (27 Aralık 2026)

- Genel Bakış ve Aile Kasası aynı aylık planı kullanır. Kalan kuruşlar en büyük kesirlerden başlayarak dağıtılır. Oranlar toplamı %100 ise kategori tutarları toplamı aylık gelire eşittir.
- Ayarlar açılırken kullanım bilgileri ve senaryo kuralları topluca okunur. Hedefler mevcut bakiyeleri kullanır. İlgili yatırım varsa portföy bir kez hesaplanır.
- Veri biçimi değişmedi. Güncellemeden önce Ayarlar üzerinden yedek alabilirsiniz.

## 2.1.6 (27 Aralık 2026)

Çok kullanılan bütçe uygulamalarının (Actual Budget, Firefly III, ezBookkeeping, Sure, Spliit, Cashew, Money Manager EX, Wallos) herkese açık hata kayıtları ve güvenlik duyuruları okundu, aynı sorunlar burada denendi. Çıkan hataların hepsi ekstre aktarmadaydı ve testleriyle düzeltildi. Yeni özellik yoktur.

- **İki kez yazma (önemli):** ekstre aktarılırken bağlantı kopar ve "Aktar"a yeniden basılırsa bütün satırlar ikinci kez yazılıyordu. Aynı istek artık bir kez işlenir; silineni geri alma ve birikimlere dağıtma da böyledir.
- **Yön sütunu:** tutarı işaretsiz yazıp yönü ayrı sütunda ("B/A", "Borç/Alacak", "Debit/Credit") veren ekstrede harcamalar gelir olarak okunuyordu.
- **Başka para birimi:** 50 dolarlık harcama 50 lira olarak okunuyordu. Bu satırlar artık atlanır ve kaç satırın atlandığı yazar. Dosyada hem ilk tutar hem kendi paranızdaki karşılığı varsa karşılığı okunur.
- **Tutar yazımı:** `1.234,567` bin kat büyük okunuyordu; artık tahmin edilmez, satır atlanır. `1'234.56`, `,50`, uzun çizgili eksi ve `50,00 B` yazımları tanınır.
- **Tarih yazımı:** `2026/01/15`, `2026.01.15`, `20260115` ve `15-Oca-26` tanınır.
- Yalnız tarih ve tutar içeren iki sütunlu dosya ile tarih sütununun başlığı tanınmayan dosya da okunur.
- Yeniden eskiye sıralı ekstrede aynı günün işlemleri listede ters sırada duruyordu.
- Dosya seçildikten sonra Excel'de kaydedilirse aktarma "Sunucuya ulaşılamıyor" diye duruyordu.
- Rapor dosyası (CSV), tam genişlikte yazılmış `＝` ve `＋` ile başlayan adları da formül saymaz.

## 2.1.5 (27 Aralık 2026)

Bütün denetimler yeni açılardan yinelendi: sızma denemeleri, telefon ve yalnız klavyeyle kullanım, yılbaşı geçişi, eski sürümlerden yükseltme, eski yedekler ve İngilizce ekran. Güvenlik açığı bulunmadı; kullanımda çıkan hatalar testleriyle düzeltildi. Yeni özellik yoktur.

- **Giriş kodu:** yöneticisi olmayan eski kurulumda `--yonetici-sifirla` komutundan sonra kod yazılacak kutu açılmıyor, uygulamaya girilemiyordu. `--pin-sifirla` da bu kurulumda kod vermiyordu.
- **Davet bağlantısı:** giriş ekranı açık duran sekmede açılan bağlantı hiçbir şey yapmıyor, kod adres çubuğunda kalıyordu.
- **Telefon:** pencerelerdeki hata yazısı düğmelerin altında kalıp görünmüyordu; artık görünür yere kaydırılır. Satır içindeki küçük düğmeler parmakla basmaya uygun yüksekliğe getirildi.
- **Klavye:** "Kaydet"e Enter ile basılıp hata alınınca odak kayboluyordu; kurulumun son adımı da Enter'a yanıt vermiyordu.
- **Hata yazısı:** sınırı aşan tutarda üst sınır kuruş olarak yazılıyordu. Geri yükleme sorusundaki bozuk cümle düzeltildi.
- **İngilizce ekran:** geri yükleme sorusu, hesap ve yatırım notları ve bazı hata iletileri Türkçe ya da yarı Türkçe kalıyordu; 40'tan çok yazı tamamlandı.
- Sayfa geçişi kaydırma animasyonunu beklemez.

## 2.1.4 (27 Aralık 2026)

Bütün kod güvenlik gözüyle baştan incelendi ve yerel bir kopyaya içeriden ve dışarıdan sızılmaya çalışıldı. Bulunanlar testleriyle düzeltildi. **Güncellemeniz önerilir.** Yeni özellik yoktur.

- **Yetki (önemli):** giriş yapmış bir üye, isteğini yarıda bekletip o sırada çıkış yaparak yetkisi olmayan kayıtları değiştirebiliyordu. Oturumu kapanan istek artık hiçbir şey yapmadan geri çevrilir.
- **Kurtarma sayfası:** kayıt dosyası açılamadığında çıkan "Bu yedeğe dön" düğmesi tarayıcıda çalışmıyordu; istek "uygulamanın kendi sayfasından gelmedi" diye geri çevriliyordu.
- **Yedek dosyası:** sonradan değiştirilmiş bir dışa aktarma dosyasıyla gizlice yönetici girişi eklenebiliyordu. Dosyadaki giriş bilgileri artık okunmaz; dosyada bugün yönetici olmayan biri yöneticiyse yükleme onayında adı yazar.
- **Yeni cihaz:** ağa açık sunucu, indirilen yedekle yeni cihazda açılınca yönetici şifresini ilk gelen belirleyebiliyordu. Artık sunucu günlüğüne yazılan kod istenir. Yöneticisi hiç olmayan eski kurulumlarda da ağdan şifresiz girilemez.
- **Gizlilik:** ayarları değiştirebilen üye, kişisel bir kategorinin türünü değiştirip geri alarak onu aile kategorisine çevirebiliyor; ortak bir hesabı üstüne alarak, kasa ya da birikim kutusu yaparak başkasının oraya gizli aktarmasını görebiliyordu.
- **Gizlilik:** pasif hesaba bağlı tekrar eden aktarmanın hata yazısı gizli hesabın adını söylüyordu.

## 2.1.3 (27 Aralık 2026)

Daha önce denenmemiş 32 testten oluşan bir liste uygulandı: krizli 10 yıllık kullanım, her rolle her düğme, rastgele tıklama, yedek gidiş dönüşü, koda bilerek konan hatalar. Bulunanlar testleriyle düzeltildi. Yeni özellik yoktur.

- **Ortak bilgisayar:** bir sekmede çıkış yapılınca aynı tarayıcıda açık duran öbür sekmede kayıtlar ekranda kalıyordu. Artık hepsi giriş ekranına döner; yarım kalan işlem aynı kişi girince geri gelir.
- **Gizlilik:** göremediğiniz bir kaydın numarası denendiğinde yanıt, olmayan kayıttan farklıydı ve kaydın var olduğu anlaşılıyordu. İkisi artık aynı yanıtı alır.
- **Aylık gelirler:** başkasının gelirini değiştiremeyen üye pencereyi dolduruyor, kaydederken geri çevriliyordu. Pencere artık ona salt okunur açılır.
- **Şifre sıfırlama:** yönetici şifreyi ya da PIN'i sıfırlarken tam o sırada eski şifreyle süren giriş tamamlanıp açık kalabiliyordu. Artık tamamlanmaz.
- **Aynı anda açılış:** birkaç cihaz sayfayı birlikte açınca sunucu bazı bağlantıları geri çeviriyordu.
- **Benzer ad:** ekranda aynı görünen ama farklı karakterlerle yazılmış ad ("Elif" ile görünmez işaretli "Elif") ikinci kayıt olarak eklenebiliyordu.
- Ara sunucu arkasında, adresi belli olmayan sayfadan gelen istek (`Origin: null`) her durumda reddedilir.
- Sunucu günlüğüne adresin soru işaretinden sonraki kısmı yazılmaz; binlerce haneli kayıt numarası sunucu hatası vermez.
- Rol yetkileri, sınır değerleri ve saldırı denemeleri için 32 yeni test eklendi. Saldırı denemelerinin yöntemi [usestrix/strix](https://github.com/usestrix/strix) skill'lerinden uyarlandı.

## 2.1.2 (27 Aralık 2026)

Uygulama bilerek bozulmaya çalışıldı: yıllara yayılan rastgele işlemler, ani kapanma, dolu disk, bozuk dosyalar, yanlış saat, aynı anda gelen istekler. Bulunan hatalar testleriyle düzeltildi. Yeni özellik yoktur.

- **Çok büyük tutarlar:** en büyük tutarla girilen binden fazla kayıt uygulamayı açılmaz kılıyordu. Tek tutarın üst sınırı artık 10 milyardır.
- **Kapatılan yıl:** kişisel harcama sınırları kapanışta saklanır. Önceden kategoriyi "aile" ya da "kişisel" yapmak ve kapanış ayında yeni üye eklemek kapalı yılın sınırlarını değiştiriyordu; 31 Aralık'ta kapatılan yılınki de ertesi gün değişebiliyordu.
- **Bozuk yedek:** içindeki tablo tanımı bozulmuş yedek yüklenebiliyor, ardından uygulama açılmıyordu. Böyle dosya artık reddedilir.
- **Ekstre:** zararlı hazırlanmış 5 MB'lık bir dosya sunucuyu yarım dakika meşgul edebiliyordu.
- Diskte yer kalmadığında ya da klasöre yazılamadığında nedeni söylenir.
- Boşluksuz çok uzun ad ve başlıklar telefonda sayfayı yana taşırmaz.
- Şema 40: `plan_limits` tablosu. Güncellemeden önce yedek kendiliğinden alınır.

## 2.1.1 (26 Aralık 2026)

Kod baştan sona yeniden okundu; bulunan 13 hata testleriyle birlikte düzeltildi. Yeni özellik yoktur.

**Kayıtların güvenliği**

- Şifreli kayıt dosyası bozulmuşsa doğru şifre yazılınca yedeğe dönme sayfası açılır. Önceden yalnız genel bir hata görünüyordu.
- Tarayıcı veri saklamayı engelliyorsa (çerezler kapalı) uygulama yine açılır.
- Bozuk bir dışa aktarma dosyası yüklenince ne olduğu söylenir.

**Para hesapları**

- **Kapatılan yıl:** yalnız geliri girilmiş üyenin silinmesi o yılın bütçesini değiştiriyordu; böyle üye artık silinmez, pasifleşir. O yılda kullanılmış kategorinin türü de değiştirilemez.
- **Geri al:** silinen satış aktarması geri alınınca satışıyla bağı kopuyor, para ikinci kez aktarılabiliyordu.
- **Kredi kartı:** kartın açılış tarihinden önceki ödeme, kalan borçtan ikinci kez düşüyordu.
- **Bugünkü gerçek tutar:** form açıkken başkası işlem girdiyse yazılan tutar tutmuyordu; fark artık sunucuda bulunur.
- Bütçe dışı gelir tekrarlanınca sonraki aylarda da bütçe dışında kalır. Var olan tekrarlarda işaret ilk kayıttan alınır.
- Bölünmüş harcamadan bir parça silinince iade kendi parçasında kalır.

**Kayıt girme**

- Bankadan ya da internetten kopyalanan yazıdaki görünmez karakterler temizlenir. 2.1.0'da böyle tek bir satır ekstrenin tamamını reddettiriyordu.
- Yatırım varlığı ya da hedef bağlı hesap kredi kartına çevrilemez.
- Birikim hesabı bağlı kategori silinmez, pasifleşir.

## 2.1.0 (26 Aralık 2026)

Uygulama baştan sona yeniden incelendi; bulunan hatalar testleriyle birlikte düzeltildi.

**Para hesapları**

- **Ekstre aktarma:** büyük harfli ya da "Paid out / Paid in" başlıklı İngilizce dökümlerde bakiye sütunu tutar sanılıyordu. Amerikan tarih sırası (ay/gün/yıl) gün/ay diye okunuyor, İngilizce ay adları hiç okunmuyordu.
- **Kredi kartı:** iade edilmiş bir ekstre gecikmiş borç olarak isteniyor ya da ödenmemiş görünüyordu.
- **Kapatılan yıl:** gelir geçmişini silmek ya da eski bir aydan yazmak kapatılmış ayları değiştirebiliyordu.
- Kullanımdan kaldırılan borçlu kart net varlıktan düşmüyordu.
- Ödeme takviminde 28-31 arası kesim ve ödeme günlerinde son ödeme tarihi Genel Bakış'tan farklı çıkabiliyordu.
- Para birimi değişince nakit ve mevduat varlıkları eski birimde kalıp değersiz görünüyordu.

**Güvenlik ve dayanıklılık**

- Kayıt dosyası bozulunca ya da disk dolunca kurtarma sayfası yerine uygulama kapanıyordu.
- Bir yedeğe dönerken eski dosyanın yarım kalmış günlüğü de ayrılır; dönülen yedeği bozabiliyordu.
- İçi bozulmuş kayıt dosyası ve bozuk anahtar dosyası artık kurtarma sayfasını açar. Bozuk demo verisi ailenin kayıtlarını kurtarma ekranına düşürmez.
- Yineleyen başarısız güncelleme, güncelleme öncesi ilk yedeği silemez. Disk doluyken yarım yedek dosyaları birikmez.
- Ağa açık kurulumda kurtarma sayfasından yedeğe dönmek için sunucu günlüğüne yazılan kod istenir. Kurtarma sayfası tarayıcının diline göre İngilizce de açılır.
- Home Assistant'ta bir kişinin yanlış PIN denemeleri artık herkesi birden bekletmez.
- Giriş kodu doğrulanmadan yavaş şifre hesabı yapılmaz.
- Görünmez ya da yön değiştiren karakterlerle başka üyenin adı taklit edilemez.
- Başkasının özel hedefinin adı hata iletisinde görünmez.

**Ekranlar**

- İngilizce arayüzde kaydetme hataları, onay soruları ve alan uyarıları Türkçe kalıyordu.
- "Vazgeç" de × gibi, yazılan kaydedilmediyse sorar.
- Süre dolunca yapılan otomatik çıkışta yarım kalan işlem saklanır; form doldurulurken oturum düşmez.
- Yaklaşan ödemelerde düzeltilen tutar liste yenilenince eski haline dönmez.
- Hesabın açılış tarihinden eski bir kayıt girilirken bakiyenin değişmeyeceği söylenir.
- Sunucuya ulaşılamazken "Çıkış" hata bildirir; varlık eklerken ikinci "Kaydet" yanlış "zaten var" hatası vermez; aile kasasını açamayan üyeye "Hesap ekle" düğmesi gösterilmez.

## 2.0.0 (26 Aralık 2026)

- Taksit önizlemesi, bölünmeyen kuruşları ilk ödemeye ekleyerek ilk ve sonraki taksitleri ayrı gösterir.
- Bakiye veya kart limitinin tamamı kullanıldığında yuvarlama nedeniyle yanlış aşım uyarısı çıkmaz.
- İade listesi kısmi iadeleri kuruş üzerinden tek geçişte toplar. Tamamı iade edilen harcamalar yeni iade seçeneklerinden çıkar.
- İngilizce arayüzde işlem araması, 1234.56 gibi binlik ayırıcı olmadan yazılan tutarları da bulur.
- **İngilizce arayüz:** uygulama Türkçe ve İngilizce kullanılabilir. Dil giriş ekranından, kurulumun ilk adımından ya da Ayarlar'dan seçilir; her cihaz kendi dilini hatırlar. İngilizcede sayılar 1,234.56 biçiminde yazılır. Sizin yazdığınız adlar ve açıklamalar çevrilmez.
- **Para birimi:** ailenin para birimi Türk lirası, ABD doları, euro ya da sterlin olabilir. Tutarlar çevrilmez; Merkez Bankası kurları seçilen birime göre hesaplanır. Yatırım işlemi girilmişken para birimi değiştirilemez.
- Kredi kartı: hesap kesiminden sonra karta gelen iade artık ödenecek ekstreden düşülür; borç kalmadıysa ödeme istenmez.
- Çok dar ekranlarda Senaryolar sayfası taşmaz.
- **Güvenlik:** biçimi bozuk bir adresle (başında “/” olmadan) yapılan istek giriş istemeden kayıtları değiştirip silebiliyordu. Artık böyle istekler geri çevrilir.
- **Güvenlik (Windows):** girişsiz bir istek, uygulamayı ağdaki başka bir bilgisayarın paylaşımına bağlanmaya zorlayabiliyordu (Windows oturum bilgisi sızabilirdi). Dosya adları artık diske sorulmadan denetlenir.
- **Gizlilik:** kayıtlarını paylaşmayan üyenin kart ya da hesap adı, yıllık raporun "en yüksek harcamalar" listesinde başkalarına görünüyordu.
- **Düzeltme:** silinen bir iade geri alınırken harcamasının tarihi ileri alınmış ya da türü değiştirilmişse iade artık o harcamaya bağlanmadan, bağımsız döner; harcamasından önce tarihli iade oluşmaz.
- Kimlik yerine liste ya da nesne gönderen bozuk istek sunucu hatası yerine "İstek beklenen biçimde değil" yanıtı alır.
- Sunucu yanıtlarında Python sürümü artık yazılmaz.
- İngilizce ekranda Türkçe kalan yerler tamamlandı: harcama grafiğinin etiketi, yatırım düğmeleri, hesap açıklaması, uygulamanın kendi doldurduğu hesap adı ve açıklamalar. Bir kayıt adı artık bir cümlenin çevirisini bozmaz.

## 1.19.0 (25 Aralık 2026)

- **Yatırım satışı:** satış ya da temettü girilirken "Para nereye geçsin" ile hesap seçilir; ayrıca transfer girilmez. Satış düzeltilir ya da silinirse aktarma da değişir.
- **Giriş kodu:** kod tek dokunuşla kopyalanır; telefonla karekodu okutan üyenin adı ve kodu hazır gelir.
- **Ödeme Takvimi:** fatura, kira, kart ödemesi, taksit ve beklenen gelir tek ayda. Kartla yapılan harcama iki kez toplanmaz.
- **Net varlık grafiği:** Raporlar'da son iki yılın ay sonu varlığı; bütün aile ya da yalnız kendi hesaplarınız.
- **Koyu görünüm:** Benim Sayfam'dan açık, koyu ya da cihazın ayarına uyan görünüm seçilir; başlangıçta cihazın ayarına uyar.

## 1.18.2 (25 Aralık 2026)

- **Düzeltme:** bağlantı tam kayıt sırasında kopunca ekran "Kaydedilemedi" diyor, yeniden Kaydet'e basılınca aynı kayıt iki kez yazılıyordu. Artık tek kayıt kalır.
- **Gizlilik:** açıklama, not ve ad kutularında tarayıcı, aynı bilgisayarda başka üyenin yazdıklarını öneri olarak göstermez.
- Dar ekranda "Ay ay yatırım" tablosu klavyeyle kaydırılabilir; açık pencere kaydırılırken arkadaki sayfa kaymaz.
- Sunucu günlüğüne denetim karakteri yazılamaz.
- Geliştirme: rastgele işlemlerle bütün toplamları denetleyen testler ve depoda iki denetim yönergesi (`.claude/skills`).

## 1.18.1 (25 Aralık 2026)

- **Aylık gelirler:** aylar alt alta. Excel'den kopyalanan net maaş sütunu (ya da satırı) tek seferde yapıştırılır; ay adları varsa tutarlar kendi ayına yerleşir. Enter ve ok tuşları aylar arasında gezdirir.
- **Düzeltme:** bu yılın Aralık geliri sonradan değişince gelecek yıl için girilen tutarlar kaymaz; yıl kapatıldıysa gelir değişikliği ilk açık aydan başlar.
- Ayları tek tek yazılmış üyeye zam girilince, sonraki ayların ayrıca yazılmış tutarla sürdüğü bildirilir.

## 1.18.0 (25 Aralık 2026)

- **Aylara göre gelir:** net maaşı aydan aya değişen üyenin her ayı ayrı yazılır ("Aylık gelirler"). Gelir kesilince başlangıç ayı, varsa işsizlik ödeneğinin tutarı ve süresi girilir; süre bitince gelir 0 olur. Bütçe, sınırlar, yıllık plan ve senaryolar her ay kendi tutarını kullanır.
- Vadesi gelen maaş kaydı, o ay için yazılan tutarla hazır gelir.

## 1.17.1 (25 Aralık 2026)

- Limiti girilmiş kartta limiti aşan harcama yazılırken uyarı çıkar.

## 1.17.0 (25 Aralık 2026)

- Döviz varlığı TL dışı para birimiyle eklenirken birim fiyat 1 gelir; TL karşılığını kur verir.
- Kartlar: son ödeme günü girilmemiş ekstre varken “Ödenmemiş ekstre yok” yazmıyor.
- Plana eklenmemiş yılın “yılını kapat” düğmesi artık ne yapılacağını söylüyor.
- **Enflasyon Merkez Bankası'ndan:** Raporlar'da "Merkez Bankası'ndan al" düğmesi, yılın "on iki aylık ortalamalara göre" TÜFE değişimini Merkez Bankası'nın Tüketici Fiyatları sayfasından hesaplar. Yıl bitmediyse açıklanan son aya kadarki ortalamadır. Oran yine elle de yazılabilir; sayfaya yalnız düğmeye basılınca bağlanılır.
- **Düzeltme:** yavaş bağlantıda "Kaydet ve yeni"den sonra yazmaya başlanan tutar ve açıklama, gecikmiş yanıt gelince siliniyordu.
- **Düzeltme:** kapalı yıldaki yatırım kayıtlarında "Sil" önce onay sorup sonra reddediyordu; artık İşlemler listesindeki gibi "Kapalı yıl" yazar.
- Döviz alımında kur boş bırakılınca "okunamadı" yerine hangi kurun istendiği yazılır.
- Yardım metnindeki alan adı formdakiyle aynı ("Tekrarla").

## 1.16.0 (25 Aralık 2026)

- **Ekstre aktarma:** İşlemler sayfasındaki "Ekstre aktar" ile bankadan indirilen CSV ya da Excel (.xlsx) dosyası okunur. Daha önce girilmiş görünen satırlar işaretsiz gelir, kategori önceki kayıtlardan önerilir, aktarma tek düğmeyle geri alınır.
- **Borcu ödedim:** kart borcu, Kartlar sayfasında ve Genel Bakış'ta kısa bir pencereyle girilir; yalnız ödenen hesap sorulur, harcama toplamı değişmez. Ekstre aktarırken kart ödemesi satırları tanınır.
- **Tek seferlik gelir:** ikramiye, miras ya da satış geliri "Bütçeye katma" ile girilince hesaba girer ama aylık bütçeyi ve kişisel sınırları büyütmez.
- **Enflasyon:** Raporlar'da yılın ortalama enflasyonu girilince önceki yıl bu yılın parasına çevrilir, gerçek değişim görünür.
- **Senaryolar:** senaryo kısarken sabit harcama sınırı olan üye varsa uyarı çıkar; sabit sınır kendiliğinden kısılmaz.
- **Düzeltme:** senaryo devredeyken işini kaybeden üyenin maaşı da 0 yazılınca gelir düşüşü iki kez sayılmıyor.

## 1.15.0 (25 Aralık 2026)

- **Windows paketi:** bilgisayara Python kurmadan çalışır. Kurulum programı (.exe) ya da kurulumsuz klasör (.zip); telefondan erişim, bilgisayar açılınca başlama ve yönetici şifresi sıfırlama seçenekleri. Kayıtlar `%LOCALAPPDATA%\AileButcesi` klasöründedir; güncelleme ve kaldırma onlara dokunmaz.
- Home Assistant, Docker ve Windows aynı sürüm numarasını kullanır.
- Windows'ta iki kopyanın aynı porta birden bağlanması engellendi.
- **Tarihler gün/ay/yıl:** tarayıcının dili ne olursa olsun tarihler 24/12/2026 biçiminde görünür ve öyle yazılır; takvim simgesinden de seçilebilir.
- **Menü sırası** yenilendi: günlük kullanılan sayfalar üstte, planlama ve tanımlar altta.
- Yan menüdeki hesap özeti yalnız giriş yapan kişinin kendi hesaplarını ve yatırımlarını gösterir.
- Genel Bakış: senaryo kutusu yalnız bir senaryo devredeyken görünür ve ne anlama geldiğini yazar; gelir kontrolü hangi ayı gösterdiğini yazar ve ek geliri de toplar.
- **Düzeltme:** kendi girişini yapan üyenin adına başkası (yönetici dahil) kart ya da kişisel hesap ekleyemez, değiştiremez, silemez. Henüz girişi olmayan üyeninkini yetkili tanımlar.
- **Düzeltme:** Türkçe harf yazamayan Windows konsolunda şifre sıfırlama artık durmaz.
- Her değişiklik Linux, Windows ve Home Assistant imajında (64 bit ARM ve x86-64) kendiliğinden denenir.
- **Yıllar "Yıl ekle" ile açılır:** Yıllık Plan yalnız eklenen yılları gösterir. Yıl eklerken bütün oranlar ve isterseniz yeni kategoriler aynı pencerede girilir. Yıl eklenmediyse kayıt engellenmez; önceki yılın oranları geçici kullanılır ve ekranda yazar. Oran değişikliği yalnız o yılı etkiler.
- **Kategoriler ve gruplar sizin:** hazır kategoriler başlangıç olarak gelir; kategori ve grup eklenir, adı ve sırası değişir, kaldırılır. Kaydı olan kategori silinmez, pasifleşir.
- **Kişisel harcama sınırı:** her kategorinin bütçesi üyelere eşit bölünmüş gösterilir. Kişisel kategorilerde (Harçlık, Özel Hedefler gibi) herkes kendi sınırını, harcadığını ve kalanını Benim Sayfam'da görür. Özel Hedefler artık kişinin kendisi için yaptığı giderdir; payı yıl içinde birikir.
- **"Aile harcaması" kutusu kalktı:** harcamanın aileye mi kişiye mi ait olduğunu kategori belirler. Aile kasasından ödenen harcama her zaman ailenindir.
- **Aile Kasası'nda** yalnız sağlık/acil durum ve yatırım payı durur.
- **Yatırım akışı:** "Birikime / yatırıma ayır" işlemi bütçede o kalemde görünür. Yatırımlar sayfası ay ay ayrılanı, varlığa döneni ve bekleyeni gösterir; işlenmeyen tutar Genel Bakış'ta da hatırlatılır. Hesapta duran para "Nakit" varlığı olarak işlenebilir.
- **Kişisel yatırımlar** paylaşım açık olsa da yalnız sahibine ve yöneticiye görünür.
- Yatırım ya da birikim hesabından ödeme girerken hesaptaki nakit ve önce satış girmek gerekip gerekmediği yazar.
- "Kedi" kategorisi "Evcil Hayvan" oldu (kayıtlar korunur).
- **Ayarlar sayfası** (yalnız yönetici): sayfaları menüden kaldırma, oturum süresi, günlük kur alma, demo verisi, yedek ve geri yükleme.
- **Demo verisi** kurulumun ilk adımından ya da Ayarlar'dan açılır ve silinir. Ayrı bir veritabanındadır; kendi kayıtlarınıza dokunmaz. Örnek üyelere yöneticinin kendi şifresiyle girilir.
- **Şifreleme** (Ayarlar'dan açılır, kurulumda kapalıdır): kayıtlar ve yedekler AES-256 ile şifrelenir; yönetici şifresi ya da kurtarma anahtarıyla açılır. İkisi de kaybolursa kayıtlar geri gelmez.
- **Güvenlik:** kullanılmayan oturum kapanır (başlangıçta 12 saat); PIN'i olmayan üye ilk girişte yöneticinin verdiği 6 haneli kodu yazar; JSON dışa aktarmada PIN ve şifre özetleri yoktur; tarayıcıya güvenlik başlıkları gönderilir.
- **Kapsamlı inceleme (132 bulgu) düzeltmeleri:**
  - Hesaplar: iade, taksit, kart ekstresi, yıl kapanışı, yatırım nakdi ve bölünmüş harcamalardaki tutarsızlıklar giderildi.
  - Yatırımlar: yabancı para, bölünme/bedelsiz, eski fiyat uyarısı ve kur alma hataları düzeltildi.
  - Yedek: bozuk dosya sağlam yedeklerin yerine geçmez; kayıt dosyası açılamazsa uygulama yedekleri listeleyen bir sayfa açar.
  - Güvenlik: şifre sıfırlama tek kullanımlık kodla yapılır; kayıt dosyalarını başka bilgisayar kullanıcıları okuyamaz.
  - Ekranlar: çift basınca iki kayıt oluşmaz; yarım kalan form kapatılırken sorulur, oturum düşerse yazılanlar geri gelir; kategori seçilmeden kaydedilmez; sayfa ve ay adres çubuğunda durur, geri tuşu çalışır.
  - Vadesi gelen ödemede bu seferki tutar onaylamadan önce değiştirilebilir.
  - Telefon ve erişilebilirlik: tablolar ekrana sığar, kontrast ve klavye kullanımı iyileşti, raporlar yazdırılabilir.
  - Hız: işlem listesi sıkıştırılmış iner ve değişmediyse yeniden inmez; uzun geçmişte bakiyeler daha hızlı hesaplanır.
  - Aynı ad, büyük/küçük harf farkıyla ikinci kez eklenemez.
  - Docker ayarları `.env` dosyasına taşındı (`deployment/docker/README.md`).
- **İki yıllık kullanım denemelerinden çıkan düzeltmeler:**
  - Kurulumda borcu boş bırakılan kart da izlenir; önceden kart borcu net varlığa girmiyordu.
  - Aile ve Hesaplar sayfasındaki "Hesap ekle" düğmesinin yazısı kaybolmaz.
  - Hesap bakiyesi tutmuyorsa hesap penceresinde bugünkü gerçek tutar yazılarak düzeltilir.
  - "Kaydet ve yeni" ile fişler art arda girilir; uzak tarih ve hesabı eksiye düşürecek harcama kaydetmeden önce söylenir.
  - Yatırım hesabına bağlı hedef, hesaptaki parayla birlikte o hesaptan alınmış varlıkların değerini de sayar.
  - "Ay ay yatırım" tablosu hesaptan doğrudan ödenen kira ve borcu da gösterir. Satışta eldeki adet ve "Tümünü sat" görünür.
  - Aileden ayrılan ya da sonradan katılan üye, geçmiş ayların kişisel sınırını değiştirmez.
  - Yönetici PIN'i sıfırlayınca yanlış denemeden kalan bekleme süresi de biter. Şifreli yedeğin şifresi yazılırken ekranda görünmez.
  - Gelirsiz ayda bütçe yüzdesi yerine açıklama yazar; arama sonuçsuz kalırsa bütün aylarda arama önerilir.
- **Beş kişilik iki yıllık simülasyondan (55 bulgu) çıkan düzeltmeler:**
  - Eski bir kaydı düzeltmek bakılan ayı değiştirmez; kasa penceresi başka aya yazacaksa söyler.
  - "Pasifleştir" düğmesiyle ayrılan üyenin geliri de gelecek aydan itibaren bütçeden çıkar; açık oturumları kapanır.
  - Tekrar eden kaydın hesabı değiştirilebilir. Kapatılan hesaba bağlı kayıt, hesabı değiştirilene kadar yazılmaz.
  - İki kişi aynı anda "Kalanı dağıt" yaparsa ya da ödenmiş tekrar eden kaydı eski ekrandan düzenlerse ikinci kayıt oluşmaz.
  - Kapatılmayan geçen yıl Genel Bakış'ta hatırlatılır. Kapalı yıla gelir girilemez.
  - Kullanımdan kaldırılan kartın borcu ödenebilir ve toplamlarda durur. Borcuyla eklenen kartın ilk ödemesi zamanında hatırlatılır; önceki ekstreden kalan borç "gecikmiş" görünür.
  - Yatırım: dolar ve euro işlemi düzenlenirken fiyat silinmez; hesaptaki paradan büyük alım uyarılır; borsadan çıkan hisse 0 fiyatla kapatılır; elde kalan pasif varlığın fiyatı güncellenir.
  - Gizlilik: aile hedefine kişisel hesap bağlanamaz; kişisele çevrilen kategorinin tekrar eden kayıtları da gizlenir; bir kategoriyi aileye açmayı yalnız yönetici yapar.
  - Unutulan sekme, kullanılan sekmenin oturumunu kapatmaz. Gün olarak seçilen oturum süresi tarayıcı kapanınca da sürer. Giriş kodu 7 gün geçerlidir.
  - Açık kalan sayfa yeni aya kendiliğinden geçer. Kayıtlar okunamazsa boş rakam yerine uyarı ve yedekler gösterilir.
  - Raporda "en büyük harcamalar" listesinde kira tek satırdır. Üyeden üyeye verilen harçlık Benim Sayfam'daki "Gelirden kalan"a katılır.
  - Her ayın ilk yedeği 24 ay saklanır.
- **Yıl kapanışı:** sonraki yıla hiçbir bütçe tutarı geçmez (Özel Hedefler payı dahil). Yılı kapatırken harcanmayan ve yatırıma ayrılmamış para sorulur, 31 Aralık tarihiyle kapanan yılın birikimlerine aktarılır. Taksitler ve tekrar eden ödemeler sürer. Önceki sürümde kapatılmış yılların kalanı da artık bir sonraki yılın planına eklenmez.
- **Sınırlı üye** gelir, maaş, oran ve aile kategorilerini görmez; yalnız kendi sınırını tutar olarak görür. Yönetici üye penceresinden kişiye sabit aylık sınır yazabilir; kalan bütçe öteki üyelere bölünür.
- **Sayfa rehberi:** her sayfa ilk açılışta ne işe yaradığını ve ne yapılacağını anlatır; sağ üstteki "i" düğmesiyle yeniden açılır. Yönetici ilk kurulumda sırayla yapılacakları Genel Bakış'ta görür. Kullanım kılavuzu: `docs/kullanim-kilavuzu.md`.
- **Silineni geri alma:** silinen işlem (taksitli ve bölünmüş dahil) ekrandaki "Geri al" ile döner.
- **Hedefler:** ulaşılan hedef "Tamamlandı" ile kapatılır; parası sonradan harcansa da geçmişte tamamlanmış görünür.
- **Aile Kasası:** beklenen aylık katkı değişince önceki aylar eski tutarla karşılaştırılmaya devam eder.
- **Altın:** gram, çeyrek ve Altın S1 sertifikası hazır seçilir. Yahoo Finance'te Altın S1 bulunmadığı için yanlış "ALTINS1.IS" önerisi kaldırıldı; altın fiyatı elle girilir.
- Sabit harcama sınırları kategorinin bütçesini aşarsa kaydetmeden önce söylenir.
- **Telefon:** "Ana ekrana ekle" uygulamanın adı ve simgesiyle ekler.
- **Docker:** ev ağında HTTPS kurulumu (`compose.https.yaml`); sürüm yayınlanınca hazır imaj `ghcr.io` adresine konur.
- Uygulama MIT lisanslıdır.
- Şema sürümü 35.

## 1.14.0 (24 Aralık 2026)

- **Yönetici bir aile üyesidir:** ilk kurulumda adınızı ve şifrenizi yazarsınız; o üye "Yönetici" rolünü alır. İki kişi (örneğin eşler) yönetici olabilir; en az bir yönetici kalır. Yönetici paylaşım seçiminden bağımsız bütün kayıtları görür. Yönetici rolünü yalnız bir yönetici verir ve verirken o kişiye şifre belirler.
- Eski sürümden kalan, aileden bağımsız yönetici hesabı çalışmaya devam eder; bir üye yönetici yapıldıktan sonra "Aile ve Hesaplar" sayfasından kaldırılabilir.
- **Eklenen üye "Üye" rolüyle başlar** (önceden "Tam yetkili").
- **Docker:** `deployment/docker` klasörüyle ev sunucusunda servis olarak çalışır. Ağa açık serviste veriye girişsiz ulaşılamaz.
- Deneme ailesinde Elif ve Mert yöneticidir (şifre `aile1234`), Deniz PIN'le girer.
- Home Assistant'a depo adresi eklenerek kurulabilir (eklenti dosyaları depo kökünde).
- Şema sürümü 25.

## 1.13.0 (24 Aralık 2026)

- **Roller:** yönetici "Aile ve Hesaplar" sayfasında her üyeye bir rol verir. Rol; aile bütçesi ve gelirleri, aile kasası ve ortak hesapları, aile yatırımlarını görmeyi ve aile ayarlarını değiştirmeyi ayrı ayrı açar. Hazır roller: Tam yetkili, Üye, Sınırlı üye; yenisi açılabilir. "Aile ayarlarını değiştirebilir" kutusu kalktı: eskiden açık olan üye "Tam yetkili", kapalı olan "Üye" olur. Katılma isteği onaylanırken rol seçilir.
- Sınırlı üyenin menüsünde aileye ait sayfalar yoktur; açılış sayfası Benim Sayfam'dır ve vadesi gelen tekrar eden kaydını İşlemler sayfasından onaylar.
- **Düzeltme:** fiyat alma yanıtı ve portföydeki fiyat durumu, giriş yapan her üyeye bütün varlıkların adını (paylaşmayan üyeninkiler dahil) veriyordu.
- **Paylaşım tek anahtar:** her üye “Kayıtlarımı ailemle paylaşıyorum” anahtarını açar ya da kapatır. Kategori seçimi ve ayrı varlık seçimi kalktı. Eski kurulumda yalnız her şeyi açmış olan üye “paylaşıyor” sayılır.
- Ayarları yönetemeyen üye, ortak hesaptan ya da kasadan kendi adına yazılmış harcamayı düzeltebilir, iade alabilir ve silebilir.
- Grafik, paylaşılmayan harcamaların hangi gün yapıldığını artık göstermez; tutarlar günlere eşit dağıtılır.
- Kod konu dosyalarına bölündü (sunucu modülleri, `app/src/web/js/`).
- Şema sürümü 24.

## 1.12.0 (24 Aralık 2026)

Şema sürümü 22.

- Home Assistant eklentisi: `deployment/home-assistant-addon` klasörü ve paketleme betiği. Uygulama Home Assistant'ın içinde, yan menüden açılır
- PIN ve şifre denemelerinde bekleme süresi uzuyor: 5 yanlışta 1 dakika, sonra 5 dakika, 15 dakika, 1 saat

## 1.11.1 (24 Aralık 2026)

Şema sürümü 22. Baştan sona gözden geçirmede bulunanlar.

- Güvenlik: "aile ayarlarını değiştiremez" üye ailenin kayıtlarını silebiliyor ve değiştirebiliyor, kasadan kendi hesabına para aktarabiliyor, başkasının adına yazabiliyor ve kendi gelirini değiştirebiliyordu; bunların bir kısmı ekrandan da yapılabiliyordu. Artık yalnız kendi adına kayıt giriyor, yalnız kendi hesabındaki kayıtları değiştiriyor; ortak hesaptan ve kasadan yalnız harcama yazabiliyor, birikim hesaplarından yazamıyor
- Güvenlik: bir üyeye ait varlığın fiyatını yalnız sahibi (ve yönetici) girebiliyor; döviz kuru ve aile varlığının fiyatı aile ayarı yetkisi istiyor
- Üye kendini pasifleştiremiyor
- Düzeltme: yedek geri yüklendiği halde "Geri yüklenmedi, mevcut veriler değişmedi" yazıyordu
- Düzeltme: beklenmeyen biçimde gelen istekler yanıtsız kalıp bağlantıyı koparıyordu
- Uygulama günlerce açık kalsa da her günün yedeği alınıyor
- Yetkisiz üye ailenin yaklaşan ödemelerini görüyor ama kaydedemiyor; kullanamayacağı düğme ve bağlantılar gizli
- "Gelirden kalan" kutusu, kasadan alınan para hesaba katıldıysa bunu yazıyor

## 1.11.0 (24 Aralık 2026)

Şema sürümü 22.

- Aileden bağımsız yönetici hesabı: ilk açılışta kurulur, şifreyle girer, paylaşım seçiminden bağımsız bütün kayıtları görür
- Giriş ekranı: herkes adı ve PIN'iyle girer; PIN'i olmayan üye ilk girişte belirler
- Katılma isteği: giriş ekranından gönderilir, yönetici onaylar ya da reddeder
- Üye yetkisi: "Aile ayarlarını değiştirebilir" kapatılırsa üye yalnız kendi kayıtlarını değiştirir
- Yönetici üyelerin PIN'ini sıfırlar; şifresi unutulursa `server.py --yonetici-sifirla`
- Ekrandaki alanlara açıklama: bakiyeyi izle, kasa, birikim kutusu, işlem türü, kategori davranışı ve diğerleri
- Beklenen kasa katkısı, girildiği aydan itibaren geçerli; önceki aylar "eksik" sayılmaz
- Örnek aile baştan yazıldı: üç yıllık kayıt, gelir ve fiyat artışları, kapatılmış iki yıl, yatırımlar, hedefler, senaryolar, hazır kullanıcılar
- Telefonda menüdeki "Diğer" açık sayfayı gösterir; yıllık plan tabloları ekrana sığar
- Yatırım işlemleri listesi son 12 kaydı gösterir, gerisi "Tümünü göster" ile açılır
- Düzeltme: hedefi silme düğmesi olan sayfalarda oluşan betik hatası, uzun hesap listesinde kullanıcı değiştirme düğmesinin ekran dışına taşması, başka üyenin sayfasındaki "benim" başlıkları

## 1.10.0 (23 Aralık 2026)

Şema sürümü 21.

- Senaryoda "kimin geliri düşer" seçimi: bütün aile ya da tek üye (örn. yalnız o üyenin maaşı gider)
- Senaryoyu devreye alma ve çıkarma; devredeyken Genel Bakış bu ay harcananı senaryo sınırıyla, Senaryolar sayfası kategori kategori gösterir
- Örnek ailede tek üyelik ikinci bir senaryo

## 1.9.0 (23 Aralık 2026)

- Aile ve Hesaplar'da hesaplar ve kartlar türe göre gruplu, her grubun toplamıyla
- Artı bakiye yeşil, eksi bakiye ve kart borcu kırmızı

## 1.8.0 (23 Aralık 2026)

Şema sürümü 20.

- Yıllık Plan'da yıl seçme
- Kategori oranları yıla özel: bir yılda değiştirilen oran o yıldan itibaren geçerlidir, önceki yıllar değişmez
- Oranı önceki yıldan farklı olan kategoride geçen yılın oranı da görünür
- Oranların toplamı her yıl için ayrı ayrı %100'ü aşamaz; kapatılan yılın oranı değiştirilemez
- Telefonda plan tablosunda oran ve aylık hedef görünür

## 1.7.0 (23 Aralık 2026)

- Düzeltme: TEFAS, Yahoo Finance ve CoinGecko'dan fiyat hiç alınamıyordu (istek başlığında Türkçe harf vardı, istek gönderilmeden düşüyordu)
- "Varlık ekle" penceresinde ilk alım: adet, birim fiyat, tarih, komisyon; alım geçersizse varlık da eklenmez
- Bağlı hesabın ne yaptığı ve alımın hesap bakiyesine etkisi pencerede yazar; yeni varlık yatırım birikiminin hesabına bağlı gelir
- "Fiyatı dene": kaydetmeden kaynaktaki kodu kontrol eder; "ALTIN.S1" yazılınca ALTINS1.IS önerilir
- Yatırımlar sayfasında "Yatırılmayı bekleyen" tutar
- Telefonda Yatırımlar sayfasının yana taşması giderildi

## 1.6.0 (23 Aralık 2026)

- Hedefler sayfasında aile hedefleri, kendi hedefleriniz ve paylaşan üyelerin hedefleri ayrı, her grubun toplamıyla
- Her hedefte biriken tutarın nereden okunduğu yazar
- Bütçedeki "Özel Hedefler" payı ile hedeflerin bu ay istediği tutarın karşılaştırması

## 1.5.0 (23 Aralık 2026)

Şema sürümü 19.

- Aile Kasası'nda sağlık, yatırım ve hedef birikimleri: güncel tutar, aile yatırımları, bu ay ve bu yıl ayrılan, plana göre durum
- "Kalanı dağıt": kasadaki parayı tek seferde birikim hesaplarına aktarma; bu ay eksik kalan paylar önerilir
- Aile hesabı bir birikim kutusuna bağlanabilir (Aile ve Hesaplar)

## 1.4.0 (23 Aralık 2026)

Şema sürümü 18; eski veritabanları açılışta yedeklenip kendiliğinden taşınır.

- Açılışta "kim kullanıyor" ekranı; isteğe bağlı 4-8 rakamlı PIN, yöneticinin PIN sıfırlaması ve `server.py --pin-sifirla "Ad"`
- Aile harcaması ve kişisel harcama ayrımı; kira, mutfak, fatura gibi kategoriler baştan aile harcaması sayılır
- Kişisel harcama satırlarını paylaşmak kişinin seçimi: hiç, seçilen kategoriler ya da hepsi; paylaşılmayanlar aylık kategori toplamı olarak görünür
- Genel Bakış'ta "kim nereye harcadı" tablosu
- Benim Sayfam ve Kartlar giriş yapanın; başkasının birikim, yatırım, hedef ve kartları yalnız o isterse görünür; birden çok kart ayrı ayrı seçilir
- Başka üyenin kayıtlarını yalnız kendisi değiştirir; dışa aktarma ve geri yükleme yalnız yöneticiye açık

## 1.3.0 (23 Aralık 2026)

Şema sürümü 17; eski veritabanları açılışta yedeklenip kendiliğinden taşınır.

- Yeni arayüz: Tabler üzerine yan menülü tasarım, güne göre gruplanan işlem listesi, telefonda alt menü
- İşlemlerde arama ve hesap, üye, kategori, tür, tarih, tutar filtreleri
- Kartlar sayfası: hesap kesim dönemi, son ekstre, limit, dönem grafiği ve kategori kırılımı
- Taksitli alışveriş
- Aile Kasası: katkılar, beklenen tutar, kasadan çıkanlar, altı aylık döküm
- Birikim hedefleri
- Benim Sayfam: kişi bazında gelir, harcama, kasaya katkı, varlıklar, kartlar, hedefler
- Dolu deneme verisi: `python app/src/server/demo.py`; Windows'ta `DENE.bat` dosyasına çift tıklamak yeterli

## 1.2.0 (23 Aralık 2026)

- Fon fiyatları TEFAS'tan, hisse ve ETF fiyatları Yahoo Finance'ten, kripto fiyatları CoinGecko'dan alınır; kaynak ve kod varlık başına seçilir (#16)
- Otomatik fiyatlar 6 ondalığa kadar gösterilir ve hesaplanır
- Düzeltme: kurulum sihirbazında "İleri" düğmesi ilk kayıttan sonra kapalı kalıyordu

## 1.1.0 (23 Aralık 2026)

- Merkez Bankası günlük döviz kurları (USD, EUR, GBP) kendiliğinden alınır; elle girilen kur korunur (#15)

## 1.0.0 (23 Aralık 2026)

İlk tam sürüm. Şema sürümü 11; eski veritabanları açılışta yedeklenip kendiliğinden taşınır.

- Aile adı ve ilk kurulum (#12)
- Yıllık raporlar ve CSV (#13)
- Bölünmüş işlem ve iade (#11)
- Gelir düşüşü senaryoları (#10)
- Yatırım kayıtları: alım, satım, temettü, masraf, elle fiyat ve kur (#9)
- Kart ödeme günü hatırlatması (#8)
- Beklenen ve gerçekleşen gelir (#7)
- Yıl kapanışı ve yıllık plan (#6)
- Yedek, dışa aktarma ve geri yükleme (#5)
- Tekrar eden işlemler (#4)
- Hesap bakiyeleri ve kart borcu (#3)
- Üye, hesap ve kategori tabloları; ekrandan yönetim (#2)
- Kalan bütçe, düzenleme, transfer hedefi ve sürümlü şema düzeltmeleri (#1)
