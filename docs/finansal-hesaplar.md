# Bütçe ve net varlık hesapları

Bütçe, hesap bakiyesi ve portföy incelemesi 2.1.8 sürümünde yapıldı; o değişiklik veritabanı şemasını, dışa aktarma biçimini ve ekranları korudu. Faiz bölümleri sonraki sürümlerde eklendi.

## Referanslardan alınan kararlar

| İncelenen kaynak | Aile Bütçesi'ndeki karşılığı |
|---|---|
| [Actual Budget · tutarın tamsayı gösterimi](https://github.com/actualbudget/actual/blob/91cc5b4b8bf684da45771080185f5bcb02435580/packages/loot-core/src/shared/util.ts) | Dağıtımda tutar kuruş, oran baz puandır. Aylık bütçe, yıllık plan, plan önizlemesi ve kasa aynı arayüz hesabını kullanır. |
| [Firefly III · dönem başı ve sonu hesap bakiyeleri](https://github.com/firefly-iii/firefly-iii/blob/6534e32814746d805f75b5839fdfee974dd19068/app/Repositories/Account/AccountTasker.php) | Hesap hareketleri toplu okunur. Transferin iki tarafı için de ilgili hesabın kendi açılış tarihi geçerlidir. |
| [Sure · net varlık serisi](https://github.com/we-promise/sure/blob/848e6282014cbbe9e20a6d8270a69d0a2a99739b/app/models/balance_sheet/net_worth_series_builder.rb) | Görülebilen hesaplar geçmiş hesaplanmadan önce seçilir. Aile ve kişisel toplamlar aynı ay sonu bakiyelerinden üretilir. |
| [Wealthfolio · portföy hesaplama mimarisi](https://github.com/wealthfolio/wealthfolio/blob/9de018c185a27e31bad5def2b023323004baf166/docs/architecture/portfolio-engine.md) | İşlemlerin adet ve maliyete etkisi ile o güne ait değerleme ayrı adımlardır. Tek günlük portföy ve 24 aylık grafik aynı kuralları çalıştırır. |
| [Ghostfolio · tarih bazında piyasa verileri](https://github.com/ghostfolio/ghostfolio/blob/c0db7a11cfe70b8708d1660a1c99eb565b8a42ce/apps/api/src/services/portfolio/calculator/portfolio-calculator.ts) | Fiyat ve kur her değerleme günü için ayrı seçilir. Bir sonraki günün kuru geçmiş günün son kur alanına giremez. |

## Korunan kurallar

- Gelir 1 kuruş, harcama ve birikim oranları %50 ise iki kalemden yalnız biri 1 kuruş alır. Kalan kuruşlar kesir büyüklüğüne göre, eşitlikte kategori sırasıyla dağıtılır. Oranlar %100'ün altındaysa yalnız oranların toplamına düşen tutar dağıtılır.
- Yıllık plan beklenen geliri, kapanış gerçekleşen bütçe içi geliri kullanır. Kişisel sınırlar hesaplanırken önce o ay kategoriye ayrılan kuruştan sabit sınırlar düşülür. Üye başına eşit sınır en yakın kuruşa yuvarlanır. Kapatılan yıllarda kaydedilmiş toplamlar ve sınırlar korunur.
- Net varlıkta ilk gösterilen aydan önceki hareketler açılış bakiyesine eklenir. Sonraki her ay yalnız o ayın net hareketi eklenir. Hesaplar en fazla 400'lük gruplar halinde okunur.
- Portföy işlemleri tarih ve kayıt kimliği sırasıyla işlenir. Gelecekteki işlemler kayıt sayısına dahildir, adet ve maliyete günü geldiğinde yansır. Aynı günün piyasa fiyatı işlem fiyatına göre önceliklidir. Bölünme yalnız daha eski fiyatı düzeltir.
- Piyasa değerlemesi (güncel portföy ve geçmiş net varlık), adet × hassas birim fiyat × kur çarpımını ara yuvarlama yapmadan aile para birimindeki en yakın kuruşa yuvarlar; yarımlar sıfırdan uzağa yuvarlanır. Alım, satım, masraf, temettü ve onlara bağlı gerçek hesap hareketleri kendi varlık para birimindeki nakit tutar hesabını korur. Portföy toplamı her varlığın aile para biriminde kuruşa yuvarlanmış, ekranda görünen değerlerinin toplamıdır; kalemler ikinci kez topluca yuvarlanmaz. İki ayrı 0,4 kuruşluk varlık kalemi 0 + 0 kuruş gösterir. Kullanılabilir kur bulunamazsa değer hesaplanmaz; işlem gününün kuru yalnız o gün ve sonrasında, daha yeni bir kur yoksa kullanılır. Bu nedenle aynı fiyattaki piyasa değerinin kaydedilmiş alış maliyetinden küçük bir yuvarlama farkı olabilir.
- Hesaplama durumu istek bitince bırakılır. Geçmiş bir işlem değiştirildiğinde sonraki istek güncel kayıtları okur.

## Doğrulama

Yerel karşılaştırmada aynı geçici SQLite verisiyle `net_worth` çağrıldı. Ocak 2025 ile Aralık 2026 arasında hesaba bağlı olmayan 30 USD fonu, fon başına her ay dört alım, bir aylık fiyat ve her ay bir USD kuru kullanıldı. Son gün 15 Aralık 2026 idi. Sorgular SQLite izleme geri çağrısıyla sayıldı. Süre ölçümünde izleme kapalıydı. İlk çağrıdan sonra yedi çalıştırmanın ortancası alındı.

| Ölçüm | 2.1.8 | İnceleme dalı |
|---|---:|---:|
| SQL sorgusu | 2.234 | 7 |
| Ortanca süre | 808 ms | yaklaşık 20 ms |

Her iki sonuçtaki tüm aylık alanlar eşleşti. Bu süreler örnek veri ve yerel bilgisayar içindir. Hesap hareketleri de izleniyorsa her hesap grubu için iki sorgu daha çalışır.

Tekrar denemek için depo kökünde aşağıdaki komutlar çalıştırılabilir.

```sh
python -m unittest discover -s app/tests -p test_financial_consistency.py
python -m unittest discover -s app/tests -p test_rules.py
node --test app/tests/web.test.mjs
```

### İsteğe bağlı basit faiz tahakkuku

Kullanıcı kişisel ve bakiyesi izlenen banka/birikim hesabı veya kredi kartında anapara, yıllık oran, 360/365/366 gün esası, başlangıç ve bitiş tarihini seçer. Vadeli hesap için isteğe bağlı stopaj oranı vardır. Varsayılan kapalı; banka/yasal oran öngörülmez. Aile kasası, sahipsiz ve bağlı yatırımı olan vadeli hesaplar kapsam dışıdır.

Başlangıç dahil, bitiş hariç; vadenin ötesinde faiz birikmez. Vadeli faiz = anapara × oran × gün / gün esası; her günün bakiyesi anaparayı karşılamalıdır. Kart için başlangıçtaki gecikmiş eski ekstre anaparası üst sınırdır. Başlangıçtan sonra ödeme, gelir ve iade bu anaparayı azaltır, yeni harcama artırmaz. Yalnız basit faiz ve eski borca önce ödeme varsayımı desteklenir; gecikmiş ekstrenin kesim tarihine dahil olan geçmiş kart faizi konservatif olarak yeni uygun anaparadan çıkarılır; henüz vadesi gelmemiş ekstredeki faiz ikinci kez düşülmez, otomatik bileşik faiz yapılmaz. Değişken faiz ve anapara değişimini sözleşmeye göre otomatik yeniden bölme desteklenmez.

Tahmin bakiyeyi değiştirmez. Kullanıcı uygun gider/ek gelir kategorisini seçip güncel önizlemeyi açıkça onaylarsa sunucu hesabı, sahibini, yetkiyi, açık yılı, kuralları ve tutarı yeniden doğrular ve aynı işlemin tek kayıt olmasını sağlar. Kart faizi kart hesabına gider, vadeli faiz ise stopaj düşülmüş net ek gelir (bütçe dışı) olarak bugün kaydedilir. Brüt, stopaj, net ve kullanılan parametreler kayıtla bağlı kalır. Kapalı yıllara veya açılış öncesine geriye dönük otomatik kayıt yoktur. Bir dönem kaydedildikten sonra yeni dönem kuralı gerekir; çakışan döneme, yinelenen onaya ve eski önizlemeye kayıt açılamaz. Onaylanmış faiz kaydı doğrudan silinemez/düzenlenemez. Yanlış kayıt için ayrı düzeltme politikası gerekir; bileşik faiz, otomatik geçmiş tahakkuk yazımı ve çoklu para birimi entegrasyonu kapsam dışıdır. Faiz kuralı/kaydı varsa aile para birimi değiştirilemez.

#### İsteğe bağlı otomatik kayıt

Her etkin basit faiz kuralı için hesabın giriş yapmış sahibi, uygun kategoriyi seçerek ayrı bir açık onay verir. Varsayılan kapalıdır; eski kurallar ve uygulama içinden geri yüklenen yedekler kendiliğinden etkinleşmez. Onay yalnız gelecekteki tek bir vade içindir. Vade gününden başlayarak en fazla yedi gün gecikmeli çalışır; gerçek kayıt günü kullanılır. Uygulama kapalıysa/şifreliyse bekler; süre aşılırsa ya da finansal kural, hesap, üye veya kategori değiştirilirse yeni otomatik kayıt yapılmaz. Yetersiz/geçersiz anapara, sıfır net tutar veya kapalı yıl kaydı engeller. Elle onaylı kayıt aynı dönemin otomatik kaydını tamamlar ve çift kayda izin verilmez. Defterde otomatik/elle kayıt ve otomatik onayı veren üye ile tarih korunur; yedek geri yüklemesi yerel otomatik onayları etkinleştirmez. Bileşik/değişken oran, kendiliğinden yinelenen vade veya otomatik geçmişe yazım desteklenmez.
