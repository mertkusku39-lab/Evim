# Evim'i tablete kurma (bilgisayarsız)

Bu kurulumda tablet hem duvar ekranı olur hem de Evim'i çalıştırır. Bilgisayara gerek yok. Telefonlar (sen ve eşin) evin WiFi'ındayken tabletin adresini açar.

Önce tableti hızlandırma adımlarını yap (sıfırlama, gereksiz uygulamaları kapatma, animasyonları kapatma). Tuya uygulamasını tablete kurmana gerek yok.

## 1. Uygulamaları kur

1. Tablette tarayıcıdan **f-droid.org** adresine gir, F-Droid'i indirip kur. Bilinmeyen kaynaklara izin ver diye sorarsa izin ver.
2. F-Droid'den şu ikisini kur:
   - **Termux**
   - **Termux:Boot** (tablet açılınca Evim'i kendiliğinden başlatır)
3. Termux:Boot'u **bir kere aç** ve kapat. Bu, otomatik başlatmayı etkinleştirir.
4. Play Store'dan **Fully Kiosk Browser** kur.

Not: Termux'u Play Store'dan değil, F-Droid'den kur. Play Store'daki sürüm eski ve çalışmıyor.

## 2. Termux'ta kurulum (tek satır)

Termux'u aç ve şu satırı yaz, Enter'a bas:

```
curl -sL https://raw.githubusercontent.com/mertkusku39-lab/evim/main/tablet-kurulum.sh | bash
```

Bu adım birkaç dakika sürer. Soru çıkarsa [Y/n] için **y** yaz. Sonunda "Kurulum bitti" yazar.

Sonra Evim'i başlat:

```
~/evim-baslat.sh
```

Ekranda `Telefondan aç: http://192.168.x.x:5000` gibi bir adres görürsün. **Bu adresi not al**, telefonlarda bunu kullanacaksın.

## 3. Tuya anahtarlarını gir

1. Tablette Chrome'u aç ve `http://localhost:5000/kurulum` adresine git.
2. Access ID, Access Secret ve bölgeyi (Central Europe) gir. Telefonlar için bir PIN belirle.
3. "Kaydet ve bağlan" de. "Bağlantı başarılı, X cihaz bulundu" yazarsa tamam.

Bu sayfa sadece tabletin kendisinden açılır. Anahtarlar sadece tablette saklanır.

## 4. Fully Kiosk ayarı

1. Fully Kiosk'u aç. Start URL olarak `http://localhost:5000` yaz.
2. Ayarlarda **Keep Screen On** (ekranı açık tut) seçeneğini aç.
3. Ayarlarda **Start on Boot** (açılışta başlat) seçeneğini aç.

## 5. Pil ayarı (önemli)

Ayarlar > Uygulamalar > Termux > Pil > **Kısıtlama yok / Optimize etme**. Aynısını Termux:Boot ve Fully Kiosk için de yap. Yoksa Android bir süre sonra Evim'i kapatabilir.

Tableti şarja takılı bırak.

## 6. Telefonlara ekle

Telefon evin WiFi'ındayken 2. adımda not aldığın adresi aç ve PIN'i gir. Sonra:
- **iPhone:** Safari > Paylaş > Ana Ekrana Ekle
- **Android:** Chrome > ⋮ > Ana ekrana ekle

Eşinin telefonunda da aynısını yap.

## Güncelleme

Evim'in en altındaki **Güncelle** düğmesine bas. Yeni sürüm varsa kendisi indirir ve birkaç saniyede yeniden açılır. Tuya anahtarların ve PIN'in yerinde kalır.

## Sorun olursa

- Tablet yeniden başladıysa Evim kendiliğinden açılır (Termux:Boot sayesinde). Açılmazsa Termux'u aç ve `~/evim-baslat.sh` yaz.
- Telefondaki adres çalışmazsa tabletin IP'si değişmiş olabilir. Modem ayarlarından tablete sabit IP vermek bunu çözer.
