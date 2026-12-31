# Hesap para birimleri: geçiş sözleşmesi (taslak)

Bu belge geniş kapsamlı gelecek çalışmanın taslağıdır. Etkinleştirilen dar kapsam
[ilk güvenli kapsam belgesinde](hesap-para-birimleri-kapsam-aday.md) açıklanmıştır. Aynı para birimiyle çalışan güncel kayıt, API, ekran ve veritabanı davranışı değişmez. Bu taslak `account_currency.py` içindeki kesin hesap ve doğrulama çekirdeğini, çalışır göç adayını ve sentetik yükseltme regresyonlarını sağlar. Tarihsel aday SQL bu belgeyle birlikte tutulur; uygulama göçü ayrı dosyadadır. Aşağıdaki geçişin tamamı bitmeden hesaplarda farklı para birimi seçimi açılmamalıdır.

## Verinin anlamı ve geçiş

- Ailenin raporlama para birimi TRY/USD/EUR/GBP olabilir. Hesap birimleri, başlangıçta geçerli aile para birimidir. Mevcut veri dosyasındaki her hesap yeni `currency` alanına bu değer ile taşınır. Açılış bakiyesi, kredi limiti, işlemler, eski yıllar ve diğer sayısal alanlar yeniden hesaplanmaz.
- Yeni hesapların birimi açıkça belirtilir. Hareket, bağlı varlık/hedef veya açılış bakiyesi olan hesabın birimi değiştirilmez: yeni bir hesap ve açık transfer gerekir. Eski hesaplar arası virman aynı şekilde çalışır.
- Her tutar, ait olduğu birimin küçük biriminde (100 = 1) tam sayıdır. `rate_micro` bir kaynak birimindeki hedef birimini milyon ile ölçekler. Para birimi, tutar ve yön birbirinden ayrı alanlardır. İşlem günü ve kur günü ISO tarihidir; kur günü işlem gününden ileri olamaz. Kur 1 varsayımı yalnız aynı birim için geçerlidir.
- Eski API ve raporların `transactions.amount_minor` alanı aile raporlama tutarı olarak korunur. Yeni yerel kaynak tutarı, yerel hedef tutarı ve her bacağın işlem anındaki raporlama kuru/tarihi ayrı sütunlarda saklanır; farklı birimlerde hedef raporlama tutarı da ayrı tutulur. Göçte eski kaynak/hedef yerel tutarlar ve rapor tutarı mevcut tutardan aynen kopyalanır; eski kur 1 ve tarih işlem günüdür. Transfer dışındaki hedef alanları boştur.
- Raporlama birimi, eski veri yeniden etiketlenmesin diye parasal kayıt bulunan ailede kilitlenir. İlk kurulumda ve parasal veri yokken seçim serbesttir. Gerçek yeniden bazlama ayrı bir açık tasarım ve veri taşıma işlemidir.
- Yeni transfer, kaynak ve hedef tutarını, para birimlerini, işlem tarihini, açık transfer kurunu ve kur tarihini, ayrıca raporlama birimine çevrilen iki bacağı birlikte kaydeder. Tek veritabanı işlemi kullanılır. Kayıtta iki bacak ayrı ayrı eklenmez; tek transfer kimliği, silme/güncelleme/geri alma işleminde bütün bacaklar birlikte değişir.
- Kur ve hedef uyuşması tam sayı ile denetlenir. Yarımlar sıfırdan uzağa yuvarlanır. Sıfıra yuvarlanan hedef tutarı ve üst sınırı aşan tutar reddedilir. Yeni transfer iki hesabın bilinen açılış tarihinden önce yazılmaz. Banka komisyonu gizlice tutardan kesilmez, ayrı gider kaydıyla belirtilir.
- Yerel bakiyeler `source_native_minor` (eksi) ve `target_native_minor` (artı) üzerinden yürür. Gider/gelir iadesi de aynı yerel birimdedir. Rapor karşılıkları iki bacağın değerinden meydana gelir: hiçbir virman bütçede gelir veya gider değildir; tahsilat/katkı gibi sınıflamalarda ilgili bacağın rapor karşılığı kullanılır. Kur farkı ve yuvarlama farkı açık gösterilir.
- İşlem anı değerleri sonraki kur değişiklikleriyle değiştirilmez. Varlık değerlemesinde ilgili tarihte mevcut rapor kuru kullanılır; bulunmuyorsa bu tutar belirsiz olarak gösterilir, 0 veya 1 kabul edilmez. Aynı birim için 1 kullanılır.
- Doğrudan SQL, eski istemci, yinelenen kural, taksit, bölünmüş harcama, iade, hedef katkısı, kart ödemesi, satış aktarımı, kapanış ve geri yükleme aynı sözleşme ile doğrulanmadan yabancı para hesabı yazılamaz. Özel kurlar sabit tutularak gelecek tekrarlar üretilmez; vade geldiğinde açık kur girilir veya tekrar reddedilir.

## Birleştirmeden önce zorunlu uygulama ve doğrulama

| Alan | Gerekli çalışma ve regresyon |
| --- | --- |
| Şema / yükseltme | Son numaralı göçü seçip ek alanları oluştur; mevcut USD/EUR/GBP ve TRY aileleri, boş ve dolu dosyalar, eski yedekler. Eski tüm tutarlar ve raporlar birebir. |
| İşlem yazma | `ledger.py` doğrulaması ve `writes.py` içindeki tüm sentetik transfer üreticileri; iki bacak tek işlem, eski aynı birim sözleşmesi, yetki/versiyon/doğrulama, tutar ve kur uyuşması, tarih/sınırlar. |
| Hesap, kart ve yatırım | `balances.py`, `records.py`, `investments.py`, `networth.py`: yerel bakiye, ekstre, limit, açılış düzeltmeleri ve yatırım nakdi; rapor değerlemesinde güncel ve geçmiş kur ekranları. |
| Bütçe, kasa, hedef | `plan.py`, kasa/birikim/hedef hesapları ve kapanmış yıllar: gelir/gider ve transferi ayır, katkı/çekilme doğru taraf; hesapların yerel para birimleri toplanmaz. |
| Uygulama arayüzü | Hesap formu ve liste, her hesap bakiyesi/limiti kendi biriminde, transfer formu iki tutar ve tarihli kur, raporlar açık aile biriminde; görünür geçmiş ve düzenleme. Kart ödeme, hedef ve yatırım formları dahil. |
| Dışa aktarma / geri yükleme | JSON, CSV, yapılandırılmış rapor, geri alma ve şifreli yedek; tüm yeni alanların sürümler arası kayıpsız dönüşü; kapalı yıl ve gizlilik koruması. |
| Yayın kapısı | İzole sentetik veride gerçek UI, API, eski veri yükseltme ve tüm finansal regresyonlar, farklı raporlama birimlerinde kontrol; gösterilen toplamlar küçük birim düzeyinde bağımsız hesaplarla karşılaştırılır. |

Bağımsız iş paketleri: (1) göç + işlem API + yedek/geri alma, (2) bakiye/ekstre/yatırım geçmişi ve rapor toplamları, (3) formlar/çeviriler/sentetik uçtan uca testler. Ortak alan sözleşmesi kilitlenmeli; iş paketleri tamamlanıp tek adayda test edilene kadar farklı para birimi ayarı etkinleştirilmemelidir.
