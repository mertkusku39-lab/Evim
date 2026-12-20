#!/data/data/com.termux/files/usr/bin/bash
# Koydeki Android telefonda (Termux) go2rtc calistirir: Xiaomi kameralara koy Wi-Fi'sinden baglanir,
# Evim (laptop) goruntuyu bu telefonun Tailscale IP'si uzerinden alir.
# Termux'ta:  curl -sL https://raw.githubusercontent.com/mertkusku39-lab/evim/main/termux-go2rtc.sh | bash
# Sonra tekrar baslatmak icin:  ~/go2rtc/baslat.sh
set -e
echo ">> Paketler kuruluyor (ilk seferde birkac dakika surer)..."
yes | pkg update -y >/dev/null 2>&1 || true
pkg install -y golang git curl ffmpeg ca-certificates >/dev/null
D="$HOME/go2rtc"; mkdir -p "$D"; cd "$D"
# Hazir linux dosyasi Android'de DNS bulamiyor ve proot ile calismiyor (e_type 2);
# Termux'un kendi Go'su ile telefona ozel derlenir (ilk seferde 3-5 dk).
echo ">> go2rtc telefona derleniyor (3-5 dakika surebilir)..."
GOBIN="$D" go install -ldflags="-s -w -checklinkname=0" github.com/AlexxIT/go2rtc@latest
if [ ! -f go2rtc.yaml ]; then
cat > go2rtc.yaml <<'EOF'
api:
  listen: ":1984"
rtsp:
  listen: "127.0.0.1:8554"
webrtc:
  listen: ""
streams:
EOF
fi
cat > baslat.sh <<EOF
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock 2>/dev/null || true
cd "$D"
pkill -f "go2rtc -config" 2>/dev/null || true
export SSL_CERT_FILE=\$PREFIX/etc/tls/cert.pem
while true; do
  ./go2rtc -config go2rtc.yaml
  echo "go2rtc durdu, 5 sn sonra tekrar"; sleep 5
done
EOF
chmod +x baslat.sh
echo ""
echo "TAMAM. go2rtc basliyor. Bu Termux penceresini KAPATMA (arka plana alabilirsin)."
echo "Simdi telefonda Chrome'da ac:  http://localhost:1984"
echo ""
exec ./baslat.sh
