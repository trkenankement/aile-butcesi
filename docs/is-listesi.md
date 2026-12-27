# İş listesi

Yapılanların ayrıntısı [CHANGELOG](../CHANGELOG.md) dosyasındadır. Numaralar eski listeden kalmıştır.

## Bitenler

| No | İş | Not |
|---|---|---|
| 1-14, 18, 19, 21, 29, 30, 32, 33 | Hesap yetkileri, menü, tarihler, yıllar, kategoriler, kasa, yatırım akışı, demo, güvenlik, şifreleme, Ayarlar | 1.15.0 |
| 15 | Altın sertifikası | Hazır seçilir; **fiyatı elle girilir**. Yahoo Finance'te bulunmadığı gerçek bağlantıyla görüldü (404), başka kaynak denenmedi |
| 16 | Sayfa rehberleri ve ilk kurulum adımları | Rehberin kapatıldığı bilgisi tarayıcıda tutulur; başka cihazda bir kez daha çıkar |
| 17 | [Kullanım kılavuzu](kullanim-kilavuzu.md) | |
| 20 | Docker'da HTTPS (`compose.https.yaml`) | Ad ve IP adresiyle denendi. Windows paketi HTTP kalır |
| 22 | Telefonda ana ekran simgesi | Gerçek telefonda denenmedi |
| 23 | Hazır Docker imajı | 1.15.0 ile yayınlandı; her sürümde yenilenir |
| 24 | Geçici kur ve fiyat deneme dosyaları | Silindi |
| 31 | MIT lisansı | |
| S-08, S-26, S-27 | Sınırlı üye, sabit harçlık, yıl kapanışı | |
| S-36 | Beklenen kasa katkısının geçmişi | |
| S-38 | Hedefi "Tamamlandı" yapma | |
| 26 | 1.15.0'ın ana dala alınması ve yayınlanması | `main` dalına alındı ve yayınlandı |
| | Aylara göre değişen gelir, işsizlik ödeneği ve gelirin kesilmesi | 1.18.0 |
| | Ekstre aktarma (CSV, .xlsx), mükerrer uyarısı | 1.16.0. Örnek dosyalarla denendi; gerçek banka ekstresiyle denenmedi |
| | Tek seferlik geliri bütçe dışında tutma | 1.16.0 |
| | Raporlarda enflasyondan arındırılmış karşılaştırma | 1.16.0. Oran elle girilir |
| | Senaryo ve maaş değişikliğinin iki kez sayılması; sabit sınır uyarısı | 1.16.0 |
| | Baştan denetim: rastgele işlem testleri, bozuk istek denemesi, ekran taraması; iki denetim skill'i depoda | 1.18.2. Kopan bağlantıda çift kayıt düzeltildi |
| | Sunucu ve ekrandaki aylık bütçe hesabının otomatik karşılaştırması | 1.18.2 (`butce_ornekleri.json`) |
| | Yatırım satışında paranın seçilen hesaba geçmesi, giriş kodu için kopyalama ve karekod, ödeme takvimi, net varlık grafiği, koyu görünüm | 1.19.0. Karekod gerçek telefonda denenmedi |
| | Silinen işlemi geri alma | 10 dakika içinde; uygulama yeniden başlarsa geri alınamaz |
| | İngilizce arayüz ve aile para birimi | 2.0.0. Ay seçme kutusundaki ay adı tarayıcının dilinde kalır |
| | Güvenlik ve gizlilik denetimi: girişsiz istek ve sızma denemeleri, bozuk girdi, eşzamanlı yazma, rastgele para senaryoları | 2.0.0. Girişsiz yazma ve Windows ağ paylaşımı açıkları kapatıldı; yalnız yerel kurulumda denendi |
| | Baştan sona ikinci inceleme: ekstre biçimleri, kart iadesi, kapatılan yıl, kurtarma sayfası, İngilizce hata ve onay yazıları | 2.1.0. Home Assistant ara sunucusunun kullanıcı başlığı gerçek cihazda doğrulanmadı |
| | Üçüncü kod incelemesi: bozuk şifreli dosya, kapatılan yıl, satış aktarmasını geri alma, kart açılış borcu, görünmez karakterler (13 düzeltme) | 2.1.1 (`test_history.py`) |
| | Bozma testleri: dev tutar, ani kapanma, dolu disk, bozuk yedek, yanlış saat, uzun rastgele işlem | 2.1.2 (`test_break.py`) |
| | Denenmemiş 32 test: krizli 10 yıl, her rol ve düğme, yedek gidiş dönüşü, bilerek konan hatalar | 2.1.3 (`test_access.py`, `test_edges.py`) |
| | Saldırı denemeleri (strix skill'lerinden uyarlandı): yarış, sahte kaynak, benzer ad, bağlantı kuyruğu | 2.1.3 (`test_security.py`) |
| | Bütün kodun güvenlik incelemesi ve yerel kopyaya saldırı: yarıda kalan istek, değiştirilmiş yedek, kurtarma düğmesi (8 düzeltme) | 2.1.4 (`test_security.py`) |
| | Denetimlerin yeni açılardan yinelenmesi: telefon, yalnız klavye, yılbaşı, eski sürüm ve yedekler, İngilizce yazılar | 2.1.5 (`web.test.mjs`) |
| | Benzer uygulamaların herkese açık hata kayıtları ve güvenlik duyuruları burada denendi; ekstre aktarma hataları düzeltildi | 2.1.6 (`test_statement.py`). Gerçek banka ekstresiyle denenmedi |

## Sahibinde

| No | İş |
|---|---|
| 27 | Home Assistant'ta, gerçek Windows bilgisayarda ve telefonda deneme |

## 8 yıllık (2019–2026) simülasyon bulguları ve sonraki işler

Beş kişilik (2 Yönetici, 1 gizlilik kapalı Üye, 1 Sınırlı üye, 1 Tam yetkili) 8 yıllık simülasyonda (96 ay, ~1.225 işlem, 7 yıl kapanışı) güvenlik/gizlilik sızıntısı çıkmadı; veritabanı 452 KB kaldı. Çıkan geliştirme noktaları:

| Öncelik | Rol | İhtiyaç / Bulgu |
|---|---|---|
| Düşük | Yatırımcı | Portföy dağılım grafiği ve altın için otomatik fiyat kaynağı |

Ölçülüp listeden çıkarılanlar: `GET /api/settings` 8 yıllık kayıtta 14 ms, 20 üye ve 10 yılda 34 ms sürüyor. Şifrelemeye geçiş yarıda kesilince kayıtlar şifresiz ve açık kalıyor, yeniden denenebiliyor.

Bu turda düzeltilenler: yedek geri yüklemede eksik yönetici rolü izinleri açıkça `1` yazıldı (`backup.py`), `undo.py` içinde `recurring_id` boşken yapılan gereksiz sorgu kaldırıldı, kullanılmayan `app/src/domain/` klasörü silindi.

## Bilerek bekletilenler

| Kod | Konu | Neden |
|---|---|---|
| S-19 | Kripto adedinde 8 hane | 6 hanenin yol açtığı fark Bitcoin'de en çok 1-2 TL; bütün yatırım hesabını değiştirmeye değmez |
| S-23, S-52 | Gizli toplamdan tutar kestirilebiliyor | Toplam bütçe için gerekli; ekranda yazıyor |
| S-32 | Aralık'ta başlayan taksit kapalı yılla birlikte kilitleniyor | Kapalı yıl kuralının sonucu; yıl yeniden açılır ya da iade girilir |
| S-45 | İki yıllık listeyi sonuna kadar açmak yavaş | Günlük kullanımı etkilemiyor |
| S-48 | Aynı adlı varlık iletisi, gizli varlığın adını belli ediyor | Ad bütün ailede tek; kayıt yapısı değişir |
| | Altın için otomatik fiyat | Güvenilir ve herkese açık bir kaynak bulunmalı |
| | Taksitli iade; bedelsiz ve bölünmeyi oranla girme | İhtiyaç olursa; şimdilik tek iade ve adet yazılır |
| | "Bu üye ne görür" önizlemesi | Yeni özellik |
| 28 | Hatırlatma bildirimi, kim kime borçlu, erişilebilirlik | Sonraki fikirler |
