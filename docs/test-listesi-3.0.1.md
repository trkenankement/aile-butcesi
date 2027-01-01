# Aile Bütçesi 3.0.1 için test listesi ve sonuçlar

1 Ocak 2027 · Şema 47 · Ana dal başlangıcı `03fd119`

Windows'ta geçici klasörlerde boş kurulum ve örnek aile kullandım. Canlı aile verisi, kullanıcıya ait yedekler ve dış piyasadan anlık kur gerekmiyor. Aşağıdaki sonuçlar bu dalın yerel testlerini kapsıyor. GitHub Actions sonuçları ilgili çekme isteğinin **Checks** sekmesinde tutulur.

| Deneme | Sonuç | Kapsam |
| --- | --- | --- |
| Python 3.12, unittest | 526 testten 517 geçti, 9 platforma bağlı atlama | Altı grupta tüm keşfedilen testler. Sekiz Home Assistant yedekleme testi ve bir SIGTERM testi Linux gerektiriyor. |
| Node.js 26 | 51 geçti | Hesaplar, metinler, formlar, eski yanıtlar ve takvim |
| JavaScript sözdizimi | 36 dosya geçti | Uygulamanın tüm JavaScript dosyaları |
| Gerçek HTTP sunucusu ve jsdom | 9 geçti | Kurulum, iki dil, üç örnek kullanıcı, iki sekme ve rol değişikliği |
| Playwright ve Chromium | 9 betik geçti | Başsız tarayıcı, gerçek sayfa, geçici sunucu ve indirmeler |
| İlk çalıştırma ve yeniden açma | İki aşama da geçti | 23 kontrol, her açılışta 40 sayfa kaynağı, şifreli kayıt ve yedek |

## Önceki denemeyle karşılaştırma

Önceki altı günlükte 494 satır vardı. 457 satır başarılı, 34 satır başarısız ve 3 satır denenmemişti. Aynı sorunun birden fazla denemesi ayrı satırlardı. Bu sayılar yukarıdaki toplamların dışındadır. Önceki gezinme adımlarının tamamı tek tek tekrarlanmadı. Aşağıdaki kimlikler bulguları yeni denemelerle eşleştirir.

**Y6c** için saatlik denetim artık [kalıcı bir testte](../app/tests/test_gaps.py) çalışıyor. Yalnızca saat ve bekleme taklit ediliyor. **11.1** banka ekstresi veya CSV içe aktarma ve **3.4.7** senaryo kopyalama bu sürümde sunulmuyor. CSV indirme ve yedekten dönüş ayrıca denendi.

## Tekrar uygulanabilir kontroller

P0 kayıt kaybı, yanlış aileye yazma veya geri yükleyememe riskini gösterir. P1 hesap ve işlev doğruluğunu, P2 metin ve görsel davranışı kapsar. Her satırdaki son sütun kontrol yöntemini gösterir. Kaynak incelemesi yazan noktalar için bağımsız bir ekran doğrulaması yapılmadı.

| No | Önceki kayıt | Deneme ve beklenen sonuç | Yöntem |
| --- | --- | --- | --- |
| P0-01 | Y7e, Y10g | Aile sekmesini açık tut. Başka sekmede demo aç, kapat veya yedeğe dön. Eski sayfanın ekleme, düzenleme ve silme isteği reddedilir. Yeni ailenin kayıtları değişmez. | test_server, web.test |
| P0-02 | Y10d | Bir sekmede hesap ve hedefin adını değiştir. Diğerinden eski sürümü sil. 409 gelir, güncel sürümle silinebilir. | test_server |
| P0-03 | Y10d | İki sekmede aynı gideri aç. Tutarı 10 TL'den 15 TL'ye değiştir. Eski sekmeden silme bakiyeyi değiştirmez. Yenile, sil, geri al. Tutar 15 TL olur. | stale_delete_headless |
| P0-04 | Y2d, 6g | JSON ile yerel yedeğin geri yükleme önizlemesini karşılaştır. Giriş bilgileri sırasıyla cihazdan ve dosyadan alınır. JSON sonrası mevcut girişler çalışır. | test_security, test_server, web.test |
| P0-05 | 6f | Şifreli yedek al, şifreyi değiştir, eski yedeğe dön ve giriş yapmadan yeniden başlat. Yedek tarihindeki şifreyle açılır. | test_server.EncryptionTests |
| P0-06 | 9d | Dönüşüm kopyası, yedek hazırlama dosyası ve SQLite yan dosyalarını bırak. Açılış temizliği bunları kaldırır, ilgisiz .tmp ve .bak dosyalarını korur. | test_server.EncryptionTests |
| P0-07 | Y6c | 31 Aralık 23.40'ta ilk yedeği al. 00.40'ta yeni dosya oluşur, 01.40'ta yinelenmez. Kopyanın bütünlüğünü ve üye kaydını oku. Onarım sırasında durur, sonra devam eder. | test_gaps.StoredFileTests |
| P0-08 | 19a, 12e | Yazılı formda art arda Escape kullan. Vazgeçince tutar korunur. Bağlantı yokken süre aşımı ekranı üç Escape sonrasında açık kalır. | web.test, ekran.test, confirmation_headless |
| P0-09 | Yeni | Boş kurulumda 123,45 TL harcama ekle, yedekle ve şifrele. Süreci durdurup aynı dizinde aç. Kilit açılınca tutar ve Türkçe başlık aynı kalır. | smoke.py ve --oku |
| P1-01 | 12c | Aynı oturumda iki sayfa aç. Kartlar ve Raporlar'ı eşzamanlı gizle. İkisi de gizlenir. Yalnız Kartlar'ı açınca Raporlar gizli kalır. | ekran.test, test_server |
| P1-02 | B1, B2 | Üye olarak kesinti içeren senaryoyu aç. Yüzdeler devre dışı kalır. Ortak hesap açıklaması aile kasası sözü vermez. | ekran.test |
| P1-03 | 05h, 05i | Aile Kasası'nda yetkisiz üyeye hesap bağlama düğmesi çıkmaz. Aile ayarlarını değiştirebilen yönetici olmayan kullanıcıya demo bağlantısı çıkmaz. | ekran.test, kasa.js incelemesi |
| P1-04 | 14d, Y5b | Rol adı değişikliği ile yetki değişikliğini ayır. Yetki, yedek oluşturma ve silme olayları günlüğe girer. | test_protection |
| P1-05 | 12.8, 12.15 | Karta gelecek taksit ekle. Kullanılabilir limite eşit tutarda uyarı yoktur. Limit geçilirse uyarı çıkar. | web.test |
| P1-06 | B5 | 200 TL harcama ve kesimden önce 150 TL ödeme için tahmin 50 TL olur. Önceki ekstre borcu ve fazla ödeme ayrı hesaplanır. | web.test |
| P1-07 | 15.9 | 42.300 TL karşılığı 1.000 USD için 0,023641 oranını kabul et. Komşu hatalı oranları ve uyumsuz tutarları reddet. | test_account_currency, web.test |
| P1-08 | 15.14, 15.17 | Tekrar kuralı bulunan hesaptan döviz al ve sat. Bakiyeleri, kuralı, silme ve geri alma sonucunu doğrula. | test_fx_candidate_api |
| P1-09 | B3 | Gerekli kur olmadan transferi dene. 409 yanıtında yönetici ve Fiyat / kur gir açıklaması görünür. Kayıt sayısı değişmez. Kur girilince aynı işlem tamamlanır. | test_fx_candidate_api |
| P1-10 | 3.8.18 | USD varlığı için alım ve satış seç. Fiyat 1 gelir. Elle yazılan 1,01 işlem türü değişince korunur. | ekran.test |
| P1-11 | B4 | Otomatik faiz onayı ver. Maaş değişikliğinde onay sürer, rol değişikliğinde kalkar. Elle yazılan faiz ikinci kez eklenmez. | test_automatic_interest |
| P1-12 | 5d | Excel indirmeyi önce iptal et, sonra onayla. Tek dosyada 32 sayfa ve bu örnekte 1.994 işlem satırı var. Tablo sayıları JSON ile eşleşir, formül ve ham sütun adı yoktur. | xlsx_export_headless, test_xlsx_export |
| P1-13 | Yeni | Boş ailede EUR ve GBP seç. İlk parasal kayıttan sonra iki seçim alanı kilitlenir. API değişikliği reddeder, bakiyeler aynı kalır. | base_currency_headless |
| P1-14 | Yeni | Eski tekrar kuralı ile işlem dene. Güncel kural yüklendikten sonra yeni tutar doğru hesaba yalnız bir kez yazılır. | recurring_stale_snapshot_headless |
| P1-15 | Yeni | Yıl değiştirirken eski 200 ve 503 yanıtlarını geciktir. Yeni yılın kapanış paneli, raporu ve CSV seçimi değişmez. | report_year_failure_headless, year_close_stale_error_headless |
| P2-01 | 3.1.11, 02g | Kategori toplamı %100,01 olunca virgüllü uyarı döner. Kurulumdaki para birimi etiketi ile açıklama arasına boşluk konur. | test_server, index.html incelemesi |
| P2-02 | 15e, 15f, 15g | İngilizce giriş yardımı, gelen ve giden transfer özeti, kaydetme hatası ve formun korunması metinlerini kontrol et. | web.test, session.js incelemesi |
| P2-03 | 15h, 15i, 15j | Birikim kategorisini çevir, kullanıcı hesap adını koru. Faiz önizlemesinde brüt, stopaj ve kayıt tarihi İngilizce olmalı. | web.test, entry.js incelemesi |
| P2-04 | Yeni | Yazılı aile formunda dil değiştir. Uyarı ve taslak korunur. Temiz formda dil değişir, aile adı aynı kalır. | language_draft_headless |
| P2-05 | Yeni | Rapor açıklamasını 320, 375, 390, 768 ve 1280 pikselde açıp kapat. Yatay taşma ve ekran dışına çıkma olmaz. | report_tooltip_headless |

## Yeniden çalıştırma

Depo kökünde, etkin bir Python sanal ortamında çalıştırın. Aşağıdaki PowerShell komutları yalnız test verisi oluşturur. Playwright betikleri için Chromium gerekir.

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHON = (Get-Command python).Source
python -m pip install --only-binary=:all: --require-hashes -r app/requirements.txt
python -m unittest discover -s app/tests -v
Get-ChildItem app/src/web -Recurse -Filter *.js | ForEach-Object {
    node --check $_.FullName
    if ($LASTEXITCODE) { throw $_.Name }
}
node --test app/tests/web.test.mjs
npm ci --ignore-scripts --no-audit --no-fund --prefix app/tests/ekran
npm test --prefix app/tests/ekran
python -m pip install playwright==1.66.1
python -m playwright install chromium --only-shell
Get-ChildItem app/tests/ekran/*_headless.py | ForEach-Object {
    python -B $_.FullName
    if ($LASTEXITCODE) { throw $_.Name }
}
```

[Başlatma denemesi](../app/tests/smoke.py) için yalnız boş ve geçici bir veri dizini kullanın. İlk çalıştırma veri ekler ve şifrelemeyi açar. Sunucuyu aynı dizinde yeniden başlattıktan sonra ikinci kez `--oku` ile çalıştırın.

[GitHub iş akışı](../.github/workflows/surum.yml) ayrıca Linux, Windows kurulumu, Docker ve Home Assistant imajlarını denetler. Fiziksel telefon, Safari, Firefox ve canlı kur sağlayıcıları bu yerel çalışmanın kapsamı dışındadır. 3.0.0'dan geçişte mevcut otomatik faiz onayının bir kez yenilenmesi gerekir.
