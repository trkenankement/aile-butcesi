# Home Assistant'a kurulum

Home Assistant OS (Raspberry Pi 5 dahil) üzerinde uygulama bir "app" (eski adıyla add-on) olarak çalışır.

1. Paketi hazırlayın (ya da size verilen zip'i kullanın):

   ```
   python deployment/home-assistant-addon/paketle.py
   ```

2. Home Assistant'ta **Samba share** eklentisini kurup başlatın. Bilgisayarınızda ağ paylaşımlarında
   `local_apps` (eski sürümlerde `addons`) klasörü görünür.
3. Zip'i açın; içindeki `aile_butcesi` klasörünü `local_apps` içine kopyalayın.
4. Home Assistant'ta **Ayarlar → Apps (Eklentiler) → App store** sayfasını açın, sağ üst menüden
   **Check for updates** deyin. "Local apps" altında **Aile Bütçesi** görünür.
5. **Install** deyin (Pi'de ilk derleme birkaç dakika sürebilir), sonra **Start**. "Show in sidebar" açıksa
   yan menüde "Aile Bütçesi" çıkar.

Güncellerken yeni klasörü eskisinin üstüne kopyalayın, eklenti sayfasında **Update** ya da **Rebuild** deyin.
Kayıtlar `/data` içinde kaldığı için silinmez.

İlk açılış, veri taşıma ve güvenlik bilgileri eklentinin **Documentation** sekmesindedir
([DOCS.md](aile_butcesi/DOCS.md)).
