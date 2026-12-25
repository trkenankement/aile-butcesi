---
name: arayuz-denetimi
description: Aile Bütçesi'nin ekranlarını denetler (erişilebilirlik, klavye, telefon, formlar, Türkçe yazım). HTML, CSS ya da tarayıcı betiği değişince ve "ekranı kontrol et", "kullanıcı gözüyle bak" istendiğinde kullanın.
---

# Ekran denetimi

Kod okumak yetmez: değişen her ekranı tarayıcıda açın, bir aile üyesi gibi kullanın, ekran görüntüsüne bakın.

## Adımlar

1. **Örnek aileyi açın.** Gerçek kayıtlara dokunmaz; şifreler ekrana yazılır.

   ```bash
   python app/src/server/demo.py --yenile
   ```

2. **Otomatik tarama.** Bütün sayfaları ve pencereleri hem bilgisayar hem telefon genişliğinde açar; erişilebilirlik
   kusurlarını (axe-core), yana taşmayı ve sayfa hatalarını yazar. Sonuç "kusur yok" olmalıdır. `playwright` ve
   `axe-core` depoya eklenmez; depo dışındaki bir klasöre kurup `NODE_PATH` ile gösterin.

   ```bash
   node .claude/skills/arayuz-denetimi/tara.cjs http://127.0.0.1:8766/ Elif aile1234
   ```

3. **Kural listesi.** Değişen dosyaları [web-interface-guidelines.md](web-interface-guidelines.md) ile karşılaştırın.
   Uygulama React kullanmaz; "Hydration", "virtualize", büyük harfli başlık ve `&` maddeleri burada geçerli değildir.
4. **Elle.** Yeni akışı baştan sona yalnız klavyeyle, bir de 390 piksel genişlikte yapın. Yanlış tutar, boş alan, kapalı yıl,
   kopan bağlantı ve çift tıklama deneyin.

## Bu uygulamaya özgü kurallar

- Metin Türkçe, "siz" dilinde, kısa ve terimsizdir. Hata iletisi ne yapılacağını söyler.
- Tutar `1.234,56` ve `1500` olarak yazılabilir; tarih gün/ay/yıl görünür.
- Kullanıcının yazdığı metin sayfaya yalnız `textContent` ile konur; `innerHTML` kullanılmaz.
- Dışarıdan betik, yazı tipi ya da resim yüklenmez.
- Açıklama, not ve ad kutularında `autocomplete="off"` bulunur: aynı tarayıcıyı kullanan başka üyenin yazdıkları öneri olarak çıkmasın.
- Yazılan bilgi hiçbir hatada kaybolmaz; kaydedilmemiş pencere sormadan kapanmaz.
- Betikler tek ortak alanda çalışır; yeni işlev adının başka dosyada kullanılmadığını arayın.

`web-interface-guidelines.md`, Vercel Labs'ın [web-interface-guidelines](https://github.com/vercel-labs/web-interface-guidelines) deposundan alınmıştır (MIT, bkz. `LICENSE-vercel.txt`).
