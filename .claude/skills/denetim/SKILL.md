---
name: denetim
description: Aile Bütçesi'nin sunucu kodunu ve para hesaplarını denetler (güvenlik, gizlilik, veri kaybı, tutar tutarlılığı). Yayından önce, para hesabı ya da yetki kodu değişince ve "kontrol et", "gözden geçir", "açık var mı" istendiğinde kullanın.
---

# Kod ve hesap denetimi

Sıra önemlidir: önce okuyun, sonra zorlayın, en son düzeltin. Kanıtlanmamış şüpheyi hata diye yazmayın;
her bulgu için onu gösteren bir istek ya da test çıkarın.

## Bozulmaması gerekenler

| Konu | Kural |
|---|---|
| Tutar | Her yerde kuruş, tam sayı. Kayan noktalı sayıyla toplama yapılmaz |
| Bölme | Taksit ve bölünmüş harcamanın parçaları toplamı ilk tutara kuruşu kuruşuna eşittir |
| İade | Eksi giderdir; bağlı iadelerin toplamı harcamayı aşmaz |
| Kart | Harcama bir kez, yapıldığı gün sayılır; kart borcunu ödemek yeni harcama değildir |
| Yıl | Hiçbir tutar sonraki yıla geçmez; kapalı yılda hiçbir kayıt değişmez |
| Bütçe | Sunucudaki `plan.monthly_bases` ile tarayıcıdaki `budgetBase` aynı sonucu verir |
| Gizlilik | Sınırlı üye gelir, maaş, yüzde ve aile kategorilerini görmez. Süzme sunucuda yapılır, ekranda gizlemek yetmez |
| Yetki | Her yazma `writes.apply_write` içinden geçer ve `access.check_write` ile denetlenir |
| Günlük | Tutar, açıklama, şifre ve PIN günlüğe yazılmaz |
| Yedek | Geri yüklemeden önce güvenlik yedeği alınır; yarım dosya yedek adını almaz |
| Bağımlılık | Uygulama Python'un kendi kitaplığıyla çalışır; yalnız şifreleme ek kitaplık ister |

## Adımlar

1. **Oku.** Değişen her dosyayı baştan sona okuyun. Her girdi için sorun: boş, sıfır, eksi, çok büyük, yanlış türde,
   başkasına ait, kapalı yılda, pasif kayıtta ne olur? Aynı anda iki kişi yaparsa ne olur? Yanıt yolda kaybolursa ne olur?
2. **Varsayılanlara bak.** Ayar verilmeden çalışınca açık kalan bir kapı, bilinen bir şifre, sessizce yutulan bir hata var mı?
3. **Benzerini ara.** Bir hata bulunca aynı kalıbı bütün kodda arayın.
4. **Testler.** Hepsi geçmelidir; test atlanmaz, gevşetilmez.

   ```bash
   python -m unittest discover -s app/tests
   ```
   ```bash
   node --test app/tests/web.test.mjs
   ```

5. **Rastgele işlemlerle zorla.** `app/tests/test_rules.py` yüzlerce karışık işlemden sonra bütün toplamları baştan hesaplayıp
   karşılaştırır. Para hesabı değiştiyse `SEEDS` aralığını geçici olarak büyütüp çalıştırın; yeni kural eklendiyse denetimini oraya yazın.
6. **Testi sına.** `hata_koy.py` kodun kopyasına bilerek hata koyar. Yakalanmayan hata, testin o kuralı korumadığını gösterir.

   ```bash
   python .claude/skills/denetim/hata_koy.py
   ```

7. **Düzelt ve yaz.** Her düzeltmenin bir testi olur. `CHANGELOG.md`, `docs/is-listesi.md` ve sürüm numaraları birlikte güncellenir.

## Kaynaklar

Yöntem şu herkese açık denetim skill'lerinden uyarlandı; metinleri kopyalanmadı:

- Trail of Bits, [skills](https://github.com/trailofbits/skills): property-based-testing (5), mutation-testing (6), sharp-edges ve insecure-defaults (1, 2), variant-analysis (3), fp-check (kanıtsız bulgu yazmama)
- OWASP, [Secure Agent Playbook](https://owasp.org/secure-agent-playbook/): yetki, girdi ve günlük başlıkları

Dışarıdan skill kurmadan önce içindeki metni ve betikleri okuyun: skill, bilgisayarda komut çalıştırabilen bir yönergedir.
