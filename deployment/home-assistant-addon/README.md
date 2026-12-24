# Home Assistant'a kurulum

Home Assistant OS (Raspberry Pi 5 dahil) üzerinde uygulama bir "app" (eski adıyla add-on) olarak çalışır. İki yoldan
**yalnız birini** kullanın: ikisi ayrı eklenti sayılır ve kayıtları ayrıdır.

## Depo adresiyle (güncellemeler Home Assistant'tan gelir)

Depo özel olduğu sürece Home Assistant'a yalnız bu depoyu okuyabilen bir anahtar gerekir. Depo herkese açıksa 1. adımı
atlayın ve adrese anahtar yazmayın.

1. GitHub'da **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
   "Only select repositories" ile yalnız `aile-butcesi` deposunu seçin, **Repository permissions → Contents: Read-only**
   verin, anahtarı kopyalayın.
2. Home Assistant'ta **Ayarlar → Apps (Eklentiler) → App store** sayfasında sağ üst menüden **Repositories** deyin ve
   şu adresi ekleyin (`ANAHTAR` yerine kopyaladığınızı yazın):

   ```
   https://x-access-token:ANAHTAR@github.com/trkenankement/aile-butcesi
   ```

3. Listede **Aile Bütçesi**'ni açın, **Install** deyin (Pi'de ilk derleme birkaç dakika sürebilir), sonra **Start**.
   "Show in sidebar" açıksa yan menüde "Aile Bütçesi" çıkar.

Anahtar Home Assistant'ın depo listesinde ve Supervisor günlüğünde okunabilir; bu yüzden başka yetki vermeyin. Süresi
dolarsa güncellemeler durur, kurulu uygulama çalışmaya devam eder.

Home Assistant eklentiyi depo adresinden tanır: adres değişirse (yeni anahtar ya da anahtarlıdan anahtarsıza geçiş)
yeni adres ayrı, boş bir eklenti sayılır. Geçerken eskisinde **Dışa aktar (JSON)** deyin, yenisinde **Dosyadan geri
yükle** ile alın, sonra eskisini kaldırın. Bunun için anahtarın süresini baştan uzun tutun.

## Dosya kopyalayarak

1. Depoyu indirdiğiniz bilgisayarda zip'i hazırlayın:

   ```
   python deployment/home-assistant-addon/paketle.py
   ```

2. Home Assistant'ta **Samba share** eklentisini kurup başlatın. Bilgisayarınızda ağ paylaşımlarında
   `local_apps` (eski sürümlerde `addons`) klasörü görünür.
3. Zip'i açın; içindeki `aile_butcesi` klasörünü `local_apps` içine kopyalayın.
4. **Ayarlar → Apps → App store** sayfasında sağ üst menüden **Check for updates** deyin. "Local apps" altında
   **Aile Bütçesi** görünür; **Install**, sonra **Start**.

Güncellerken yeni klasörü eskisinin üstüne kopyalayın, eklenti sayfasında **Update** ya da **Rebuild** deyin.
Kayıtlar `/data` içinde kaldığı için silinmez.

İlk açılış, veri taşıma ve güvenlik bilgileri eklentinin **Documentation** sekmesindedir ([DOCS.md](../../DOCS.md)).
