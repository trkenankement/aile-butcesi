# Mimari ve veri modeli taslağı

## Şu an: masaüstünde yerel uygulama

- Uygulama kodu bu masaüstü klasöründe geliştirilir.
- İlk sürüm bilgisayarda yerel web uygulaması olarak çalışır; arayüz tarayıcıda `localhost` üzerinden açılır.
- Arayüz masaüstü ve telefon ekranlarına uyumlu tasarlanır. İlk testte uygulama aynı bilgisayarda denenir; ağdan telefon erişimi ayrıca kararlaştırılır.
- Yerel geliştirme sırasında Docker, Home Assistant OS, Ingress veya HA add-on kullanılmaz.
- Tek aile ve düşük eşzamanlı kullanım için SQLite yeterlidir.
- Veritabanı yolu `AILE_BUTCESI_DATA_DIR` ortam değişkeniyle seçilir; verilmezse `local-data/` kullanılır. İleride HA add-on'da `/data` verilir. Port `AILE_BUTCESI_PORT` ile değiştirilebilir (varsayılan 8765).
- Şema `app/migrations/NNN_*.sql` dosyalarıyla sürümlenir. Sunucu açılışta sırası gelmemiş dosyaları uygular ve sürümü SQLite `PRAGMA user_version` alanında tutar. Var olan yerel veritabanı silinmeden yeni sürüme taşınır.
- Sunucu yalnız `127.0.0.1` adresini dinler ve `Host` başlığı yerel ad değilse isteği 421 ile reddeder (DNS rebinding koruması). Telefondan erişim kararlaştırılırsa ek adlar `AILE_BUTCESI_ALLOWED_HOSTS` ile verilir.
- İlk veriler sentetik olur. Gerçek kayıtlar kod dizininden ayrı tutulur.

Bu yaklaşım, finans kurallarını HA bağımlılığı olmadan denemeyi sağlar. Sonradan dağıtım biçimi değişse de domain/hesaplama kodunun yeniden yazılması gerekmez.

## Daha sonra: Home Assistant dağıtımı

Gereksinimler ve yerel prototip doğrulanırsa uygulama HA OS için ARM64 uyumlu container/add-on olarak paketlenebilir. HA Ingress, kalıcı `/data`, yedekleme ve Supervisor davranışları o aşamada ayrıca test edilir. Bu klasör yalnızca gelecekteki dağıtım yeridir; şu an kullanılmaz.

## Hedef klasörler

```text
Aile Bütçesi/
├── docs/
├── app/
│   ├── src/domain/       # Finans kuralları ve hesaplamalar
│   ├── src/server/       # API, doğrulama, erişim kontrolü
│   ├── src/web/          # Mobil uyumlu kullanıcı arayüzü
│   ├── migrations/       # Sürümlü veritabanı şeması
│   └── tests/            # Hesaplama ve API testleri
├── local-data/           # Yerel SQLite ve geliştirme yedekleri
├── sample-data/          # Sentetik test girdileri
└── deployment/
    └── home-assistant-addon/  # Yalnız sonraki dağıtım aşaması
```

## Kavramsal veri modeli

```text
Household
├── Member
│   ├── IncomeRule / IncomeEntry
│   ├── Account / Card
│   └── VisibilityPreference
├── CategoryGroup
│   └── Category (owner, type, percentage, scenario behavior)
├── AnnualPlan (year, expected income, status/version)
│   ├── CategoryAllocation (annual target, monthly baseline)
│   └── Scenario (income change + category adjustments)
├── Transaction (income, expense, transfer, investment)
├── Valuation (price, currency, provider, quoted_at, fetched_at, freshness)
├── FXRate (base/quote currency, rate, provider, quoted_at, fetched_at)
└── YearEndClose (unused category budget → investment allocation)
```

Piyasa verisi için sunucu tarafında sağlayıcı adaptörü kullanılır; arayüz sağlayıcının API'sini doğrudan çağırmaz. Normalleştirilmiş kotasyon kaydı sağlayıcı sembolünü, borsa/işlem çiftini, fiyat para birimini, kaynak fiyat zamanını ve çekilme zamanını taşır. İlk değerleme hedefi hisse piyasalarında günlük kapanış, kriptoda seçilen kotasyon kaynağının son fiyatıdır. Eski fiyatlar silinmez veya yeni fiyat gibi gösterilmez; son başarılı değer eski olarak etiketlenir. USD/EUR varlıkların TRY karşılığı ayrı FX kotasyonuyla hesaplanır.

Sağlayıcı kararı, gerçek portföy sembollerinin ABD, Avrupa, XIST/BIST ve kripto kapsamı; fiyat gecikmesi; kişisel kullanım/görüntüleme lisansı; çağrı kotası ve ücret doğrulandıktan sonra verilir. İlk aday Twelve Data'dır: yayınlanan listesi Borsa İstanbul'u XIST koduyla EOD olarak gösteriyor; Avrupa pazarlarının gecikme ve plan koşulları borsaya göre değişiyor. Bu liste her sembol için veri erişimini veya lisans uygunluğunu garanti etmez.

## Doğruluk kuralları

- Transfer hesap bakiyelerini değiştirir, gelir/gider toplamını değiştirmez.
- Kredi kartı harcaması giderdir; kart ödemesi ikinci gider değildir.
- Rezerv ve yatırım tahsisi tüketim gideri olmaz.
- Yatırım alımı nakit ile varlık arasındaki dağılımı değiştirir, işlem anında net varlığı azaltmaz.
- Yüzde dağıtımındaki yuvarlama farkı raporlanır; toplam tahsis geliri aşmaz.
- Yıllık plan sürümlenir; geçmiş aylar yeni kurallar yüzünden sessizce değişmez.
- Kullanılmış kategori silinmez, pasifleştirilir.

## Veri güvenliği

- İlk aşamada uygulama yalnızca masaüstü bilgisayarda yerel çalışır.
- Yerel veritabanı `local-data/` altında; bu klasör `.gitignore` ile dışarıda tutulur.
- Loglara finansal tutar ve açıklama yazılmaz.
- Piyasa verisi API anahtarları sunucu tarafındaki gizli ayarlarda tutulur; loglara anahtar veya tam sağlayıcı yanıtı yazılmaz.
- CSV dışa aktarımı kullanıcı tarafından başlatılır.
- İleride HA'ya geçerken veritabanı taşınması ve yedekleme ayrıca tasarlanır.
