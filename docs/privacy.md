# Gizlilik politikası / Privacy policy

1 Ocak 2027 · Aile Bütçesi 3.0.0

## Kayıtlarınız nerede tutulur?

Aile Bütçesi, girdiğiniz üye adlarını, hesapları, para hareketlerini, bütçe planlarını ve yatırım bilgilerini çalıştığı cihazdaki SQLite veritabanında tutar. Uygulama banka hesabınıza bağlanmaz. Proje geliştiricisine kullanım istatistiği veya bütçe kayıtları göndermez. Kod imzalama işlemi sırasında kişisel bütçe dosyalarınız kullanılmaz.

Sunucu günlükleri bağlantı adresini, istek yolunu ve yanıt durumunu içerebilir. Günlükleri paylaşmadan önce kişisel bilgileri kaldırın.

Windows paketinde veritabanı, yerel günlükler ve yedekler `%LOCALAPPDATA%\AileButcesi` klasöründedir. Docker ve Home Assistant kurulumlarında veri dizini `/data` yolundadır. Home Assistant yedekleri uygulama verilerini içerebilir. Yedeklerin nereye kopyalandığı kullandığınız sistemin ayarlarına bağlıdır.

- Uygulamadaki roller ve paylaşım ayarları aile üyelerinin erişimini belirler. Yönetici tüm kayıtları görebilir. İsteğe bağlı otomatik faiz onayı cihazda kalır; uygulama içinden yedek geri yüklemek bu onayı kapatır. Home Assistant yedeği ya da veri klasörünün kopyası geri konursa onay o günkü haliyle döner.
- Tarayıcı oturum çerezi kullanır. Dil ve tema gibi tercihler cihazda saklanır. İşlem taslağı ve geçici giriş bilgileri sekme belleğinde tutulabilir. Paylaşılan cihazda oturumu kapatın ve sekmeyi kapatın.
- Veritabanı ve yedek şifrelemesi isteğe bağlıdır. JSON, CSV ve Excel (XLSX) dışa aktarma dosyaları şifrelenmez.
- Windows uygulamasını kaldırmak kayıtları ve yedekleri silmez. Tüm verileri silmek isterseniz uygulamayı kapattıktan sonra veri klasörünü, ayrıca sakladığınız kopyaları ve tarayıcıdaki site verilerini de yönetmeniz gerekir.

## Ağ bağlantıları

Windows paketinde standart açılışta sunucu yalnızca bu bilgisayardan erişilir. Ev ağı seçeneği aynı ağdaki cihazların giriş sayfasına ulaşmasını sağlar. Bu bağlantı HTTP kullanır. Yalnızca güvendiğiniz ağda etkinleştirin.

Windows paketi varsayılan olarak internetten piyasa verisi almaz. [`--piyasa` seçeneği](../deployment/windows/README.md) o çalıştırma için sorgulara izin verir. Docker, Home Assistant ve doğrudan kaynak koddan çalıştırmada piyasa bağlantıları varsayılan olarak açıktır. Günlük yenileme açıksa girişten sonra sorgular yapılabilir. Elle güncelleme, fiyat kaynağını deneme, bir varlığa kaynak seçme ve enflasyon verisi isteme de bağlantı başlatabilir.

| Kaynak ve gizlilik bildirimi | İstenen bilgi |
| --- | --- |
| [TCMB](https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Bottom+Menu/Diger/KisiselVerilerinKorunmasi) | Döviz kurları ve enflasyon tabloları |
| [TEFAS / Takasbank](https://www.tefas.gov.tr/tr/kisisel-verilerin-korunmasi) | Fon koduna göre fiyat |
| [Yahoo Finance](https://legal.yahoo.com/us/en/yahoo/privacy/index.html) | Hisse veya ETF sembolüne göre fiyat |
| [CoinGecko](https://www.coingecko.com/en/privacy) | Kripto varlık kimliği ve para birimine göre fiyat |

Kaynaklar isteğin geldiği IP adresini ve uygulamanın gönderdiği istemci bilgilerini görebilir. Sorgulanan sembol veya kod hangi varlıkla ilgilendiğinizi gösterebilir. Uygulama bu sorgulara üye adlarını, hesap bakiyelerini, sahip olduğunuz miktarları veya işlem geçmişini eklemez.

## English summary

Aile Bütçesi stores household data and backups on your computer or home server. It does not send financial records or analytics to the developer or to a code signing service. Access depends on household roles and sharing settings. The browser stores a session cookie, preferences and temporary form data. Database encryption is optional. JSON, CSV and Excel (XLSX) exports are unencrypted. Uninstalling the Windows app leaves your records and backups in place.

The Windows launcher defaults to local access with online market data disabled. Local network access and market queries are separate options. Server deployments allow market queries by default. When enabled, requests to the providers listed above can disclose your IP address, client information, asset codes and currency, without sending balances, holdings or transaction history.

For general questions, use [GitHub Issues](https://github.com/trkenankement/aile-butcesi/issues). Never post private records, backups, passwords or recovery keys in a public issue.
