# Docker ile servis olarak çalıştırma

Ev sunucusu, NAS ya da herhangi bir Linux makine (ARM ya da x86) için. Home Assistant OS kullanıyorsanız bunun
yerine [eklentiyi](../home-assistant-addon/README.md) kurun; Home Assistant OS kendi Docker'ını elle kullandırmaz.

## Kurulum

Docker ve Compose kurulu olmalıdır.

```bash
git clone https://github.com/trkenankement/aile-butcesi.git
```

```bash
cd aile-butcesi/deployment/docker
```

```bash
docker compose up -d --build
```

Tarayıcıda `http://SUNUCUNUN-IP-ADRESI:8765` adresini açın. İlk açan kişi yönetici hesabını kurar; bunu hemen siz
yapın. Uygulama makine açıldığında kendiliğinden başlar (`restart: unless-stopped`).

### Hazır imajla (derlemeden)

Sürüm yayınlandığında imaj `ghcr.io/trkenankement/aile-butcesi` adresine de konur (x86-64 ve 64 bit ARM). Paket gizliyse
önce `docker login ghcr.io` gerekir. Derleme yerine şu iki komut yeterlidir:

```bash
docker compose pull
```

```bash
docker compose up -d
```

## HTTPS ile kullanım (önerilir)

`compose.https.yaml`, uygulamanın önüne [Caddy](https://caddyserver.com) koyar: PIN ve şifreler ev ağında şifreli gider,
dışarıya yalnız HTTPS portu açılır. Kayıtlar aynıdır; önceden `compose.yaml` ile çalıştırdıysanız önce onu durdurun
(`docker compose down`, `-v` eklemeden).

1. `ornek.env` dosyasını `.env` adıyla kopyalayıp sunucunun adını ya da IP adresini yazın: `AILE_AD=192.168.1.20`
2. Başlatın:

   ```bash
   docker compose -f compose.https.yaml up -d --build
   ```

3. `https://192.168.1.20` adresini açın (yazdığınız adla). 443 doluysa `.env` dosyasında `AILE_HTTPS_PORT` ile başka port verin.

Sertifikayı sunucunuz kendisi ürettiği için tarayıcı ilk açılışta uyarır. Uyarıyı kaldırmak için kök sertifikayı alıp
telefonunuza ve bilgisayarınıza "güvenilir sertifika" olarak yükleyin; yalnız kendi cihazlarınıza yükleyin:

```bash
docker compose -f compose.https.yaml cp https:/data/caddy/pki/authorities/local/root.crt aile-kok.crt
```

Bu kurulumda diğer komutlara da `-f compose.https.yaml` ekleyin. Windows paketi HTTP ile çalışmaya devam eder; Home
Assistant'ta bağlantıyı Home Assistant'ın kendisi yönetir.

## Ayarlar (`.env`)

`compose.yaml` dosyasını değiştirmeyin; güncelleme onu yeniler. Bir ayar değişecekse örneği kopyalayıp düzenleyin:

```bash
cp ornek.env .env
```

| Ayar | Anlamı |
|---|---|
| `AILE_PORT` | Sunucudaki port (hazır değer 8765) |
| `AILE_SAAT_DILIMI` | Saat dilimi; "bugün" buna göre belirlenir (hazır değer `Europe/Istanbul`) |
| `AILE_ADLAR` | Sunucuya adla ulaşılacaksa ad, virgülle (örn. `sunucum.local`). IP adresi için gerekmez |
| `AILE_AD`, `AILE_HTTPS_PORT` | Yalnız `compose.https.yaml` için: sunucunun adı ya da IP adresi ve HTTPS portu |

`compose.yaml` dosyasını daha önce elle değiştirdiyseniz değerleri `.env` dosyasına yazıp `git checkout compose.yaml` deyin; sonra güncelleyin.

## Güncelleme

```bash
git pull
```

```bash
docker compose up -d --build
```

Kayıtlar korunur; şema değişirse uygulama önce kendisi yedek alır.

## Kayıtlar ve yedek

Kayıtlar `aile-veri` adlı Docker diskindedir. `docker compose down` bunu silmez; **`docker compose down -v` siler.**
Uygulama her gün kendi yedeğini alır. Yedeği makinenin dışında da tutun: uygulamada **Dışa aktar (JSON)** ya da günlük
yedekleri bulunduğunuz klasöre kopyalayıp başka bir yere taşıyın:

```bash
docker compose cp aile-butcesi:/data/yedekler ./yedekler
```

Bilgisayardaki kayıtları taşımak için orada yönetici olarak **Dışa aktar (JSON)**, burada **Dosyadan geri yükle** deyin.

## Yönetici şifresi unutulursa

Uygulama açıkken kayıt klasörü kilitlidir; bu yüzden önce durdurulur:

```bash
docker compose stop
```

```bash
docker compose run --rm aile-butcesi python3 -B /opt/aile/app/src/server/server.py --yonetici-sifirla
```

```bash
docker compose up -d
```

İkinci komut yönetici üyenin adını ve 6 haneli bir kod yazar. Yönetici giriş ekranında adına dokunur, bu kodu yazar ve
yeni şifresini belirler. Kayıtlar silinmez.

## Güvenlik

- `compose.yaml` ile bağlantı düz HTTP'dir; şifreli bağlantı için yukarıdaki HTTPS kurulumunu kullanın. Yalnız ev ağında kullanın, modemden bu porta yönlendirme açmayın. Dışarıdan erişim için
  Tailscale gibi bir VPN kullanın.
- Veriye giriş yapmadan ulaşılamaz; giriş ekranı ağdaki herkese üyelerin adlarını gösterir.
- Yanlış PIN denemeleri deneyen cihaza sayılır ve bekleme süresi uzar. `compose.https.yaml` bunu Caddy arkasında da sağlar.
  Uygulamanın önüne kendi ters vekilinizi koyuyorsanız uygulamanın ortamına vekilin adını ya da IP adresini
  `AILE_BUTCESI_TRUSTED_PROXY` ile yazın; yazılmazsa bütün cihazlar tek cihaz sayılır. Vekil, bağlanan cihazın adresini
  `X-Forwarded-For` başlığının sonuna eklemelidir.
- Sunucuyu yöneten kişi dosyaları okuyabilir. **Ayarlar > Şifreleme** açılırsa kayıtlar ve yedekler yönetici şifresi ya da kurtarma anahtarı olmadan okunamaz; kap her yeniden başladığında bir yöneticinin kilidi açması gerekir.
