# Aile Bütçesi — masaüstü çalışma taslağı

Bu proje şu anda masaüstündeki bu klasörde geliştirilecek ve yerel bilgisayarda denenecek. Home Assistant'a henüz kurulmayacak. İhtiyaçlar ve uygulama doğrulandıktan sonra Home Assistant'a taşınması ayrıca ele alınacak.

- Uygulama bilgisayarda yerel çalışır; arayüz tarayıcıda `localhost` üzerinden açılır.
- Docker, Home Assistant OS veya GitHub yayını bu aşamada kullanılmaz.
- Banka bağlantısı yok; tüm finansal işlemler elle girilir.
- İlk denemelerde sentetik veri kullanılır.
- Gerçek finansal veri yerel veri dizininde tutulur; kaynak koduna ve test verisine eklenmez.

## Prototipi çalıştırma

 Python 3 kuruluysa proje kökünde PowerShell ile `.\run-local.ps1` çalıştırın ve tarayıcıda `http://127.0.0.1:8765` adresini açın. Elle eklenen işlemler `local-data/aile-butcesi.sqlite3` dosyasına kaydedilir. Uygulama her gün ilk açılışta ve şema güncellemesinden önce `local-data/yedekler/` klasörüne yedek alır; Üyeler ve hesaplar sayfasındaki "Veri ve yedek" bölümünden elle yedek alınabilir, JSON olarak dışa aktarılabilir ve geri yüklenebilir. Bu klasörü ara sıra başka bir diske ya da buluta kopyalayın.

 İşlemler arayüzden eklenir, düzenlenir ve silinir. Tutar Türkçe biçimde girilebilir (`1.234,56`). Kredi kartı ekstre ödemesi ve hesaplar arası aktarım "Hesap transferi" türüyle, kaynak ve hedef hesap seçilerek girilir.

Üyeler, hesaplar ve kartlar "Üyeler ve Hesaplar" sayfasından; kategoriler ve yıllık oranlar "Yıllık Plan" sayfasından eklenir ve düzenlenir.

Testler: proje kökünde `python -m unittest discover -s app/tests`.

Boş yerel veritabanına Elif ve Mert için 24 sentetik harcama ve 2 maaş kaydı eklemek üzere `python app\src\server\seed_demo_data.py` çalıştırın. Komut veritabanı boş değilse hiçbir kaydı değiştirmez. Veri `sample-data/demo-household.json` dosyasındadır.

## Klasör yapısı

```text
Aile Bütçesi/
├── README.md
├── docs/
│   ├── gereksinimler.md
│   ├── mimari-ve-veri-modeli.md
│   ├── is-akislari.md
│   └── karar-listesi.md
├── app/
│   ├── src/domain/
│   ├── src/server/
│   ├── src/web/
│   ├── migrations/
│   └── tests/
├── local-data/                   # Yerel veritabanı; kaynak kontrolüne alınmaz
├── sample-data/                  # Yalnız sentetik test verisi
└── deployment/
    └── home-assistant-addon/      # Sonraki aşama; şimdilik kullanılmaz
```

`app/` altındaki klasörler masaüstü prototipinin hedef yapısıdır. `deployment/home-assistant-addon/` gelecekteki paketleme içindir; şu an uygulamayı HA üstünde çalıştırmaz.

## Belgeler

- [Gereksinimler](docs/gereksinimler.md)
- [Mimari ve veri modeli](docs/mimari-ve-veri-modeli.md)
- [İş akışları](docs/is-akislari.md)
- [Karar listesi](docs/karar-listesi.md)
- [QA test senaryolari ve sonuclari](docs/qa-test-senaryolari.md)

## Aşamalar

1. İş kurallarını ve açık kararları kesinleştir.
2. Masaüstünde yerel çalışan mobil uyumlu arayüzü geliştir.
3. Sentetik veriyle hesaplamaları ve kullanıcı akışlarını dene.
4. Yerel SQLite verisi, yedekleme ve dışa aktarmayı doğrula.
5. Kullanıcı onayıyla HA dağıtımına uygun paketlemeyi hazırla.
6. Home Assistant'ta ayrıca kurup dene; ancak bu aşama tamamlanana kadar HA'ya kurulum yok.
