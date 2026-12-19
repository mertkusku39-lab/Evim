#!/usr/bin/env bash
# DJI kamera ve telefon -> Dosyalarim (Mert 2026-12-19)
# Laptopu kucuk bir NAS (SMB paylasimi) yapar: DJI Mimo'daki "Kamera Dosya Yukleme Ayarlari > NAS"
# kamerayi WiFi uzerinden dogrudan ~/evim/veri/dosyalar/DJI klasorune yukletir. Telefon gerekmez.
# Calistir (Terminal'de):
#   wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/dji-paylasim.sh | sudo bash
# Sifre koda yazilmaz: komut calisirken sana sorulur.
set -e
if [ "$(id -u)" -ne 0 ]; then
  echo "Bu komutu sudo ile calistir:  wget -qO- ...dji-paylasim.sh | sudo bash"; exit 1
fi
KUL="${SUDO_USER:-$(logname 2>/dev/null || echo root)}"
EV=$(getent passwd "$KUL" | cut -d: -f6)
KLASOR="$EV/evim/veri/dosyalar/DJI"
echo ">>> Kullanici: $KUL"
echo ">>> Klasor:    $KLASOR"

echo ">>> Samba (SMB) kuruluyor..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y >/dev/null
apt-get install -y samba >/dev/null

sudo -u "$KUL" mkdir -p "$KLASOR"

CONF=/etc/samba/smb.conf
if ! grep -q "^\[DJI\]" "$CONF"; then
  cat >> "$CONF" <<PAY

# Evim: DJI kamera yuklemeleri -> Dosyalarim/DJI
[DJI]
   path = $KLASOR
   valid users = $KUL
   force user = $KUL
   read only = no
   browseable = yes
   create mask = 0644
   directory mask = 0755
PAY
fi
if ! grep -q "^\[Dosyalarim\]" "$CONF"; then
  cat >> "$CONF" <<PAY2

# Evim: butun Dosyalarim (telefondan arka planda senkron icin, ornek FolderSync)
[Dosyalarim]
   path = $EV/evim/veri/dosyalar
   valid users = $KUL
   force user = $KUL
   read only = no
   browseable = yes
   create mask = 0644
   directory mask = 0755
PAY2
fi
# Eski / basit cihazlar icin SMB2 de acik kalsin
grep -q "server min protocol" "$CONF" || sed -i '/^\[global\]/a \   server min protocol = SMB2' "$CONF"

echo ""
echo ">>> Kameranin baglanacagi SMB sifresini belirle (kullanici: $KUL)."
echo "    Yazarken ekranda bir sey gorunmez, normal. Iki kere yazacaksin."
smbpasswd -a "$KUL" < /dev/tty

systemctl enable smbd >/dev/null 2>&1 || true
systemctl restart smbd
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then ufw allow samba >/dev/null; fi

IP=$(hostname -I | tr ' ' '\n' | grep -E '^(192\.168|10\.|172\.)' | head -n1)
[ -n "$IP" ] || IP=$(hostname -I | awk '{print $1}')
echo ""
echo "================ TAMAM ================"
echo "DJI Mimo > Kamera Dosya Yukleme Ayarlari > NAS ekranina sunlari yaz:"
echo "  SMB Adresi:              $IP"
echo "  SMB Baglama Noktasi Adi: DJI"
echo "  Hesap:                   $KUL"
echo "  Sifre:                   az once belirledigin sifre"
echo "Kamera ile laptop ayni WiFi'de (ayni modemde) olmali."
TS=$(command -v tailscale >/dev/null && tailscale ip -4 2>/dev/null | head -n1)
echo ""
echo "Telefon senkron uygulamasi (FolderSync vb.) icin:"
echo "  Sunucu: ${TS:-$IP}   Paylasim: Dosyalarim   Kullanici: $KUL"
echo "======================================="
