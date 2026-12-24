# Kod sağlamlığı ve hız

Testler, hatalı istekler, büyük veride hız, bakım. 8 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| K-01 | Orta | Kesin | Her küçük kayıttan sonra bütün geçmiş yeniden indiriliyor | Sürüyor |
| K-02 | Orta | Kesin | Arayüzün otomatik testi yok; sunucuda da bazı kurallar bozulsa testler fark etmiyor | Sürüyor |
| K-03 | Düşük | Kesin | Bakiye hesapları kayıt sayısıyla orantısız yavaşlıyor; bir dizin eksik | Sürüyor |
| K-04 | Düşük | Kesin | Sayfa her açılışta 1,1 MB'lık arayüz dosyasını baştan indiriyor | Sürüyor |
| K-05 | Düşük | Kesin | Birkaç bozuk istek 400 yerine 500 dönüyor; adlara görünmez karakter girebiliyor | Sürüyor |
| K-06 | Düşük | Kesin | Yarım kalan bağlantılar sunucuda süresiz bekliyor | Sürüyor |
| K-07 | Düşük | Kesin | Geç gelen eski yanıt yeni listeyi ezebiliyor | Sürüyor |
| K-08 | Düşük | Görüş | Aynı kural sunucuda ve arayüzde ayrı ayrı yazılı; büyük işlevler değişikliği zorlaştırıyor | Sürüyor |

## Orta önem

### K-01: Her küçük kayıttan sonra bütün geçmiş yeniden indiriliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Tek harcama eklemek ya da üye adını düzeltmek, bütün yılların kayıtlarını tekrar indirtir; ekran da iki kez baştan çizilir. Telefon verisiyle ve Raspberry Pi'de yavaşlar.

**Neden:** `/api/transactions` sayfalama, tarih aralığı ve "şu andan beri" bilgisi tanımıyor. `refreshAfterSettingsChange` ekranı `loadPersistedTransactions` içinde bir kez, sonunda bir kez daha çiziyor; `api/years/YIL/close` da bu yüzden iki kez isteniyor.

**Nerede:** app/src/server/web.py:440-448; app/src/web/js/settings.js:294-299, js/core.js:188-218

**Nasıl denendi:** Örnek ailenin çoğaltılmış verisiyle tarayıcıda ölçüldü (4 çekirdekli bilgisayar; parantez içi, işlemci dörtte bir hıza indirilince):

| İşlem sayısı | İşlem listesi | Ayarlar | Açılışta inen | Açılış | Kayıttan sonra tazeleme |
|---|---|---|---|---|---|
| 5.000 | 61 ms, 2,3 MB | 112 ms | 3,6 MB | 0,7-0,9 sn (1,9-2,8) | 0,7 sn (2,7) |
| 20.000 | 447 ms, 9,2 MB | 589 ms | 10,5 MB | 1,6-1,8 sn (3,7-3,8) | 1,7 sn (3,8) |
| 50.000 | 703 ms, 23 MB | 1.580 ms | 24,4 MB | 2,5-2,6 sn | 2,6 sn |

Raporlar 50.000 işlemde 92 ms, portföy 7 ms: sorun yok. Raspberry Pi'de denenmedi; kaba tahminle sunucu süreleri 3-5 kat uzar. Ölçümler ±%50 oynayabilir.

**Öneri:** Önce ucuz adımlar: ikinci çizimi kaldırmak, yanıtı gzip'lemek, yazma yanıtında değişen satırı döndürüp yalnız onu güncellemek. Sonra yıl bazında yükleme (madde 21); toplamlar ve iade/taksit bağları sunucudan gelmeli.

**İş listesi:** planlı: madde 21 (liste); her kayıttan sonraki tam tazeleme ve çift çizim yazmıyor.

### K-02: Arayüzün otomatik testi yok; sunucuda da bazı kurallar bozulsa testler fark etmiyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 5.338 satır JS için hiç test, sözdizimi ya da statik denetim çalışmıyor. Bütçe tabanı, oran seçimi, senaryo, tutar okuma gibi hesaplar yalnız orada. P-01, E-02, E-03, E-04, K-07, Y-17 bu yüzden görünmemiş.

**Neden:** Testler yalnız Python tarafında. Sunucu satır kapsaması iyi (%91,4) ama şunlar hiç çalışmıyor: `db.daily_backup`, `server.run` ve günlük yedek döngüsü, `--pin-sifirla`, `demo.py`, statik dosya sunumu, gerçek indirme işlevleri, eski yönetici hesabının şifre değişikliği, `check_family_settings` içinde varlık/işlem/hedef birikimi dalları (access.py:449-475).

**Nerede:** app/tests/, .github/workflows/surum.yml:36-37

**Nasıl denendi:** Satır kapsaması ölçüldü. Ayrıca 25 kritik satır tek tek bozulup testler çalıştırıldı: 21'i yakalandı, dördü bütün testlerle de kaçtı:
  1. `ledger.py:248`: sonraki taksitlerin kapalı yıla yazılması
  2. `balances.py:77-78`: kesim **günündeki** kart ödemesinin yeni ekstreye sayılması
  3. `access.py:556`: gizli harcamaların aya göre ayrılması
  4. `backup.py:169`: geri yüklemeden sonra oturumların düşürülmesi

**Öneri:** Bu dört satıra birer test. JS için kurulum istemeyen ilk adım: saf hesapları (core.js, budget.js, `parseAmount`, `parseDecimal`) `node --test` ile denemek ve CI'da `node --check`. Ardından işlem ekle, düzenle, sil ve vade onayı için kısa bir tarayıcı testi.

## Düşük önem

### K-03: Bakiye hesapları kayıt sayısıyla orantısız yavaşlıyor; bir dizin eksik

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Ayar yanıtı 5 binde 0,1 sn iken 50 binde 1,6-3,6 sn olur; bu yanıt her kayıttan sonra beklenir.

**Neden:** Kasa dökümü her ay ve her kasa hesabı için bakiyeyi baştan toplar (180 ay × hesap sayısı kadar tam sorgu). Sorgu `account_id = ? OR target_account_id = ?`; ikincisinin dizini olmadığından tarih dizini üzerinden bütün satırlar gezilir.

**Nerede:** app/src/server/balances.py:12-21 ve 167-176; app/migrations/002-003 (`target_account_id` dizini yok)

**Nasıl denendi:** 50.000 işlemlik yapay veride ölçüldü; iki dizin eklenince ayar yanıtı 3,6 saniyeden 2,5 saniyeye indi. Örnek ailenin 20.000 işlemlik kopyasında 0,71 saniyeden 0,22 saniyeye.

**Öneri:** Asıl kazanç ay sonu bakiyesini tek sorguda aylık toplamlardan biriktirmek; yanında bu iki dizin (göç gerekir). `load_settings` içindeki "kullanıldı mı" sorgusu işlem ve birikim satırları için de tek tek çalışıyor; toplu yapılabilir.

### K-04: Sayfa her açılışta 1,1 MB'lık arayüz dosyasını baştan indiriyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yenilemede de ilk açılış kadar veri iner; telefonla ev dışından açanda belirgindir.

**Neden:** `Cache-Control: no-cache` var ama ETag ya da Last-Modified yok; tarayıcı "değişti mi" diye soramıyor. Sıkıştırma da yok.

**Nerede:** app/src/server/web.py:513-519

**Nasıl denendi:** 23 dosya 1.160 KB (`tabler.min.css` 754 KB). Tarayıcı "değişti mi" diye sorsa da yanıt yine tam dosya. Sıkıştırılsa 204 KB olurdu.

**Öneri:** Dosya özetinden ETag ve 304; metin dosyalarına ve büyük JSON'a gzip (standart kitaplık yeter).

### K-05: Birkaç bozuk istek 400 yerine 500 dönüyor; adlara görünmez karakter girebiliyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Arayüzden ulaşılmaz; veri bozulmaz, yazma geri alınır. Günlükte "beklenmeyen hata" görünür. Yapıştırılan metindeki NUL, satır sonu ya da sıfır genişlikli boşluk başlık ve ad olarak kaydolur; görünmez adlı üye eklenebilir.

**Neden:** `read_json_body` yalnız `JSONDecodeError` yakalıyor; 4.300 basamağı aşan sayı `ValueError`, derin iç içe dizi `RecursionError`, vekil karakter `UnicodeEncodeError` veriyor. İki yerde `Content-Length` korumasız `int()` ile okunuyor. `GET http://[` isteğinde hata yakalayıcının kendi `urlparse` çağrısı da patladığından yanıt hiç gitmiyor. `clean_name` yalnız boşluk ve uzunluğa bakıyor.

**Nerede:** app/src/server/web.py:44-55, 239, 334-338, 369, 385, 422-425; fields.py:67-70

**Nasıl denendi:** 34 yazma isteğinin her alanına yaklaşık 30 bozuk değer gönderildi (6.357 istek); 500 yalnız bu üç türde çıktı.

**Öneri:** Gövde okumada `(ValueError, RecursionError)` yakalansın, `Content-Length` tek işlevden okunsun, metin alanlarında denetim ve vekil karakterler reddedilsin.

### K-06: Yarım kalan bağlantılar sunucuda süresiz bekliyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Bağlantısı koparılmadan yarıda kalan her istek bir iş parçacığını süresiz tutar. Kopan bağlantı da günlüğe 53 satır hata dökümü yazar.

**Neden:** `BaseHTTPRequestHandler.timeout` varsayılanı `None`; iş parçacığı sayısı sınırsız; `ConnectionError` yeniden yükseltilince `socketserver` dökümü basıyor.

**Nerede:** app/src/server/web.py:59 (`timeout` tanımsız), 422, 644; server.py:51

**Nasıl denendi:** 200 yarım istekten 10 saniye sonra 200 bekleyen iş parçacığı vardı.

**Öneri:** `timeout = 30` (geri yükleme için daha uzun); `ConnectionError` ve zaman aşımı tek satır yazılsın.

**İş listesi:** planlı: madde 19 (genel).

### K-07: Geç gelen eski yanıt yeni listeyi ezebiliyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yavaş ağda iki tazeleme çakışırsa yeni girilen kayıt listeden kaybolur; sayfa yenilenince geri gelir. Kullanıcı yeniden girebilir.

**Neden:** Rapor ve yıl sonu isteklerinde sıra numarası var (`reportRequest`, `yearCloseRequest`); işlem, ayar ve portföy isteklerinde yok.

**Nerede:** app/src/web/js/core.js:177-224, js/invest.js:119-127

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: geciktirilen eski yanıt gelince yeni kayıt listeden kayboldu.

**Öneri:** Aynı sıra numarası kalıbı üç yükleyiciye de konsun ya da tek bir "tazele" kuyruğu kullanılsın.

### K-08: Aynı kural sunucuda ve arayüzde ayrı ayrı yazılı; büyük işlevler değişikliği zorlaştırıyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Bugün yanlış sonuç üreten tek örnek G-11; öbürleri değişiklik yapılırken ayrışma riski.

**Neden:**

- **Yinelenen kurallar:** yetki (access.py ile session.js:9-41), yıl oranı (plan.py:24 ile budget.js:10-20), beklenen gelir (family.py:63 ile core.js:130 ve me.js:116), gelir × oran (plan.py:72'de Python `round`, başka yerde `div_round`, JS'te ondalıklı sayı), tutar okuma (entry.js:84 ile invest.js:311).
  - **Karmaşıklık** (yaklaşık dal sayısı): `check_write` 72, `apply_write` 67 (128 satır), `validate_transaction` 54, `openSettingsDialog` 74, ayar formunun gönderimi 54, `openInvestDialog` 41, işlem formunun gönderimi 39.
  - **Ortak genel alan:** 20 dosyada (icons.js ve session.js dahil) 371 genel ad ve 34 değişen genel değişken. Bugün çakışan ad, tanımsız ad ya da kullanılmayan genel ad yok; ama sıra yalnız `index.html`'de duruyor ve yeni bir dosya sessizce bir adı ezebilir. `data.js` adı yıl kapanışı, yedek, açılış ve bütün olay bağlamalarını taşıyor.
  - **Türler:** Python'da tür notları var ama denetleyen araç yok; satırlar `dict[str, object]` olarak dolaştığından denetim de az şey yakalar. P-04 tam bu yüzden olmuş (kural, işlem yerine geçmiş).
  - **Belge farkı:** mimari belge "en çok 20 bekleyen istek" diyor, kod 10 (config.py:72). `.gitignore` satır sonları karışık (19 satırın 14'ü CRLF), `.gitattributes` yok.

**Nasıl denendi:** Kod tarandı (söz dizimi ağacı ve ESLint).

**Öneri:** Sırayla: (1) sunucu kayıt başına `can_edit`/`can_spend` ve yıl başına geçerli oranları göndersin, arayüzdeki kopyalar silinsin; (2) `check_write` kaynak başına küçük işlevlere ayrılsın; (3) formlar için ortak "gönder, kilitle, tazele" yardımcısı (E-03, E-04, K-07'yi birlikte çözer); (4) JS dosyaları zamanla `type="module"` olsun; (5) `.gitattributes` ile CRLF kuralı yazılsın.
