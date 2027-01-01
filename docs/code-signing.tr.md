# Kod imzalama politikası

[English](code-signing.md) | [Türkçe](code-signing.tr.md) · [Ana sayfa](../README.tr.md)

Güncel Windows kurulum dosyası imzasızdır. Aile Bütçesi SignPath Foundation programına başvuruyor. Aşağıdaki atıf yalnızca program kapsamında imzalandığı açıkça belirtilen sürümler için geçerlidir; sertifika verildiğini göstermez.

Ücretsiz kod imzalama [SignPath.io](https://about.signpath.io/) tarafından, sertifika [SignPath Foundation](https://signpath.org/) tarafından sağlanır.

## Kapsam ve sorumluluklar

Yalnız `aile-butcesi-<version>-windows-kurulum.exe` kurulum dosyasının imzalanması öngörülür. Üçüncü taraf yazılımların mevcut imzaları korunur. Taşınabilir ZIP, Home Assistant ve Docker paketleri kapsam dışıdır.

| Rol | Sorumlu | Görev |
|---|---|---|
| Geliştirici | [@trkenankement](https://github.com/trkenankement) | Kaynak kod, kurulum ve derleme |
| İnceleyen | [@trkenankement](https://github.com/trkenankement) | Birleştirme öncesi değişiklikleri inceleme |
| İmza onayı | [@trkenankement](https://github.com/trkenankement) | Her imza isteğini onaylama veya reddetme |

GitHub ve SignPath erişimi için çok faktörlü doğrulama gerekir. Dış katkıcıların imzalama yetkisi yoktur.

## Sürüm kontrolleri

1. [GitHub Actions iş akışı](../.github/workflows/surum.yml) ile sürüm etiketinden derle; kaynak sürümü ve bağımlılık özetlerini doğrula.
2. Windows ürün adı ve sürümü, kurulum, güncelleme, kaldırma ve taşınabilir kullanım testlerini doğrula.
3. İmzalama için derleme kaynağını ve kurulum dosyası kapsamını doğrula. Her istekte commit, iş akışı ve test sonuçlarını incele.
4. İmzalı sürümleri yayımlamadan önce Authenticode imzasını ve yayıncısını doğrula. Başarısız istek imzalı olarak belirtilmez.

[Sürümler](https://github.com/trkenankement/aile-butcesi/releases) · [Gizlilik politikası](privacy.tr.md) · [SignPath Foundation koşulları](https://signpath.org/terms)
