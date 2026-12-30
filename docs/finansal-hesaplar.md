# Bütçe ve net varlık hesapları

Bu inceleme 2.1.8 sürümündeki bütçe, hesap bakiyesi ve portföy hesaplarını kapsar. Veritabanı şeması, dışa aktarma biçimi ve ekranlar korunur.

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

### İsteğe bağlı faiz tahmini (taslak)

Bakiye izlenen banka/birikim hesabı veya kredi kartında kullanıcı sabit anapara, yıllık oran, 360/365/366 gün esası, başlangıç ve bitiş tarihlerini seçer. Vadeli hesap için isteğe bağlı stopaj oranı vardır. Eski ve yeni hesaplarda kural varsayılan olarak kapalıdır; banka/yasal oran öngörülmez.

Basit faiz = anapara × yıllık oran × geçen gün / gün esası. Başlangıç günü 0 gün, bitiş ve sonrasında vade günü sayısı sabit kalır; stopaj hesaplanan brüt kuruşa uygulanır ve net değer brütten düşülür. Faiz tahmini deftere, hesap bakiyesine veya kapalı yıl raporuna yazılmaz. Kısmi ödeme, değişen anapara, bileşik faiz veya birden çok dönem otomatik izlenmez; kullanıcı kuralı günceller. Doğrulanmış bankacılık faizi, tahakkuk onayı ve yinelenmeyen defter kaydı bu taslağın kapsamı dışındadır.
