# Denenenler

Hangi ekranda ne denendi, sonuç ne oldu. Bir satırda bulgu kodu varsa ayrıntısı o kodun dosyasındadır. Örnek aile uydurmadır: Elif ve Mert yönetici, Deniz sınırlı üye. Denemeler 1.15.0 hazırlığında (`d5fead2`) yapıldı.

## Yeni kullanıcının ilk haftası (telefon, boş kurulum)

Adım = dokunma, seçim ya da alan doldurma. Kurulum: yönetici hesabı ve 4 adımlı sihirbaz; dört hesapla yaklaşık 25 adım.

| İş | Adım | Nasıl geçti, nerede takıldı |
|---|---|---|
| Kurulum | ~25 | Sıra anlaşılır. "Sahibi" okunmuyor (E-06); Elif'in yıllık geliri eksik sayılıyor (P-02); kartın kesim günü ve limiti sorulmuyor |
| Maaş gir | 6 | Sorunsuz. Hazır hesap Nakit olduğu için hesabı değiştirmek unutulabilir (E-08) |
| Market harcaması | 6 | Sorunsuz. Kategori değiştirilmezse kiraya yazılır (E-08) |
| Kartla 6 taksit | 7 | İyi. Taksit alanı yalnız kart seçilince çıkıyor, açıklaması net; Kartlar'da kalan taksit ve aylara dağılım doğru |
| Kart ekstresi öde | 6 | En çok takılınan yer. Yeni kullanıcıda "Ödemeyi gir" düğmesi yok (borç "ekstre" sayılmıyor), işlemi "Hesap transferi" olarak kendisi bulmalı. Formdaki not bunu söylüyor. Düğme çıktığında form tam dolu geliyor (2 adım) |
| Kasaya para koy | 4 | Çok iyi. "Katkı ekle" kaynak ve hedefi doğru dolduruyor |
| İade | 5 | İyi. "Düzenle > İade gir" her şeyi dolduruyor, ama yolu keşfetmek zor (iade düzenleme penceresinin içinde). Beş haftadan eski alışverişte çalışmıyor (P-05) |
| Yanlış kaydı düzelt | 3 | Sorunsuz; bütün toplamlar hemen güncellendi |

Kurulumdan sonraki yedi işin toplamı 37 adım. Sonunda bakiyeler elle hesapla tuttu: Elif maaş 10.000+50.000−2.000−15.000 = 43.000; kart 2.000+580,50+2.000−120−2.000 = 2.460,50; kasa 5.000+15.000 = 20.000.

## Yeni ailenin ilk kurulumu (senaryo)

5 ekran, en az 5 düğme, iki kişilik ailede en az 7 alan (ad, iki kez şifre, iki gelir, eşin adı, aile adı); hesap adımı hazır iki satırla geçilebiliyor.

| # | Ekran | Yazılan | Takılınan yer |
|---|---|---|---|
| 1 | Yönetici hesabını oluşturun | ad, şifre, şifre tekrar | Sorunsuz; hata iletileri açık |
| 2 | Hoş geldiniz (1/4) | aile adı ("Bizim Aile" dolu gelir), ad (yeniden sorulur) | Az önce yazılan ad ikinci kez soruluyor |
| 3 | Aile üyeleri (2/4) | gelirler, eşin adı | P-02; eş burada yönetici yapılamıyor, sonra 4 tık ve şifre gerekiyor |
| 4 | Hesaplar ve kartlar (3/4) | bakiye, kart | E-06; hesap kesim günü sorulmuyor, sonradan hesaptan girilmeli |
| 5 | Bütçe oranları (4/4) | yok | Yalnız üç grubun toplamı görünüyor, burada değiştirilemiyor |

Bitince Genel Bakış ₺74.000 kalan bütçeyle (doğru) açılıyor, sıradaki adım söylenmiyor (madde 16 rehberi). Raporlar bozuk (E-09), Yıllık Plan yanlış (P-02).
Yarıda bırakma: 2. adımdan sonra sayfa yenilenince sihirbaz kendiliğinden açılmıyor, "Kurulumu tamamla" düğmesi görünüyor; kaydedilenler duruyor. Üye ve hesap varsa düğme de kalkıyor (bilinçli).
Tek üyeli, gelirsiz aile: kurulum bitiyor, on bir sayfa da hatasız açılıyor (Raporlar grafiği dışında).

## Günlük sayfalar

M = masaüstü, T = telefon. E = Elif, Me = Mert, D = Deniz, Y = yeni kullanıcı. Ayrı yazılmadıkça sonuç beklendiği gibi.

### Ortak çerçeve
| Öğe | Kim, nerede | Sonuç |
|---|---|---|
| Giriş, "Değiştir"/"Çıkış yap" | E, Me, D; M, T | Çalışıyor. Yenilemede oturum korunuyor |
| Menü ve telefonda "Diğer" | E, D; M, T | Deniz'de Genel Bakış ve Kasa gizli, alt çubukta Benim Sayfam. "Diğer" açılıyor |
| Ay okları | E; M | Çalışıyor, yılbaşını doğru geçiyor (Aralık 2025, Ocak ve Aralık 2026, Ocak 2027) |
| Ay kutusu | E; M | E-13. 1900 gibi ay boş ekran veriyor, çökme yok |
| Sol özet: hesap satırı | E; M | İşlemleri o hesapla süzüyor. Uzun ad kısalıyor. Yalnız kendi hesapları: planlı madde 5 |
| "1 katılma isteği" | Me; M | Aile ve Hesaplar'a gidiyor |
| Geri tuşu, yenileme | E; M | E-07 |
| Sunucu kapalı, yeniden açılmış, 401 | E; M, T | E-05, E-01 |

### Genel Bakış
| Öğe | Kim, nerede | Sonuç |
|---|---|---|
| Dört özet kutu | E, Y; M, T | 987 milyon TL'lik harcamada taşma yok; trilyonluk kasa bakiyesi "…" ile kısalıyor |
| Harcama akışı grafiği, üzerine gelme | E, Me; M | İpucu ve özet cümlesi doğru; gelecek ay ve boş ay metinleri uygun |
| Kim nereye harcadı, kategori bağlantısı | E; M, T | İşlemleri kategoriyle açıyor; telefonda tablo yana kayıyor |
| Kategori bütçeleri, "Yıllık plan" | E, Me; M, T | Bağlantı çalışıyor; "ayrıldı" P-22 |
| Son işlemler, "Tümünü gör" | E, Me; M, T | Çalışıyor |
| Yaklaşan ödemeler: Kaydet | E; M | Tek tıkta doğru, çift tıkta P-01 |
| Yaklaşan ödemeler: Atla | E; M | Çalışıyor, sonraki tarihi söylüyor |
| Yaklaşan ödemeler: Ödemeyi gir | E; M | Form tam dolu; kısmi ödemede kalan (3.223,50) doğru |
| Gelir kontrolü | E, Y; M, T | Seçili aya göre "Bekleniyor", "Girilmedi", "Tam", "fazla" doğru (madde 4 planlı) |
| Hesap bakiyeleri | E, Y; T | Görünüyor (masaüstünde sol özet onun yerine) |
| Gelir düşerse, "Senaryolar" | Me, Y; M, T | Bağlantı çalışıyor (kutunun kendisi: planlı madde 3) |

### Benim Sayfam
| Öğe | Kim, nerede | Sonuç |
|---|---|---|
| Üye sekmeleri | E, Me; M | Başlıklar "Varlıkları" vb. oluyor, paylaşım bölümü gizleniyor. Deniz'de sekme yok |
| Dört özet kutu | E, D, Y; M, T | Deniz'in 200 TL geliri sonrası kalan 373,75 doğru |
| İşlemleri gör, Kartlar | Me; M | Üye süzgeciyle açılıyor; Kartlar'da ilk kart geliyor |
| Hedef ekle | D; T | Geçersiz tutar iletisi anlaşılır; çift tık E-04 |
| Para aktar, Birikim ekle | D; T | Form dolu geliyor; çift tık E-04 |
| Paylaşım anahtarı | D; T | Hemen kaydediyor ve bildiriyor |
| PIN değiştirme | D; T | Yanlış PIN ve kısa PIN iletileri anlaşılır |

### İşlemler
| Öğe | Kim, nerede | Sonuç |
|---|---|---|
| Arama | E, D; M, T | "dogalgaz", "İNTERNET", "850", "₺850" buluyor. "zzz" için "Bu filtreye uyan kayıt yok." |
| Dönem: seçili ay, bütün aylar, aralık | E; M | Çalışıyor; ters aralık E-18/6 |
| Hesap, üye, kategori, tür | E, Me; M | Çalışıyor; sayfa değişince filtre korunuyor ve "Filtreyi temizle" görünüyor |
| Tutara göre | E; M | Çalışıyor; geçersiz değer E-18/6 |
| Filtreler (telefon), Filtreyi temizle | D; T | Çalışıyor |
| Daha fazla göster | Me; M | 200 → 400 satır |
| Düzenle | E, Y; M, T | Tür, bölme, taksit ve iade kayıtlarında denendi |
| Sil | E, D; M, T | Onay soruyor; taksitte "3 taksiti birlikte silinsin mi?". Çift tıkta ikinci onay çıkıyor, zarar yok. Kapalı yıl E-10 |
| Tekrar tablosu: Düzenle | E; M | Bitişi başlangıçtan önce olunca anlaşılır ileti |
| Tekrar tablosu: Kaydet, Atla | D; T | Ekran dışında, E-12 |

### Yeni işlem / düzenle penceresi
| Öğe | Kim, nerede | Sonuç |
|---|---|---|
| Gider, gelir, transfer, iade türleri | E, D, Y; M, T | Alanlar ve yardım metni türe göre doğru değişiyor |
| Tutar | E; M | "1.234", "1.5", "1.234,56" doğru okunuyor. 0, "0,001", "1,234.56" reddediliyor. "150 TL", "abc", "-5" tarayıcının kendi genel iletisiyle duruyor. Üst sınırda sunucu iletisi |
| Kaydet çift tık, Enter iki kez | E; M | Tek kayıt |
| Esc, dışına tıklama, Vazgeç | E; M | Dışına tıklama kapatmıyor; Esc uyarısız siliyor (E-07) |
| Kategorilere böl, Parça ekle/kaldır, kalan yazısı | E; M, T | Eksik kategori ve eşit olmayan toplam engelleniyor; aile kutusu G-05 (parça ekle ve kaldır düğmeleri yalnız koddan) |
| Taksit | E, Y; M, T | Ayın 31'i doğru kayıyor (31 Eki, 30 Kas, 31 Ara), kuruş ilk taksitte, bütün olarak düzenleniyor |
| İade gir | E, Y; M, T | Kalan tutar geliyor, fazlası engelleniyor; iadesi olan harcama düşürülemiyor; eski harcama P-05 |
| Transfer | E, Y; M, T | Aynı hesaba transfer anlaşılır iletiyle duruyor |
| Tekrarla | D; T | Kural oluşuyor; ileti E-12 |
| Aile harcaması kutusu | E, D; M, T | Kasa hesabında kilitli ve işaretli |
| Hesap listesi (sınırlı üye) | D; T | Gelir ve transfer yalnız kendi hesabından; hedefte ailenin bütün hesap adları görünüyor (bakiyesiz). (bkz. G-03) |

### Kartlar
| Öğe | Kim, nerede | Sonuç |
|---|---|---|
| Kart seçici, özet kutular | E, Me; M | Çalışıyor; fazla ödeme limiti aşırtmıyor |
| İşlemleri gör | E; M | Bütün aylar ve kart süzgeciyle açılıyor |
| Kartı düzenle | E, Me; M | Yalnız kendi kartında görünüyor. 45. gün ve "abc" limit engelleniyor |
| Ödemeyi gir | E; M | Kısmi ve tam ödeme doğru, "Ödendi"ye dönüyor |
| Dönem sütunları | E; M | Dağılım o döneme geçiyor |
| Süren taksitler bağlantısı | E; M | Taksit düzenlemeyi açıyor |
| Kartsız durum | D; T | "Henüz kredi kartı yok. Kart ekle" görünüyor (düğmeye basılmadı) |

### Aile Kasası
| Öğe | Kim, nerede | Sonuç |
|---|---|---|
| Özet kutular, son 6 ay, kasadan nereye gitti | E, Y; M, T | Kalemlerin toplamı "çıkan"a eşit (59.230,75) |
| Katkı ekle | E, Y; M, T | Eksik tutarı öneriyor (3.000); gelecek ayda ayın 1'i |
| Beklenen tutarları ayarla | Me; M | Aile ve Hesaplar'a gidiyor (doğrudan ilgili alana değil) |
| Kalanı dağıt | E; M, T | Çift tıkta tek kayıt, geçersiz tutar ve kapalı yıl engelli; gelecek ay P-12, telefonda ileti E-01 |
| Kasa hesabı düzenle | Me; M | Pencere açılıyor, Vazgeç çalışıyor |
| Birikim kutusu "Hesap ekle" | Y; T | Görünüyor (düğmeye basılmadı) |

## Kurulum, planlama ve tanım sayfaları

D: masaüstü 1366×900, T: telefon 390×844. Y: Yönetici, Ü: Üye, S: Sınırlı üye. Telefonda bütün sayfalar açılıp bakıldı; düğmelerin çoğu masaüstünde kullanıldı.

### İlk açılış, giriş, katılma
| Öğe | Denenen | Sonuç |
|---|---|---|
| Yönetici adı, şifre, tekrar, Oluştur | boş ad, 3 karakter, farklı tekrar, çift tık (D) | İletiler doğru; çift tık tek yönetici |
| Üye düğmeleri | PIN'li, PIN'siz, yönetici | Doğru |
| PIN belirle, tekrar, Kaydet ve gir, Geri | "12", farklı, doğru (D) | Doğru |
| Şifre, Giriş yap | yanlış ve doğru (D, T) | "Şifre yanlış" |
| Yeni kullanıcı oluştur, ad, PIN, tekrar, İstek gönder, Giriş ekranına dön | "CAN", "İpek ışıl" (var olan), çift tık | Aynı ad Türkçe harfle de reddediliyor; tek istek |
| "N katılma isteği" düğmesi, rol seçimi, Onayla, Reddet | onay (çift tık), ret | Doğru; tarih V-14; ret soru sormuyor |
| Değiştir | Y, Ü, S | Girişe dönüyor; E-16 |

### Kurulum sihirbazı ve Aile ayarları
| Öğe | Denenen | Sonuç |
|---|---|---|
| İleri, Geri, Sonra, X, Esc, Kurulumu tamamla | her adımda (D) | E-14 |
| Aile adı, Sizin adınız | boş, `&<b>` | Zorunlu; HTML düz metin görünüyor |
| Üye satırı, gelir, Üye ekle | "kırk bin", 60.000 | Doğru ileti; P-02 |
| Hesap satırı: ad, tür, sahip, bakiye, ödeme günü, sil, Hesap ekle | gün 45, aynı ad, kart borcu | Doğru; ilk kaydedilenler listeye geçiyor; E-06 |
| Kurulumu bitir | çift tık | Tek kez |

### Hedefler
| Öğe | Denenen | Sonuç |
|---|---|---|
| Hedef ekle (ad, kimin, tutar, tarih, kaynak) | 0 tutar, geçmiş tarih, hesaba bağlı, çift tık; Y, Ü | E-04; geçmiş tarih "Süresi geçti" |
| Birikim ekle (ayır / geri al, tutar, tarih, not) | fazlasını geri alma, çift tık | Fazlası reddediliyor; E-04 |
| Para aktar | aile hedefi | İşlem penceresi doğru dolu geliyor |
| Geçmiş, kayıt sil | onaylı | P-17 |
| Düzenle, Sil/Pasifleştir, Pasif hedefler | | Doğru |
| Aile Kasası'na git | | Doğru |

### Yatırımlar
| Öğe | Denenen | Sonuç |
|---|---|---|
| Varlık ekle (bütün alanlar) | sembolden kod önerisi, tür/kaynak değişimi, ilk alım, 6 ondalık; Y, Ü, S | Y-08, Y-01 |
| Fiyatı dene | dış ağ kapalı | "TEFAS kaynağına ulaşılamadı" |
| Alım / satım gir: alım, satış, masraf | fazla satış, ileri tarih, noktalı adet, çift tık | Fazla satış reddediliyor; Y-02, E-04, Y-03 |
| Fiyat / kur gir | fiyat, EUR; Ü | Doğru; Ü'de kur seçeneği kapalı |
| Her gün kendiliğinden al, Şimdi al | Y, Ü | Y-16; ağ yokken açık ileti |
| Düzenle, Pasifleştir, işlem Sil, Tümünü göster | | Doğru, onay soruyor |

### Yıllık Plan
| Öğe | Denenen | Sonuç |
|---|---|---|
| Yıl seçimi | 2024-2030 | Devreden tutar ve önceki yıl oranı doğru |
| Kategori ekle/düzenle, oran | %105, %130, "abc", "%9,5" | %100 üstü reddediliyor; altı "%10,5 dağıtılmamış"; E-01, P-03 |
| Yılı kapat / yeniden aç | 30 Ara, 31 Ara, 2 Oca; vazgeç, çift tık | 30'unda düğme yok ve sunucu 400; 31'inde kapanıyor; sıra kuralı işliyor |
| Kapalı yılda oran ve işlem | | Kilitli, nedeni yazıyor |

### Raporlar
| Öğe | Denenen | Sonuç |
|---|---|---|
| Yıl, Aylık tablo | dolu, boş, kapalı yıl | E-09 |
| CSV indir | 2026 | Türkçe ondalık, noktalı virgül; toplam ekranla aynı |

### Senaryolar
| Öğe | Denenen | Sonuç |
|---|---|---|
| Senaryo seçimi, Yeni senaryo, Ayarlar, Sil | aynı ad (İ/ı), tek üye, ek gelir, çift tık | Doğru; tek üye seçilince düşüş %100 oluyor |
| Karar, Kesinti %, Kararları kaydet, Geri al | 0, 33,4; kaydedilmemişken değiştirme | 1-99 dışı reddediliyor; soru soruyor. Geri al kayıtlı kararlara dönüyor |
| Devreye al / çıkar | iki senaryo | Tek senaryo devrede kalıyor; Genel Bakış kutusu değişiyor (madde 3) |
| Ü rolü | | Kararlar kapalı, düğmeler gizli |

### Aile ve Hesaplar
| Öğe | Denenen | Sonuç |
|---|---|---|
| Üye ekle/düzenle (ad, gelir, ay, katkı, rol, şifre, etkin) | aynı ad, 40 harf, ₺999 milyar, gelecek ay zam, kaydı kaldırma | Doğru; E-01, E-15 |
| Yönetici rolü verme/alma | şifresiz, tek yönetici | Şifre zorunlu; son yönetici korunuyor |
| PIN'i sıfırla, Pasifleştir, yeniden etkin | Deniz | Doğru, onay soruyor |
| Hesap ekle/düzenle (bütün alanlar) | kart, kesim 32, limit "elli bin", izleme aç/kapa | P-13, P-16 |
| Rol ekle, düzenle, sil | "üye" | E-15 |
| Şimdi yedek al, İndir, Geri yükle, Dosyadan geri yükle, Dışa aktar | JSON, yedek, bozuk dosya, .txt, vazgeç (D, T) | İçerik özeti ve onay var; önce yedek alınıyor; herkes çıkarılıyor ve yeniden girilebiliyor |

### Bu sayfalar için küçük öneriler

- Kurulumun 2. adımında "ikinci yönetici" seçilebilsin; 4. adımda oranlar değiştirilebilsin; 1. adım ad sormasın.
- Kartta kesim günü de sihirbazda sorulsun; Kartlar sayfası ona dayanıyor.
- Düzenleme pencereleri (üye, hesap, hedef) dolu alanlarla Vazgeç/Esc'de sormadan kapanıyor.
- "Reddet" onay istesin; yeni istek açık sayfaya kendiliğinden düşmüyor, yenilemek gerekiyor.
- Üye düzenlemede gelir alanı boşaltılırsa bu aydan 0 olur; "boş = 0" yazılmalı.
- Hazır oranlar tam %100: yeni kategoriye oran vermek için önce başka satırı azaltmak gerekiyor. Pencerede "dağıtılabilir: %0" görünse iyi olur.
- "Bütçe davranışı" sözcükleri (tasarruf rezervi, yatırım tahsisi) ağır; ilk kullanımda açıklama okumadan anlaşılmıyor.

## Yetkiler ve paylaşım

On kullanıcılı bir kurulumda (her rol; paylaşan, paylaşmayan ve PIN'siz üyeler) okuma ve yazma istekleri tek tek denendi.

| Ne | Yönetici | Tam yetkili | Üye | Sınırlı üye |
|---|---|---|---|---|
| Aile bütçesi, kasa, aile yatırımları | görür | görür | görür | görmez |
| Paylaşmayan üyenin harcama satırları, bakiyesi, kartı, hedefi | görür | yalnız ay ve kategori toplamı | yalnız ay ve kategori toplamı | görmez |
| Paylaşmayan üyenin hesap **adı ve türü** | görür | **görür (G-03)** | **görür (G-03)** | **görür (G-03)** |
| Kendi adına harcama, kendi hedefi | yapar | yapar | yapar | yapar |
| Girişi olan başka üyenin kartı ve kişisel hesabı | değiştiremez | değiştiremez | değiştiremez | değiştiremez |
| Ortak hesap ve kasadan aktarma | yapar | yapar | yapamaz | yapamaz |
| Aile kasası tanımlama | yapar | yapar | **açabiliyor (G-04)** | **açabiliyor (G-04)** |
| Kategori, oran, senaryo, yıl kapatma, kur | yapar | yapar | yapamaz | yapamaz |
| Rol, PIN sıfırlama, yedek, dışa aktarma, geri yükleme | yapar | yapamaz | yapamaz | yapamaz |
