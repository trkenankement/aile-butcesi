# İş akışları

Uygulama Home Assistant eklentisi, Docker servisi ya da Windows programı olarak çalışır; kullanıcı bilgisayarın ya da telefonun tarayıcısından açar.

## İlk kurulum

1. Uygulama kurulur ve açılır; ilk açan kişi yönetici olur.
2. Aile adı yazılır. Ailenin para birimi Ayarlar'dan seçilir (TL, ABD doları, euro ya da sterlin).
3. Üyeler eklenir.
4. Kategori grupları ve varsayılan kategoriler oluşturulur.
5. Her kategoriye tip, sahiplik, oran ve senaryo davranışı atanır.
6. Nakit/banka/yatırım hesapları ve kartlar eklenir.
7. Gelecek yıl için gelir tahminleri girilir ve yıllık plan taslağı hazırlanır.

## Kullanıcılar ve roller

1. Uygulamayı ilk açan kişi adını ve şifresini yazar; o adla aile üyesi olur ve "Yönetici" rolünü alır.
2. Yönetici üyeleri ekler ya da kişi giriş ekranından katılma isteği yollar. Yeni üye "Üye" rolüyle başlar.
3. Yönetici her üyeye bir rol verir: rol, aile bütçesinin, kasanın ve yatırımların görülüp görülmeyeceğini ve ayarların değiştirilip değiştirilemeyeceğini belirler. İsterse ikinci bir üyeye (örneğin eşine) şifre belirleyerek "Yönetici" rolünü verir.
4. Yönetici şifresiyle, diğer üyeler PIN'iyle girer; menüde yalnız rolünün açtığı sayfalar görünür.
5. Üye kendi kayıtlarını ailesiyle paylaşıp paylaşmayacağını tek anahtarla seçer; yöneticiler her durumda görür.

## Maaş ve ek gelir

1. Üyeye düzenli gelir ve geçerlilik aralığı tanımlanır.
2. Beklenen gelir plan ekranında görünür.
3. Maaş geldiğinde gerçekleşen tutar kaydedilir; beklenenden farkı gösterilir.
4. Ek gelir üyeye ve gerçekleştiği aya eklenir.
5. Her gerçekleşen gelir kategori oranlarıyla bütçeye tahsis edilir.

## Harcama ve kart

1. Tarih, tutar, kategori ve işlem türü girilir.
2. Ödeyen üye ve kullanılan kart/nakit seçilir.
3. Kategori gerçekleşeni ve hesap izleniyorsa gerçek bakiye güncellenir.
4. Kredi kartı alışverişi gider, ekstre ödemesi transfer olarak kaydedilir.
5. Kalan bütçe ve limit aşımı gösterilir.

## Rezerv ve yatırım

1. Kategoriye aylık tasarruf/yatırım tahsisi hesaplanır.
2. Tahsis bütçede görünür, gider raporuna girmez.
3. Gerçekten hesaplar arasında para taşınırsa transfer kaydedilir.
4. Gerçek yatırım alımı yapılırsa varlık, adet, fiyat, masraf ve hesap girilir.
5. Güncel değer fiyat tarihiyle birlikte gösterilir.

## İşsizlik/gelir düşüşü senaryosu

1. Temel planın kopyası oluşturulur.
2. Beklenen gelir azaltılır.
3. Kategoriye göre koru/kıs/durdur davranışı uygulanır.
4. Aylık açık/fazla ve kategori farkları temel planla karşılaştırılır.
5. Senaryo ana planı değiştirmez.

Önerilen renk anlamı: yeşil = koru, turuncu = belirli oran/tutar azalt, kırmızı = durdur. Renk ve davranış kullanıcı tarafından değiştirilebilir.

## Yıl sonu

1. Gelir ve işlemler gözden geçirilir.
2. Kategori tahsisi ile gerçekleşen harcama farkı hesaplanır.
3. Yıl kapatılırken harcanmayan ve ayrılmamış para sorulur; onaylanan tutar 31 Aralık tarihli transferle o yılın birikimine aktarılır.
4. Sonraki yıla bütçe tutarı geçmez; taksitler ve tekrar eden ödemeler sürer.
5. Eski yıl raporu korunur; yeni yıl "Yıl ekle" ile açılır.

## Daha sonraki dağıtım akışı

Home Assistant eklentisi hazırdır (eklenti dosyaları depo kökünde, kurulum `deployment/home-assistant-addon`). Gerçek bir Home Assistant cihazında (ARM64 ya da x86-64) imaj, Ingress, kalıcı veri dizini ve Home Assistant yedekleri ayrıca denenmelidir.

## İş akış matrisi

| İşlem | Bütçe etkisi | Gerçek hesap etkisi | Gider raporu |
|---|---|---|---|
| Maaş/ek gelir | Geliri artırır, kategori oranlarıyla tahsis eder | Gelirin alındığı hesap artar (hesap takibi açıksa) | Hayır |
| Kategori harcaması | Kategori gerçekleşeni artar | Ödeme hesabı azalır | Evet |
| Kişisel hesaptan ortak hesaba transfer | Tahsis değişmez | Kaynak azalır, hedef artar | Hayır |
| Acil durum rezerv tahsisi | Rezerv hedefine tahsis ekler | Gerçek aktarım yoksa değişmez | Hayır |
| Yatırım hesabına transfer | Ayrılan tutarı yatırıma hazırlar | Nakit azalır, yatırım hesabı artar | Hayır |
| Varlık alımı | Portföy kaydı güncellenir | Nakit/varlık dağılımı değişir | Hayır |
| Burs ödemesi | Burs bütçesi azalır | Ödeme hesabı azalır | Evet |
| Yıl sonu kalan aktarımı | Kapanan yılın yatırımına ayrılmış sayılır | Kaynak hesap azalır, birikim hesabı artar | Hayır |
