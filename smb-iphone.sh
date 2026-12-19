#!/bin/bash
# iPhone "Dosyalar" uygulamasi Samba paylasimina kaydedebilsin (Mert 2026-12-20: Kaydet gri kaliyordu).
# Apple istemcileri icin Samba'nin "fruit" ayarlarini [global]'e ekler, smbd'yi yeniden baslatir.
# Calistir: wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/smb-iphone.sh | sudo bash
set -e
CONF=/etc/samba/smb.conf
[ -f "$CONF" ] || { echo "Samba kurulu degil (once dji-paylasim.sh)"; exit 1; }
apt-get install -y -qq samba-vfs-modules >/dev/null 2>&1 || true   # fruit modulu
if grep -q "fruit:metadata" "$CONF"; then
  echo ">>> iPhone ayarlari zaten var."
else
  cp "$CONF" "$CONF.yedek-iphone"
  sed -i '/^\[global\]/a \   vfs objects = fruit streams_xattr\n   fruit:metadata = stream\n   fruit:model = MacSamba\n   fruit:posix_rename = yes\n   fruit:veto_appledouble = no\n   fruit:nfs_aces = no\n   fruit:wipe_intentionally_left_blank_rfork = yes\n   fruit:delete_empty_adfiles = yes' "$CONF"
  echo ">>> iPhone ayarlari eklendi."
fi
testparm -s "$CONF" >/dev/null 2>&1 || { echo "!!! Ayar hatasi, eski haline donuluyor"; cp "$CONF.yedek-iphone" "$CONF"; exit 1; }
systemctl restart smbd
echo ">>> TAMAM. iPhone'da Dosyalar uygulamasini tamamen kapatip yeniden ac, tekrar dene."
