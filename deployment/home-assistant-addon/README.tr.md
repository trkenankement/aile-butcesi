# Home Assistant'a kurulum

[English](README.md) | [Türkçe](README.tr.md)

Home Assistant OS üzerinde uygulama bir "app" (eski adıyla add-on) olarak çalışır. 64 bit ARM (`aarch64`) ve x86-64
(`amd64`) desteklenir. İki yoldan **yalnız birini** kullanın: ikisi ayrı eklenti sayılır ve kayıtları ayrıdır.

## Depo adresiyle (önerilen; güncellemeler Home Assistant'tan gelir)

1. **Ayarlar → Apps (Eklentiler) → App store** sayfasında sağ üst menüden **Repositories** deyin.
2. Şu adresi ekleyin:

   ```
   https://github.com/trkenankement/aile-butcesi
   ```

3. Listede **Aile Bütçesi**'ni açın, **Install** deyin (ilk kurulumda imaj cihazınızda derlenir, birkaç dakika
   sürebilir), sonra **Start**. "Show in sidebar" açıksa yan menüde "Aile Bütçesi" çıkar.

Home Assistant eklentiyi depo adresinden tanır. Başka bir adresten (örneğin kendi kopyanızdan) kurarsanız ayrı, boş
bir eklenti sayılır; geçerken **Dışa aktar (JSON)** ve **Dosyadan geri yükle** ile taşıyın.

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

İlk açılış, veri taşıma ve güvenlik bilgileri eklentinin **Documentation** sekmesindedir ([DOCS.tr.md](../../DOCS.tr.md)).
