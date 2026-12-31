# Mimari ve veri modeli

## Uygulama

- Tek süreç: Python standart kitaplığıyla yazılmış HTTP sunucusu (`app/src/server`) ve tarayıcıda çalışan arayüz (`app/src/web`). Derleme adımı ve dış JavaScript bağımlılığı yoktur; Tabler dosyaları depodadır.
- Veri tek bir SQLite dosyasındadır; bir ailenin düşük eşzamanlı kullanımı için yeterlidir. Klasör `AILE_BUTCESI_DATA_DIR`, port `AILE_BUTCESI_PORT` ile değişir (hazır değer 8765).
- Şema `app/migrations/NNN_*.sql` dosyalarıyla sürümlenir. Sunucu açılışta sırası gelmemiş dosyaları uygular ve sürümü `PRAGMA user_version` alanında tutar; önce yedek alınır. Daha yeni sürümün dosyası açılmaz.
- `Host` başlığı tanınmayan istek 421 ile reddedilir (DNS rebinding koruması); ek adlar `AILE_BUTCESI_ALLOWED_HOSTS` ile verilir.
- Ters vekil arkasında cihaz adresi `X-Forwarded-For` başlığının son değeridir; başlığa yalnız `AILE_BUTCESI_TRUSTED_PROXY` ile adı ya da IP adresi verilen vekilden gelen istekte bakılır.
- Kayıt dosyası açılamazsa sunucu kapanmaz: `recovery.py` sorunu ve eldeki yedekleri gösteren bir sayfa sunar, seçilen yedeğe döner. Home Assistant'ta ve ağa açık serviste günlüğe yazılan kod istenir. Açılamayan dosya silinmez, `acilamayan-…` adıyla saklanır; şifreleme açıkken yönetici bu dosyaları Ayarlar'dan siler.
- Veri klasöründeki dosyaları yalnız uygulamayı çalıştıran kullanıcı okuyabilir (Linux'ta `umask 077`).
- Arayüz dosyaları özetleriyle (`ETag`) verilir ve sıkıştırılır. İşlem listesi de özetlidir: değişmediyse yeniden inmez. Liste ekranda parça parça çizilir; toplamlar tarayıcıda bütün kayıtlardan hesaplanır.
- Yeni kayıt isteği `X-Request-Key` başlığı taşır. Yanıtı gelmeyen istek aynı anahtarla yeniden gelirse sunucu ilk yanıtı döner, ikinci kayıt yazmaz (`once.py`; anahtarlar 15 dakika yalnız bellekte durur).

## Kurulumlar

| Kurulum | Kayıtlar | Erişim |
|---|---|---|
| Home Assistant eklentisi | `/data` | Yalnız Home Assistant'ın ara sunucusu (Ingress) |
| Docker servisi | `aile-veri` diski (`/data`) | Ev ağı, düz HTTP |
| Windows paketi | `%LOCALAPPDATA%\AileButcesi` | Yalnız o bilgisayar; `--ag` ile ev ağı |
| Kaynak koddan | proje içinde `local-data/` | Yalnız o bilgisayar |

## Klasörler

```text
app/src/server/     API, finans kuralları, doğrulama, erişim denetimi
app/src/web/        arayüz (js/ klasöründe sayfa sayfa betikler; ortak davranış forms.js)
app/migrations/     sürümlü veritabanı şeması
app/tests/          sunucu testleri (Python) ve arayüz hesaplarının testleri (web.test.mjs)
app/tests/ekran/    ekranların gerçek sunucuyla uçtan uca denemesi (jsdom; uygulamaya girmez)
deployment/         Docker ve Windows paketi, Home Assistant belgesi (eklenti dosyaları depo kökünde)
local-data/         yerel kayıtlar; depoya girmez
```

## Giriş ve görünürlük

`members.pin_hash` (PBKDF2-SHA512, tuzlu), `members.sharing` (0/1; şema 23) ve `categories`, `transactions`, `recurring` üzerinde `is_family`. Kurallar `app/src/server/access.py` içindedir ve sunucuda uygulanır: her yanıt giriş yapana göre süzülür (`Viewer`), yazma istekleri sahipliğe ve role göre denetlenir. Arayüzün sayfa gizlemesi yalnız kolaylıktır.

- Paylaşmayan üyenin satır, hesap, kart, yatırım ve hedefleri başka üyeye gitmez. Bütçeyi gören üyeye harcamaları ay, üye ve kategori toplamı olarak döner (`private` satırları). Grafik için gizli tutarlar günlere eşit dağıtılır (`spread_evenly`); gün bilgisi verilmez.
- Home Assistant Ingress çerezi, yapılandırılmış vekilin bildirdiği `X-Forwarded-Prefix` veya eski `X-Ingress-Path` eklenti yoluyla sınırlanır. Geçerli eklenti yolu bildirilmezse tarayıcının varsayılan istek klasörü kullanılır; Home Assistant köküne yayılmaz. Bağımsız kurulumun kök yolu değişmez.
- Oturumlar bellekte tutulur (`GET`, `POST`, `DELETE /api/session`; `HttpOnly`, `SameSite=Strict` çerez). Her 5 yanlış denemede bekleme uzar: 1, 5, 15 dakika, sonra 1 saat.
- `PUT /api/me` paylaşımı ve PIN'i, `DELETE /api/members/{id}/pin` yöneticinin sıfırlamasını yapar.

## Yönetici, katılma isteği ve roller

- Yönetici bir roldür: `roles.is_admin = 1` olan "Yönetici" rolü (göç 025 ekler). Bu roldeki üye bütün kayıtları görür (`Viewer.sees_all`); kendi girişi olan başka üyenin hesap ve kart tanımını değiştiremez. Rol silinmez ve değiştirilmez; en az bir yönetici kalır. Rolü yalnız bütün kayıtları gören biri verir; verirken `new_password` zorunludur. Kimse kendi şifresini bu yolla değiştirmez (`PUT /api/me`).
- Yönetici şifresi 6-64 karakterdir ve `members.pin_hash` içinde durur. `members.has_password` giriş kutusunun şifre mi PIN mi isteyeceğini söyler; rolü alınan eski yönetici şifresiyle girmeyi sürdürür.
- `POST /api/admin` yalnız yönetici yokken çalışır: yazılan ad etkin bir üyeyle eşleşirse o üye, yoksa yeni bir üye yönetici olur. Kilitli eski kurulumda yalnız PIN'li ilk üye kurabilir.
- `admin_account` eski sürümlerden kalan, aile üyesi olmayan hesaptır (oturum kimliği 0); yeni kurulumda oluşturulmaz. `PUT /api/admin` adını ve şifresini değiştirir, `DELETE /api/admin` şifreli bir yönetici üye varsa kaldırır.
- Yönetici varken her veri isteği oturum ister ve her üye PIN'le girer; PIN'i olmayan üye ilk girişte `code` (yöneticinin `POST /api/members/{id}/code` ile aldığı, 7 gün geçerli tek kullanımlık kod) ve `new_pin` ile belirler. Yönetici şifresi sıfırlandıysa kod komutun çıktısına (Home Assistant'ta eklenti günlüğüne) yazılır; kodsuz yeni şifre belirlenemez.
- Oturum `household.session_minutes` kadar kullanılmazsa, her durumda 30 günde kapanır; `?auto=1` istekleri süreyi uzatmaz.
- Şifreleme isteğe bağlıdır (`vault.py`, `encryption.py`): dosyanın başlığı `SQLite format 3` değilse SQLCipher'la açılır. `sifre-anahtarlari.json` veri anahtarının Argon2id + AES-GCM ile sarılmış kopyalarını tutar; yönetici ya da şifresi değişince `database()` çıkışında güncellenir. `.aile-yedek` = başlık + anahtar kopyaları + şifreli veritabanı.
- Demo (`POST` ve `DELETE /api/demo`) `demo/demo.sqlite3` dosyasında ayrı bir veritabanıdır; `demo/acik` dosyası varken uygulama onunla çalışır, günlük yedek yine ailenin veritabanından alınır.
- `join_requests` (ad, PIN özeti): giriş ekranından `POST /api/join` (en çok 10 bekleyen istek), ad ve PIN özetinden başka bilgi tutulmaz; geri yüklemede bekleyen istekler korunur ve dışa aktarmaya girmez, yöneticinin onayı `POST /api/join/{id}` (isteğe bağlı `role_id`, yoksa "Üye"; yönetici rolü bu yolla verilmez), reddi `DELETE /api/join/{id}`.
- `roles` (`name`, `see_budget`, `see_kasa`, `see_investments`, `manage_settings`, `is_admin`) ve `members.role_id`. Hazır roller: 1 Tam yetkili, 2 Üye (yeni üyenin rolü), 3 Sınırlı üye ve Yönetici. `manage_settings` diğer üç izni gerektirir (tablo kısıtı). `POST/PUT/DELETE /api/roles` yalnız yöneticiye açıktır; "Üye", "Yönetici" ve kullanılan rol silinmez. Göç 024: `can_manage` açık olan üye 1, kapalı olan 2 numaralı role taşınır.
- Görme izinleri sunucuda uygulanır: bütçe yoksa bütün gelirler (kendi düzenli geliri dahil), oranlar, senaryolar ve kapanış tutarları yanıttan çıkar, kasa izni de yoksa aile kategorileri dönmez; üye yalnız kendi sınırını tutar olarak alır, rapor ve yıl özeti 403 döner; kasa yoksa kasa dökümünden yalnız kendi katkısı kalır ve ortak hesapların bakiyesi gizlenir; yatırım yoksa aileye ait ve başkasının varlıkları (fiyat alma yanıtındaki adları dahil) dönmez.
- `manage_settings` yoksa üye kategorilere, senaryolara, yıl kapanışına, döviz kuruna, kendi gelirine ve ortak ya da başkasına ait tanımlara yazamaz (`check_family_settings`).
- Aynı üyenin işlem ve tekrar kuralı sınırı (`check_restricted_movement`): yalnız kendi adına yazılmış kaydı değiştirir; kendi hesabında her kaydı, ortak hesapta ve kasada (birikim kutusu hariç) yalnız harcama ve iadesini ekler, düzeltir, siler.
- Elle fiyat (`check_price_write`): kişiye ait varlıkta yalnız sahibi; aile varlığında ve döviz kurunda `manage_settings`.
- `members.kasa_expected_from`: beklenen kasa katkısının geçerli olduğu ilk ay.
- Yöneticisi olmayan eski kurulumda en küçük kimlikli etkin üye yönetici sayılır ve PIN isteğe bağlıdır.
- Geri yüklenen dosyada yönetici yoksa şu anki yöneticiler korunur: adı eşleşen üye rolü ve şifreyi alır, eşleşme yoksa ayrı yönetici hesabı oluşturulur.
- Dışa aktarma dosyasındaki giriş bilgileri okunmaz; yükleme onayı, dosyada yönetici olup bugün olmayanları adıyla yazar.
- Ağa açık serviste ve Home Assistant'ta hiçbir yönetici giremiyorsa (giriş bilgisi çıkarılmış yedekle yeni kurulum) giriş kodu sunucu günlüğüne yazılır.
- Ağa açık servis (Docker): `AILE_BUTCESI_HOST` döngü adresi değilse veri istekleri PIN olmasa da oturum ister; `Host` başlığında IP adresi ya da `AILE_BUTCESI_ALLOWED_HOSTS` içindeki ad kabul edilir.
- Komut satırı: `--yonetici-sifirla` eski hesabı kaldırır ve yönetici üyelerin şifresini siler (yöneticisi olmayan eski kurulumda ilk üyeye giriş kodu verir), `--pin-sifirla "Ad"` üyenin PIN'ini kaldırır ve yeni PIN için giriş kodu verir.

## Birikim kutuları

`accounts.saving_category_id`, bir aile hesabının (sahipsiz, kredi kartı olmayan) hangi birikim kategorisinin parasını tuttuğunu söyler (`reserve`, `investment_allocation`, `personal_goal`). Ayrılan tutar ayrıca saklanmaz: kutunun hesaplarına dışarıdan gelen transferler eksi dışarıya gidenlerdir (`GET /api/settings` içinde `savings`). Kutunun güncel tutarı hesap bakiyeleri ve aile yatırımlarının değeridir. `POST /api/kasa/distribute` birden çok transferi birlikte kaydeder.

## Yıla özel oranlar

`plan_years` (yıl): plana eklenmiş yıllar. `POST /api/years` yılı oranları ve yeni kategorileriyle ekler, `DELETE /api/years/{yıl}` siler, `PUT /api/category-groups` grubu adlandırır, taşır ya da kaldırır. Oran yalnız eklenmiş yıla yazılır; bir yılı değiştirmek sonraki yılı değiştirmez. `/api/settings` yanıtındaki `limits` kişisel kategorilerin üye başına aylık eşit payı, `fixed_limits` üyeye özel sabit sınırlar, `investment_flow` ay ay ayrılan, varlığa dönen ve bekleyen yatırımdır.

`year_rates` (yıl, kategori, oran): bir kategorinin bir yıldaki oranı, o yıl ya da daha önceki bir yıl için en son girilen satırdır; satır yoksa `categories.rate_bp` kullanılır. Kapalı yılda her zamanki gibi `plan_rates` geçerlidir. `POST` ve `PUT /api/categories` gövdesinde `year` verilirse `rate_bp` o yıldan itibaren geçerli olur; yeni kategori önceki yıllarda pay almaz. Etkilenen her açık yılda toplam %100'ü aşamaz.

## Uygulanan veri modeli (şema sürümü 47)

Cihazda kalan, uygulama içinden yedek yüklenince geri gelmeyen otomatik faiz onayı: `interest_auto_rules`. Hesap sahibi `POST /api/interest/auto` ile gelecekteki tek vadeye açık onay verir. `interest_postings` elle/otomatik kayıt türü, otomatik onayı veren üye ve onay tarihini taşır. Yerel sunucu 60 saniyede bir vadesi gelen onayları denetler; vade +7 günden sonra otomatik kayıt yapmaz.

İsteğe bağlı ikinci faktör ve güvenlik olayları ayrı, cihazda kalan tablolardır: `second_factors` ve `security_events`. Kullanım ve dışa aktarma sınırları için [İki adımlı giriş ve güvenlik olayları](iki-adimli-giris.md).

| Tablo | Alanlar | Not |
|---|---|---|
| `household` | tek satır: aile adı, kurulumu yapan kişinin adı, ilk kurulum bitti mi, `auto_fx` (kur ve fiyat kendiliğinden alınsın), oturum süresi, menüden kaldırılan sayfalar, `currency` (ailenin para birimi: TRY, USD, EUR, GBP; kurlar buna göre tutulur, Merkez Bankası kurları çapraz kurla çevrilir) | Kaydı olan veritabanında göç kurulumu tamamlanmış sayar. Boş veritabanında ilk açılışta 4 adımlı kurulum (aile, üyeler, hesaplar, oranlar) açılır; "Sonra" o oturum için kapatır. `PUT /api/household` |
| `members` | ad, düzenli aylık gelir (kuruş), etkin, `role_id`, `sharing`, `pin_hash`, `has_password`, `kasa_expected_minor`, `kasa_expected_from` | Plan, işlem girilmemiş aylarda bu gelirlerin toplamını kullanır |
| `member_incomes` | üye, geçerli olduğu ay (YYYY-AA), aylık düzenli gelir | Bir ayın beklenen geliri, her üyenin o aya kadarki son kaydıdır; zam yalnız geçerli olduğu aydan sonrasını değiştirir. Aylara göre girişte `PUT /api/members/{id}` gövdesindeki `incomes` ({yıl: 12 tutar}) yalnız değişen ayları yazar. Pasifleştirilen üyeye sonraki aydan 0 yazılır, geri etkinleştirince kaldırılır. `members.monthly_income_minor` bugünkü değerin önbelleğidir; ekrana her istekte geçmişten hesaplanan değer gider |
| `accounts` | ad, tür (nakit, banka, ortak, kredi_karti, birikim, yatirim), sahibi, kart hesap kesim günü, son ödeme günü ve limiti, aile kasası işareti, bakiye takibi, açılış bakiyesi ve tarihi, etkin | Sahibi boşsa ortak hesaptır. Bakiye = açılış bakiyesi + açılış tarihinden bugüne gelir − gider − giden transfer + gelen transfer; gelecek tarihli kayıtlar sayılmaz. Kredi kartında eksi bakiye borçtur. Bakiyesi izlenmeyen hesapta rakam gösterilmez. `PUT` gövdesinde `real_balance_minor` bugünkü gerçek tutardır; açılış bakiyesi aradaki fark kadar düzeltilir |
| `account_activity` | hesap, etkinliğin değiştiği yerel gün, etkinlik, ilk bilinen değişiklik öncesi görünürlük | Yeni pasifleştirme veya yeniden etkinleştirme yalnız o tarihten sonraki net varlık noktalarını değiştirir. Önceki günlere tarih uydurulmaz; eski tarihsiz pasif hesapların önceki görünümü korunur. Aynı günün son durumu tutulur. Borcu olan pasif kart hesaba katılır. Dışa aktarma ve geri yüklemede saklanır. |
| `interest_postings` | hesap, onaylı dönem, kayıt tarihi, anapara, faiz oranı/gün esası, brüt/stopaj/net, para birimi ve bağlı işlem kimliği | `accounts.interest_rule` isteğe bağlı kural; `POST /api/interest/quote` önizleme, `POST /api/interest/post` kullanıcı onayı ve atomik tek kayıt. Çakışan dönem, yinelenen onay ve doğrudan düzenleme/silme engellenir; kapalı yıla kayıt yok. |
| `categories` | ad, grup, davranış (expense, donation, reserve, investment_allocation, personal_goal, income), oran (baz puan), sıra, etkin | Gider/bağış dışındaki tahsisler kalan bütçeye girmez; etkin oranların toplamı %100'ü aşamaz |
| `transactions` | başlık, tarih, tutar (kuruş), tür, `member_id`, `account_id`, `target_account_id`, `category_id`, `recurring_id`, `split_group`, `refund_of`, `outside_budget` | Ad sütunları kayıt anındaki adı saklar; ekranda tablodaki güncel ad gösterilir. Bölünmüş giderin parçaları aynı `split_group` (ilk parçanın kimliği) değerini taşır. İade eksi tutarlı giderdir; `refund_of` iadesi yapılan harcamayı gösterir |
| `inflation_rates` | yıl, önceki yıla göre ortalama enflasyon (baz puan) | `PUT /api/inflation`; yıllık raporda önceki yılı bu yılın parasına çevirir |
| `recurring` | başlık, tür, tutar, üye, hesap, hedef hesap, kategori, sıklık (weekly, monthly, yearly), sabit gün, sonraki tarih, bitiş tarihi, `outside_budget`, etkin | Hiçbir zaman kendiliğinden kaydedilmez. Sonraki tarihi 7 gün içinde ya da geçmişte olan etkin kurallar Genel Bakış'ta "Kaydet" ve "Atla" ile çıkar. Aylık ve yıllıkta sabit gün ay sonuna sıkıştırılır (31 → 30 Kasım → 31 Aralık). Bitiş tarihi geçilince kural pasifleşir |
| `year_closings` | yıl, kapanış zamanı, gerçekleşen gelir, harcama ve bağış tahsisi, harcanan, kalan, `moved_minor`, hedef kategori | Kalan = Σ(yılın geliri × oran − harcama), aşımlar dahil. Sonraki yıla hiçbir tutar geçmez. Kapanmadan önce `remaining`, sağlık ve yatırım payından henüz ayrılmamış tutarı (yatırıma harcama bütçesinden kalan eklenir, aşım düşülür) verir; `POST /api/years/{yıl}/close` gövdesinde `source_account_id` ve `items` gelirse bunlar 31 Aralık tarihli transfer olarak yazılır ve toplamı `moved_minor` olur. `transfer_minor` eski sürümlerden kalmıştır, kullanılmaz. Kapalı yıla işlem eklenemez, düzenlenemez, silinemez; yıl yeniden açılabilir |
| `kasa_expectations` | üye, geçerli olduğu ay, aylık beklenen kasa katkısı (0: serbest) | Tutar değişince önceki aylar o günkü tutarla karşılaştırılır |
| `member_limits` | üye, kategori, geçerli olduğu ay, tutar | Kişisel kategoride üyeye özel sabit aylık sınır (`PUT /api/members/{id}` gövdesinde `limits`). Bütçenin kalanı öteki üyelere eşit bölünür; boş tutar yeniden eşit pay demektir |
| `plan_limits` | yıl, ay, üye, kategori, tutar | Kapanışta o yılın kişisel harcama sınırları saklanır (üye boşsa eşit pay). Sonradan eklenen üye ya da aileye çevrilen kategori kapalı yılı değiştirmez |
| `plan_rates` | yıl, kategori, oran | Kapanışta etkin kategorilerin oranları dondurulur (pasifler 0). Kapalı yılın ayları ve planı bu oranlarla gösterilir; sonradan oran değişse de değişmez |
| `assets` | ad, sembol, tür (hisse, fon, etf, altin, doviz, kripto, tahvil, diger), para birimi (TRY, USD, EUR, GBP), sahibi, bağlı hesap, etkin | İşlemi ya da fiyatı olan varlığın para birimi, işlemi olan varlığın hesabı değiştirilemez. Kredi kartına bağlanamaz |
| `investment_trades` | varlık, tür (buy, sell, dividend, fee), tarih, adet (milyonda bir), birim fiyat, tutar, masraf, kur (milyonda bir), satış parasının aktarma kaydı (`transfer_id`) | Alım ve satışta adet × fiyat, temettü ve masrafta tutar kullanılır. Satış, o tarihe kadar eldeki adetten fazla olamaz. Yabancı para biriminde işlem günü kuru zorunludur. Kapalı yıla işlem girilemez, silinemez |
| `asset_prices`, `fx_rates` | varlık ya da para birimi, tarih, fiyat ya da kur, kaynak | Elle girilir ya da TCMB, TEFAS, Yahoo Finance ve CoinGecko'dan alınır (aşağıda), ileri tarih olamaz; aynı güne ikinci giriş öncekini günceller |
| `scenarios` | ad, gelir düşüşü (baz puan), ek aylık gelir, not, `member_id`, `active_since` | Ad Türkçe büyük/küçük harf farkı gözetmeden tekildir. Göç, eski örnek senaryoyu "İşsizlik" adıyla kurar. `member_id` doluysa düşüş yalnız o üyenin gelirine uygulanır. `active_since` doluysa senaryo devrededir; aynı anda en çok bir senaryo devrede olur (`PUT` gövdesinde `is_active`) |
| `scenario_rules` | senaryo, kategori, kesinti (baz puan, 1-10000) | Kural yoksa kategori korunur; 10000 durdurulur. Senaryo ya da kategori silinince, kategori gelire çevrilince kural gider |

Kayıtlarda kullanılmış üye, hesap ya da kategori silinmez, pasifleştirilir; pasif kayıt yeni işlemde seçilemez ama geçmiş işlemlerde kalır. API: `GET /api/settings`, `POST /api/{members|accounts|categories|recurring}`, `PUT` ve `DELETE /api/{...}/{id}`, `POST /api/recurring/{id}/post` ve `/skip`. Görülen vadeyi (`occurrence`) veya işlem tutarı/tarihi değişikliğini gönderen tekrar kaydetme ve atlama istekleri, `GET /api/settings` yanıtındaki güncel kuralın tam sayı `version` değerini de göndermelidir. Sürüm eksik ya da eskiyse sunucu 409 döndürür ve kayıt/tarih değişmez; sayfa yenilenip güncel kural yeniden seçilir. Parametresiz eski API çağrısı açıkça sunucudaki güncel kuralı işler. `POST /api/transactions` gövdesinde `repeat` verilirse işlemle birlikte kural da oluşur. Üye gelirinde `income_from` (geçerli olduğu ay) ve `remove_income_from` (yanlış ayı kaldırma) kullanılır. Yıl sonu: `GET /api/years/{yıl}/close` özet, `POST` kapatır (en erken o yılın 31 Aralık'ında), `DELETE` yeniden açar.

Kart ekstresi: dönem, bir önceki hesap kesiminin ertesi gününden kesim gününe kadardır (kesim günü boşsa takvim ayı). Son ekstre, bakiye izleniyorsa kesim günündeki borçtur, izlenmiyorsa o dönemin harcamasıdır; kesimden sonraki karta transferler ve karta girilen gelirler ödeme sayılır. Ödenmemiş kısım, son ödeme günü 7 gün içindeyse ya da geçtiyse "Yaklaşan ödemeler"de gösterilir; karta aylık tekrar eden ödeme kuralı varsa hatırlatma o kurala bırakılır. Kullanılan limit = güncel borç + ileri tarihli kart harcamaları.

Taksitli alışveriş: toplam tutar taksit sayısına bölünür, kuruş artığı ilk taksite yazılır ve her ay için bir gider kaydı oluşur (`installment_group` ilk taksitin kimliği, `installment_no`, `installment_count`). Grup bütün olarak düzenlenir ve silinir; yalnız kredi kartı gideri taksitlendirilir, bölme ve tekrar ile birlikte kullanılmaz. İade ilk taksite bağlanır, sınırı alışverişin toplamıdır.

Aile kasası: `is_kasa` işaretli hesaplardır (yeni ortak hesap kendiliğinden işaretlenir; kredi kartı ve yatırım hesabı işaretlenemez). Katkı, kasa dışı hesaptan kasaya transfer (kaynak hesabın sahibine, sahibi yoksa işlemdeki üyeye yazılır) ve kasaya girilen gelirdir. Kasadan üyenin kendi hesabına dönen para geri alımdır; karta ödeme ve sahipsiz hesaplara aktarma ayrı satırlardır; kasa hesapları arasındaki transfer sayılmaz. Üyede aylık beklenen katkı (`kasa_expected_minor`) isteğe bağlıdır.

Birikim hedefi (`goals`): sahibi (boşsa aile), hedef tutar, isteğe bağlı tarih. Bir hesaba bağlıysa biriken, hesabın bakiyesidir (bakiyesi izlenmeli, kredi kartı olamaz, bir hesap tek etkin hedefe bağlanır). Bağlı değilse `goal_entries` toplamıdır; bu kayıtlar hesaplarda para hareketi oluşturmaz, eksiye düşemez ve ileri tarihli olamaz. Aylık gereken = kalan / hedef tarihine kalan ay (en az 1). `completed: true` hedefi pasifleştirir ve `completed_date` yazar.

Silineni geri alma: `DELETE /api/transactions/{id}` yanıtındaki `undo` anahtarı 10 dakika içinde `POST /api/transactions/undo` ile gönderilirse satırlar aynı kimliklerle döner. Silinen satırlar yalnız sunucunun belleğinde tutulur; dosyaya, yedeğe ve günlüğe yazılmaz.

Benim Sayfam (arayüzde hesaplanır): kişisel harcama, kişinin kendi hesap ve kartlarından yapılanlar ile sahipsiz, kasa olmayan hesaplardan onun adına girilenlerdir; kasadan ödenenler katılmaz. Gelirden kalan = gelir − kişisel harcama − kasaya katkı + kasadan geri alınan + başka üyenin hesabından gelen (verilen düşülür). Varlıklar: kişinin kasa olmayan hesapları (kart borcu eksi olarak) ve sahibi olduğu yatırımlar.

Aylık kategori hedefleri: içinde bulunulan ve gelecek aylarda her üyenin maaşı girildiyse girilen, girilmediyse beklenen tutar; geçmiş aylarda gelir girildiyse yalnız girilenler, hiç girilmediyse beklenen gelir. Ek gelirler her durumda eklenir. Yıllık plan, 12 ayın beklenen gelirinin toplamıdır.

Yatırımlar: maliyet TL'ye işlem günü kuruyla çevrilen ortalama maliyettir, alım masrafı maliyete eklenir; satışta satılan payın maliyeti düşer, fark gerçekleşen kâr/zarardır. Güncel değer son girilen fiyat × son kurdur; son işlemden eski fiyat yerine son işlem fiyatı, 7 günden eski fiyat ya da kur "fiyat eski" olarak işaretlenir. Hesaba bağlı varlıkta alım, satış, temettü ve masraf o hesabın bakiyesine yansır; bütçedeki yatırım tahsisi ayrıdır. Tutarlar tam sayıyla hesaplanır, yarımlar sıfırdan uzağa yuvarlanır. Piyasa değerlemesi adet × hassas fiyat × kur üzerinden yalnız aile para birimindeki son tutarda yuvarlanır; kaydedilen alım, satım ve diğer nakit hareketlerinin hesabı değişmez. API: `GET /api/portfolio`, `POST /api/{assets|trades}`, `PUT` ve `DELETE /api/{assets|trades}/{id}`, `POST /api/prices`, `POST /api/fx`.

Senaryolar: normal aylık harcama = bu ayın beklenen düzenli geliri × kategorinin güncel oranı (seçili aydan bağımsız). Senaryo geliri = gelir − düşen gelir × düşüş + ek gelir (düşen gelir: tek üyenin senaryosunda o üyenin geliri, yoksa aile geliri); senaryo harcaması = Σ normal × (1 − kesinti). Açık varsa, bakiyesi izlenen hesapların toplamı (kart borcu düşülür, yatırım hesapları hariç) açığa bölünerek kaç ay yeteceği gösterilir. Senaryo normal planı ve bütçeyi değiştirmez. API: `POST /api/scenarios` (`rules`: `[{category_id, cut_bp}]`), `PUT` (rules verilirse tüm kurallar değişir), `DELETE /api/scenarios/{id}`.

Bütçe dışı gelir (`outside_budget`): düzenli olmayan gelirde seçilir; aylık bütçe tabanına, kişisel sınırlara, yıllık plana ve kapanışa girmez, hesap bakiyesi ve raporlarda durur.

Bölünmüş işlem ve iade: `POST /api/transactions` gövdesinde `splits: [{category_id, amount_minor}]` (2-20 parça, toplam tutara eşit, yalnız gider, tekrar yok) her kategori için bir kayıt oluşturur; ortak alanlar (başlık, tarih, üye, hesap) aynıdır. Grubun bir parçası `splits` ile düzenlenir (yerinde güncellenir, tek parça kalınca sıradan işlem olur) ve silinince bütün grup silinir. İade `transaction_type: "refund"` ve artı tutarla gönderilir, eksi tutarlı gider olarak saklanır: kategori harcamasını düşürür, parayı hesaba geri koyar (kartta borcu azaltır). `refund_of` verilirse iadeler toplamı harcamayı aşamaz ve iade harcamadan önceye girilemez; iadesi olan harcamanın tutarı iadelerin altına düşürülemez, türü değişemez, ilk iadeden sonraya taşınamaz. Harcama silinirse iadeleri bağımsız iade olarak kalır. İade, girildiği ayın ve yılın harcamasından düşer.

Yıllık rapor: `GET /api/reports/{yıl}` aylara göre gelir ve gider (iadeler düşülmüş, transferler hariç), kategori bazında plan (yılın gerçekleşen geliri × oran, kapalı yılda dondurulmuş oran), gerçekleşen ve önceki yıl, üyeler, iade sonrası net tutara göre en büyük 5 harcama ve yatırım alım/satım/temettü toplamlarını döner. Kategorisiz eski kayıtlar ve sonradan gider dışına çevrilen kategoriler "Diğer / kategorisiz" satırında toplanır; satırlar toplamı gider toplamına eşittir. `GET /api/reports/{yıl}.csv` aynı tabloyu Excel'in Türkçe ayarına uygun (noktalı virgül, virgüllü ondalık, UTF-8 BOM) indirir; formül gibi başlayan hücrelerin önüne kesme işareti konur.

Varlık fiyatları: `assets.price_source` (elle, tefas, yahoo, coingecko) ve `assets.price_code` (TEFAS fon kodu, Yahoo Finance sembolü, CoinGecko kimliği). `POST /api/prices/fetch` kaynağı seçilmiş etkin varlıkların son fiyatını alır: TEFAS'ta yatırım ve emeklilik fonları tek adresten aranır; Yahoo Finance'te fiyatın para birimi varlıkla aynı olmalıdır; CoinGecko fiyatı varlığın para biriminde ister. Fiyat `asset_prices.price_e10` sütununda birim × 10^10 olarak saklanır (fonlarda 6, ucuz kriptoda daha çok ondalık); `price_minor` kuruşa yuvarlanmış kopyadır. Bir varlıktaki hata diğerlerini durdurmaz, hatalar varlık adıyla döner. Aynı gün elle girilen fiyat korunur. Kendiliğinden alım kurlarla aynı `household.auto_fx` ayarına ve zamanlamaya uyar; yalnızca hiçbir fiyat alınamadıysa 15 dakikada bir yeniden denenir. Uygulama kendini `aile-butcesi/<sürüm>` olarak tanıtır; bir kaynak isteği geri çevirirse o varlık için hata gösterilir. `AILE_BUTCESI_TEFAS_URL`, `AILE_BUTCESI_YAHOO_URL` ve `AILE_BUTCESI_COINGECKO_URL` test için başka adres verir (`{code}`, `{currency}` yer tutucularıyla).

Döviz kurları: `POST /api/fx/tcmb` Merkez Bankası'nın `today.xml` dosyasından USD, EUR ve GBP döviz alış kurunu alır ve bültenin tarihiyle `fx_rates` tablosuna `TCMB` kaynağıyla yazar; aynı gün için elle girilmiş kur korunur. Sayfa açılınca ve açık kaldıkça saatte bir `?auto=1` ile istenir; sunucu başarılı alımdan sonra 3 saat, hatadan sonra 15 dakika içinde yeniden denemez, `household.auto_fx` kapalıysa hiç denemez. Bağlantı yoksa son kur kalır ve uyarı gösterilir. Dosya 512 KB ile sınırlıdır, varlık (entity) tanımı içeren XML reddedilir. `AILE_BUTCESI_TCMB_URL` ortam değişkeni test için başka bir adres verir.

Yazma istekleri (POST, PUT, DELETE) başka bir siteden gelirse (`Origin` ya da `Sec-Fetch-Site` farklıysa) 403 ile reddedilir.

## Yedek ve geri yükleme

- Home Assistant yedeği uygulama açıkken alınır. `config.yaml` içindeki `backup_pre`, `pause.py` ile veritabanına SQLite'ın yazma kilidini koyar, `backup_post` kaldırır; arada okuma sürer, yazma ve yeni giriş isteği 503 alır. `backup_post` gelmezse kilit 10 dakika sonra kendiliğinden kalkar. Dosyanın içi okunmadığından şifreli ve kilitli kayıtlarda da çalışır.
- Yedekler veri dizinindeki `yedekler/` klasörüne SQLite'ın yedekleme API'siyle alınır: açılışta ve açık kaldıkça saatte bir bakılarak günde bir kez (`gunluk`), şema güncellemesinden önce (`goc-oncesi-vN`), geri yüklemeden önce (`geri-yukleme-oncesi`) ve elle (`elle`). En yeni 30 günlük yedek ve ayrıca her ayın ilki (24 ay) tutulur; elle alınanlar kendiliğinden silinmez, yönetici Ayarlar'daki listeden siler.
- `GET /api/export` tabloları (bekleyen katılma istekleri ve giriş bilgileri dışında) tek JSON dosyası olarak indirir (`app`, `format`, `schema_version`, `exported_at`, `tables`).
- `POST /api/restore` JSON ya da `.sqlite3` dosyası alır; `POST /api/backups/{ad}/restore` listedeki yedeği geri yükler. `?dry_run=1` yalnız dosyadaki kayıt sayılarını döndürür.
- Geri yükleme önce geçici bir veritabanında yapılır: JSON için dosyanın şema sürümüne kadar göç, kayıtlar, sonra kalan göçler; ardından tür, tarih, CHECK, yabancı anahtar ve bütünlük kontrolleri. Dosya geçmezse asıl veriye dokunulmaz ve yedek de alınmaz.
- `GET /api/backups` listeyi, `GET /api/backups/{ad}` dosyayı verir; ad deseni dışındaki yollar 404 döner.

## Piyasa verisi

Sağlayıcılara yalnız sunucu bağlanır; arayüz onları doğrudan çağırmaz. Seçilen dört kaynak anahtar istemez: Merkez Bankası (kur), TEFAS (fon), Yahoo Finance (hisse, ETF) ve CoinGecko (kripto). Saklanan bilgi varlık ya da para birimi, tarih, fiyat ve kaynaktır; çekilme saati ve gecikme durumu saklanmaz. Eski fiyat silinmez ve yeniymiş gibi gösterilmez.

## Doğruluk kuralları

- Transfer hesap bakiyelerini değiştirir, gelir/gider toplamını değiştirmez.
- Kredi kartı harcaması giderdir; kart ödemesi ikinci gider değildir.
- Rezerv ve yatırım tahsisi tüketim gideri olmaz.
- Yatırım alımı nakit ile varlık arasındaki dağılımı değiştirir, işlem anında net varlığı azaltmaz.
- Yüzde dağıtımındaki yuvarlama farkı raporlanır; toplam tahsis geliri aşmaz.
- Yıllık plan sürümlenir; geçmiş aylar yeni kurallar yüzünden sessizce değişmez.
- Kullanılmış kategori silinmez, pasifleştirilir.

## Veri güvenliği

- Kayıtlar kurulumun kendi diskindedir; `local-data/` ve `*.sqlite3` depoya girmez.
- Günlüğe tutar, açıklama, anahtar ya da sağlayıcı yanıtı yazılmaz; yalnız istek yolu, durum kodu ve hatanın türü yazılır.
- Dışa aktarma (JSON, CSV) yalnız kullanıcı isteğiyle yapılır ve şifrelenmez.
- Geri yüklenen veritabanında uygulamaya ait olmayan tetikleyici ya da görünüm varsa dosya reddedilir.
