# QA Test Senaryolari ve Sonuclari

Tarih: 21 Aralik 2026  
Ortam: Yerel uygulama, `127.0.0.1:8765`; masaustu ve 375 px mobil gorunumu.  
Veri: Yalnizca `QA-` on ekli sentetik test kayitlari kullanildi. Test sonunda bu kayitlar silindi ve SQLite tablosunun bos oldugu dogrulandi.

## Test Sonuclari

| ID | Senaryo | Sonuc |
|---|---|---|
| NAV-01 | Altı ana gezinme düğmesini tek tek aç; aktif sayfa ve başlık eşleşsin. | Geçti |
| NAV-02 | Genel bakıştan plan, kategori, senaryo ve işlem sayfalarına giden kısayolları dene. | Geçti |
| UI-01 | İki İşlem ekle düğmesi formu açsın; X ve Vazgeç formu kapatsın. | Geçti |
| UI-02 | Escape tuşuyla açık işlem formunu kapat. | Başarısız: Form açık kaldı |
| UI-03 | Ay, fiyat güncelle ve üye ekle düğmelerini dene. | Engelli: Üçü de yalnızca “henüz etkin değil” bildirimi gösteriyor |
| FORM-01 | Gider, gelir ve transfer türlerinde kategori alanı doğru etkin/pasif olsun. | Geçti |
| FORM-02 | Sıfır tutar form doğrulamasından geçmesin. | Geçti |
| CRUD-01 | 123,45 TL gider, 1.000,20 TL gelir ve 250 TL transfer ekle; kayıtlar DB'ye yazılsın. | Geçti: Üç kayıt SQLite'a yazıldı |
| CRUD-02 | Kayıt listesinden test kaydını sil. | Engelli: Arayüzde silme düğmesi yok; `DELETE /api/transactions/{id}` 501 döndü |
| DATA-01 | Kuruş hassasiyetini tabloda ve özetlerde göster. | Başarısız: API 12.345 kuruş sakladı; arayüz 123 TL gösterip kuruşu gizledi |
| DATA-02 | Kasım tarihli ek gelirin Aralık özetine etkisini kontrol et. | Başarısız: Ay seçimi işlemi yok; Kasım kaydı Aralık gelir özetini etkiledi |
| DATA-03 | Kayıtlı işlem yüklenince demo değerlerin gerçek kayıtlarla karışmadığını doğrula. | Başarısız: Demo maaş ve kategori harcama tutarları, kayıt listesinde bulunmamasına rağmen özetlerde kalıyor |
| SAVE-01 | POST başarısız olduğunda satır/özet geri alınsın veya kayıt başarısız durumu açık kalsın. | Başarısız: Uyarı çıktı, satır oturumda kaldı; yenileyince kayboldu |
| API-01 | Sıfır tutar, tanınmayan işlem tipi ve zorunlu alan eksikliğini API'ye gönder. | Geçti: Üç istek de 400 döndü |
| API-02 | Geçersiz tarih biçimini API'ye gönder. | Başarısız: `not-a-date` tarihi 201 ile kaydedildi |
| API-03 | Benzersiz test kaydı için DELETE metodunu dene. | Başarısız: Sunucu DELETE desteklemiyor (501) |
| UX-01 | Mobil genişlikte yatay taşma ve sabit alt gezinmeyi kontrol et. | Geçti: 375 px görünümde belge genişliği 375 px |
| UX-02 | Metin boyutu, kontrast, ekran okuyucu gezinmesi ve dokunma hedeflerini incele. | Takip gerekli: 7 px mobil gezinme etiketi; aktif gezinme için ARIA durumu yok; tablo başlıklarında `scope`/caption yok; kapatma hedefi 28 px |
| CLEAN-01 | Oluşturulan QA kayıtlarını kaldır ve boş DB durumunu doğrula. | Geçti: Dört sentetik satır silindi, kalan satır sayısı 0 |

## Sonraki Testler

| ID | Senaryo | Durum |
|---|---|---|
| MKT-01 | Sağlayıcı adaptörünü mock yanıtlarla ABD, Avrupa, XIST/BIST ve kripto sembollerinde test et. | Uygulama yok |
| MKT-02 | Kaynak zamanı, çekilme zamanı, para birimi, EOD/gecikme ve sağlayıcıyı her kotasyonda sakla/göster. | Uygulama yok |
| MKT-03 | USD/EUR→TRY kurunu zaman damgasıyla uygula; kur kaynağı yok/eskimiş durumunu göster. | Uygulama yok |
| MKT-04 | Kotasyon API'si hata, kota aşımı, eksik sembol veya eski veri döndürdüğünde son başarılı fiyatı eski olarak göster. | Uygulama yok |
| MKT-05 | Gerçek sembol kapsamı ve kişisel kullanım/görüntüleme lisansını sağlayıcı sözleşmesiyle doğrula. | Sağlayıcı kararı bekleniyor |
| DATA-04 | İşlem düzenle/sil, kategori pasifleştirme ve silme onayı akışlarını test et. | Uygulama yok |
| SEC-01 | API anahtarının tarayıcıya/loglara sızmadığını ve yerel veri yedeğinin gizliliğini doğrula. | Piyasa verisi entegrasyonu öncesi |
| A11Y-01 | Klavye ve ekran okuyucuyla tüm sayfaları/formu test et; kontrastı otomatik ölç. | Otomatik erişilebilirlik testi yok |

## Kaynak Adaylari

- [Twelve Data borsa listesi](https://twelvedata.com/exchanges?level=pro): yayınlanan listede Borsa İstanbul (`XIST`) EOD ve Grow; Avrupa borsalarının erişim/gecikme koşulları borsaya göre farklı. ABD ve kripto erişimi de plan bazında doğrulanmalı.
- [Twelve Data kişisel planları](https://twelvedata.com/pricing): gecikme, kota ve kişisel kullanım koşulları plan bazında açıklanıyor. Ücret ve koşullar entegrasyon öncesi tekrar kontrol edilmeli.
- [Twelve Data fiyat API dokümanı](https://twelvedata.com/docs/market-data/quote): fiyat yanıtında borsa, para birimi, zaman ve piyasa açık bilgileri bulunabiliyor.
- [CoinGecko API dokümanı](https://docs.coingecko.com/reference/introduction) ve [Kraken ticker API](https://docs.kraken.com/api/docs/rest-api/get-ticker-information/): kripto toplayıcı referans fiyatı ile belirli borsadaki işlem çifti fiyatı farklı kaynak anlamına gelir.
- [EODHD lisans ve kullanım notları](https://eodhd.com/financial-apis/commercial-vs-personal-license-use): geniş piyasa kapsamı sunar; sağlayıcı kendi fiyatlarının her zaman gerçek zamanlı/doğru olmayabileceğini belirtiyor. Kaynak uygunluğu ve lisans şartları ayrıca incelenmeli.

Bu QA turu manuel tarayıcı/API denemesidir; otomatik test paketi değildir. API anahtarı kullanılmadı ve piyasa sağlayıcısına gerçek istek gönderilmedi.

## Guvenlik Siniri

Kod incelemesinde yerel sunucunun yalnızca `127.0.0.1` adresine bağlandığı ve `local-data/` dizininin kaynak kontrolü dışında tutulduğu görüldü. Uygulama API'sinde kimlik doğrulama ve gövde boyutu sınırı yok; bu nedenle bu prototipe gerçek aile finans verisi girmeden önce yerel tehdit modeli ayrıca gözden geçirilmeli. Bu turda yetki aşımı veya saldırı testi yapılmadı.