#!/usr/bin/env bash
# Evim'i Linux bilgisayara (Ubuntu / Xubuntu / Debian) kurar ya da gunceller.
# Tek satirla calistir (Terminal'de):
#   curl -sL https://raw.githubusercontent.com/mertkusku39-lab/evim/main/linux-kurulum.sh | sudo bash
#
# Yaptiklari:
#  - python, git kurar; Evim'i ~/evim klasorune indirir (varsa gunceller, config.json ve veri/ korunur)
#  - Evim'i bir sistem servisi yapar: bilgisayar acilinca kendiliginden baslar, cokerse yeniden baslar
#  - Bilgisayarin uyumasini ve kapak kapaninca kapanmasini engeller (sunucu gibi hep acik kalsin)
set -e
DEPO="https://github.com/mertkusku39-lab/evim"

if [ "$(id -u)" -ne 0 ]; then
  echo "Bu komutu sudo ile calistir:  curl -sL ...linux-kurulum.sh | sudo bash"; exit 1
fi
KUL="${SUDO_USER:-$(logname 2>/dev/null || echo root)}"
EV=$(getent passwd "$KUL" | cut -d: -f6)
HEDEF="$EV/evim"
echo ">>> Kullanici: $KUL  Klasor: $HEDEF"

echo ">>> Paketler kuruluyor (birkac dakika surebilir)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-pip git curl ffmpeg

echo ">>> Evim indiriliyor..."
if [ -d "$HEDEF/.git" ]; then
  sudo -u "$KUL" git -C "$HEDEF" pull --ff-only
else
  sudo -u "$KUL" git clone "$DEPO" "$HEDEF"
fi

echo ">>> Python ortami hazirlaniyor..."
if [ ! -x "$HEDEF/.venv/bin/python" ]; then
  sudo -u "$KUL" python3 -m venv "$HEDEF/.venv"
fi
sudo -u "$KUL" "$HEDEF/.venv/bin/pip" install -q --upgrade pip
sudo -u "$KUL" "$HEDEF/.venv/bin/pip" install -q -r "$HEDEF/requirements.txt"

echo ">>> Otomatik baslatma (servis) ayarlaniyor..."
cat > /etc/systemd/system/evim.service <<SERVIS
[Unit]
Description=Evim akilli ev paneli
Wants=network-online.target
After=network-online.target

[Service]
User=$KUL
WorkingDirectory=$HEDEF
Environment=EVIM_LOOP=1
ExecStart=$HEDEF/.venv/bin/python $HEDEF/app.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
SERVIS
systemctl daemon-reload
systemctl enable evim.service
systemctl restart evim.service

echo ">>> Uyku ve kapak ayarlari (hep acik kalsin)..."
systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null 2>&1 || true
mkdir -p /etc/systemd/logind.conf.d
cat > /etc/systemd/logind.conf.d/evim.conf <<'LID'
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
LID
systemctl restart systemd-logind 2>/dev/null || true

sleep 3
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo ""
echo "=== Kurulum bitti ==="
if systemctl is-active --quiet evim.service; then
  echo "Evim calisiyor."
else
  echo "UYARI: Evim baslamadi. Bunu calistirip ciktisini gonder:  journalctl -u evim -n 40"
fi
echo "Bu bilgisayarda ac:   http://localhost:5000"
echo "Ayni WiFi'deki tablet ve telefonlarda ac:   http://$IP:5000"
echo "Eski tabletteki ayarlari tasimak icin: tablette http://127.0.0.1:5000/yedek ile yedegi indir,"
echo "sonra bu bilgisayarda http://localhost:5000/yedek-yukle sayfasindan yukle."
