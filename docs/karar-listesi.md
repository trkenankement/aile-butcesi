# Karar listesi

> Bu belge projenin başındaki plandır ve güncellenmiyor. Aşağıdaki açık sorular ve yapılacaklar o güne aittir; güncel durum [yol haritasında](yol-haritasi.md) ve [değişiklik geçmişindedir](../CHANGELOG.md).

## Netleşenler

- [x] İlk geliştirme ve deneme masaüstündeki klasörde, yerel bilgisayarda yapılacak.
- [x] Home Assistant dağıtımı sonraki aşama; şu an HA OS üzerinde kurulum yapılmayacak.
- [x] Kod özel (private) GitHub deposunda geliştirilir; herkese açık yayın ayrıca kararlaştırılır. Gerçek finans verisi depoya girmez.
- [x] Banka bağlantısı yok; tüm hareketler elle girilecek.
- [x] Yıllık oranlar aile gelirine uygulanacak; hedefler aylara eşit bölünecek.
- [x] Ek gelir de aynı yüzdelerle ilgili ayın bütçesini artıracak.
- [x] Sonraki yıla hiçbir bütçe tutarı geçmeyecek (Özel Hedefler dahil). Yıl kapatılırken harcanmayan ve yatırıma ayrılmamış para sorulacak ve kapanan yılın yatırımına aktarılacak. Taksitler sürer.
- [x] Sınırlı üye gelir, maaş, oran ve aile kategorilerini görmeyecek; yalnız kendi sınırını tutar olarak görecek. Yönetici isterse üyeye sabit sınır yazacak.
- [x] Burs giderdir; acil durum tasarruf rezervidir; özel hedefler kişinin kendisi için yaptığı giderdir.
- [x] Bütün kategoriler toplam gelirin tamamını dağıtır; her kategorinin bütçesi etkin üyelere eşit bölünür. Aile kategorileri ortak kalır, kişisel kategorilerde pay üyenin harcama sınırıdır.
- [x] Aile / kişisel ayrımını kategori belirler; işlemde ayrı kutu yoktur.
- [x] Hazır kategoriler başlangıç olarak gelir; kullanıcı değiştirir, siler, ekler.
- [x] Plana eklenmeyen yılda kayıt engellenmez; önceki yılın oranları geçici kullanılır.
- [x] Kişisel yatırımı yalnız sahibi ve yönetici görür.
- [x] Veriler ve yedekler şifreli olacak (Bitwarden/Vaultwarden düzeni: rastgele veri anahtarı, yönetici şifresi ve kurtarma anahtarıyla sarılır). Henüz yapılmadı.
- [x] Kategori tipi/ davranışı kişiye göre değişebilir.
- [x] Kart ödeme günü tutulabilir, kart bakiyesi zorunlu değildir.
- [x] Tasarruf, transfer, yatırım alımı ve günlük gider birbirinden ayrılacak.
- [x] Aile içi görünürlük ayarlanabilir.

## Prototipten önce karara bağlanacaklar

1. **Gelir tabanı:** Oranlar hesaba geçen net gelire uygulansın mı? Öneri: evet.
2. **Yıl sonu aktarımı:** Kalan yalnız yatırım bütçesine mi tahsis edilsin, yoksa gerçek hesaba transfer de oluşturulsun mu? Öneri: otomatik tahsis, gerçek hareket elle.
3. **Kasa modu:** Sanal aile bütçe havuzu mu, fiziksel ortak hesap mı, yoksa ikisi de mi? Öneri: sanal havuz varsayılan, gerçek ortak hesap isteğe bağlı.
4. **Gizlilik:** Gizli gelir tamamen saklı mı, yoksa detay saklanıp bütçe havuzundaki toplam görünür mü?
5. **Para birimi:** İlk sürüm yalnız TRY mi; yabancı varlıklarda alış ve güncel fiyat farklı para birimi olabilir mi?
6. **Kart:** Ödeme günü dışında ödeme hatırlatması yeterli mi? Kart borcu/limit takibi kapsam dışı mı?
7. **Manuel fiyat güncelliği:** Eski fiyat için kaç gün sonra uyarı gösterilsin?
8. **Oran toplamı:** Yüzdeler %100'ü aşamasın; %100'den azsa fark “dağıtılmamış” olarak kalsın mı? Öneri: farkı görünür göstermek.

## Yapılacaklar

### Piyasa verisi kararı

- [ ] ABD, Avrupa, XIST/BIST, kripto ve USD/EUR→TRY kuru için gerçek portföy sembollerinin kapsamını sağlayıcı kataloglarından doğrula.
- [ ] EOD/gecikmeli/canlı fiyat, yenileme sıklığı, kota, ücret ve kişisel görüntüleme lisansını karşılaştırıp sağlayıcıyı seç.
- [ ] Sağlayıcı API anahtarlarının yalnız sunucuda tutulmasını; kotasyon ve kur zamanı ile eski fiyat göstergesini tasarla.
- [ ] Kripto için borsa çifti fiyatı mı, piyasa toplayıcısı referans fiyatı mı kullanılacağını kararlaştır.

### A — Ürün ve kurallar

- [ ] Açık kararları varsayılanlarıyla onayla.
- [ ] Her işlem tipinin bütçe, nakit akışı ve net varlık etkisini kesinleştir.
- [ ] Kategori tipleri, sahibi ve görünürlük kurallarını kesinleştir.

### B — Prototip

- [ ] Genel Bakış, Üyeler, Gelirler, İşlem Ekle, Kategori/Bütçe, Senaryo ve Yatırım ekranlarını sentetik verilerle çiz.
- [ ] Mobil ve masaüstü akışlarını dene.
- [ ] Sanal kasa ile gerçek hesapların karışmadığını doğrula.

### C — Hesaplama ve veri

- [ ] Üye/gelir/hesap/kart/kategori/plan/işlem/portföy modelini uygula.
- [ ] Gelir oranı, yuvarlama, ek gelir, transfer, kredi kartı, rezerv ve yıl sonu testlerini yaz.
- [ ] Plan ve kategori değişikliklerinde geçmiş kayıtları koru.

### D — Yerel bilgisayarda deneme

- [ ] Yerel geliştirme sunucusunu bilgisayarda başlat.
- [ ] Sentetik verilerle masaüstü ve telefon ekranı akışlarını dene.
- [ ] Yerel SQLite verisinin uygulama yeniden başlatıldığında korunduğunu doğrula.
- [ ] Dışa aktarma, içe aktarma ve yerel yedek/geri yüklemeyi dene.
- [ ] Hesaplama testlerini ve senaryoları doğrula.

### E — Sonraki aşama: HA dağıtımı

- [ ] Yerel prototip ve kullanıcı akışları onaylandıktan sonra HA paketleme kararını ver.
- [ ] HA OS için ARM64 container/add-on hazırla.
- [ ] Kalıcı `/data`, Ingress, yetkiler ve HA yedeklerini sınayıp doğrula.
- [ ] HA dağıtımı için kullanıcı onayı al; onay olmadan kurma/yayınlama.

### F — Yayın kararı

- [ ] Aylık/yıllık raporları beklenen sonuçlarla karşılaştır.
- [ ] Yerel kullanım ve gerekiyorsa HA denemesi tamamlanınca yayınlama seçeneğini ayrıca değerlendir.
- [ ] GitHub'da yayınlama için ayrı kullanıcı onayı al.

## Hedef kod yapısı (henüz oluşturulmayacak)

```text
family-budget/
├── docs/
├── app/
│   ├── src/domain/
│   ├── src/server/
│   ├── src/web/
│   ├── migrations/
│   └── tests/
├── local-data/
├── deployment/home-assistant-addon/
└── sample-data/
```

Bu yalnızca gelecekteki kod/dağıtım hedefidir. Şimdiki geliştirme ortamı masaüstü klasörüdür; gerçek finans verileri, dışa aktarımlar ve yedekler kaynak koduna veya Git deposuna eklenmemeli.
