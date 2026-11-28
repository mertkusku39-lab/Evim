# Evim: Tuya cihazların için kendi uygulaman

**Tablete kurmak için TABLET-KURULUM.md dosyasına bak (bilgisayar gerekmez).** Aşağıdaki adımlar bilgisayara kurmak içindir.

Bu uygulama evdeki bir bilgisayarda çalışır. Sen ve eşin, evdeki WiFi'a bağlı telefonlardan tarayıcıyla açarsınız. "Ana ekrana ekle" yapınca telefonda normal bir uygulama gibi simgesi olur.

## 1. Bilgisayara kurulum (bir kere)

1. https://www.python.org adresinden Python'u indir ve kur. Windows'ta kurarken **"Add Python to PATH"** kutusunu işaretle.
2. Bu klasörü (`akilli-ev`) bilgisayarına kopyala.
3. Klasörün içinde bir komut penceresi aç ve şunu yaz:
   ```
   pip install -r requirements.txt
   ```

## 2. Tuya anahtarlarını al

1. https://iot.tuya.com adresinde ücretsiz hesap aç.
2. **Cloud > Development > Create Cloud Project**. Data Center olarak **Central Europe** seç.
3. Projede **Devices > Link App Account > Add App Account**. Çıkan QR kodu telefondaki Tuya / Smart Life uygulamasıyla okut (Ben sekmesi, sağ üstteki tarama simgesi).
4. Projenin **Overview** sayfasındaki **Access ID** ve **Access Secret** değerlerini not al.

## 3. Ayar dosyası

1. `config.example.json` dosyasının bir kopyasını oluştur ve adını `config.json` yap.
2. İçine Access ID ve Access Secret değerlerini yaz.
3. `pin` kısmına kendi PIN kodunu yaz. Telefonlar ilk açılışta bunu sorar, sonra bir yıl hatırlar.
4. `secret_key` kısmına rastgele, uzun bir yazı yaz.

Bu dosyayı kimseyle paylaşma. Anahtarlar sadece bu dosyada durur.

`config.json` yoksa uygulama **demo modunda** açılır ve örnek cihazlar gösterir.

## 4. Çalıştır

```
python app.py
```

Ekranda `Telefondan aç: http://192.168.x.x:5000` gibi bir adres çıkar.

## 5. Telefonlara ekle (senin ve eşinin)

1. Telefon evin WiFi'ına bağlıyken bu adresi tarayıcıda aç ve PIN'i gir.
2. **iPhone:** Safari > Paylaş > **Ana Ekrana Ekle**.
   **Android:** Chrome > ⋮ menü > **Ana ekrana ekle**.
3. Aynısını eşinin telefonunda da yap.

## Notlar

- Bilgisayar açık ve uygulama çalışıyor olmalı.
- Windows bir güvenlik duvarı uyarısı gösterirse "Özel ağlarda izin ver" seçeneğini seç.
- Bilgisayarın IP adresi değişirse telefondaki adres de değişir. Modem ayarlarından bilgisayara sabit IP verirsen bu sorun olmaz.
