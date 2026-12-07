#!/bin/bash
# Evim laptopuna go2rtc (Xiaomi kamera koprusu) kurar.
# Calistirma:  wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/go2rtc-kurulum.sh | sudo bash
# - go2rtc sadece bu laptoptan erisilir (127.0.0.1:1984). Evim yayinlari kendi uzerinden gosterir.
# - Xiaomi girisi laptopta Chrome'da http://localhost:1984 adresinden yapilir (sifre sadece laptopta kalir).
set -e
DIR=/opt/go2rtc
ARCH=$(uname -m)
case "$ARCH" in
  x86_64) BIN=go2rtc_linux_amd64 ;;
  aarch64) BIN=go2rtc_linux_arm64 ;;
  *) BIN=go2rtc_linux_386 ;;
esac
echo ">> go2rtc indiriliyor ($BIN)..."
mkdir -p "$DIR"
wget -q --show-progress -O "$DIR/go2rtc.new" "https://github.com/AlexxIT/go2rtc/releases/latest/download/$BIN"
chmod +x "$DIR/go2rtc.new"
mv "$DIR/go2rtc.new" "$DIR/go2rtc"
"$DIR/go2rtc" -version || true

echo ">> ffmpeg (H.265 -> H.264 donusturme icin) kuruluyor..."
apt-get install -y -qq ffmpeg >/dev/null || echo "!! ffmpeg kurulamadi, sonra tekrar denenir"

if [ ! -f "$DIR/go2rtc.yaml" ]; then
  cat > "$DIR/go2rtc.yaml" <<'EOF'
# Evim icin go2rtc ayarlari. Kameralar "streams" altina eklenir (Xiaomi girisinden sonra).
api:
  listen: "127.0.0.1:1984"   # sadece bu laptop; Evim yayinlari kendisi aktarir
rtsp:
  listen: "127.0.0.1:8554"
webrtc:
  listen: ""                 # kapali (Evim HLS kullanir)
streams:
EOF
fi

cat > /etc/systemd/system/go2rtc.service <<EOF
[Unit]
Description=go2rtc (Evim kamera koprusu)
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=$DIR
ExecStart=$DIR/go2rtc -config $DIR/go2rtc.yaml
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now go2rtc
systemctl restart go2rtc
sleep 2
if systemctl is-active --quiet go2rtc; then
  echo ""
  echo "TAMAM: go2rtc calisiyor."
  echo "Simdi laptopta Chrome'da su adresi ac:  http://localhost:1984"
else
  echo "!! go2rtc baslamadi. Su komutun ciktisini gonder:  journalctl -u go2rtc -n 30 --no-pager"
fi
