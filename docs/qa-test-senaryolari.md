# QA Test Senaryolari ve Sonuclari

## 24 Aralık 2026 turu 19: yönetici üye ve Docker (sürüm 1.14.0)

Örnek aileyle, gerçek Chromium ve gerçek Docker ile (amd64).

| ID | Senaryo | Sonuç |
|---|---|---|
| YON-01 | İlk kurulumda adını yazan kişi yönetici üye oluyor; eklenen üye "Üye" başlıyor (18 adım) | Geçti |
| YON-02 | İkinci yönetici yapma (şifre zorunlu), ikinci yöneticinin her şeyi görmesi, son yöneticinin rolünü bırakamaması, rolü alınanın şifresiyle girmesi; öteki işlem akışlarıyla birlikte 64 adım | Geçti |
| YON-03 | Sınırlı üyenin bütün okuma adreslerinde başkasının adları ve tutarları; 26 yasak yazma denemesi (yönetici rolü ve şifresi dahil) | Hepsi 403; tek eşleşme kendi harçlık kayıtlarındaki kategori adı |
| YON-04 | Satır düğmeleri (70 tıklama), 11 sayfa × 3 kullanıcı masaüstü ve telefon, yalnız kasa ve yalnız bütçe rolleri | Geçti; tek uyarı Merkez Bankası'na erişilememesi |
| YON-05 | Şema 22 veritabanının 25'e taşınması (2.025 işlem): tutarlar aynı, bütünlük sorunu yok, göç öncesi yedek, eski yönetici hesabı duruyor | Geçti |
| DOC-01 | `docker compose up -d --build`, IP adresiyle ilk kurulum, girişsiz veri isteği 401, tanınmayan ad 421, yeniden başlatınca kayıtlar duruyor, yönetici sıfırlama, yedek kopyalama | Geçti |
| HA-01 | 1.14.0 paketinden derlenen eklenti, Home Assistant'ı taklit eden ara sunucunun arkasında: ilk kurulum, geri yükleme, dışa aktarma, CSV, üye girişi, işlem ekleme | Geçti |

Birim testleri 99/99. Docker kurulumu Raspberry Pi'de (arm64), eklenti gerçek Home Assistant'ta, arayüz gerçek telefonda denenmedi; erişilebilirlik taraması yapılmadı.

## 24 Aralık 2026 turu 18: roller ve tek anahtarlı paylaşım (sürüm 1.13.0)

Örnek aileyle, sunucuya doğrudan isteklerle ve gerçek Chromium'da.

| ID | Senaryo | Sonuç |
|---|---|---|
| ROL-01 | Sınırlı üyenin bütün okuma adreslerinde başkasının kayıt, varlık, hedef ve senaryo adlarının ve tutarlarının aranması | İlk denemede fiyat alma yanıtı bütün varlık adlarını veriyordu (rollerden önce de vardı); düzeltildi. Kalan tek eşleşme kendi harçlık kayıtlarındaki kategori adı |
| ROL-02 | Sınırlı üyenin 22 yasak yazma denemesi: ortak parayı aktarma, başkası adına yazma, kendine rol verme, rol açma, aileye ait varlık ve hedefe yazma, yıl kapatma | Hepsi 403 |
| ROL-03 | Her izin tek başına yalnız kendi alanını açıyor; yalnız bütçe ve yalnız kasa rollerinde menü ve sayfalar | Geçti |
| ROL-04 | Yönetici rol açıyor, veriyor, siliyor; katılma onayında rol seçimi; üye rol değiştiremiyor | Geçti |
| ROL-05 | Şema 22 veritabanının 24'e taşınması (2.025 işlem): tutarlar aynı, bütünlük ve yabancı anahtar sorunu yok, göç öncesi yedek alınıyor | Geçti |
| ROL-06 | İşlem akışları (53 adım), satır düğmeleri (109 tıklama), 11 sayfa × 4 kullanıcı masaüstü ve telefon, boş veritabanından ilk kurulum (18 adım) | Geçti; tek uyarı test ortamından Merkez Bankası'na erişilemediği için |
| ROL-07 | 1.13.0 paketinden çıkan uygulama, Home Assistant'ın yan menüden açışını taklit eden ara sunucunun arkasında: ilk kurulum, geri yükleme, dışa aktarma, CSV, üye girişi, 11 sayfa, işlem ekleme | Geçti |

Birim testleri 89/89. Home Assistant eklentisi gerçek Raspberry Pi'de, arayüz gerçek telefonda denenmedi; erişilebilirlik taraması yapılmadı.

## 24 Aralık 2026 turu 17: baştan sona gözden geçirme

Örnek aileyle, sunucuya doğrudan isteklerle ve gerçek Chromium'da. Önceki turun yetki denemeleri dar kalmıştı (yalnız kategori ve hesap tanımları denenmişti); bu turda her rolle yazma istekleri tek tek denendi.

| ID | Senaryo | Sonuç |
|---|---|---|
| REV-01 | Yetkisiz üyenin ailenin kaydını silmesi ve değiştirmesi, kasadan para aktarması, başkasının adına yazması, gelir, fiyat ve kur değiştirmesi | İlk denemede sunucu kabul etti; düzeltildi, hepsi 403 |
| REV-02 | Aynı kuralı adla yazma, tekrar, bölme, iade, hedef ve varlık yoluyla dolanma; izinli işlerin çalışması | Geçti |
| REV-03 | Paylaşmayan üyenin satır, bakiye, yatırım ve hedeflerinin başka üyeye gitmemesi; oturumsuz ve başka siteden istek; yol aşma | Geçti |
| REV-04 | Bakiyeler, raporlar, yıllık plan ve her üyenin kategori toplamları bağımsız hesapla; dışa aktar ve geri yükle | Geçti, fark yok |
| REV-05 | Her adrese bozuk gövdeler | 36 istek yanıtsız kalıyordu; düzeltildi |
| REV-06 | Her rolde görünen satır düğmelerine tek tek tıklama (110 tıklama) | Geçti |
| REV-07 | Yedek geri yükleme sonrasında ekranın söylediği | "Geri yüklenmedi" yazıyordu; düzeltildi |
| REV-08 | İşlem akışları (38 adım), boş veritabanından ilk kurulum, 11 sayfa × 4 kullanıcı masaüstü ve telefon | Geçti |

Birim testleri 76/76. Erişilebilirlik taraması ve gerçek telefon, Raspberry Pi, Home Assistant denemesi yapılmadı.

## 24 Aralık 2026 turu 16: yönetici, kullanıcılar ve üç yıllık örnek aile

Gerçek Chromium'da, örnek aileyle. Dört kullanıcı (yönetici, iki yetkili üye, bir yetkisiz üye) 11 sayfanın her birini masaüstünde ve 390 piksellik telefonda gezdi (88 sayfa görünümü): betik hatası, bozuk metin ve yana taşma yok. Test ortamından Merkez Bankası'na bağlanılamadığı için kur alma uyarısı beklenen biçimde çıktı. Erişilebilirlik taraması bu turda yapılmadı.

| ID | Senaryo | Sonuç |
|---|---|---|
| US-01 | Boş veritabanı: yönetici kurulumu, uyuşmayan şifre, kurulum sihirbazı, PIN'siz üyenin ilk girişte PIN belirlemesi | Geçti |
| US-02 | Katılma isteği, yanlış yönetici şifresi, onay; yetkisi kapatılan üyede aile ayarı düğmeleri gizli, yalnız kendi hesabını ekleyebiliyor | Geçti |
| US-03 | Gider ekleme, arama, düzenleme, iade, gelir, transfer, 3 taksit, kategorilere bölme, yaklaşan ödemeyi kaydetme | Geçti |
| US-04 | Kişisel hedef ve birikim, yatırım ve ilk alım, yıllık plan oranı, senaryoyu devreye alma ve çıkarma, kapalı yıla kayıt reddi | Geçti |
| US-05 | Paylaşımı değiştirme, PIN değiştirme, kasaya eksik katkıyı tamamlama, kalanı dağıtma, CSV indirme | Geçti |
| US-06 | Üye başkasının paylaşmadığı kartı görmüyor; yetkisiz üyenin yazma isteğini sunucu da reddediyor (403) | Geçti |
| US-07 | Yönetici: her şeyi görme, istek onayı, PIN sıfırlama, hesap ekleme ve silme, yedek, dışa aktarma | Geçti |

İşlem akışlarında 38/38 adım geçti. Birim testleri 74/74.

Turda bulunup düzeltilenler:

- Hedefler sayfasında silme düğmesi betik hatası veriyordu.
- Hesap listesi uzayınca kullanıcı değiştirme düğmesi ekranın dışında kalıyordu.
- Yönetici başka üyenin sayfasında "benim" başlıklarını görüyordu.
- Telefonda menü açık sayfayı göstermiyordu; yıllık plan tabloları sağa taşıyordu.
- Örnek aile 1 Ocak'tan sonra kurulunca bazı hesaplar eksiye düşüyordu (17 farklı tarihle denendi).

## 23 Aralık 2026 turu 15: TEFAS, Yahoo Finance ve CoinGecko fiyatları

Bu kaynaklara test ortamından bağlanılamadığı için gerçek yanıt biçiminde örnek dosyalar kullanıldı. Gerçek Chrome'da 23 kontrol, 0 hata; erişilebilirlik sayfada ve diyalogda temiz; mobilde taşma yok. Kod incelemesinde çıkan 8 bulgu düzeltildi. Bu turda 1.1.0'da kurulum sihirbazının "İleri" düğmesinin ilk kayıttan sonra kapalı kalması da bulundu ve düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| PR-01 | Fon için TEFAS, hisse/ETF için Yahoo Finance (TRY'de .IS eki), kripto için CoinGecko kaynağı ve kodu önerilir | Geçti |
| PR-02 | Sembol ya da para birimi değişince öneri güncellenir; kodsuz kaynak kaydedilmez | Geçti |
| PR-03 | "Kurları ve fiyatları şimdi al": fon 6 ondalıkla (₺0,012345), hisse ve kripto kaynak adıyla gösterilir, değer yeni fiyatla hesaplanır | Geçti |
| PR-04 | Kodu yanlış varlık için uyarı ve bildirim çıkar, diğerleri güncellenir | Geçti |
| PR-05 | Düzenlemede kaynak "Elle girerim"e alınabilir | Geçti |
| PR-06 | Emeklilik fonu, çok ucuz kripto (10 ondalık), para birimi uyuşmazlığı, bozuk/eski/aşırı değer, 404 sembol | Geçti (birim test) |

Birim testleri 42/42, Python 3.11, 3.12 ve 3.13'te; önceki tüm turlar 0 hata.

## 23 Aralık 2026 turu 14: Merkez Bankası kurları

Merkez Bankası'na bu test ortamından bağlanılamadığı için gerçek dosya biçiminde örnek bir bülten kullanıldı. Gerçek Chrome'da 13 kontrol, 0 hata; erişilebilirlik masaüstü ve mobilde temiz. Kod incelemesinde çıkan 8 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| FX-01 | Açılışta kurlar kendiliğinden alınır, dolar varlığın değeri yeni kurla hesaplanır | Geçti |
| FX-02 | "Kurları şimdi al" yeni bülteni alır; aynı gün elle girilen kur korunur ve bildirimde söylenir | Geçti |
| FX-03 | "Her gün kendiliğinden al" kapatılınca açılışta istek gitmez | Geçti |
| FX-04 | Bağlantı yoksa son kur kalır, uyarı ve bildirim çıkar | Geçti |
| FX-05 | Bozuk, eski ya da ileri tarihli bülten, yarım kalan yanıt, NaN/sonsuz değer, DOCTYPE içeren dosya reddedilir | Geçti (birim test) |

Birim testleri 41/41, Python 3.11, 3.12 ve 3.13'te; önceki tüm turlar 0 hata.

## 23 Aralık 2026 turu 13: yıllık raporlar

İki yıllık rastgele veriyle gerçek Chrome'da: 18 kontrol, 0 hata; erişilebilirlik taraması masaüstü ve mobilde temiz, mobilde yana taşma yok. Kod incelemesinde çıkan 9 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| REP-01 | Gelir, gider, fark ve önceki yıla göre değişim bağımsız hesapla aynı | Geçti |
| REP-02 | 12 aylık grafik; çubuğun üstüne gelince ayın gelir, gider ve farkı; aynı rakamlar aylık tabloda | Geçti |
| REP-03 | Kategori satırında plan (gelir × oran) ve gerçekleşen; en büyük harcama ilk sırada; üyeler | Geçti |
| REP-04 | CSV bağlantısı ve içeriği; noktalı virgüllü ve tırnaklı ad doğru sütunda; formül gibi başlayan hücre korunur | Geçti (Chrome + birim test) |
| REP-05 | Yıl değişince rapor o yılla yenilenir; rapor açıkken eklenen işlem rapora yansır | Geçti |
| REP-06 | Tamamen iade edilen harcama en büyükler listesinde yer almaz; kategori satırları toplamı gider toplamına eşit | Geçti (birim test) |

Birim testleri 39/39, Python 3.11, 3.12 ve 3.13'te. Önceki turlar (675 ve 635 kontrollük iki veri seti, yedek, yıl kapanışı, gelir, kart, yatırım, senaryo, bölünmüş işlem, kurulum) 0 hata. Var olan bir veritabanının kopyasında 2026 raporu: kategori satırları toplamı gider toplamına eşit.

## 23 Aralık 2026 turu 12: aile adı ve ilk kurulum

Boş veritabanıyla gerçek Chrome'da: 31 kontrol, 0 hata; erişilebilirlik taraması masaüstü, mobil ve kurulum penceresinde temiz. Kod incelemesinde çıkan 6 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| SET-01 | Boş veritabanında kurulum kendiliğinden açılır; aile adı zorunlu, kenar çubuğu ve üst çubuk aile adını gösterir | Geçti |
| SET-02 | Üyeler adımı kurulumu yapanın adıyla başlar; hatalı gelir reddedilir, boş satır atlanır, geri dönünce üye iki kez eklenmez | Geçti |
| SET-03 | Hesaplar adımı ortak banka ve nakit önerir; bakiye girilen hesapta takip açılır, kartta tutar borç, ödeme günü kaydedilir | Geçti |
| SET-04 | Oranlar adımı grup toplamlarını gösterir; "Kurulumu bitir" sonrası yeniden açılışta pencere gelmez | Geçti |
| SET-05 | "Aile ayarları" yalnız aile adı ve kişi adını değiştirir | Geçti |
| SET-06 | "Sonra" pencereyi kapatır; eksik kurulumda üst çubuktaki "Kurulumu tamamla" ile açılır | Geçti |
| SET-07 | Ekranda sabit "Bizim Aile", "örnek veriler", "Yerel prototip" yazısı kalmaz | Geçti |

Birim testleri 38/38, Python 3.11, 3.12 ve 3.13'te. Önceki turlar (675 ve 635 kontrollük iki veri seti, yedek, yıl kapanışı, gelir, kart, yatırım, senaryo, bölünmüş işlem) 0 hata. Var olan bir veritabanının kopyası 0 sürümünden 11'e taşındı: 26 işlem aynı, kurulum tamamlanmış sayıldı, aile adı "Bizim Aile" (Aile ayarlarından değiştirilir).

## 23 Aralık 2026 turu 11: bölünmüş işlem ve iade

Kredi kartıyla gerçek Chrome'da: 30 kontrol, 0 hata; erişilebilirlik taraması pencerede ve işlemler sayfasında temiz, mobilde pencere ve liste taşmıyor. Kod incelemesinde çıkan 8 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| SPL-01 | "Kategorilere böl" ilk parçayı mevcut kategori ve tutarla açar; dağıtılmayan ya da fazla tutar gösterilir, eksik dağıtım kaydedilmez | Geçti |
| SPL-02 | Üç parça kaydedilir, listede "Bölünmüş 1/3" etiketiyle görünür | Geçti |
| SPL-03 | Parça düzenlenir, kaldırılır; tek parça kalınca sıradan işleme döner, ilk kimlik korunur | Geçti |
| SPL-04 | Bölünmüş işlemin bir parçası silinince onayla bütün parçalar silinir | Geçti |
| REF-01 | Harcamada "İade gir" iade formunu harcama, kategori, hesap, açıklama ve kalan tutarla doldurur | Geçti |
| REF-02 | İade listede "İade" etiketi ve artı tutarla görünür; kart borcu ve kategori harcaması net tutarla hesaplanır | Geçti |
| REF-03 | İadeler toplamı harcamayı aşamaz; iadesi olan harcama iadelerin altına indirilemez, türü ve tarihi korunur | Geçti (Chrome + birim test) |

Birim testleri 37/37, Python 3.11, 3.12 ve 3.13'te. Önceki turlar (675 ve 635 kontrollük iki veri seti, yedek, yıl kapanışı, gelir, kart, yatırım, senaryo) 0 hata. Var olan bir veritabanının kopyası 0 sürümünden 10'a taşındı: 26 işlem ve toplam tutar aynı.

## 23 Aralık 2026 turu 10: senaryo ayarları

İki üye, banka, kredi kartı ve yatırım hesabıyla gerçek Chrome'da: 40 kontrol, 0 hata; erişilebilirlik taraması masaüstü, mobil ve pencerede temiz. Kod incelemesinde çıkan 7 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| SCN-01 | Göçle gelen "İşsizlik" senaryosu eski örnek kararlarla açılır; Genel Bakış'ta açık ve karar sayısı görünür | Geçti |
| SCN-02 | Senaryo geliri, harcaması ve farkı bağımsız hesapla aynı; birikim kart borcu düşülerek, yatırım hariç hesaplanır | Geçti |
| SCN-03 | Korunur / Kısılır (yüzde) / Durdurulur kararı tutarı hemen günceller, "Kaydedilmedi" etiketi çıkar, Geri al eski hale döndürür | Geçti |
| SCN-04 | Geçersiz yüzde (1-99 dışı) kabul edilmez | Geçti |
| SCN-05 | Kararlar kaydedilir, sayfa yenilenince korunur | Geçti |
| SCN-06 | Yeni senaryo: aynı ad reddedilir; gelir düşüşü, ek gelir ve not kaydedilir, hepsi korunur başlar | Geçti |
| SCN-07 | Kaydedilmemiş kararla başka senaryoya geçerken onay istenir | Geçti |
| SCN-08 | Senaryo silinir; hiç senaryo yokken boş durum ve Genel Bakış metni | Geçti |
| SCN-09 | Mobilde (375 px) sayfa yana taşmaz | Geçti |

Birim testleri 35/35, Python 3.11, 3.12 ve 3.13'te. Önceki turlar (675 ve 635 kontrollük iki veri seti, yedek, yıl kapanışı, gelir, kart, yatırım) 0 hata. Var olan bir veritabanının kopyası 0 sürümünden 9'a taşındı: 26 işlem korunuyor, "İşsizlik" senaryosu beş kuralla kuruldu.

## 23 Aralık 2026 turu 9: yatırım kayıtları

TL fon ve dolar bazlı ETF ile gerçek Chrome'da alım, satış, temettü, masraf, elle fiyat ve kur: 34 kontrol, 0 hata; erişilebilirlik taraması masaüstü, mobil ve pencerede temiz. Kod incelemesinde çıkan 10 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| INV-01 | Ortalama maliyet, satışta düşen maliyet, gerçekleşen kâr, temettü ve masraf bağımsız hesapla aynı | Geçti |
| INV-02 | Dolar varlıkta kur alanı açılır, maliyet işlem günü kuruyla, değer son kurla TL'ye çevrilir | Geçti |
| INV-03 | Eldeki adetten fazla satış pencerede hata verir, kayıt oluşmaz | Geçti |
| INV-04 | 7 günden eski fiyat "fiyat eski" etiketi alır, Genel Bakış'ta not çıkar | Geçti |
| INV-05 | Bağlı yatırım hesabının bakiyesi alım, satış, temettü ve masrafla değişir | Geçti |
| INV-06 | İşlem silinir; elinde adet olan varlık pasifleşince listede "Pasif" etiketiyle kalır, para birimi kilitli | Geçti |
| INV-07 | Kapalı yılda işlem eklenemez ve silinemez; işlemi olan varlığın hesabı, fiyatı olan varlığın para birimi değişmez; ileri tarihli fiyat ve kur reddedilir | Geçti (birim test) |
| INV-08 | Mobilde (375 px) sayfa yana taşmaz | Geçti |

Birim testleri 34/34, Python 3.11, 3.12 ve 3.13'te. Önceki turlar: 675 ve 635 kontrollük iki veri seti, yedek 25, yıl kapanışı 30, gelir 31, kart 19 kontrol; hepsi 0 hata. Var olan bir veritabanının kopyası 0 sürümünden 8'e taşındı: 26 işlem korunuyor, bütünlük ve yabancı anahtar kontrolü temiz.

## 23 Aralık 2026 turu 8: kart ödeme günü

Dokuz kredi kartıyla (ödenmiş, geç ödenmiş, bir ya da iki dönemi eksik, yeni eklenmiş, borcu olmayan, ödeme günü olmayan, tekrar eden ödemesi olan) gerçek Chrome'da: 19 kontrol, 0 hata. Kod incelemesinde çıkan 8 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| CARD-01 | Ödeme günü 7 gün içindeki kart "Vadesi gelen" listesinde güncel borçla görünür | Geçti |
| CARD-02 | Ödenmemiş geçmiş dönem "Gecikti", birden fazlaysa "2 dönem gecikti" yazar | Geçti |
| CARD-03 | Karta yapılan her transfer en eski ödenmemiş döneme sayılır; geç ödeme sonraki dönemi kapatmaz | Geçti |
| CARD-04 | Yeni eklenen, borcu olmayan, ödeme günü olmayan ve aylık tekrar eden ödemesi olan kart hatırlatılmaz | Geçti |
| CARD-05 | "Borcu ödedim" penceresi: kaynak son ödenen hesap (yoksa sahibinin hesabı ya da ortak hesap), tutar ekstreden kalan; harcama toplamı değişmez | Geçti |
| CARD-06 | Ödeme kaydedilince kart listeden çıkar, bakiyesi sıfırlanır; sonraki "İşlem ekle" formu temiz açılır | Geçti |

Birim testleri 32/32, Python 3.11, 3.12 ve 3.13'te.

## 23 Aralık 2026 turu 7: beklenen ve gerçekleşen gelir

Gerçek Chrome'da üyeler ekrandan eklendi, gelecek yıl için zam girildi, maaşlar eksik ve tam girildi: 31 kontrol, 0 hata. Önceki turların uçtan uca denetimi yeni kurala göre güncellendi (beklenen gelir ayrıca hesaplanıyor) ve iki veri setinde yeniden çalıştırıldı: 1.310 kontrol, 0 hata. Kod incelemesinde çıkan 9 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| INC-01 | Gelir girilmemiş ayda hedefler beklenen gelire göre hesaplanır ve not bunu söyler | Geçti |
| INC-02 | Maaştan önce küçük bir ek gelir girilince hedefler küçülmez (girilmeyen maaş için beklenen tutar kullanılır) | Geçti |
| INC-03 | "Gelir kontrolü" üye bazında Tam / eksik / fazla / Girilmedi / Bekleniyor gösterir; ek gelir ayrı yazılır | Geçti |
| INC-04 | Gelir kartı düzenli geliri beklenenle karşılaştırır | Geçti |
| INC-05 | Gelecek aydan geçerli zam bugünkü geliri değiştirmez; zam ayında ve sonraki yıl planında kullanılır | Geçti |
| INC-06 | Yalnız ad değişikliği gelir geçmişine kayıt eklemez, geliri sıfırlamaz | Geçti |
| INC-07 | Yanlış girilen gelir ayı pencereden kaldırılır; başlangıç kaldırılamaz | Geçti |
| INC-08 | Pasifleştirilen üye geçmiş ayların ve bu yılın planında kalır, sonraki aylarda düşer | Geçti |
| INC-09 | Gelir geçmişi olmayan ya da boş gelen geri yükleme dosyası üyelerin gelirinden başlatılır; geçersiz ay reddedilir | Geçti |
| MIG-06 | Şema 0 veritabanı şema 7'ye taşınır, 26 kayıt korunur | Geçti |

Birim testleri 31/31, Python 3.11, 3.12 ve 3.13'te.

## 23 Aralık 2026 turu 6: yıl kapanışı

2025 yılı için 12 ay maaş, ek gelir, kira, market, aşan bir tatil ve burs girilen veriyle gerçek Chrome'da: 30 kontrol, 0 hata. Önceki turların betikleri (iki veri seti ve yedek akışı) bu dalda yeniden çalıştırıldı. Kod incelemesinde çıkan 8 bulgu düzeltildi.

| ID | Senaryo | Sonuç |
|---|---|---|
| YIL-01 | Yıl sonu özetindeki gelir, tahsis, harcanan ve kalan elle hesapla tutar; aşan kategori eksi ve kırmızı | Geçti |
| YIL-02 | Kapatırken harcanmayan ve ayrılmamış para sorulur, 31 Aralık tarihiyle o yılın birikimlerine aktarılır; sonraki yıla tutar geçmez | Geçti |
| YIL-03 | Harcama bütçesi aşıldıysa aşım, yatırıma aktarılacak tutardan düşülür | Geçti |
| YIL-04 | Kapalı yılın oranları dondurulur; oran değişince o yılın planı, aylık hedefleri ve kalanı değişmez | Geçti |
| YIL-05 | Kapalı yıla kayıt eklemek, düzenlemek, silmek ya da taşımak reddedilir; ekranda neden yazar, form korunur | Geçti |
| YIL-06 | Yeniden açınca kilit ve dondurulan oranlar kalkar; kapanışta aktarılan para yerinde kalır | Geçti |
| YIL-07 | İçinde bulunulan yıl en erken 31 Aralık'ta kapatılabilir | Geçti |
| YIL-08 | Pasif kategorinin oranı tahsise girmez ve dondurulmaz | Geçti |
| YIL-09 | Tarihi kapalı yılda kalan tekrar eden kural düzenlenebilir ve atlanabilir, kaydedilemez; kapanış onayı bunu söyler | Geçti |
| YIL-10 | Kapanışlar ve dondurulan oranlar dışa aktarma ve geri yüklemede korunur | Geçti |
| SEC-03 | Başka siteden gelen yazma istekleri (form, betik) 403 ile reddedilir | Geçti |
| MIG-05 | Şema 0 veritabanı önce yedeklenip şema 6'ya taşınır, 26 kayıt korunur | Geçti |

Birim testleri 28/28, Python 3.11, 3.12 ve 3.13'te.

## 23 Aralık 2026 turu 5: yedek ve geri yükleme

Gerçek Chrome'da, yüklenen ilk sürüm veritabanının (şema 0, 26 kayıt) kopyasıyla başlandı: 25 kontrol, 0 hata. Önceki turun uçtan uca betiği (Firefly III tarzı veri) bu dalda yeniden çalıştırıldı.

| ID | Senaryo | Sonuç |
|---|---|---|
| BAK-01 | Eski veritabanı açılınca önce "Şema güncellemesinden önce" yedeği alınır; yedek şema 0'da ve 26 kayıtlı | Geçti |
| BAK-02 | "Şimdi yedek al" listeye "Elle alınan" ekler; listeden indirilen dosya açılır | Geçti |
| BAK-03 | "Dışa aktar (JSON)" tüm tabloları indirir | Geçti |
| BAK-04 | JSON, listedeki yedek ve indirilen .sqlite3 dosyasından geri yükleme kayıtları birebir geri getirir | Geçti |
| BAK-05 | Onay penceresi dosyadaki sayıları gösterir; "Vazgeç" hiçbir şeyi değiştirmez | Geçti |
| BAK-06 | Geri yüklemeden önce o anki veri yedeklenir | Geçti |
| BAK-07 | Bozuk dosya (olmayan üye, yazıyla tutar, yanlış tarih, bilinmeyen alan, yinelenen kimlik, yanlış davranış, bozuk JSON/SQLite) reddedilir; veri ve yedek listesi değişmez | Geçti |
| BAK-08 | En yeni 30 otomatik yedek tutulur, elle alınanlar silinmez | Geçti |
| A11Y-05 | Veri ve yedek bölümü axe-core temiz, dosya seçici klavyeyle odaklanır, 375 px'te taşma yok | Geçti |

Birim testleri 24/24, Python 3.11, 3.12 ve 3.13'te.

## 22 Aralık 2026 turu 4: tekrar eden işlemler

Turu 3'teki uçtan uca betiğe tekrar eden işlemler eklendi: işlem formunda "Tekrarla" seçildi, vadesi gelenler Genel Bakış'tan kaydedildi ve atlandı, kural düzenlendi ve silindi. Her adımdan sonra ekrandaki rakamlar yeniden hesapla karşılaştırıldı.

| ID | Senaryo | Sonuç |
|---|---|---|
| REC-01 | İşlem "Her ay" ile kaydedilince kural oluşur, ilk işlem kurala bağlanır, sonraki tarih bir ay sonradır | Geçti |
| REC-02 | 31 Ekim'li aylık kural 30 Kasım, sonra 31 Aralık olur | Geçti |
| REC-03 | Gecikmiş kural "Gecikti" etiketiyle görünür; 7 günden uzak olan görünmez | Geçti |
| REC-04 | "Kaydet" işlemi ekler ve tarihi ilerletir; "Atla" işlem eklemeden tarihi ilerletir | Geçti |
| REC-05 | Düzenlenen tutar ve tarih sonraki kayıtta kullanılır | Geçti |
| REC-06 | Kullanılmış kural silinince pasifleşir ve vadelerden kalkar; bitiş tarihi geçince pasifleşir | Geçti |
| MIG-04 | Sürüm 0 ve sürüm 4 veritabanları sürüm 5'e taşınır, 26 kayıt korunur, bütünlük kontrolü temiz | Geçti |

Birim testleri 20/20, Python 3.11, 3.12 ve 3.13'te.

## 22 Aralık 2026 turu 3: hesap bakiyeleri

Turu 2'deki uçtan uca betik genişletildi: iki veri setinde de iki hesap için bakiye takibi ekrandan açıldı (biri eksi açılış bakiyesiyle), ekrandaki ve Genel Bakış'taki bakiyeler kayıtlardan bağımsız hesaplanan değerle karşılaştırıldı, sonra yeni bir giderin bakiyeyi anında düşürdüğü doğrulandı: 1.000 kontrol, 0 hata.

| ID | Senaryo | Sonuç |
|---|---|---|
| BAL-01 | Bakiye = açılış + gelir − gider − giden transfer + gelen transfer | Geçti |
| BAL-02 | Açılış tarihinden önceki ve bugünden sonraki kayıtlar sayılmaz | Geçti |
| BAL-03 | Kredi kartında harcama borcu artırır, ekstre ödemesi (transfer) azaltır; ekranda "Borç" yazar | Geçti |
| BAL-04 | Bakiyesi izlenmeyen hesapta rakam yerine "İzlenmiyor" | Geçti |
| BAL-05 | Genel Bakış'taki "Hesap bakiyeleri" toplamı ve yeni kayıttan sonra anında güncellenmesi | Geçti |
| MIG-03 | Sürüm 0 ve sürüm 3 veritabanları sürüm 4'e taşınır, kayıtlar korunur, takip kapalı başlar | Geçti |

Birim testleri 17/17, Python 3.11, 3.12 ve 3.13'te. axe-core temiz.

## 22 Aralık 2026 turu 2: üye, hesap ve kategori tabloları

Ortam aynı (gerçek Chrome, Playwright). Boş veritabanıyla başlandı; üyeler ve 9-11 hesap ekrandan eklendi, sonra Firefly III ve Actual Budget tarzı 105 satır formdan tek tek girildi. Her aşamadan sonra (giriş, düzenleme, silme, yeniden başlatma, ayar değişikliği) ekrandaki her rakam hesapla karşılaştırıldı: 980 kontrol, 0 hata. Denetim betiğinin hatayı yakaladığı, beklenen değer bilerek bozularak doğrulandı.

| ID | Senaryo | Sonuç |
|---|---|---|
| SET-01 | Boş veritabanında işlem formu "önce üye ve hesap ekleyin" uyarısı gösterir, Kaydet kapalıdır | Geçti |
| SET-02 | Üye ekleme (gelir Türkçe biçimde), hesap ekleme (tür, sahip, kart ödeme günü) | Geçti |
| SET-03 | Hesabı yeniden adlandırınca eski işlemler yeni adı gösterir | Geçti |
| SET-04 | Kullanılmış hesap silinmez, pasifleşir ve formdan kalkar | Geçti |
| SET-05 | Kategori oranı değişince hedefler güncellenir; toplamı %100'ü aşan oran reddedilir | Geçti |
| SET-06 | Kullanılmamış kategori gerçekten silinir | Geçti |
| MIG-02 | Yüklenen orijinal veritabanı (sürüm 0) ve PR #1 sonrası veritabanı (sürüm 2) sürüm 3'e taşınır; 26 kaydın hepsi üye, hesap ve kategoriye bağlanır | Geçti |
| API-06 | Gelire gider kategorisi, gidere rezerv kategorisi, bilinmeyen üye reddedilir; aynı ad 409 döner | Geçti (birim testi) |
| A11Y-03 | Yeni pencereler ve sayfalar axe-core taramasında temiz; 375 px'te yatay taşma yok | Geçti |

Birim testleri 16/16, Python 3.11, 3.12 ve 3.13'te.

## 22 Aralık 2026 turu (bu sürüm)

Ortam: Yerel sunucu, gerçek Chrome (Chrome for Testing 161, başsız) ile Playwright; 1440 px masaüstü ve 375 px mobil. Erişilebilirlik için axe-core (WCAG 2 A/AA). Veri: `sample-data/demo-household.json` ve `PW-` önekli sentetik kayıtlar; test sonunda silindi. Ayrıca Firefly III ve Actual Budget tarzında hazırlanan 105 sentetik satır arayüzden tek tek girildi; gelir, gider ve kullanım yüzdesi elle hesapla kuruşu kuruşuna tuttu.

| ID | Senaryo | Sonuç |
|---|---|---|
| NAV-01 | 6 menü düğmesi doğru sayfayı açar; başlıkta simge yok; aktif menüde `aria-current` | Geçti |
| UI-02 | Gerçek Escape tuşu işlem penceresini kapatır | Geçti |
| UI-04 | Vazgeç/X/Escape sonrası form temizlenir | Geçti |
| FORM-05 | Tutar Türkçe girilir: `1.234,56` → 123456 kuruş; `12,345` reddedilir | Geçti |
| FORM-06 | Gelirde "Düzenli gelir / Ek gelir" seçilir | Geçti |
| FORM-07 | Transferde hedef hesap zorunlu, kaynakla aynı olamaz, listede "kaynak → hedef" görünür | Geçti |
| CRUD-01 | Gider, gelir, transfer ekleme | Geçti |
| CRUD-02 | Sil: İptal korur, Tamam siler | Geçti |
| CRUD-03 | Düzenle: form dolu açılır, `PUT /api/transactions/{id}` ile güncellenir | Geçti |
| CRUD-04 | Başka sekmede silinmiş kaydın Sil düğmesi satırı listeden kaldırır | Geçti |
| SORT-01 | Liste tarihe göre yeniden eskiye | Geçti |
| DATA-01 | Tutarlar her yerde iki ondalıkla (5.370,30) | Geçti |
| CALC-01 | Kalan bütçe yalnız harcama/bağış kategorilerinin payından hesaplanır; rezerv, yatırım ve hedefler ayrı gösterilir | Geçti |
| CALC-02 | Genel Bakış'ta 16 kategorinin tamamı; aşan kategori kırmızı | Geçti |
| CALC-03 | Plan ve senaryo, seçili ayda "Düzenli gelir" kaydı varsa onu, yoksa örnek üye gelirini kullanır | Geçti |
| MONTH-01 | Ay alanı boşaltılınca seçili ay geri gelir; Ocak 2027'de "2027 planı" | Geçti |
| API-05 | 2000-2100 dışı tarih, hedefsiz transfer, yabancı `Host` başlığı reddedilir | Geçti (birim testi) |
| MIG-01 | İlk sürümün veritabanı veri kaybı olmadan yeni şemaya taşınır | Geçti (birim testi) |
| UX-01 | 375 px'te yatay taşma yok; işlem tablosu mobilde kart düzeninde | Geçti |
| UX-02 | Mobil alt menü yazısı 11 px, dokunma hedefi 59×62 px | Geçti |
| A11Y-01 | axe-core renk kontrastı (6 sayfa) | Geçti |
| A11Y-02 | Tablo başlıklarında `scope`, düğmelerde `type`, pencerede `aria-labelledby` | Geçti |
| UI-03 | Fiyatı güncelle, Üye ekle | Engelli: henüz uygulanmadı |

Açık kalanlar: üye/kategori/hesap tabloları, bölünmüş işlem, tekrar eden fatura, rezerv aktarımı ve yatırım alım kaydı, iade. Ay seçici tarayıcının dilini kullanır (İngilizce Chrome'da "December 2026").

## 21 Aralık 2026 turu (önceki sürüm)

Tarih: 21 Aralik 2026  
Ortam: Yerel uygulama, `127.0.0.1:8765`; masaustu ve 375 px mobil gorunumu.  
Veri: Yalnizca `QA-` on ekli sentetik test kayitlari kullanildi. Test sonunda bu kayitlar silindi ve SQLite tablosunun bos oldugu dogrulandi.

### Test Sonuclari (önceki sürüm)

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
| MKT-01 | Sağlayıcı adaptörünü mock yanıtlarla ABD, Avrupa, XIST/BIST ve kripto sembollerinde test et. | Uygulandı; sunucu testleri var |
| MKT-02 | Kaynak zamanı, çekilme zamanı, para birimi, EOD/gecikme ve sağlayıcıyı her kotasyonda sakla/göster. | Uygulandı; sunucu testleri var |
| MKT-03 | USD/EUR→TRY kurunu zaman damgasıyla uygula; kur kaynağı yok/eskimiş durumunu göster. | Uygulandı; sunucu testleri var |
| MKT-04 | Kotasyon API'si hata, kota aşımı, eksik sembol veya eski veri döndürdüğünde son başarılı fiyatı eski olarak göster. | Uygulandı; sunucu testleri var |
| MKT-05 | Gerçek sembol kapsamı ve kişisel kullanım/görüntüleme lisansını sağlayıcı sözleşmesiyle doğrula. | Sağlayıcı kararı bekleniyor |
| DATA-04 | İşlem düzenle/sil, kategori pasifleştirme ve silme onayı akışlarını test et. | Uygulandı; sunucu testleri var |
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