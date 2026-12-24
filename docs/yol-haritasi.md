# Yol haritası

23 Aralık 2026, sürüm 1.2.0 üzerinden hazırlandı ve onaylandı. Maddeleri numarasıyla çıkarabilir ya da sırasını değiştirebilirsiniz.

## Durum

| İş | Durum |
|---|---|
| Yeni tasarım (Tabler tabanlı) | Hazır |
| 22 Dolu deneme verisi | Hazır |
| 9 Arama ve filtre | Hazır |
| 1 Kart ekranı | Hazır |
| 2 Taksitli alışveriş | Hazır |
| 3 Aile kasası | Hazır |
| 4 Birikim hedefleri | Hazır |
| 5 Benim sayfam | Hazır |
| 7 Paylaşım tercihi ve girişin kendisi | Hazır (geri bildirim turu G1, G2) |
| 6 Telefonlardan erişim | Geri bildirim turundan sonra |

## Geri bildirim turu 1 (23 Aralık 2026)

Deneme sonrası yorumlardan çıkan işler; bu sırayla yapılır, sonra listedeki kalan maddelere geçilir.

| # | İş | Kapsam | Durum |
|---|---|---|---|
| G1 | Giriş ve kişiye özel görünüm | Açılışta "kim kullanıyor", isteğe bağlı PIN; Benim Sayfam ve Kartlar yalnız giriş yapanın; birden çok kart ayrı ayrı | Hazır |
| G2 | Aile ve kişisel harcama, paylaşım | Splitwise'daki gibi ayrım; kategori toplamları herkese açık, kişisel satırlar sahibi açmadıkça gizli; Genel Bakış'ta kim nereye harcadı | Hazır |
| G3 | Aile Kasası | Sağlık, yatırım ve hedef birikimleri, aile yatırımları, ay sonunda kalanı dağıtma | Hazır |
| G4 | Hedefler | Aile ve kişi hedefleri ayrı; bütçedeki "Özel Hedefler" payıyla bağ; biriken tutarın kaynağı anlaşılır | Hazır |
| G5 | Yatırımlar | Varlık eklerken ilk alım (adet, fiyat, komisyon); bağlı hesabın anlatımı; fiyat kodu kontrolü; fiyat alma hatası giderildi | Hazır |
| G6 | Yıllık Plan | Yıl seçme; oranlar yıla özel | Hazır |
| G7 | Aile ve Hesaplar | Hesaplar türe göre gruplu; eksi bakiye kırmızı | Hazır |
| G8 | Senaryolar | Kişi bazında gelir kaybı; senaryo devrede işareti | Hazır |

G1 ve G2 için varsayımlar: temel ihtiyaçlar (kira, mutfak, fatura) aile harcaması sayılır ve herkes görür, işlem bazında değiştirilebilir; gelirler herkese açıktır; yönetici de başkasının kişisel satırlarını görmez. PIN isteğe bağlıdır; biri belirleyince herkesten giriş istenir. Birikim, yatırım, hedef ve kartlar başkasına yalnız sahibi isterse görünür. Gizlilik uygulama içindir: bilgisayardaki veritabanı ve yedekleri açabilen her şeyi okur.

## Geri bildirim turu 2 (23 Aralık 2026)

| # | İş | Durum |
|---|---|---|
| T1 | Yönetici hesabı, giriş ekranı, katılma isteği, üye yetkileri | Hazır |
| T2 | Ekrandaki alanların açıklamaları | Hazır |
| T3 | Üç yıllık ayrıntılı örnek aile | Hazır |
| T4 | Bütün sayfaların kullanıcı ve arayüz testi | Hazır |
| T5 | Akış, yetki, sayfa ve sözlük belgesi; Home Assistant değerlendirmesi | Hazır |

T1 ile "yönetici de başkasının kişisel satırlarını görmez" varsayımı değişti: ayrı yönetici hesabı her şeyi görür. Üyeler arasındaki kurallar aynıdır. Paylaşımı sadeleştirme (satır yerine kategori toplamı) değerlendirmede; uygulanmadı.

## Gözden geçirme (24 Aralık 2026, sürüm 1.11.1)

Bulunan açık hatalar düzeltildi (ayrıntı [değişiklik geçmişinde](../CHANGELOG.md)). Aşağıdakiler karar gerektirdiği için yapılmadı.

| Konu | Şimdiki durum | Öneri |
|---|---|---|
| Home Assistant paketi | Yok; uygulama yalnız aynı bilgisayardan açılıyor | Sıradaki iş; pakete PIN deneme sınırını sıkılaştırma da girer |
| Paylaşımı sadeleştirme | Üç seçenek: kategori toplamı, seçilen kategoriler, bütün satırlar | İki seçeneğe indirmek |
| Günlük harcama grafiği | Gizli harcamaların gün toplamını içerir; dikkatli biri tutarı ve günü çıkarabilir | Paylaşım kararıyla birlikte ele almak |
| Çocuğun gördükleri | Aile gelirleri, kasa ve aile yatırımları açık | Çocuk için sade görünüm isteniyorsa ayrıca tasarlanır |
| Çocuk ve ortak para | Kendi adına harcama yazabiliyor; aktaramıyor, yazdığını da sonradan düzeltemiyor | Yazdığı gün düzeltebilsin |
| Kodun bölünmesi | `server.py` yaklaşık 3.200, `app.js` yaklaşık 4.800 satırlık tek dosya | Yeni büyük özellikten önce sayfa sayfa ayırmak |
| Erişilebilirlik | Son sürümlerde otomatik tarama yapılmadı | Bir sonraki arayüz turunda |

## Başlangıçtaki durum (sürüm 1.2.0)

| İhtiyaç | Bugün var olan | Eksik olan |
|---|---|---|
| Harcama takibi | Gelir, gider, transfer, iade, bölme, tekrar, yıllık plan, raporlar, senaryolar | Arama ve filtre, İşlemler sayfasında ay seçimi, taksit, dosyadan aktarma |
| Ailece kullanım | Her kayıtta üye seçiliyor | Başka cihazdan giriş (sunucu yalnız `127.0.0.1`), kişiye özel giriş ve görünürlük |
| Kişisel birikim | "Özel Hedefler" için yüzde ayırma | Kişinin ne biriktirdiği, hedef tutar ve ilerleme |
| Aile kasası | Ortak hesap ve transfer | Kim kasaya ne kadar koydu, kasadan ne harcandı |
| Kart harcaması | Kart bakiyesi (borç) ve ödeme günü | Kart başına dönem harcaması, hesap kesim günü, limit, taksit |
| Yatırım takibi | Alım, satım, temettü, masraf; TCMB, TEFAS, Yahoo Finance, CoinGecko | Grafikler, dağılım, net varlık, altın fiyatı, döviz hesabı, kredi borcu |

## Liste

Boyut: **K** küçük, **O** orta, **B** büyük.

### Paket 1: Ailenin kasası, kartları, birikimi

| No | Özellik | Ne göreceksiniz | Boyut |
|---|---|---|---|
| 1 | Kart ekranı | Kart başına ekstre dönemi harcaması, hesap kesim ve son ödeme günü, limit ve kalan limit, kategori ve kişi kırılımı | O |
| 2 | Taksitli alışveriş | "6 taksit" girince aylara dağılım ve gelecek ayların kart yükü | O |
| 3 | Aile kasası | Kişi kişi kasaya katkı, kasadan harcanan, kasada kalan; istenirse aylık beklenen katkı ve eksik/fazla | O |
| 4 | Birikim hedefleri | Kişisel ya da aile hedefi, hedef tutar ve tarih, ilerleme çubuğu (Firefly III "piggy bank") | O |
| 5 | Benim sayfam | Seçilen kişinin geliri, harcaması, kartları, birikimi, yatırımı ve kasaya katkısı | O |

### Paket 2: Herkes kendi telefonundan

| No | Özellik | Ne göreceksiniz | Boyut |
|---|---|---|---|
| 6 | Evdeki ağdan erişim ve giriş | Her üyeye PIN ya da şifre; telefonlardan aynı kayıtlara erişim | B |
| 7 | Paylaşım tercihi | Herkesin harcama detayı aileye açık olmak zorunda değil: kişi isterse paylaşır, istemezse paylaşmaz | O |
| 8 | Telefon arayüzü | 3-4 dokunuşla harcama girişi, sade alt menü, ana ekrana ekleme | O |

**7 için notlar**

- İstek (23 Aralık 2026): aile de olsa herkesin harcama detayının açık olması gerekmiyor; paylaşmak kişinin seçimi.
- 6 olmadan uygulanamaz: bugün giriş yok, Benim Sayfam'da herkes istediği adı seçebiliyor ve İşlemler bütün kayıtları gösteriyor. Gizleme sunucuda, giriş yapan kişiye göre yapılmalı.
- Öneri, onayınızı bekliyor: paylaşım başta kapalıdır. Kasadan yapılan harcamalar ve kasaya katkılar herkese açık kalır. Paylaşmayanın harcaması aile toplamlarında sayılır ama kalem kalem görünmez. Aynı tercih kişisel birikim, yatırım ve hedefleri de kapsar.
- Sınırı: uygulamanın çalıştığı bilgisayardaki veritabanı ve yedek dosyalarına erişebilen kişi her şeyi okuyabilir.

### Paket 3: Günlük kullanım

| No | Özellik | Ne göreceksiniz | Boyut |
|---|---|---|---|
| 9 | Arama ve filtre | Kişi, kart, kategori, tarih ve tutara göre; İşlemler sayfasında ay seçici | K |
| 10 | Ekstre dosyasından aktarma | Bankadan indirilen CSV/Excel'i sütun eşleştirerek alma, mükerrer uyarısı (banka bağlantısı değil) | B |
| 11 | Otomatik kategori | "Açıklamada şu market geçiyorsa Mutfak" gibi kurallar | O |
| 12 | Etiket ve fiş fotoğrafı | "Tatil 2027" gibi etiket; işleme fiş ekleme | O |
| 13 | Ödeme takvimi | Fatura, abonelik, kart ve taksit ödemeleri tek takvimde | K |
| 14 | Harcama grafikleri | Kategori halka grafiği, kişi ve kart dağılımı, ay karşılaştırma | K |

### Paket 4: Yatırım ve servet

| No | Özellik | Ne göreceksiniz | Boyut |
|---|---|---|---|
| 15 | Net varlık | Hesaplar + yatırımlar − borçlar, aylara göre grafik; aile ve kişi bazında | O |
| 16 | Portföy grafikleri | Tür, para birimi ve kişiye göre dağılım; değerin seyri ve dönem getirisi | O |
| 17 | Altın | Gram ve çeyrek için yaklaşık otomatik fiyat (ons × kur; kuyumcu fiyatından farklı olur, elle giriş kalır) | O |
| 18 | Döviz hesapları | USD ve EUR hesap bakiyesi, TL karşılığı | O |
| 19 | Kredi takibi | Konut, taşıt, ihtiyaç kredisi: taksit planı ve kalan borç | O |

### Paket 5: Kalıcı kurulum

| No | Özellik | Ne göreceksiniz | Boyut |
|---|---|---|---|
| 20 | Sürekli açık kurulum | Home Assistant eklentisi ya da Docker; bilgisayar kapalıyken de erişim | O |
| 21 | Karanlık tema | Gece kullanımı | K |
| 22 | Dolu deneme verisi | Tek komutla kartlı, kasalı, yatırımlı örnek aile (testleriniz için) | K |

## Önerilen sıra

22, 9, 1, 2, 3, 4, 5, sonra 6, 7, 8, ardından Paket 4 ve kalanlar. Her madde ayrı bir adım olarak teslim edilir: testler, ekran görüntüsü, sizin denemeniz, düzeltmeler, sonraki madde.

## Önerilmeyenler

- **Banka bağlantısı ve otomatik alım-satım:** gereksinimlerde kapsam dışı.
- **Yapay zekâ asistanı** (Sure'da var): aile finans verisini dış bir servise göndermeyi gerektirebilir.
- **Firefly III'e geçmek:** README'sinde aile paylaşımı, taksit, ekstre günü ve yatırım portföyü geçmiyor. Mevcut kodu geliştirip fikirlerini almak öneriliyor.

## Karar vermeniz gerekenler

1. **Erişim:** yalnız bu bilgisayar, evdeki Wi-Fi'den telefonlar, yoksa ev dışından da mı? Öneri: önce evdeki Wi-Fi.
2. **Aile kasası:** gerçek bir ortak hesap mı, evdeki nakit mi, ikisi de mi? Katkı serbest mi, eşit mi, gelire orantılı mı? Öneri: gerçek hesaplar kasa olarak işaretlenir, katkı serbest, beklenen tutar isteğe bağlı.
3. **Gizlilik:** karar verildi. Harcama detayını paylaşmak kişinin seçimidir (madde 7).
4. **Dosyadan aktarma (10):** "her şey elle" kuralı buna izin versin mi? İsterseniz hangi bankalar olduğunu yazın; örnek dosyada gerçek bilgileri silin.

## Yerelde deneme

Gerçek kayıtlarınıza dokunmayan örnek aileyle çalıştırın (Python 3.11+).

```bash
git clone https://github.com/trkenankement/aile-butcesi.git
cd aile-butcesi
git checkout claude/admiring-babbage-f1v7u9
```

```bash
python app/src/server/demo.py
```

macOS ve Linux'ta `python` yerine `python3` yazın. `http://127.0.0.1:8766` adresini açın. Sonraki sürümleri denemek için sunucuyu durdurun (Ctrl+C), `git pull` yapıp yeniden başlatın; örnek aileyi baştan kurmak için komuta `--yenile` ekleyin.

Geri bildirim için ekran görüntüsünün üstünü işaretleyip madde numarasıyla yazmanız yeterli.

## İncelenen uygulamalar

| Uygulama | Alınacak fikir | Demo ya da görüntü |
|---|---|---|
| [Firefly III](https://github.com/firefly-iii/firefly-iii) | Birikim kumbaraları, kurallar, etiketler, tekrar eden işlemler | [Demo](https://demo.firefly-iii.org/) |
| [Actual Budget](https://github.com/actualbudget/actual) | Zarf bütçe, cihazlar arası kullanım, dosyadan aktarma | [Site](https://actualbudget.org/) |
| [Sure](https://github.com/we-promise/sure) | Net varlık ve nakit akışı paneli | [Görüntü](https://raw.githubusercontent.com/we-promise/sure/main/docs/screenshots/dashboard-light.webp) |
| [Ghostfolio](https://github.com/ghostfolio/ghostfolio) | Portföy performansı ve dağılım grafikleri | [Demo](https://ghostfol.io/en/demo) |
| [ezBookkeeping](https://github.com/mayswind/ezbookkeeping) | Telefon arayüzü, fiş ekleme, CSV/Excel aktarma, 2FA | [Demo](https://ezbookkeeping-demo.mayswind.net) |
