# Yatırım

Varlıklar, alım satım, fiyat ve kur kaynakları. 18 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| Y-01 | Yüksek | Kesin | Fon ve ucuz kripto alımı gerçek fiyatıyla girilemiyor (en çok 2 ondalık) | Sürüyor |
| Y-02 | Orta | Kesin | Noktayla yazılan üç ondalıklı sayı 1000 katı kaydediliyor (0.016 → 16) | Sürüyor |
| Y-03 | Orta | Kesin | İleri tarihli alım ya da satış portföye hemen, hesaba günü gelince yansıyor | Sürüyor |
| Y-04 | Orta | Kesin | Yanlış girilen yatırım işlemi düzeltilemiyor; sonrasında satış varsa silinemiyor da | Sürüyor |
| Y-05 | Orta | Kesin | Pasifleştirilen varlık listeden kayboluyor, geri açılamıyor, adı yeniden kullanılamıyor | Sürüyor |
| Y-06 | Orta | Kesin | Bedelsiz ve hisse bölünmesi işlenemiyor; portföy zararda görünüyor | Sürüyor |
| Y-07 | Orta | Kesin | Sahibi ya da hesabı pasif olan varlık düzenlenince sahibi siliniyor ya da kayıt hep reddediliyor | Sürüyor |
| Y-08 | Orta | Kesin | "Üye" ve "Sınırlı üye" kendi varlığını eklerken yanıltıcı bir yetki hatası alıyor | Sürüyor |
| Y-09 | Düşük | Kesin | Kasadaki döviz sürekli "fiyat eski" diyor; kuru eski olan varlıkta da hangisinin eski olduğu yazmıyor | Sürüyor |
| Y-10 | Düşük | Kesin | Fiyat alınırken bir varlık silinirse o turdaki bütün fiyatlar kayboluyor ve "veritabanı meşgul" deniyor | Sürüyor |
| Y-11 | Düşük | Kesin | Yavaş bir fiyat kaynağı bütün fiyatları sıraya sokuyor; toplam süre sınırı yok | Sürüyor |
| Y-12 | Düşük | Kesin | TEFAS, CoinGecko ve Merkez Bankası isteği reddedince "ulaşılamadı, interneti kontrol edin" deniyor; eksik bültende hiç uyarı yok | Sürüyor |
| Y-13 | Düşük | Kesin | Yeni eklenen varlığın fiyatı 3 saate kadar gelmiyor | Sürüyor |
| Y-14 | Düşük | Kesin | Aynı gün alım ve satışta sonuç, hangi kaydın önce yazıldığına bağlı | Sürüyor |
| Y-15 | Düşük | Kesin | Yahoo kod önerisi parite ve sınıflı hisselerde yanlış kod dolduruyor | Sürüyor |
| Y-16 | Düşük | Kesin | Yetkisiz üyede "Her gün kendiliğinden al" kutusu açık duruyor ama hep hata veriyor | Sürüyor |
| Y-17 | Düşük | Kesin | Yatırımlar yüklenemeyince "Henüz varlık yok" yazıyor | Sürüyor |
| Y-18 | Düşük | Görüş | Gram ve çeyrek altın için fiyat kaynağı yok; altın sertifikası kendiliğinden önerilmiyor | Sürüyor |

## Yüksek önem

### Y-01: Fon ve ucuz kripto alımı gerçek fiyatıyla girilemiyor (en çok 2 ondalık)

**Yüksek** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kaynaktan gelen fiyat 6-10 ondalıkla saklanıyor, alım/satım fiyatı ise yalnız 2 ondalık. Kullanıcı "Fiyatı dene" ile ₺0,034567 sonucunu görüyor, aynı sayıyı "Birim alış fiyatı"na yazınca "İlk alım için adet, birim fiyat ve tarihi girin, ya da boş bırakın" uyarısını alıyor. Uyarı asıl nedeni (en çok 2 ondalık) söylemiyor. 0,03 yazarsa 34.567 TL'lik alım 30.000 TL kaydediliyor: 4.567 TL sahte kâr, bağlı hesapta 4.567 TL fazla para. 3,456789 TL'lik fonda hata küçüktür (binde 1). Fiyatı 1 kuruşun altındaki kripto hiç girilemez. Aynı sınır elle fiyat girişinde ve "104,2375" gibi ortalama gerçekleşme fiyatlarında da var.

**Neden:** 013 göçü `asset_prices`'a `price_e10` ekledi; `investment_trades` kuruşta kaldı, toplam tutar da ayrıca girilemiyor.

**Nerede:** app/src/web/js/invest.js:319 (`toMinor`), 479-489, 517; app/src/server/investments.py:117-118; app/migrations/008_investments.sql (`investment_trades.price_minor`)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi ve doğrudan isteklerle: 34.567 TL'lik alım 30.000 TL kaydoldu, ekranda 4.567 TL sahte kâr çıktı; bağlı hesapta da aynı tutar fazla kaldı.

**Öneri:** İşleme `price_e10` sütunu eklemek (göç) ya da formda "Toplam tutar" alanı açıp maliyeti ondan almak; fiyat kutularını 10 ondalığa kadar kabul etmek; uyarıda hangi alanın neden geçersiz olduğunu yazmak.

## Orta önem

### Y-02: Noktayla yazılan üç ondalıklı sayı 1000 katı kaydediliyor (0.016 → 16)

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Borsadan ya da İngilizce bir uygulamadan kopyalanan "0.125" BTC, 125 BTC olarak kaydoluyor; "42.123" kuru 42.123 TL/USD oluyor. "0.12", "0.1250" ve "42.1234" doğru okunduğu için kural kullanıcıya tutarsız görünür. Ayrıca "1,234.5" sessizce 1,2345 olur. Alım penceresinde toplam yazıyor (fark edilebilir), ama "Alım / satım gir" penceresinde kurun TL etkisi hiç gösterilmiyor; "Fiyat / kur gir"de de özet yok ve kur bütün aileyi etkiler.

**Neden:** `^\d{1,3}(\.\d{3})+$` deseni baştaki 0'ı ve tek grubu da binlik ayırıcı sayıyor.

**Nerede:** app/src/web/js/invest.js:311-320 (aynı kural app/src/web/js/entry.js:84-91)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: "0.125" 125, "42.123" 42.123 (kırk iki bin) olarak kaydedildi; "42.1234" doğru okundu.

**Öneri:** 0 ile başlayan sayıyı ondalık say. Adet ve kur alanlarında tek noktalı 3 haneyi belirsiz kabul edip sor ya da "125 adet, 42.123 TL" diye geri yaz. İşlem ve kur pencerelerine TL toplamı koy; kuru son bilinen kurdan çok farklıysa uyar.

### Y-03: İleri tarihli alım ya da satış portföye hemen, hesaba günü gelince yansıyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yılı yanlış yazılan (2027) bir alım net varlığı o an artırır; ileri tarihli satışta varlık bugünden kaybolur, parası görünmez. İleri tarihli alım varken bugünkü internet fiyatı da kullanılmaz, eski işlem fiyatı "eski" uyarısı olmadan kalır ("Son fiyat 25 Ara 2027").

**Neden:** `investment_cash` işlemleri `trade_date <= today` ile süzüyor, `portfolio` süzmüyor. Son işlem tarihi gelecekte olunca gerçek fiyat "eski" sayılıyor.

**Nerede:** app/src/server/investments.py:116 (`future_ok=True`), 184-185 (`today` süzgeci yok); karşıtı 258-265; app/src/web/index.html:675 (`trade-date` için üst sınır yok, `first-date`'te var)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi ve doğrudan isteklerle: ileri tarihli alım net varlığı o an 100.000'den 130.000'e çıkardı, ileri tarihli satış 100.500'den 97.000'e düşürdü.

**Öneri:** Portföyü de bugüne kadar olan işlemlerle hesapla (eldeki adet denetimi hepsine baksın) ya da işlem tarihini bugünle sınırla.

**İş listesi:** listede yok (madde 32 ile birlikte ele alınabilir).

### Y-04: Yanlış girilen yatırım işlemi düzeltilemiyor; sonrasında satış varsa silinemiyor da

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** İşlem satırında yalnız "Sil" var. Eski bir alımın fiyatı yanlışsa ve sonradan satış yapıldıysa silme "satış, o tarihte eldeki adetten fazla" diye reddediliyor. Kullanıcı bütün satışları silip hepsini yeniden yazmak zorunda. İşleme yazılan "Not" da hiçbir yerde görünmüyor.

**Neden:** Arayüz yalnız POST ve DELETE gönderiyor; `trade.note` hiç okunmuyor.

**Nerede:** app/src/web/js/invest.js:275-295, 482-501; sunucuda düzeltme hazır: app/src/server/writes.py (`PUT /api/trades/{id}`)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: satırda düzenleme düğmesi yok, girilen not sayfada görünmüyor. Sunucu düzeltme isteğini (PUT) doğru işliyor, yani eksik olan yalnız ekran.

**Öneri:** Satıra "Düzenle" koyup aynı pencereyi doldurarak `PUT` göndermek; notu satırda göstermek.

### Y-05: Pasifleştirilen varlık listeden kayboluyor, geri açılamıyor, adı yeniden kullanılamıyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** THY'yi tamamen satıp "Pasifleştir" diyen kullanıcı bir yıl sonra yeniden alınca: listede yok, işlem penceresinde yok, "Varlık ekle" → "Bu adla bir varlık zaten var". "Etkin" kutusu yalnız listeden açılan pencerede olduğundan geri açma yolu yok. Aynı tuzak yanlış tanımlanan varlıkta da var: bir kez otomatik fiyat geldiyse hiç işlemi olmasa bile para birimi kilitli, silinemiyor, yalnız gizleniyor.

**Neden:** Liste `active || quantity_micro` ile süzülüyor; ad denetimi pasifleri de sayıyor.

**Nerede:** app/src/web/js/invest.js:207 ve 338; app/src/server/investments.py:50-52; app/src/server/writes.py:33-34 (fiyat kaydı "kullanılmış" sayılıyor)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: pasif varlık listede ve işlem penceresinde yok, aynı adla ekleme reddedildi.

**Öneri:** "Pasif varlıkları göster" bağlantısı; ad çakışmasında "pasif varlığı yeniden aç" önerisi; işlemi olmayan varlık silinirken fiyatlarını da silmek (tabloda `ON DELETE CASCADE` zaten var).

### Y-06: Bedelsiz ve hisse bölünmesi işlenemiyor; portföy zararda görünüyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** BIST'te yaygın olan %100 bedelsizden sonra otomatik fiyat 200'den 100'e iner; adet aynı kaldığı için 10.000 TL zarar görünür. Bedelsiz pay 0 fiyatla girilemiyor. 0,01 TL ile girince maliyet şişiyor ve bağlı hesaptan olmayan para düşüyor.

**Neden:** Tür yok, alımda fiyat > 0 zorunlu.

**Nerede:** app/src/server/investments.py:18, 125-127; app/migrations/008_investments.sql (`trade_type` listesi)

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: %100 bedelsiz sonrası portföy 10.000 TL zarar gösterdi (gerçek fark 0); 0 fiyatlı alım reddedildi.

**Öneri:** "Bedelsiz / bölünme" işlem türü (oran ya da eklenen adet; nakit ve maliyet etkisi 0). Ters bölünme için adet azaltma da düşünülmeli.

### Y-07: Sahibi ya da hesabı pasif olan varlık düzenlenince sahibi siliniyor ya da kayıt hep reddediliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Aileden ayrılan (pasif) Deniz'in altınında yalnız sembolü değiştiren yönetici, varlığı farkında olmadan "Aile (ortak)" yapıyor. Varlık artık aile yatırımlarında ve yatırım görme izni olan herkeste görünür. Bağlı hesabı pasif olan varlıkta ise hiçbir alan (ad, sembol, fiyat kaynağı) kaydedilemiyor: "İşlemi olan varlığın hesabı değiştirilemez".

**Neden:** Seçenek listeleri yalnız etkin kayıtlarla doluyor; şimdiki değer listede olmayınca kutu boş kalıyor ve `null` gönderiliyor. Sunucu eski pasif değeri kabul ediyor (`optional_ref`), sorun arayüzde. İşlem penceresi bunu `keepId` ile çözmüş.

**Nerede:** app/src/web/js/invest.js:342-343, 350-351, 466-467

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: pasif üyenin varlığı yalnız sembolü değiştirilince sahipsiz kaldı; pasif hesaba bağlı varlık hiç kaydedilemedi.

**Öneri:** Şimdiki sahip ve hesabı pasif olsa da "(pasif)" etiketiyle listeye eklemek; değişmeyen alanı göndermemek.

### Y-08: "Üye" ve "Sınırlı üye" kendi varlığını eklerken yanıltıcı bir yetki hatası alıyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Deniz "Varlık ekle" penceresini doldurup kaydedince "Aile ayarlarını değiştirme yetkiniz yok; yöneticiden isteyin" görüyor. "Sahibi" kutusu boş duruyor; içindeki tek seçenek (kendi adı) elle seçilirse kayıt oluyor.

**Neden:** Yetkisiz üyede "Aile (ortak)" seçeneği yok, ama yeni varlıkta kutuya `""` atanıyor; eşleşen seçenek olmadığı için hiçbir şey seçilmiyor ve `owner_member_id: null` (aile varlığı) gidiyor. Hesap ve hedef pencereleri bu durumda kendi kimliğini seçiyor.

**Nerede:** app/src/web/js/invest.js:342, 350, 467

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: "Sahibi" kutusu boş geldi ve kayıt reddedildi; ad elle seçilince kaydoldu.

**Öneri:** `canManage()` değilse varsayılan `viewerId()` olsun (settings.js'teki hesap/hedef gibi).

**İş listesi:** listede yok (madde 13 aynı alana dokunuyor).

## Düşük önem

### Y-09: Kasadaki döviz sürekli "fiyat eski" diyor; kuru eski olan varlıkta da hangisinin eski olduğu yazmıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 1.000 USD nakit "1 adet = 1 USD" diye girilir. Kur her gün gelir, değer doğrudur, ama 1 USD'nin fiyat tarihi alım günü kaldığından 7 gün sonra etiket çıkar ve Genel Bakış'taki "eski" sayısı kalıcı olur. Tersinde, fiyatı bugünkü ama kuru bir aylık ETF'de satır bugünkü tarihi gösterip "fiyat eski" der; kur tarihi görünmez.

**Neden:** Eskilik fiyat ve kur tarihinin herhangi biriyle ölçülüyor, tek etiket var; döviz türü için istisna yok.

**Nerede:** app/src/server/investments.py:226-227; app/src/web/js/invest.js:231-236

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi ve ekranda görüldü.

**Öneri:** "Döviz" türünde ve birim fiyatı 1 olan varlıkta yalnız kur tarihine bakmak; etiketi "fiyat eski" / "kur eski" diye ayırıp kur tarihini yazmak.

### Y-10: Fiyat alınırken bir varlık silinirse o turdaki bütün fiyatlar kayboluyor ve "veritabanı meşgul" deniyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Başka bir üye alım sürerken işlemsiz bir varlığı silerse kullanıcı 503 alır, diğer varlıkların alınmış fiyatları kaydedilmez. Sonraki otomatik deneme de 3 saat bekler (elle "Şimdi al" çalışır).

**Neden:** Varlık listesi indirmeden önce okunuyor; silinen kimlikte yabancı anahtar hatası `sqlite3.Error` olarak yakalanıp bütün işlem geri alınıyor.

**Nerede:** app/src/server/market.py (`fetch_prices`, 388-404)

**Nasıl denendi:** Sahte bir fiyat kaynağıyla denendi: alım 503 verdi, öteki varlığın fiyatı eski kaldı.

**Öneri:** Yazarken varlığın hâlâ var olduğunu, para birimi ve kaynak kodunun değişmediğini denetleyip yalnız onu atlamak.

### Y-11: Yavaş bir fiyat kaynağı bütün fiyatları sıraya sokuyor; toplam süre sınırı yok

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Varlıklar tek tek istenir; kaynak yanıt vermezse 20 varlık yaklaşık 200 saniye sürer (hesap; ölçülen 4 × 1,5 = 6 sn). Bu sırada "Şimdi al" kapalı kalır, ikinci kullanıcı "birkaç saniye sonra yeniden deneyin" görür. 10 saniye yalnız iki parça arasındaki bekleyiştir: damla damla gelen yanıt bitene kadar sürer ve o süre başka alım başlamaz.

**Neden:** Sıralı döngü ve parça başına zaman aşımı.

**Nerede:** app/src/server/market.py:227 (`timeout=10`), 374

**Nasıl denendi:** Yavaş yanıt veren sahte bir kaynakla ölçüldü: 4 varlık × 1,5 saniye = 6 saniye; damla damla gelen tek yanıt 12 saniye sürdü. Bu sırada başka kayıtlar beklemiyor.

**Öneri:** Kaynak başına toplam süre sınırı; bir kaynak zaman aşımına düşünce o turda diğer varlıklarını beklememek; CoinGecko'yu tek istekte (`ids=a,b,c`) sormak.

### Y-12: TEFAS, CoinGecko ve Merkez Bankası isteği reddedince "ulaşılamadı, interneti kontrol edin" deniyor; eksik bültende hiç uyarı yok

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** 403 (engelleme), 429 (kota) ve 500 aynı mesaja iniyor; kullanıcı sağlam internetini kurcalar. mimari-ve-veri-modeli.md "kaynak isteği geri çevirirse hata gösterilir" diyor; bu yalnız Yahoo'da net. Bültende EUR/GBP boşsa "kurlar alındı" denir, eski EUR kuru söylenmez.

**Nerede:** app/src/server/market.py:149-153, 341, 383 (HTTP kodu yalnız Yahoo'da okunuyor: 292-295)

**Nasıl denendi:** Sahte kaynaklarla denendi: 429 yanıtını yalnız Yahoo ayırdı; EUR'su boş bülten uyarısız kabul edildi.

**Öneri:** Dört kaynakta ortak ayrım: "engelledi (403)", "çok istek, sonra dene (429)", "kaynakta arıza (5xx)", "bağlantı yok". Eksik para birimlerini yanıta yazmak.

### Y-13: Yeni eklenen varlığın fiyatı 3 saate kadar gelmiyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Kaynağı seçilip geçmiş tarihli alımıyla eklenen varlık kendi alış fiyatıyla, "fiyat eski" etiketiyle görünür. Sayfa yenilense de "yakın zamanda denendi" diye alınmaz; kullanıcının "Şimdi al"a basmayı bilmesi gerekir.

**Neden:** 3 saatlik bekleme bütün varlıklar için ortak.

**Nerede:** app/src/web/js/invest.js (`submitInvest`, fiyat istemiyor); app/src/server/market.py:367-369

**Nasıl denendi:** Sahte kaynakla denendi: yeni varlığın fiyatı alış fiyatında kaldı, kaynaktaki yeni fiyat gelmedi.

**Öneri:** Kaynaklı varlık eklenince ya da kodu değişince yalnız onun fiyatını almak ("Fiyatı dene" sonucu da kullanılabilir).

### Y-14: Aynı gün alım ve satışta sonuç, hangi kaydın önce yazıldığına bağlı

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** O gün aldığını o gün satan kişi önce satışı yazarsa "eldeki adetten fazla" hatası alır. İki sıra da kabul edildiğinde kâr farklı çıkar (100 TL / 0 TL) ve sıra sonradan değiştirilemez.

**Neden:** Saat ya da sıra alanı yok; kayıt kimliği sıra sayılıyor.

**Nerede:** app/src/server/investments.py:87-95, 184 (`ORDER BY trade_date, id`)

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: önce satış reddedildi; iki sıranın gerçekleşen kârı 100 TL ve 0 TL çıktı.

**Öneri:** Hata metnine "aynı gün aldıysanız önce alımı girin" eklemek; istenirse gün içi sıra alanı.

### Y-15: Yahoo kod önerisi parite ve sınıflı hisselerde yanlış kod dolduruyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** "USDTRY=X" için "USDTRY=X.IS" önerilir. "BRK.B" olduğu gibi bırakılır; bilinen Yahoo yazımı BRK-B'dir (doğrulanamadı). Kullanıcı "Yahoo Finance'te bu sembol yok" görür.

**Nerede:** app/src/web/js/invest.js:43

**Nasıl denendi:** Kod önerisi işlevi örnek sembollerle çalıştırıldı. Yahoo'nun bu kodları tanıyıp tanımadığı doğrulanamadı.

**Öneri:** `=`, `^`, `-` içeren koda `.IS` eklememek; USD hissede noktayı tireye çevirip önermek.

**İş listesi:** listede yok (madde 15 aynı bölüme dokunuyor).

### Y-16: Yetkisiz üyede "Her gün kendiliğinden al" kutusu açık duruyor ama hep hata veriyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Üye kutuya basınca "Aile ayarlarını değiştirme yetkiniz yok" çıkıyor, kutu eski hâline dönüyor.

**Neden:** Kutu `canManage()` ile kapatılmıyor.

**Nerede:** app/src/web/js/data.js:257, invest.js:143

**Nasıl denendi:** Üye rolüyle Yatırımlar'daki kutuya tıklandı: sunucu 403 verdi, kutu işaretli kaldı.

**Öneri:** Yetki yoksa kutu kapalı (disabled) gösterilsin.

### Y-17: Yatırımlar yüklenemeyince "Henüz varlık yok" yazıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Sunucu yanıt vermezse liste boşalır, "Varlık ekle ile tanımlayın" denir; üstteki toplam ise eski değerinde kalır. Uyarı yoktur.

**Neden:** `catch` hatayı yutuyor ve yalnız `assets` alanını boşaltıyor.

**Nerede:** app/src/web/js/invest.js:119-127

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: portföy isteği düşürülünce liste "Henüz varlık yok" dedi, üstteki toplam eski değerinde kaldı.

**Öneri:** Eski liste korunsun, "Yatırımlar yenilenemedi" yazılsın.

### Y-18: Gram ve çeyrek altın için fiyat kaynağı yok; altın sertifikası kendiliğinden önerilmiyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** "Altın" türünde kaynak hep "Elle girerim" gelir.
  - Gram, çeyrek: tek yol elle girmek. Girilmezse değer alış fiyatında kalır, fark yeşil "+₺0,00" görünür, 7 gün sonra "fiyat eski" çıkar. Ekranda başka seçenek olmadığını söyleyen bir yazı yok.
  - Sertifika: sembole ALTINS1 yazmak yetmez; kaynağı elle Yahoo yapınca kod ALTINS1.IS dolar. Bilgi yalnız Yahoo seçilince çıkan notta. Bir sertifikanın kaç gram olduğu da yazmıyor, gram sayısını adet diye girmek kolay.

**Nerede:** app/src/web/js/invest.js:36; app/src/server/market.py (`PRICE_SOURCES`)

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: iki altın örneğinde de kaynak "Elle girerim" geldi.

**Öneri:** Madde 15'i yaparken türe göre kısa seçim ("sertifika / gram / çeyrek") ve gram-çeyrek için "fiyatı haftada bir elle girin" notu; ya da sertifika fiyatından yaklaşık gram değeri.

**İş listesi:** planlı: madde 15 (yalnız sertifika; gram ve çeyrek listede yok).
