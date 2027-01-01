# Aile Bütçesi 3.0.1 — hesap ve kayıt incelemesi

## Düzeltme ve doğrulama

Güncel ana dalın `b2b8213` sürümünde 10 hesap testinin 5’i başarısız oldu. Düzeltmeden sonra 10’u da geçti. [Hesap testleri](../app/tests/test_ledger_reconciliation.py) dört davranışı denetliyor.

- Açılış bakiyesi, hesaplara ve net varlığa açılış günü eklenir.
- İleri tarihli iade, bakiye takibi açık ve kapalı kartlarda ancak iade günü kullanılabilir limiti artırır. İleri tarihli taksitler limiti kullanmaya devam eder.
- Kartın açılış borcu, açılış gününden önce ekstreye ve kullanılan limite yansımaz.
- Açılıştan önce bugünkü tutarı değiştirme isteği reddedilir. Açılış bakiyesi korunur.

[Türkçe ve İngilizce form testleri](../app/tests/ekran/transaction-retry.test.mjs) yanıt kaybolduğunda yeniden gönderilen giderin yalnızca bir kez kaydedildiğini denetler.

## İlk inceleme kaydı

Aşağıdaki bulgular ve sayılar düzeltmeden önceki sürüme aittir.

1 Ocak 2027 · [Ana dal 9ff869f](https://github.com/trkenankement/aile-butcesi/commit/9ff869ff8b89834ee66f37b11c826117295a8636) · Şema 47 · Windows, Python 3.12.10, Node.js 26.15.1

**İki yeni test başarısız oldu.** Aynı ay içinde ileride açılacak bir hesap bugünkü net varlığı, ileri tarihli bir iade de bugünkü kullanılabilir kart limitini yükseltiyor. Her iki durumda da tutar, beklenen tarihten önce ekranda kullanılabilir görünüyor. Denemeler geçici veritabanlarında yapıldı. Gerçek bir ailenin kaydı veya canlı Home Assistant kurulumu kullanılmadı.

## Sonuçlar

| Deneme | Geçti | Başarısız | Atlandı |
|---|---:|---:|---:|
| Mevcut Python paketi | 517 | 0 | 9 |
| Yeni hesap ve kayıt testleri | 5 | 2 | 0 |
| JavaScript birim testleri | 51 | 0 | 0 |
| Yerel HTTP sunucusu ve jsdom, ikisi yeni | 11 | 0 | 0 |
| **Toplam** | **584** | **2** | **9** |

Python için önce mevcut 526 test, sonra yeni 7 test ayrı çalıştırıldı. jsdom toplamı son çalıştırmayı içerir. Önceki koşular tekrar sayılmadı. Sekiz Home Assistant yedekleme testi ve bir SIGTERM testi Windows'ta atlandı. Uygulamanın 36 JavaScript dosyası ayrıca sözdizimi denetiminden geçti. Tam Linux eklenti kurulumu ve harici Chromium betikleri çalıştırılmadı.

## 1. Açılış günü gelmeden bakiye görünüyor

**Öncelik yüksek.** 500,00 TL bakiyeli banka hesabı varken 16 Aralık 2026 açılış tarihli, 123,45 TL bakiyeli ikinci hesabı ekle. Değerleme günü 15 Aralık olsun.

| 15 Aralık sorgusu | Beklenen | Gözlenen |
|---|---:|---:|
| Tarihe göre hesaplanan yeni hesap bakiyesi | 0,00 TL | 0,00 TL |
| Tek hesap bakiyesi | 0,00 TL | 123,45 TL |
| Ayarlar yanıtındaki hesap bakiyesi | 0,00 TL | 123,45 TL |
| Net varlık | 500,00 TL | 623,45 TL |

16 Aralık'ta dört hesap da beklenen sonucu veriyor. [Tarih bazlı hesap](../app/src/server/currency_projection.py#L133) açılış öncesi sıfır döndürüyor. [Tek hesap](../app/src/server/balances.py#L69) ve [toplu ayarlar](../app/src/server/family.py#L92) hareketleri süzdükten sonra açılış bakiyesini koşulsuz ekliyor. [Net varlık](../app/src/server/networth.py#L40) ilk tarihi aya indirgediği için aynı ayın ileriki günlerini ayırt edemiyor. [Kasa özeti](../app/src/server/balances.py#L276) ise tam tarihi karşılaştırıyor.

Önerilen düzeltme, açılış gününü hem tekil hem toplu bakiyede aynı kuralla denetlemek ve net varlık noktasına yalnız açılmış hesapları eklemek. Açılış gününü dahil et, önceki gün toplamı ve yeni başlayan hesaplar listesini değiştirme. Bakiye takibi kapalı hesaplarda mevcut boş değer anlamını koru. [Yeniden üretim testi](../app/tests/test_ledger_reconciliation.py#L173)

## 2. Gelecek iade bugünkü limiti yükseltiyor

**Öncelik yüksek.** 200,00 TL limitli kartla 31 Ocak'ta 100,01 TL alışveriş yap. 2 Şubat tarihli 30,01 TL iadeyi kaydet. 1 Şubat'ta beklenen kullanılabilir limit 99,99 TL iken ayarlar yanıtı 130,00 TL veriyor. 2 Şubat'ta 130,00 TL doğru. Beklenti, ileri tarihli bir alacağın gerçekleşmeden harcanabilir sayılmamasına dayanıyor.

[İade](../app/src/server/ledger.py#L100) negatif gider olarak saklanıyor. [Kart özeti](../app/src/server/balances.py#L108) ileri tarihli taksitleri hesaplarken aynı toplama negatif giderleri de katıyor. [Kartlar](../app/src/web/js/cards.js#L53) ve [harcama uyarısı](../app/src/web/js/entry.js#L401) bu değeri kullanıyor. Örnekte 110 TL'lik bir gider için kullanıcı limit aşımı uyarısını kaçırabilir.

Önerilen düzeltme, ileri tarihte limit ayıran pozitif hareketleri gerçekleşen iadelerden ayrı toplamak. Ekstredeki gerçekleşmiş iadeleri koru. Bakiye takibi kapalı kartın hesaplama yolunu ayrıca doğrula. [Yeniden üretim testi](../app/tests/test_ledger_reconciliation.py#L101)

## Kodun ve verinin izlediği yol

Graphify ile kod ve SQL dosyaları yerel olarak ayrıştırıldı. Testler dahil 3.216 düğüm ve 8.420 bağlantı bulundu. Bağlantıların 7.951'i doğrudan çıkarıldı, 469'u çıkarıma dayanıyor. Bunlar test kapsamı yüzdeleri değildir. Olay dinleyicileri ve dinamik HTTP uçları ayrıca kaynakta incelendi. Özellikle yeni jsdom dosyasında ayrıştırıcı ayrı bir sembol bulamadığı için davranış gerçek isteklerle doğrulandı.

| Akış | Değerlendirme |
|---|---|
| Form → HTTP → SQLite | [Form](../app/src/web/js/navigation.js#L124) çift gönderimi durduruyor. [İstek anahtarı](../app/src/web/session.js#L36) içerik aynı kaldıkça yeniden kullanılabiliyor. [Sunucu](../app/src/server/web.py#L941) SQLite yazma işlemini başlatıp önce kayıtlı yanıta bakıyor. [Bellek sınırı](../app/src/server/once.py) 900 saniye ve 500 yanıt. Yeniden başlatma sonrasında aynı korumanın süreceği varsayılmamalı. |
| Yazma → grup → geri alma | [apply_write](../app/src/server/writes.py#L65) sürüm ve kayıt kurallarını ortak noktada uyguluyor. [Taksit](../app/src/server/ledger.py#L347) tek alışverişten çok sayıda gider üretiyor. [Geri alma](../app/src/server/undo.py#L135) grup ve iade bağlarını yeniden kurarken sürümü artırıyor. |
| Hesaplar → değerleme | [Hareket geçmişi](../app/src/server/balances.py#L14) hesapları 400'lük gruplarda okuyor. Net varlık 24 aylık pencereyi o günkü kurlarla hesaplıyor. Ayarlar ve net varlığın açılış tutarını ayrı yerlerde eklemesi ilk bulgunun nedenini açıklıyor. |
| Tekrar kuralı → hareket | [Kural](../app/src/server/ledger.py#L402) ayın asıl gününü ve sürümü taşıyor. Eski ekranın yeni vadeyi yanlışlıkla tüketmemesi için aynı tarih ve sürümle tekrar gönderim sınandı. |
| Şema → yedek | [Geçişler](../app/src/server/db.py#L183) dosya numarasını SQLite sürümüyle karşılaştırıyor. Depoda 46 adet SQL geçiş dosyası var ve son sürüm 47. 41 numaralı dosya yok. Yedekleme ve göç için mevcut testler kullanıldı. |

## Dokuz yeni denemenin kapsamı

| Senaryo | Gözlenen sonuç |
|---|---|
| 31 Ocak'ta 100,01 TL, üç taksit | 33,35 + 33,33 + 33,33 TL. 29 Şubat dahil altı tarihte limit, ekstre ve net varlık uzlaştı. |
| Kart ödemesi ardından kısmi iade | 70 TL ödeme nakdi ve borcu eşit azalttı. 30,01 TL iade kalan borcu kapattı. |
| Orta taksitten silip geri alma | Üç taksit ve iade bağlantısı döndü. Eski düzenleme 409, ikinci geri alma 410 aldı. |
| İleri tarihli iade | Limit bir gün erken arttı. |
| USD transferi ve yeniden değerleme | 10 USD alındı. Ocak ve şubat sonları 500,00 TL kaldı. Martta yarım kuruş yukarı yuvarlanarak 530,01 TL oldu. Nisan kuru mart değerine taşınmadı. |
| 31'inde yinelenen ve şubatta değişen kural | Eski atlama reddedildi. 29 Şubat atlandı. 31 Mart bir kez işlendi ve kural sona erdi. |
| Yarın açılacak hesap | Açılış tutarı bugünkü toplama erken girdi. |
| Türkçe gider formu | 123,45 TL giderde ilk başarılı yanıt düşürüldü. Taslak korundu ve tekrar denemede tek kayıt kaldı. |
| İngilizce gider formu | 123.45 girişi aynı kuruş tutarına dönüştü. Hata mesajı, aynı anahtar ve tek bakiye düşüşü doğrulandı. |

[Python testleri](../app/tests/test_ledger_reconciliation.py) ve [iki dilde form testleri](../app/tests/ekran/transaction-retry.test.mjs) deponun mevcut test keşif düzenini kullanıyor. İki başarısızlık atlama veya beklenen hata olarak işaretlenmedi.

## Görsel kontrol

Codex uygulama içi tarayıcısında geçici örnek aileyle 390 × 844 görünüm kullanıldı. Genel Bakış ve Kartlar sayfalarında içerik genişliği ve kaydırma genişliği 375'er piksel, işlem penceresinde 322'şer pikseldi. Yatay taşma gözlenmedi. Tutar alanı otomatik odaklandı ve Escape odağı açan düğmeye döndürdü. Bu ekran boyutunda Kaydet düğmesi ikinci satıra iniyor. Gerçek telefon klavyesi ve başka ekran genişlikleri denenmedi.

## Yeniden çalıştırma

Depo kökünde Python bağımlılıkları kurulu bir ortamla PowerShell üzerinden çalıştır. İlk Python komutu 10 hesap testini, ikincisi tüm Python testlerini çalıştırır.

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHON = (Get-Command python).Source
python -m unittest discover -s app/tests -p test_ledger_reconciliation.py -v
python -m unittest discover -s app/tests -v
node --test app/tests/web.test.mjs
npm ci --ignore-scripts --no-audit --no-fund --prefix app/tests/ekran
npm test --prefix app/tests/ekran
```
