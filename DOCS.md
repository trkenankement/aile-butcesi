# Aile Bütçesi

Ailenin gelir, harcama, birikim ve yatırım kayıtları. Kayıtlar yalnız bu Home Assistant cihazında tutulur.

## İlk açılış

1. Eklentiyi başlatın ve **Web arayüzünü aç** düğmesine (ya da yan menüdeki "Aile Bütçesi"ne) basın.
2. İlk açan kişi adını ve şifresini yazar ve yönetici olur. Bunu kendiniz yapın: yönetici bütün kayıtları görür ve
   kullanıcıları yönetir. Eşinizi de yönetici yapmak isterseniz **Aile ve Hesaplar** sayfasında üyeyi düzenleyip
   "Yönetici" rolünü seçin ve bir şifre belirleyin.
3. Üyeleri ekleyin ya da herkesten giriş ekranındaki "Katılma isteği"ni göndermesini isteyin.
4. Kimin neyi göreceğini **Aile ve Hesaplar** sayfasındaki **Roller** bölümünden ayarlayın. Eklediğiniz üye
   "Üye" rolüyle başlar (her şeyi görür, aile ayarlarını değiştiremez); yalnız kendi kayıtlarını görmesi gereken kişiye
   "Sınırlı üye" rolünü verin.

Dil (Türkçe / English) ve para birimi kurulumun ilk adımından seçilir; sonra **Ayarlar**'dan değiştirilir. Para birimi
tutar içeren ilk kayıttan (maaş, açılış bakiyesi, işlem) sonra değiştirilemez; kurulumda doğru seçin.

## Bilgisayardaki kayıtları taşımak

Bilgisayardaki uygulamada yönetici olarak **Ayarlar** sayfasından **Dışa aktar (JSON)** deyin. Burada yönetici
olarak aynı sayfadan **Dosyadan geri yükle** ile o dosyayı seçin. Buradaki kayıtların yerine dosyadakiler geçer.

Dosyada şifre ve PIN bulunmaz. Yönetici adını burada bilgisayardakiyle aynı yazın; geri yükledikten sonra burada belirlediğiniz
şifreyle girersiniz. Öteki üyelere **Aile ve Hesaplar** sayfasından yeni giriş kodu verin.

## Kayıtlar nerede

- Kayıtlar Home Assistant cihazının diskinde, yalnız bu uygulamaya ayrılmış `/data` klasöründedir
  (`aile-butcesi.sqlite3` dosyası ve `yedekler` klasörü). Bu klasör Samba paylaşımında görünmez.
- **Uygulamayı kaldırırsanız Home Assistant bu klasörü, içindeki yedeklerle birlikte siler.** Kaldırmadan önce
  **Ayarlar** sayfasından **Dışa aktar (JSON)** deyin ya da Home Assistant yedeği alın. Güncellemek ve
  yeniden başlatmak kayıtları silmez.

## Yedek

- `/data` klasörü Home Assistant yedeklerine girer (**Ayarlar → Sistem → Yedekler**). Yedek alınırken uygulama açık
  kalır, açık oturumlar kapanmaz. Yalnız o sırada yeni kayıt eklenemez ve yeni giriş yapılamaz; "Uygulama meşgul"
  uyarısı çıkarsa biraz sonra yeniden deneyin.
- Uygulama ayrıca her gün kendi yedeğini alır; **Ayarlar** sayfasında listelenir.

## Güvenlik

- Uygulamaya yalnız Home Assistant üzerinden ulaşılır; ağda ayrı bir kapı açılmaz.
- Home Assistant'a girebilen herkes giriş ekranını görür; kayıtlar için ayrıca uygulamanın PIN'i ya da şifresi gerekir.
- Yanlış PIN denemeleri sayılır: 5 yanlışta 1 dakika, sonra 5 dakika, 15 dakika ve 1 saat beklenir. Bekleme yanlış deneyen Home Assistant kullanıcısınadır; aynı üye için toplam 20 yanlışta, o üyenin daha önce girmediği her yerden beklenir.
- Kayıt dosyası açılamazsa uygulama yedekleri gösteren bir kurtarma sayfası açar; oradan bir yedeğe dönülür.
- Home Assistant'ı yöneten kişi cihazdaki dosyaları okuyabilir. **Ayarlar > Şifreleme** açılırsa kayıtlar ve yedekler yönetici şifresi ya da kurtarma anahtarı olmadan okunamaz; eklenti her yeniden başladığında bir yöneticinin kilidi açması gerekir. İkisi de kaybolursa kayıtlar geri gelmez.

## Yönetici şifresi unutulursa

1. Eklentinin **Yapılandırma** sekmesinde "Yönetici hesabını sıfırla"yı açın ve eklentiyi yeniden başlatın.
2. Eklentinin **Günlük (Log)** sekmesinde yönetici üyenin adı ve 6 haneli bir kod yazar.
   Giriş ekranında yönetici adına dokunup bu kodu yazsın ve yeni şifresini belirlesin.
3. Ayarı kapatın. Kayıtlar silinmez.

PIN'ini unutan üyenin PIN'ini yönetici uygulamanın içinden sıfırlar.
