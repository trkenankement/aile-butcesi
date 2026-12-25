# Docker ile servis olarak çalıştırma

Ev sunucusu, NAS ya da herhangi bir Linux makine (ARM ya da x86) için. Home Assistant OS kullanıyorsanız bunun
yerine [eklentiyi](../home-assistant-addon/README.md) kurun; Home Assistant OS kendi Docker'ını elle kullandırmaz.

## Kurulum

Docker ve Compose kurulu olmalıdır.

Depo gizliyse `git` GitHub girişi ister: önce `gh auth login` ile girin ya da depoya salt okunur bir "deploy key" ekleyin.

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

```bash
docker compose exec aile-butcesi python3 -B /opt/aile/app/src/server/server.py --yonetici-sifirla
```

```bash
docker compose restart
```

İlk komut yönetici üyenin adını ve 6 haneli bir kod yazar. Yönetici giriş ekranında adına dokunur, bu kodu yazar ve
yeni şifresini belirler. Kayıtlar silinmez.

## Güvenlik

- Bağlantı düz HTTP'dir. Yalnız ev ağında kullanın, modemden bu porta yönlendirme açmayın. Dışarıdan erişim için
  Tailscale gibi bir VPN ya da HTTPS sağlayan bir ters vekil kullanın (alan adını `AILE_BUTCESI_ALLOWED_HOSTS`'a yazın).
- Veriye giriş yapmadan ulaşılamaz; giriş ekranı ağdaki herkese üyelerin adlarını gösterir.
- Yanlış PIN denemeleri sayılır ve bekleme süresi uzar.
- Sunucuyu yöneten kişi dosyaları okuyabilir. **Ayarlar > Şifreleme** açılırsa kayıtlar ve yedekler yönetici şifresi ya da kurtarma anahtarı olmadan okunamaz; kap her yeniden başladığında bir yöneticinin kilidi açması gerekir.
