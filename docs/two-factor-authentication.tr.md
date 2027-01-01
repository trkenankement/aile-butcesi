# İki adımlı giriş ve güvenlik olayları

[English](two-factor-authentication.md) | [Türkçe](two-factor-authentication.tr.md)

## Kullanım

Benim Sayfam > İki adımlı giriş bölümünden açın. Önce mevcut PIN'iniz ya da yönetici şifreniz istenir. Telefonunuzdaki doğrulama uygulamasına QR kodunu okutun (ya da anahtarı elle ekleyin), sonra uygulamanın altı haneli kodunu girin. Kurulum ancak bu doğrulama başarılı olunca etkinleşir. Uygulama doğrulama kodu üretmek için internete bağlanmaz.

2FA, yönetici rolündeki aile üyeleri dahil kendi PIN ya da şifresi olan aile üyelerinde kullanılabilir. Eski sürümlerden kalan ayrı yönetici hesabı giriş yapmaya ve yetkili üye işlemlerine devam eder, fakat kendi 2FA kaydı açamaz. Yönetici olarak 2FA kullanmak için bir aile üyesine Yönetici rolü verip o üyeyle giriş yapın; yeni hesabın girişini ve 2FA kurulumunu doğruladıktan sonra eski ayrı hesabı kaldırabilirsiniz.

Yedek kodları bir kez görebilirsiniz; güvenli bir konumda saklayın. Her kod tek kullanımlıktır. Kodları yenilemek eski kodları geçersiz kılar. Telefon ve kodlar kaybolursa yetkili yönetici, Aile ve Hesaplar sayfasından başka bir üyenin ikinci faktörünü kaldırabilir. Kendi ikinci faktörünüzü kapatırken mevcut PIN/şifre ile geçerli doğrulama veya yedek kod gerekir. Yerel yönetici kurtarma yolunu yalnız kurulum sahibi kullanmalıdır.

İki adımlı giriş açıkken PIN/şifre doğrulanmadan doğrulama kodu sorulmaz. PIN ile OTP deneme sınırları ayrıdır. Geçerli zaman dilimindeki kod da tekrar kullanılamaz. İkinci faktörü açtığınızda veya kapattığınızda diğer oturumlarınız kapanır; doğrulamayı yapan mevcut oturumunuz sürer. Yedek kodları yenilemek yalnız eski yedek kodları geçersiz kılar, hâlihazırda doğrulanmış oturumları kapatmaz. Başka bir üye için yönetici kurtarma işlemi yapılırsa o üyenin tüm oturumları kapanır; yeniden giriş gerekir. Bu özellik oturumların mevcut bellekte saklanma davranışını değiştirmez; sunucu yeniden başladığında yeniden giriş yapılır.

## Güvenlik kaydı

Ayarlar > Güvenlik kaydı alanı yalnız yetkili yöneticiye erişilebilir. Giriş, kilitlenme, rol, kimlik doğrulama ve yedek işlemlerinin zamanı, ilgili üye, işlemi yapan kişi ve cihaz bilgisi kaydedilir. Tutarlar, PIN/şifre, TOTP anahtarı veya yedek kodun kendisi yazılmaz. Son olaylar sınırlı tutulur; çok sayıda yanlış giriş denemesi diğer olayları silemez.

## Veriler ve yedekler

TOTP anahtarı doğrulama için yerel veritabanında durur; yedek kodların yalnız özeti saklanır. Veritabanı şifreli değilse cihaz dosyalarına erişimi olan kişilerden koruma amacıyla Ayarlar'dan veri şifrelemesini açmak önerilir. JSON dışa aktarma ve indirilen şifresiz yedek kopyasında ikinci faktörler ve güvenlik olayları bulunmaz. Yerel otomatik yedekler ve şifreli yerel yedek paketi mevcut şifreli saklama düzenini korur; normal geri yükleme hedef cihazdaki ikinci faktörleri ve güvenlik geçmişini değiştirmez. Cihaz artık açılamıyorsa kurtarma yolunda sağlam yedek ve yönetici kurtarma anahtarı gerekebilir.

Bu özellik ayrı bir güvenlik işlevi; veri şifrelemesi veya güncelleme yedeğinin yerine geçmez.