# Güvenlik ve gizlilik

Giriş, yetkiler, paylaşım, ağdaki başka cihazlar. 16 bulgu. İşaretlerin anlamı ve genel özet: [README](README.md).

| Kod | Önem | Durum | Bulgu | Yeni kodda |
|---|---|---|---|---|
| G-01 | Yüksek | Kesin | PIN'i olmayan üyeyi (sıfırlama sonrası yöneticiyi de) ağdaki herhangi bir cihaz ele geçirebiliyor | Kısmen |
| G-02 | Orta | Kesin | Yedek ve dışa aktarma dosyasındaki PIN özetleri kırılabilir | Kısmen |
| G-03 | Orta | Kesin | Paylaşmayan üyenin hesaplarının adı, türü ve sahibi diğer üyelere görünüyor | Sürüyor |
| G-04 | Orta | Kesin | Yetkisiz üye kendi adına "ortak" hesap açarak aile kasasına hesap ekleyebiliyor | Sürüyor |
| G-05 | Orta | Kesin | "Aile harcaması" kapatılıp bölünen harcama yine aileye açık kaydediliyor | Kapandı |
| G-06 | Orta | Kesin | Oynanmış bir .sqlite3 yedeği geri yüklenince içindeki gizli kural çalışmaya devam ediyor | Sürüyor |
| G-07 | Orta | Kesin | Ağdaki bir cihaz giriş yapmadan herkesin kaydını durdurabiliyor | Sürüyor |
| G-08 | Orta | Kesin | Beş yanlış denemeyle herhangi bir üye, yönetici dahil, dışarıda bırakılabiliyor | Sürüyor |
| G-09 | Orta | Kesin | Aynı adresteki başka bir uygulamanın çerezi girişi sonsuz döngüye sokabiliyor | Sürüyor |
| G-10 | Düşük | Kesin | Tarayıcıya güvenlik başlıkları gönderilmiyor | Kapandı |
| G-11 | Düşük | Kesin | Bir üyenin kasa sayılan hesabından sunucu harcama kabul ediyor, ekran hesabı göstermiyor | Sürüyor |
| G-12 | Düşük | Kesin | Yetkisiz üye göremediği kaydın kimliğini deneyerek varlığını öğrenebiliyor (403/404 ayrımı) | Sürüyor |
| G-13 | Düşük | Kesin | Kayıt ve yedek dosyalarını Linux'ta aynı bilgisayardaki her kullanıcı okuyabilir | Sürüyor |
| G-14 | Düşük | Görüş | Kaynağını söylemeyen yazma istekleri kabul ediliyor | Sürüyor |
| G-15 | Düşük | Görüş | Oturumların süresi yok; güvenli bağlantıda çerez yalnız ona özel değil | Kapandı |
| G-16 | Düşük | Görüş | Gizli bir üyenin bir kategori-ayda tek harcaması varsa, "gizli harcamalar" toplamı tam tutarı açık ediyor | Sürüyor |

## Yüksek önem

### G-01: PIN'i olmayan üyeyi (sıfırlama sonrası yöneticiyi de) ağdaki herhangi bir cihaz ele geçirebiliyor

**Yüksek** · Kesin · Yeni kodda: **Kısmen**

**Ne oluyor:** Yönetici PIN'siz bir üye ekler (çocuk, yeni eş). O kişi ilk girişini yapmadan **ev ağındaki başka bir cihaz** giriş ekranında o ada dokunup PIN belirlerse hesap onun olur, gerçek kişi giremez. Aynısı yönetici şifresi sıfırlandığında yönetici için geçerlidir: sıfırlamadan sonra ağdaki ilk cihaz yeni şifreyi belirleyip **yönetici olur**. Yalnız bu bilgisayarda çalışan kurulumda tehlike yoktur; ağa açık kurulumda (Docker, Windows "telefondan da aç") vardır.

**Neden:** İlk PIN belirleme girişsiz yapılıyor ve ağa açık kurulumda giriş ekranını ağdaki herkes görüyor.

**Nerede:** app/src/server/web.py:167-176 (`session_action`: üyenin `pin_hash` NULL ve `has_admin` ise, giriş yapmamış istek `new_pin` ile PIN belirler); app/src/server/server.py:95-101 (`reset_admin` yönetici üyelerin `pin_hash`'ini NULL yapar)

**Nasıl denendi:** Ağa açık deneme kurulumunda girişsiz bir istekle yeni üyenin PIN'i belirlendi ve oturum açıldı; gerçek üye 401 aldı.

**Öneri:** Üye tarafı yeni kodda çözülmüş (yöneticinin verdiği 6 haneli kod). Kalan parça için: sıfırlamada tek kullanımlık kodu sunucu günlüğüne ya da komut penceresine yazıp yeni şifreyi onunla istemek.

**İş listesi:** planlı: madde 19 "Oturum ve güvenlik sertleştirmesi" kapsamında değerlendirilmeli; açıkça listede yok.

**Yeni kodda:** Yeni üye için yöneticinin verdiği 6 haneli kod isteniyor (denendi). Tek yöneticinin şifresi sıfırlanınca kod istenmiyor; ağdaki ilk cihaz hâlâ yönetici olabilir.

## Orta önem

### G-02: Yedek ve dışa aktarma dosyasındaki PIN özetleri kırılabilir

**Orta** · Kesin · Yeni kodda: **Kısmen**

**Ne oluyor:** Yönetici "Dışa aktar (JSON)" ya da bir SQLite yedeği indirir. Belgeler bu dosyayı "başka bir diske, USB'ye, buluta kopyalayın", "başka bir cihazdan geri yükleyin" diye öneriyor. Dosyayı eline geçiren herkes üyelerin 4-8 haneli PIN'lerini kırabilir. Uygulama "banka/kart PIN'inizi kullanmayın" diye uyarsa da PIN tekrarı yaygındır.

**Neden:** PIN özeti PBKDF2-SHA512/210k + tuz (güçlü) ama PIN uzayı yalnız 10.000 (4 hane). Özet düz metin olarak dışa aktarma dosyasında duruyor; dosya şifrelenmiyor (madde 30 "tüm veriler şifreli" henüz yapılmamış).

**Nerede:** app/src/server/backup.py:19-27 (`export_data` tüm `DATA_TABLES`'ı, `members.pin_hash` ve `admin_account.password_hash` dahil döker); app/src/server/web.py:479-497 (`/api/export`, `/api/backups/{ad}`)

**Nasıl denendi:** Dışa aktarma dosyasında üç üyenin de PIN özeti doluydu. Bir deneme ölçüldü (0,186 sn): tek işlemciyle 10.000 olasılığın hepsi yaklaşık yarım saat sürer; örnek üyenin PIN'i özetinden bulundu.

**Öneri:** Dışa aktarma ve yedekte giriş özetleri hiç yazılmasın, geri yüklemede o cihazdaki girişler korunsun. Yeni kod bunu JSON için yapmış; indirilen `.sqlite3` yedeğinde özetler hâlâ duruyor. Dosya şifreleme (madde 30) ikisini de kapatır.

**İş listesi:** planlı: madde 30 ile ilişkili ("Tüm veriler şifreli", "dışa aktarmalar korunsun") ama "özet hiç yazılmasın" ayrıca not edilmeli.

**Yeni kodda:** JSON dosyasında özet yok (denendi). İndirilen `.sqlite3` yedeğinde duruyor.

### G-03: Paylaşmayan üyenin hesaplarının adı, türü ve sahibi diğer üyelere görünüyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Mert "paylaşmıyorum" seçse de öteki bütün üyelere hesaplarının **adı**, **türü** ve **sahibi** gider; yalnız bakiye gizlenir. Ötekiler bunu "Aile ve Hesaplar" sayfasında, sınırlı üye ise aktarma penceresinin hesap listesinde görür. Girişi olmayan üyenin hesapları için de aynı. README "Paylaşmayanın hesapları, kartları diğer üyelere görünmez" diyor; hesap adı da kişisel olabilir (ör. "Sürpriz tatil birikimi").

**Neden:** Paylaşılmayan hesapta bakiye, limit ve kart alanları temizleniyor ama satır listede kalıyor; ad, tür ve sahip silinmiyor.

**Nerede:** `app/src/server/access.py:492-497` (`filter_settings`), arayüzde `app/src/web/js/family.js:83,86,88`

**Nasıl denendi:** On kullanıcılı deneme kurulumunda paylaşmayan üyenin hesaplarının adı ve türü her roldeki üyenin ayar yanıtında çıktı.

**Öneri:** Paylaşılmayan hesapta adı "Gizli hesap" yapıp türü göndermemek ya da satırı listeden tamamen çıkarmak.

**İş listesi:** listede yok (madde 13 yalnız yatırımı anıyor; hesap adı kapsanmıyor).

### G-04: Yetkisiz üye kendi adına "ortak" hesap açarak aile kasasına hesap ekleyebiliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Ayar yetkisi olmayan bir üye, sınırlı üye bile, kendi adına "ortak" türünde hesap açınca hesap sessizce **aile kasası** sayılır. Kasayı gören herkesin listesinde çıkar ve herkes oradan aile harcaması yazabilir. Oysa yetkisiz üyenin kasa tanımlaması engellenmek isteniyor: açıkça "kasa" gönderilince sunucu 403 veriyor.

**Neden:** Yetki denetimi yalnız gönderilen alana bakıyor. Alan hiç gönderilmezse "ortak" türünün varsayılanı kasa oluyor ve denetim bunu görmüyor.

**Nerede:** `app/src/server/access.py:447` (`check_family_settings`) ile `app/src/server/records.py:207` (`validate_account`)

**Nasıl denendi:** Üye ve Sınırlı üye rolleriyle ortak hesap açıldı: 201 ve kasa işaretli. Aynı istek kasa alanı yazılarak gönderilince 403.

**Öneri:** Yetkiyi gönderilen gövdeye değil, varsayılanlar uygulandıktan sonraki son değere bakarak denetlemek.

**İş listesi:** listede yok (madde 33 "Ayarlar yalnız yöneticide" ile ilgili ama bu kasa açma yolunu kapsamıyor).

### G-05: "Aile harcaması" kapatılıp bölünen harcama yine aileye açık kaydediliyor

**Orta** · Kesin · Yeni kodda: **Kapandı**

**Ne oluyor:** Elif kendi hesabından yaptığı mutfak harcamasında "Aile harcaması"nı kaldırır, sonra "Kategorilere böl" der. Kutu kaybolur ve parçalar kategorinin varsayılanıyla "aile" olarak kaydedilir. Kişisel saydığı satırı bütçeyi gören üyeler görür; Benim Sayfam ve kasa katkısı da kayar. Tersi de geçerli: işaretlenen kutu bölünce düşer.

**Neden:** Kutu gizliyse `is_family` hiç gönderilmiyor; sunucu yeni kayıtta kategorinin varsayılanını alıyor. (Var olan harcama sonradan bölününce eski değeri korunuyor; yeni eklenen parça için varsayılan geliyor.)

**Nerede:** app/src/web/js/entry.js:225 (kutu bölmede gizlenir), navigation.js:127; app/src/server/ledger.py:109-111

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: kutu kaldırılıp bölününce iki parça da aile harcaması olarak kaydedildi.

**Öneri:** Kutuyu bölmede de göster ve değerini gönder; istenirse parça başına seçim. Hiç değilse kullanıcı elle değiştirdiyse değeri gönder.

**İş listesi:** listede yok (madde 29 kutunun geleceğini tartışıyor; bu hata orada yazmıyor).

**Yeni kodda:** Kutu kaldırıldı; aile ya da kişisel ayrımını kategori belirliyor.

### G-06: Oynanmış bir .sqlite3 yedeği geri yüklenince içindeki gizli kural çalışmaya devam ediyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Yönetici "Dosyadan geri yükle" ile başka bir yerden gelen `.sqlite3` dosyasını yükler. Dosyaya gizlice konmuş bir veritabanı kuralı (tetikleyici) canlı veritabanında kalır ve sonraki kayıtlarda çalışıp verileri sessizce değiştirebilir. Yalnız kendi yedeğinizi yüklüyorsanız tehlike yoktur. JSON dosyası bu riski taşımaz.

**Neden:** Geri yükleme bütünlüğe ve kayıtlara bakıyor, dosyanın içindeki tetikleyici ve görünümlere bakmıyor.

**Nerede:** app/src/server/backup.py:95-139 (`prepare_restore`/`check_restored`: bütünlük ve yabancı anahtar denetlenir ama tetikleyici/görünüm denetlenmez), restore `work.backup(connection)` ile tüm şemayı (trigger/view dahil) canlı DB'ye kopyalar

**Nasıl denendi:** Yedeğe yeni kaydı ikiye katlayan bir tetikleyici eklendi ve yüklendi; sonra girilen 100 TL'lik harcama 200 TL olarak kaydoldu.

**Öneri:** Yalnız **veriyi** boş ve bilinen bir şemaya aktarmak (JSON yolundaki gibi) ya da beklenenden başka tetikleyici ve görünüm içeren dosyayı reddetmek.

**İş listesi:** listede yok (madde 30 "geri yükleme geçici dosyası korunsun" farklı konu).

### G-07: Ağdaki bir cihaz giriş yapmadan herkesin kaydını durdurabiliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Ağa açık kurulumda art arda katılma isteği gönderen tek bir cihaz varken aile üyelerinin kaydı 3-5 saniye bekler, çoğu "İstek işlenemedi" ile düşer. Bekleyen istek kotası dolu olsa da sürer.

**Neden:** Özellikle yavaş olan PIN özeti (burada 221 ms) `BEGIN IMMEDIATE` ile alınan yazma kilidi içinde hesaplanıyor. SQLite 5 saniye bekleyip "database is locked" veriyor, bu da 500 oluyor.

**Nerede:** app/src/server/web.py:246-249 (kilit), family.py:143-148 (özet, sınır denetiminden önce); aynı kalıp web.py:155-173 (giriş) ve :274-279 (PIN değiştirme)

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: yalnız 5 girişsiz bağlantı katılma isteği gönderirken 5 kayıttan 3'ü 5 saniye bekleyip hata aldı; sakinken kayıt anında yazılıyor.

**Öneri:** Özet kilitten önce hesaplansın; ad ve kota denetimi özetten önce yapılsın; "database is locked" için 503 ve "yeniden deneyin" iletisi verilsin. Girişte de doğrulama kilit dışına alınabilir (sayaç zaten kendi kilidinde); eşzamanlı denemelerin sayılması korunmalı.

**İş listesi:** planlı: madde 19 (genel "oturum ve güvenlik sertleştirmesi"; bu ayrıntı yazmıyor).

### G-08: Beş yanlış denemeyle herhangi bir üye, yönetici dahil, dışarıda bırakılabiliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Ağdaki bir cihaz bir üye için 5 yanlış PIN gönderince o üye 1 dakika giremez; sürdürürse 5, 15 dakika ve 1 saat. Gerçek kişi doğru şifreyle de giremez. Açık oturumlar etkilenmez, yalnız yeni giriş durur.

**Neden:** Kilit üyeye bağlı; isteğin hangi cihazdan geldiğine bakmıyor ve giriş yapmadan tetiklenebiliyor.

**Nerede:** app/src/server/access.py:121-139 (`require_pin`: kilit `member_id` anahtarlı, tüm oturumları etkiler)

**Nasıl denendi:** Yönetici için 5 yanlış denemeden sonra doğru şifre 429 aldı; o sırada açık olan oturum çalışmayı sürdürdü. 60 eşzamanlı denemede sayaç 5'i aşmadı, yani kilit atlatılamıyor.

**Öneri:** Sayacı cihaz (IP) ve üye birlikte tutmak ya da daha önce giriş yapılmış cihazda kilidi ayrı saymak.

**İş listesi:** planlı: madde 19 kapsamı; açıkça yok.

### G-09: Aynı adresteki başka bir uygulamanın çerezi girişi sonsuz döngüye sokabiliyor

**Orta** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Doğru şifre yazılır, sayfa yenilenir ve yine giriş ekranı gelir. Hiçbir hata görünmez. Tarayıcı çerezleri porta göre ayırmadığından ev sunucusunda (NAS, Docker) aynı IP'deki öbür uygulamaların çerezleri de gelir.

**Neden:** `SimpleCookie` içinde boşluk ya da çift tırnak olan bir değere rastlayınca bütün başlığı sessizce boş sayıyor; bizim çerez de kayboluyor.

**Nerede:** app/src/server/web.py:75-80

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: önde boşluk ya da tırnak içeren başka bir çerez varken oturum tanınmadı (401); yalnız uygulamanın çerezi varken 200.

**Öneri:** Başlık `;` ile bölünüp yalnız `ab_oturum_PORT` adı aransın. Test eklensin.

## Düşük önem

### G-10: Tarayıcıya güvenlik başlıkları gönderilmiyor

**Düşük** · Kesin · Yeni kodda: **Kapandı**

**Ne oluyor:** Sayfa başka bir sitenin çerçevesine alınıp kullanıcı yanıltılarak bir düğmeye bastırılabilir. Zararlı içerik çalıştıran bir giriş noktası bulunmadı; bu yüzden önemi düşük.

**Neden:** Yanıtlara `Content-Security-Policy`, `X-Frame-Options` ve `X-Content-Type-Options` eklenmemiş.

**Nerede:** app/src/server/web.py:311-320 (`send_json`) ve 514-519 (statik dosyalar): yalnız Content-Type, Content-Length, Cache-Control yazılıyor

**Nasıl denendi:** Yanıt başlıkları okundu: 1.14.0 ve 1.15.0 hazırlığında yok, en yeni kodda var.

**Öneri:** Yeni kodda eklenmiş; başka bir şey gerekmiyor.

**İş listesi:** planlı: madde 19 kapsamı.

**Yeni kodda:** Dört başlık da gönderiliyor.

### G-11: Bir üyenin kasa sayılan hesabından sunucu harcama kabul ediyor, ekran hesabı göstermiyor

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** README "ortak hesaptan ve kasadan kendi adına harcama yazabilir" diyor. Kasa hesabının sahibi bir üyeyse yetkisiz üye formda bu hesabı bulamaz ve kendi kayıtlarının düğmelerini göremez.

**Neden:** Kural iki yerde ayrı yazılmış: sunucu `kasa or owner is None`, arayüz yalnız "sahipsiz" diyor (üstündeki yorum "sahipsiz ya da kasa olan" dese de).

**Nerede:** app/src/web/session.js:33-37 ile app/src/server/access.py:382-386

**Nasıl denendi:** Örnek verili kurulumda gerçek tarayıcıyla denendi: form hesabı göstermedi, aynı hesaba doğrudan istek kabul edildi (201).

**Öneri:** Arayüz koşuluna `is_kasa` eklensin; kalıcısı, sunucunun her hesap ve kayıtta "yazabilir mi" bilgisini vermesi.

### G-12: Yetkisiz üye göremediği kaydın kimliğini deneyerek varlığını öğrenebiliyor (403/404 ayrımı)

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Bir üye, görmediği bir işlem/varlık/hedef kimliğine PUT/DELETE atınca var olan (ama gizli) kayıt için 403,
  hiç olmayan kimlik için 404 alır. Böylece hangi kimliklerin var olduğunu (dolaylı olarak kayıt sayısını/aralığını)
  sayabilir. İçerik sızmaz, yalnız varlık bilgisi.

**Neden:** 404 kontrolü yetki kontrolünden önce yapılıyor; mevcutluk, yetkiden bağımsız olarak dışarı sızıyor.

**Nerede:** `app/src/server/writes.py:52-55` (`apply_write`: önce kayıt çekilir, yoksa 404; varsa `check_write` → 403)

**Nasıl denendi:** Örnek verili kurulumda sunucuya doğrudan istek gönderilerek denendi: var olan ama gizli kayıtlar 403, olmayan kimlik 404 verdi.

**Öneri:** Görülemeyen kayıt için de 404 dönmek. Para etkisi olmadığından öncelik düşük.

### G-13: Kayıt ve yedek dosyalarını Linux'ta aynı bilgisayardaki her kullanıcı okuyabilir

**Düşük** · Kesin · Yeni kodda: **Sürüyor**

**Ne oluyor:** Dosyalar 0644, klasör 0755 ile oluşur. Çok kullanıcılı bir ev sunucusunda başka hesap bütün kayıtları ve şifre özetlerini okuyabilir. README dosyayı açabilenin her şeyi okuyabileceğini söylüyor, ama izinleri daraltmak kolay.

**Neden:** İzin verilmiyor, sistemin varsayılanı kalıyor. Windows'ta klasör kullanıcının kendi profilindedir; orada denenmedi.

**Nerede:** app/src/server/db.py:17 ve 80-88

**Nasıl denendi:** Linux'ta oluşan dosyaların izinleri okundu.

**Öneri:** Veri klasörünü 0700, dosyaları 0600 yap (açılışta `os.umask(0o077)` yeter).

**İş listesi:** ilgili: madde 30 (şifreleme); izinler ayrıca yazılı değil.

### G-14: Kaynağını söylemeyen yazma istekleri kabul ediliyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** İstekte ne `Origin` ne `Sec-Fetch-Site` başlığı varsa sunucu isteği kendi sayfasından gelmiş sayar. Güncel tarayıcılar bu başlıkları gönderir ve oturum çerezi başka siteden hiç gitmez; bu yüzden kötüye kullanılabilen bir yol bulunmadı. Savunma eski tarayıcıda yalnız çereze kalır.

**Nerede:** app/src/server/web.py:331-342 (`same_origin`)

**Nasıl denendi:** Başlıksız yazma 201, yabancı kaynaklı yazma 403.

**Öneri:** Ağa açık kurulumda iki başlıktan birini zorunlu tutmak.

**İş listesi:** planlı: madde 19 kapsamı.

### G-15: Oturumların süresi yok; güvenli bağlantıda çerez yalnız ona özel değil

**Düşük** · Görüş · Yeni kodda: **Kapandı**

**Ne oluyor:** Açık oturum çıkış yapılana ya da sunucu yeniden başlayana kadar sürer; ortak cihazda başkası kullanabilir. Uygulama HTTPS arkasında çalışsa da çerez şifresiz bağlantıda gidebilir.

**Neden:** Oturum kaydında zaman yok; çerezde `Secure` işareti yok.

**Nerede:** app/src/server/access.py:89-101 (`SessionStore`: token'ın TTL'i yok, yalnız çıkış ya da sunucu yeniden başlayınca düşer); web.py:69-73 (çerezde `HttpOnly; SameSite=Strict` var, `Secure` yok)

**Nasıl denendi:** Kod ve çerez başlığı okundu.

**Öneri:** Yeni kodda eklenmiş: kullanılmayan oturum başlangıçta 12 saatte, her oturum en geç 30 günde kapanıyor; HTTPS arkasında çerez `Secure`.

**İş listesi:** planlı: madde 19 kapsamı.

**Yeni kodda:** Oturum süresi ve HTTPS arkasında `Secure` eklendi.

### G-16: Gizli bir üyenin bir kategori-ayda tek harcaması varsa, "gizli harcamalar" toplamı tam tutarı açık ediyor

**Düşük** · Görüş · Yeni kodda: **Sürüyor**

**Ne oluyor:** Bütçeyi gören üye, paylaşmayan üyenin ay-kategori harcama toplamını "Ayrıntısı gizli harcamalar" satırı
  olarak görür (tasarım bu). Ama o ay o kategoride **tek** harcama varsa, bu toplam o işlemin **kuruşu kuruşuna tutarını**
  verir (başlık, hesap, gün gizli kalsa da). Tek kalemlik kategorilerde "paylaşmıyorum" pratikte tutarı gizlemiyor.

**Neden:** Gruplama anahtarı `(ay, üye, kategori)`; grup tek işlemden oluşunca toplam = işlem tutarı. Belge zaten
  "kategori başına ne kadar harcadığını görür" diyor, dolayısıyla bu bilinçli bir ödün.

**Nerede:** `app/src/server/access.py:542-564` (`hidden_totals`)

**Nasıl denendi:** Tek harcaması olan bir kategoride görünen gizli toplam, o harcamanın tutarıyla birebir aynı çıktı.

**Öneri:** Bilinçli karar olarak kalabilir; paylaşım anahtarının yanına "paylaşmasanız da kategori toplamınız görünür" yazmak yeterli.

**İş listesi:** listede yok (karar-listesi madde 4 "gizlilik" tartışması ve yol-haritası madde 7 ile ilgili).
