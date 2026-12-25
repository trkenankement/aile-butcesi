# İş listesi (iki kol)

Numaralar sabittir. **Kol A:** `claude/admiring-babbage-f1v7u9` dalı; göç isteyen ya da ortak mantık ve ekran değiştiren işler.
**Kol B:** diğer kodlama aracı, kendi dalında; yalıtık ve göç istemeyen işler. Birleştirmede önce Kol A, sonra Kol B.

## Kol A

| No | İş | Not / karar |
|---|---|---|
| 1 | ✔ Başkası adına kart ve kişisel hesap açılamasın | Girişi olan üyenin hesabını yalnız kendisi, girişi olmayanınkini yönetici açar |
| 2 | ✔ Windows'ta yönetici sıfırlama Türkçe yazıda (cp1252) çökmesin | `server.py` |
| 3 | ✔ Genel Bakış senaryo kutusu yalnız devredeyken görünsün; "devrede" ne demek, yazsın | |
| 4 | ✔ Gelir kontrolü seçilen ayın gelirini göstersin | |
| 5 | ✔ Sol özette yalnız giriş yapanın hesapları | |
| 6 | ✔ Menü sırası | Genel Bakış, Benim Sayfam, İşlemler, Kartlar, Aile Kasası, Yatırımlar, Hedefler, Yıllık Plan, Senaryolar, Raporlar, Aile ve Hesaplar, Ayarlar |
| 7 | ✔ Tarihler gün/ay/yıl | |
| 8 | ✔ Yıllar yalnız "Yıl ekle" ile, oranlarıyla birlikte | Göç |
| 9 | ✔ Kategori ve grupları kullanıcı tanımlar; hazır olanlar başlangıç olarak gelir | Göç |
| 10 | ✔ "Kedi" → "Evcil Hayvan" | Göç |
| 11 | ✔ Aile Kasası'nda yalnız sağlık/acil ve yatırım | Göç |
| 12 | ✔ Özel Hedefler ve Harçlık kişisel; kategoriler aile / kişisel ayrılır | Göç |
| 13 | ✔ Kişisel yatırımı yalnız sahibi ve yönetici görür | |
| 14 | ✔ Yatırım hesabından borç ve kira ödemesi anlaşılır olsun | |
| 18 | ✔ İlk kurulumda demo verisi sorulsun; sonradan silinebilsin | |
| 19 | ✔ Oturum ve güvenlik sertleştirmesi | |
| 21 | ✔ Uzun yıllarda işlem listesi hızlı açılsın | Ekranda parça parça çizilir; veri sıkıştırılmış iner, değişmediyse hiç inmez. Toplamlar bütün kayıtlardan hesaplanır |
| 25 | İş listesi depoda (`docs/is-listesi.md`) | Bu dosya |
| 29 | ✔ "Aile harcaması" kutusu | Kaldırıldı; kategori belirler |
| 30 | ✔ Tüm veriler şifreli | Onaylandı; yedekler de şifreli (Bitwarden düzeni) |
| 32 | ✔ Ay sonu yatırım akışı: transfer yatırım kalemi sayılır; Yatırımlar'da ayrılan, işlenen, kalan, kasada nakit ve hatırlatma | Göç |
| 33 | ✔ Ayarlar ekranı (özellik aç/kapat) | Göç |

## Sahibinde ve sonraya

| No | İş | Not |
|---|---|---|
| 26 | 1.15.0 ana dala | Sahibi onaylar |
| 27 | Sahibin cihazlarında deneme | |
| 28 | Sonraki fikirler | Şimdilik yapılmayacak |

## Kol B ortak kuralları

- `claude/admiring-babbage-f1v7u9` dalından kendi dalını aç (`claude/kol-b` adı otomatik testleri de çalıştırır).
- Yalnız maddede yazan dosyalara dokun. `CHANGELOG.md` ve bu dosyayı değiştirme.
- Dosyalar CRLF satır sonludur; tek istisna `docs/yol-haritasi.md`.
- Test: `python3 -m unittest discover -s app/tests`
- Yeni göç (`app/migrations`) ekleme. Sürüm numaralarını değiştirme.
- Arayüz ve belgeler Türkçe ve her aileye uygun. Depo gizli ya da açık olabilir: gerçek veri yazma; tutar ve açıklama loglama.
- Yalnız kendi dalını gönder. Ana dala ya da Kol A dalına gönderme, birleştirme yapma.

## Kol B maddeleri

### 15. Altın sertifikası fiyatı
- Dosyalar: `app/src/server/market.py`, `app/src/web/js/invest.js` (yalnız fiyat kaynağı ve kodu bölümü), testler için yeni `app/tests/test_altin.py`.
- Bitti: "Altın" türünde varlık eklerken Borsa İstanbul altın sertifikası (ALTINS1.IS) hazır seçilebiliyor, güncel fiyatı alınıp gösteriliyor;
  alınamazsa nedeni ekranda yazıyor. Gerçek kaynaktan denendiyse ya da denenemediyse açıkça belirtilsin.

### 16. Sayfa rehberleri
- Dosyalar: `app/src/web/js/rehber.js` ve `app/src/web/rehber.css` (yeni), `app/src/web/index.html` (yalnız bu iki dosyayı ekleyen satırlar).
- Bitti: her sayfada ilk açılışta kısa bir rehber çıkıyor (ne işe yarar, ne yapılır), kapatılınca bir daha çıkmıyor, bir düğmeyle yeniden açılıyor;
  ilk kurulumda sırayla ne yapılacağı yazıyor (aile üyeleri, hesaplar ve kartlar, gelirler, yıllık plan, ilk işlem). Metinler sade Türkçe.

### 17. Kullanım kılavuzu
- Dosya: `docs/kullanim-kilavuzu.md` (yeni).
- Bitti: ilk kurulum, roller ve gizlilik, yedek anlatılmış; her menü (6'daki sırayla) için ne işe yarar, ne yapılır, neye bağlıdır yazılmış;
  bir veri akış şeması (mermaid) var. Kol A'nın değiştirdiği yerler "(yenileniyor: madde N)" diye işaretli.

### 20. Ev ağında HTTPS (Docker)
- Dosyalar: `deployment/docker/compose.https.yaml` (yeni, tek başına çalışır), `deployment/docker/Caddyfile` (yeni), `deployment/docker/README.md`.
- Bitti: HTTPS adresinden giriş ve kayıt çalışıyor; dışarıya yalnız HTTPS portu açık; ad `AILE_BUTCESI_ALLOWED_HOSTS` ile veriliyor;
  belge yerel sertifika uyarısını ve Windows paketinin HTTP kaldığını anlatıyor. Sunucu koduna dokunulmadı.

### 22. Telefonda ana ekran simgesi
- Dosyalar: `app/src/web/manifest.webmanifest` (yeni), `app/src/web/icons/` (192 ve 512 PNG, `icon.png`'den),
  `app/src/web/index.html` (yalnız `<head>` satırları), `app/src/server/web.py` (yalnız `content_types` sözlüğü).
- Bitti: "Ana ekrana ekle" "Aile Bütçesi" adı ve simgesiyle ekliyor; yollar göreli (Home Assistant için); çevrimdışı çalışma yok.
  Tam uygulama kurulumu HTTPS ister; HTTP'de kısayol olur.

### 23. Hazır Docker imajı
- Dosyalar: `.github/workflows/surum.yml`, `deployment/docker/compose.yaml`, `deployment/docker/README.md`.
- Bitti: sürüm yayımlanınca amd64 ve arm64 imajı `ghcr.io/<depo>` altına gidiyor; `packages: write` yalnız o işte;
  `--build` ile yerel derleme ve mevcut testler çalışmaya devam ediyor. İmaj elle yayımlanmaz; paketi herkese açmak sahibindedir.

### 24. Geçici dosyaları sil
- Dosyalar: `.github/canli.py`, `.github/workflows/gecici-canli.yml`.
- Bitti: ikisi de silindi, depoda onlara atıf kalmadı.

### 31. Açık kaynak lisansı
- Dosyalar: `LICENSE` (yeni, MIT), `README.md` (kısa "Lisans" bölümü).
- Bitti: telif satırı "Aile Bütçesi katkıcıları"; Tabler ve Tabler Icons (MIT), Source Sans 3 (OFL), Windows paketindeki Python (PSF) anılmış.
  **MIT henüz öneridir; sahibi onaylamadan birleştirilmez.** Şifreleme kitaplığının bildirimlerini Kol A ekler (30).

## Ek ihtiyaçlar (Kol A; notlarda yoktu)

| İhtiyaç | Madde | Öncelik |
|---|---|---|
| Anahtar veriden ayrı dursun, kurtarma anahtarı verilsin (Home Assistant yedeği `/data`'yı alır) | 30 | Yüksek |
| Eski düz yedekler, dışa aktarmalar, geri yükleme geçici dosyası da korunsun; silme onayla | 30 | Yüksek |
| Şifreleme kitaplığı paketlere girsin (Windows paketi `site-packages`'ı atıyor); lisans bildirimleri | 30 | Yüksek |
| Gelir türü ada değil işarete bağlansın (kod "Düzenli gelir" adını arıyor) | 4, 9 | Yüksek |
| Transferde "yatırım" amacı; iki kez sayılmasın, geri transfer düşsün | 32 | Yüksek |
| "Nakit, kasada bekleyen" kayıt türü (varlık türlerinde yok) | 32 | Yüksek |
| Satış ve temettüyle yeniden alım yeni para sayılmasın; hatırlatmanın başlangıç ayı olsun | 32 | Orta |
| Mevcut "Özel Hedefler" birikim hesapları için göç | 11, 12 | Yüksek |
| Kişisel varlık yalnız kişinin kendi hesabına bağlansın | 13 | Orta |
| Demo ayrı veritabanında olsun; demo şifreleri gerçek kuruluma girmesin | 18 | Yüksek |
| "Evcil Hayvan" zaten varsa göç hata verip uygulamayı kilitlemesin | 10 | Orta |
| Ayarlar yalnız yöneticide; özelliği kapatmak veri silmesin | 33 | Orta |

Kodda dikkat edilecekler:
- Senaryo kutusu seçili ayı değil bugünü kullanıyor; "devrede" bütçeyi değiştirmiyor.
- Gelir kontrolünde büyük rakam yalnız düzenli gelir; ek gelir küçük yazıda.
- Yıl listesi kendiliğinden üretiliyor, oranlar önceki yıldan geliyor; göç mevcut yılları oluşturmalı.
- Şifreli dosya bugünkü geri yükleme başlık denetiminden geçmez; yedekleme API'si şifreli ile düz veritabanı arasında çalışmaz;
  `except sqlite3.*` satırları yeni kitaplığın hatalarını yakalamaz.
- Gün/ay/yıl için tarayıcının tarih kutusu yetmez (tarayıcı diline uyar).

Sahibine sorular:
1. Elektrik kesintisinden sonra uygulama kendiliğinden mi açılsın, yoksa her açılışta parola mı girilsin?
2. Harçlık ve Özel Hedefler payı kişilere nasıl bölünsün? Ortak tatil gibi aile hedefleri kalacak mı?
3. Yıl eklenmeden girilen kayıt engellensin mi, geçen yılın oranları geçici mi kullanılsın?
4. İşlenmemiş yatırım ay ay mı izlensin, birikimli toplam mı?

Şifreleme önerisi: `sqlcipher3` 0.7.0 (SQLCipher). Hazır paketi Home Assistant (Alpine, 3.13, x86_64 ve aarch64), Docker slim
(x86_64 ve aarch64) ve Windows x64 (3.14) için var. Yalnız indirme denetlendi; şifreli açma, göç ve yedek denenmedi.

## İki yıllık kullanım denemelerinden kalan fikirler

Dört kullanıcı tipi (titiz yönetici, dağınık telefon kullanıcısı, yatırımcı çift, gizlilik isteyen altı kişilik aile) iki yıl boyunca
toplam 3.796 kayıt girdi; hesaplar kuruşu kuruşuna tuttu. Bulunan hatalar düzeltildi (CHANGELOG). Kalanlar:

| Fikir | Neden bekliyor |
|---|---|
| Kripto adedinde 8 hane | Kayıt yapısı 6 haneye göre; göç gerekir |
| Taksitli iade | Yeni özellik; şimdilik iade tek kayıtla girilir |
| Bedelsiz ve bölünmeyi oranla girme | Yeni özellik; şimdilik adet yazılır |
| Kişiye özel harçlık tutarı, üyeyi paylaşımdan hariç tutma | Bütün kategoriler eşit bölünsün kararını değiştirir; sahibinin kararı |
| Kurulumda maaş, kira ve ikinci yönetici adımı | 16. maddeyle (rehber) birlikte |
| Silineni geri alma | Yeni özellik; silmeden önce sorulur |
| "Bu üye ne görür" önizlemesi, giriş kodu için bağlantı ya da QR | Yeni özellik |

## Beş kişilik simülasyondan (S-01 … S-55) kalanlar

55 bulgunun düzeltilenleri CHANGELOG'dadır. Aşağıdakiler bilerek bekletildi:

| Kod | Konu | Neden bekliyor |
|---|---|---|
| S-08 | Sınırlı üye, harçlık sınırından ailenin gelirini hesaplayabiliyor | Eşit bölme kararının sonucu; sahibinin kararı |
| S-26 | Biriken Özel Hedefler payı 1 Ocak'ta sıfırlanıyor | Kişiye mi, yatırıma mı geçsin: sahibinin kararı |
| S-27 | Yatırıma ayrılmayan plan payı sonraki yıla geçmiyor | Sahibinin kararı |
| S-23, S-52 | Gizli toplamdan tutar kestirilebiliyor | Toplam bütçe için gerekli; ekranda yazıyor |
| S-19 | Kripto adedinde 8 hane | Kayıt yapısı değişir |
| S-36 | Beklenen kasa katkısının geçmişi | Kayıt yapısı değişir |
| S-38 | Ulaşılıp harcanan hedefi "tamamlandı" yapma | Yeni özellik; şimdilik hedef pasifleştirilir |
| S-45 | İki yıllık listeyi sonuna kadar açmak yavaş | Günlük kullanımı etkilemiyor |
| S-48 | Aynı adlı varlık iletisi, gizli varlığın adını belli ediyor | Ad bütün ailede tek; kayıt yapısı değişir |
| S-32 | Aralık'ta başlayan taksit kapalı yılla birlikte kilitleniyor | Kapalı yıl kuralının sonucu; yıl yeniden açılır ya da iade girilir |

## Diğer araca yapıştırılacak talimat

```text
docs/is-listesi.md dosyasını oku ve yalnız Kol B maddelerini yap: 15, 16, 17, 20, 22, 23, 24, 31.
claude/admiring-babbage-f1v7u9 dalından claude/kol-b dalını aç ve "Kol B ortak kuralları"na uy.
Her maddeyi ayrı commit yap, testleri çalıştır, yalnız kendi dalını gönder.
Yapamadığın ya da deneyemediğin her şeyi sonunda açıkça yaz.
```
