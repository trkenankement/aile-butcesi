# Veri ve yedek

Göç, yedek, geri yükleme, iki kişinin aynı anda çalışması. 15 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| V-01 | Orta | Kesin | İki kişi aynı kaydı açarsa sonra kaydeden ötekinin düzeltmesini sessizce siler | Sürüyor |
| V-02 | Orta | Kesin | Yarım kalan günlük yedek geçerli yedek gibi listelenir ve o gün bir daha yedek alınmaz | Sürüyor |
| V-03 | Orta | Kesin | Günlük yedek alınamazsa uygulama hiç açılmaz | Sürüyor |
| V-04 | Orta | Kesin | Eski sürüm, yeni sürümün veritabanını uyarmadan açar | Sürüyor |
| V-05 | Orta | Kesin | Güncelleme her açılışta hata verirse yeniden denemeler günlük yedekleri siler | Sürüyor |
| V-06 | Orta | Kesin | Veritabanı bozulursa günlük yedek bunu fark etmez; 30 gün sonra sağlam yedek kalmaz | Sürüyor |
| V-07 | Orta | Kesin | Kayıt dosyası bozulunca uygulama açılmaz, kaybolunca ilk kurulum ekranı gelir; yedeklerden söz edilmez | Sürüyor |
| V-08 | Orta | Kesin | Tabloları eksik bir JSON dosyası uyarısız kabul edilir ve eksik kayıtlar silinir | Sürüyor |
| V-09 | Düşük | Kesin | Takvimde olmayan tarih geri yüklemeden geçer ve ayarları açılmaz hale getirir | Sürüyor |
| V-10 | Düşük | Kesin | Geri yükleme anında kaydedilen işlem ne yeni veride ne güvenlik yedeğinde kalır | Sürüyor |
| V-11 | Düşük | Kesin | Dışa aktarma sırasında kayıt girilirse dosya kendi içinde tutarsız olabilir ve geri yüklenemez | Sürüyor |
| V-12 | Düşük | Kesin | Bilgisayarın saati geriyse geri yükleme öncesi güvenlik yedeği alınır alınmaz silinir | Sürüyor |
| V-13 | Düşük | Kesin | JSON geri yükleme bekleyen katılma isteklerini siler | Sürüyor |
| V-14 | Düşük | Kesin | Gece 00.00-03.00 arasında yıl kapanışı ve katılma isteği bir gün önceki tarihle yazılıyor | Sürüyor |
| V-15 | Düşük | Görüş | Bazı kurallar yalnız uygulama kodunda; veritabanı onları kendisi korumuyor | Sürüyor |

## Orta önem

### V-01: İki kişi aynı kaydı açarsa sonra kaydeden ötekinin düzeltmesini sessizce siler

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Elif tutarı 100 TL'den 999 TL'ye düzeltir. Formu daha önce açmış olan Mert yalnız açıklamayı değiştirip kaydeder; tutar 100 TL'ye döner. İkisi de "kaydedildi" görür.

**Neden:** Form kaydın tamamını gönderiyor; sunucu kaydın o arada değişip değişmediğine bakmıyor. `updated_at` sütunu var ama kullanılmıyor.

**Nerede:** app/src/server/writes.py:156-159, app/src/server/ledger.py:192 ve 254

**Nasıl denendi:** İki tarayıcıda gerçek formla ve doğrudan isteklerle denendi: Elif'in düzeltmesi Mert'in kaydıyla geri gitti. Yalnız işlemlerde denendi; üye, hesap ve kategori aynı yazma yolunu kullandığından onlarda da beklenir.

**Öneri:** Form, açtığı kaydın `updated_at` değerini geri göndersin; farklıysa 409 "Bu kayıt siz açtıktan sonra değişti" dönsün. Damga saniyelik olduğundan artan bir sürüm sayısı daha sağlamdır. Göçsüz ara çözüm: yalnız değişen alanları göndermek.

### V-02: Yarım kalan günlük yedek geçerli yedek gibi listelenir ve o gün bir daha yedek alınmaz

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Disk doluyken ya da yedek alınırken program kesilirse `yedekler/` içinde 0 baytlık bir dosya kalır. Listede "Günlük otomatik, 1 KB" diye normal bir yedek gibi durur. Yer açılsa bile o gün yeni yedek alınmaz. Sahip bunu ancak geri yüklemeye çalışınca anlar.

**Neden:** Yedek doğrudan son adına yazılıyor; hata olunca dosya silinmiyor. `daily_backup` yalnız bugünün adıyla başlayan bir dosya var mı diye bakıyor. `formatSize` en az 1 KB gösteriyor. Boş dosyalar 30 sınırından yer de alıyor; "elle" adıyla kalanı ise hiçbir şey silmiyor.

**Nerede:** app/src/server/db.py:78-98 (`create_backup`), db.py:107-111 (`daily_backup`), app/src/web/js/data.js:110 (`formatSize`)

**Nasıl denendi:** Yer kalmayan bir diskte ilk açılış hata verdi ve 0 baytlık dosya kaldı; yer açılınca listede yalnız o vardı, geri yüklemesi reddedildi. 30 MB'lık veritabanında geri yükleme 25 kez zorla kesildi, 3'ünde güvenlik yedeği boş kaldı.

**Öneri:** Yedeği `.tmp` adıyla yaz, `PRAGMA integrity_check` sonucu `ok` ise `os.replace` ile son adını ver, hata olursa sil. `daily_backup` boş dosyayı saymasın.

### V-03: Günlük yedek alınamazsa uygulama hiç açılmaz

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Disk doluysa (kod aynı olduğu için `yedekler` klasörüne yazılamıyorsa da; bu ikincisi denenmedi) sahip kayıtlarını göremez; program hata verip kapanır. İkinci açılışta V-02'deki boş dosya sayesinde açılır, yani sorun kendini gizler.

**Neden:** Saatlik döngü (`server.py:30-34`) hatayı yakalıyor, açılıştaki `daily_backup()` çağrısı yakalamıyor.

**Nerede:** app/src/server/server.py:60

**Nasıl denendi:** Aynı dolu disk denemesinde program hata koduyla kapandı; veritabanı o sırada sağlamdı.

**Öneri:** Açılıştaki çağrıyı da aynı `try/except` içine al; yöneticiye "Bugünün yedeği alınamadı" uyarısı göster. Göç öncesi yedek alınamazsa durmak doğrudur, o kalsın.

### V-04: Eski sürüm, yeni sürümün veritabanını uyarmadan açar

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yanlışlıkla eski paket ya da imaj çalıştırılırsa hata çıkmaz. 1.2.0 ile açınca bütün işlemler **girişsiz** görünür, yazma da çalışır. O sürümde alınan JSON "şema 25" der ama hedefleri, rolleri ve yıl oranlarını içermez; 1.15.0 bu dosyayı uyarmadan kabul eder. 1.15.0 da ileriki bir sürümün veritabanını açar, sonra sayfalar 500 verir.

**Neden:** `user_version` en son göçten büyükse hiçbir şey yapılmıyor. Aynı denetim geri yüklemede var (`backup.py`: "daha yeni bir sürümüyle alınmış"), açılışta yok.

**Nerede:** app/src/server/db.py:57-64 (`initialize_database`), db.py:44-51

**Nasıl denendi:** 1.2.0 kodu güncel veritabanını açtı: girişsiz bütün işlemleri gösterdi ve yeni üye ekledi. En yeni kodda veritabanına ileride çıkacak bir şema numarası (99) yazılıp denendi: uygulama yine uyarmadan açıldı.

**Öneri:** Açılışta `current > latest_version()` ise dosyaya dokunmadan dur ve "Bu kayıtlar daha yeni bir sürümle açılmış; uygulamayı güncelleyin" yaz. Yayımlanmış eski sürümler düzelmez, ama bundan sonrakiler korunur. Kol A yeni göçler eklemeden önce yapılması yararlı.

### V-05: Güncelleme her açılışta hata verirse yeniden denemeler günlük yedekleri siler

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Bir göç hata verirse uygulama kapanır; Docker (`restart: unless-stopped`) onu durmadan yeniden başlatır. Her açılış yeni bir "Şema güncellemesinden önce" yedeği alır; 30 denemeden sonra bütün günlük yedekler gitmiştir. Son veri durur, ama önceki 30 günün geçmişi kaybolur. Günde çok sayıda geri yükleme denemesi de aynı şekilde yer kaplar.

**Neden:** 30 sınırı bütün otomatik türler için ortak; aynı sürüm için alınmış göç yedeği varsa yeniden kullanılmıyor.

**Nerede:** app/src/server/db.py:61-62, db.py:101-104 (`prune_backups`)

**Nasıl denendi:** Bilerek bozuk bir göç eklenip uygulama art arda açıldı: 15. açılışta 15 günlük yedek, 30. açılışta hiç günlük yedek kalmadı. Bugünkü göçlerde böyle bir hata yok; Docker'ın kendisi çalıştırılmadı.

**Öneri:** Sınırı tür başına uygula (ör. 30 günlük, 5 göç öncesi, 10 geri yükleme öncesi). O sürüm için sağlam bir `goc-oncesi-vN` varsa ve veri değişmediyse yenisini alma.

**İş listesi:** listede yok (ilgili: Ek ihtiyaçlar, "Evcil Hayvan" göçü uygulamayı kilitlemesin, madde 10).

### V-06: Veritabanı bozulursa günlük yedek bunu fark etmez; 30 gün sonra sağlam yedek kalmaz

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Disk ya da SD kart hatasıyla bir sayfa bozulursa bozuk kopya her gün "yedek" diye saklanır ve sağlam olanların yerini alır. Bozulan yer sık açılan bir tablodaysa sahip hatayı ekranda görür; eski yılların kayıtlarındaysa geç fark edebilir.

**Neden:** Yedekleme API'si sayfaları olduğu gibi kopyalar. Ne kaynakta ne kopyada `integrity_check` çalışıyor; bu denetim yalnız geri yüklemede var (`backup.py:36`).

**Nerede:** app/src/server/db.py:107-114 (`daily_backup`), db.py:78-98

**Nasıl denendi:** 3.000 işlemli veritabanında bir sayfa bozuldu: sağlam yedek sayısı 0. günde 29, 10. günde 19, 20. günde 9, 30. günde **0**. Kayıt saymak bozuk dosyada bile doğru sonuç verdi, yani sayım koruma sağlamıyor.

**Öneri:** Yedekten sonra kopyada `integrity_check` çalıştır. Geçmezse kopyayı "bozuk" diye ayır, eski yedek silme, yöneticiye uyarı göster.

### V-07: Kayıt dosyası bozulunca uygulama açılmaz, kaybolunca ilk kurulum ekranı gelir; yedeklerden söz edilmez

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Dosya bozuksa program İngilizce teknik hatayla kapanır. Geri yükleme yalnız uygulamanın içinden yapıldığı için sahip en çok gerektiği anda yedeğine ulaşamaz; belgelerde de yol yok. Dosya boşsa ya da silinmişse uygulama hiçbir şey olmamış gibi "ilk kurulum" açar, oysa `yedekler/` doludur. Ağa açık kurulumda o an ilk gelen kişi yönetici olabilir.

**Neden:** `sqlite3.connect` olmayan dosyayı sessizce oluşturuyor; açılışta yedek klasörüne bakılmıyor.

**Nerede:** app/src/server/db.py:57-64, app/src/server/server.py:56-60; belgeler README.md:115-120, DOCS.md:29, deployment/*/README.md

**Nasıl denendi:** Dosya dört biçimde bozuldu: başı bozuk ve yarısı kesik dosyada program İngilizce hatayla kapandı; boş ya da silinmiş dosyada kurulum ekranı geldi, yanında yedek duruyordu. Belgelerde bu duruma dair bir yol bulunmadı.

**Öneri:** `server.py --yedekten-don` gibi bir komut ekle ve belgelere yaz. Veritabanı yok ya da boşken yedek varsa kurulum açma; "Kayıt dosyası bulunamadı, şu yedekler var" diye dur. Bozuk dosyada Türkçe ileti yaz, dosyayı silme.

### V-08: Tabloları eksik bir JSON dosyası uyarısız kabul edilir ve eksik kayıtlar silinir

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Dosyada hedefler ya da yatırım işlemleri hiç yoksa geri yükleme başarılı görünür, canlıdaki hedefler ve yatırımlar silinir. Onay sorusu yalnız üye, hesap, kategori, işlem, tekrar kuralı ve kapalı yılı sayar; hedef ve yatırımın 0 olduğunu söylemez. `tables: {}` bile kabul edilir (0 üye, 0 işlem). Önceki veri güvenlik yedeğinden döner.

**Neden:** Olmayan tablo boş tablo sayılıyor. Belgede (INC-09) bu hoşgörü yalnız gelir geçmişi için yazılı.

**Nerede:** app/src/server/backup.py:67 (`tables.get(table, [])`), app/src/web/js/data.js:149 (`countsText`)

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: hedefleri olmayan dosya kabul edildi ve canlıdaki hedefler silindi; bomboş dosya bile "0 üye, 0 işlem" özetiyle kabul edildi.

**Öneri:** Dosyanın şema sürümünde var olması gereken tablo eksikse reddet (`member_incomes` istisnası kalabilir). Onay sorusuna hedef ve yatırım işlemi sayılarını ekle; canlıda olup dosyada 0 olan türü ayrıca söyle.

## Düşük önem

### V-09: Takvimde olmayan tarih geri yüklemeden geçer ve ayarları açılmaz hale getirir

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Elle düzenlenmiş dosyada hedef tarihi `2027-02-31` ise geri yükleme başarılı olur, sonra `/api/settings` 500 verir ve ekran yüklenmez. Mimari belgesi tarih denetimi yapıldığını söylüyor.

**Neden:** Yalnız rakam biçimine bakılıyor (`\d{4}-\d{2}-\d{2}`). `.sqlite3` yolunda tarih denetimi hiç yok.

**Nerede:** app/src/server/backup.py:80

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: 31 Şubat tarihli hedef yüklendi, sonra ayarlar 500 verdi.

**Öneri:** `date.fromisoformat` ve 2000-2100 aralığıyla doğrula; denetimi iki yol için de `check_restored` içinde yap.

### V-10: Geri yükleme anında kaydedilen işlem ne yeni veride ne güvenlik yedeğinde kalır

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yönetici geri yüklerken başka biri tam o anda kayıt girerse "kaydedildi" görür ama kayıt iki yerde de yoktur.

**Neden:** Güvenlik yedeği ile asıl değişim iki ayrı adım; arada yazma kilitli değil.

**Nerede:** app/src/server/backup.py:164-167

**Nasıl denendi:** Araya kayıt konarak denendi: kayıt ne canlıda ne yedekte kaldı. 12 geri yükleme sırasında 4 istemci durmadan yazınca onaylanan 624 kayıttan 20'si iki yerde de yoktu. Gerçek evde bu pencere çok kısadır.

**Öneri:** Yedekten değişimin sonuna kadar yazma isteklerini süreç içi bir kilitle beklet.

### V-11: Dışa aktarma sırasında kayıt girilirse dosya kendi içinde tutarsız olabilir ve geri yüklenemez

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Dosya sorunsuz iner; geri yüklemede "birbirine bağlanamayan kayıtlar var" diye reddedilir. Yani yedeğin işe yaramadığı geç anlaşılır.

**Neden:** Her tablo ayrı `SELECT` ile, ortak bir okuma işlemi (`BEGIN`) olmadan okunuyor.

**Nerede:** app/src/server/backup.py:18-22 (`export_data`)

**Nasıl denendi:** İki okuma arasına yeni hesap ve işlem kondu; uygulama kendi dışa aktarmasını reddetti. Durmadan yazan bir istemciyle 150 dışa aktarmanın 119'u tutarsızdı; bu aşırı yüktür, evde nadirdir.

**Öneri:** `export_data` başında `BEGIN` aç.

### V-12: Bilgisayarın saati geriyse geri yükleme öncesi güvenlik yedeği alınır alınmaz silinir

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Ekran "Önceki veri yedeklendi" der, ama yedek yoktur. Koşul: 30 otomatik yedeğin hepsi, o anki yanlış saatten daha yeni tarihli olmalı (ör. saati sıfırlanmış cihaz).

**Neden:** En yeni 30 dosya ada göre seçiliyor; az önce alınan dosya korunmuyor.

**Nerede:** app/src/server/db.py:97 ve 101-104

**Nasıl denendi:** Saat geri alınarak denendi: ekrandaki yedek adı diskte yoktu.

**Öneri:** `prune_backups` yeni oluşturulan dosyayı hiçbir zaman silmesin; V-05'daki tür başına sınır da etkisini azaltır.

### V-13: JSON geri yükleme bekleyen katılma isteklerini siler

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Onay bekleyen kişi listeden kaybolur, yeniden istek göndermesi gerekir. `.sqlite3` yolu istekleri korur. Mimari belgesi "tüm tabloları" dışa aktardığını söylüyor.

**Neden:** `join_requests` tablo listesinde yok. Bütün tablolar arasında tek eksik budur.

**Nerede:** app/src/server/config.py:40 (`DATA_TABLES`)

**Nasıl denendi:** Aynı veri iki yolla geri yüklendi: `.sqlite3` sonrasında 1 istek, JSON sonrasında 0.

**Öneri:** Bilinçliyse belgeye yaz ve geri yüklemede canlıdaki istekleri koru; değilse listeye ekle.

### V-14: Gece 00.00-03.00 arasında yıl kapanışı ve katılma isteği bir gün önceki tarihle yazılıyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Saat 25 Aralık 01.19 iken gönderilen istek "24 Ara 2026", kapanan yıl "Kapatıldı (24 Ara 2026)" görünüyor.

**Neden:** UTC damgası çevrilmeden ilk 10 karakteri gösteriliyor.

**Nerede:** app/migrations/006_year_closing.sql:4 (CURRENT_TIMESTAMP, UTC); data.js:34, settings.js renderJoinRequests

**Nasıl denendi:** Gece 01.19'da denendi: uygulamanın günü 25 Aralık, kaydın gösterdiği gün 24 Aralık.

**Öneri:** Yerel tarihe çevrilsin.

### V-15: Bazı kurallar yalnız uygulama kodunda; veritabanı onları kendisi korumuyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Bugün bir hata görülmedi: örnek veride yetim bölme, taksit ya da rol yok. Ama kodda bir yanlış ya da elle düzenleme olursa veritabanı durdurmaz.

**Neden:** `members.role_id` yabancı anahtar değil; `split_group` ve `installment_group` bağlantısız; `transactions.amount_minor` için sıfır olamaz kuralı, tarih sütunlarında biçim kuralı yok; gelir eksi tutarla geri yüklenebiliyor. `target_account_id` için dizin yok (tam tarama); bu boyutta önemsiz.

**Nerede:** app/migrations/001, 010, 015, 024

**Nasıl denendi:** Şema okundu; eksi tutarlı gelir içeren JSON geri yüklemede kabul edildi.

**Öneri:** Göç gerektiren Kol A işlerinden biri `transactions` tablosunu yeniden kurarsa bu kısıtları o sırada ekle; yalnız bunun için göç yapma.
