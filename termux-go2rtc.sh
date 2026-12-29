#!/data/data/com.termux/files/usr/bin/bash
# Koydeki Android telefonda (Termux) go2rtc calistirir: Xiaomi kameralara koy Wi-Fi'sinden baglanir,
# Evim (laptop) goruntuyu bu telefonun Tailscale IP'si uzerinden alir. Telefon dakikada bir Evim'e haber
# verir; Tailscale koparsa kendisi ya da Evim'deki "Köy telefonunu düzelt" tusu onu yeniden baglar.
# Kurulum komutu (adres ve anahtarla) Evim'de /xiaomi-kamera sayfasinda. Tekrar calistirilabilir, kameralar silinmez.
set -e
EVIM="${1:-}"; ANAHTAR="${2:-}"
D="$HOME/go2rtc"; mkdir -p "$D"; cd "$D"
if [ -n "$EVIM" ]; then
  [[ "$EVIM" =~ ^https?://[A-Za-z0-9.:-]+$ && "$ANAHTAR" =~ ^[0-9a-f]{48}$ ]] || { echo "Komut eksik kopyalanmis, Evim'den yeniden kopyala."; exit 1; }
  (umask 077; printf 'EVIM=%s\nANAHTAR=%s\n' "$EVIM" "$ANAHTAR" > evim.conf)
fi
[ -f evim.conf ] || { echo "Kurulum komutunu Evim'deki Xiaomi kameralar sayfasindan kopyala."; exit 1; }
. ./evim.conf

# </dev/null: betik "curl | bash" ile boruya akiyor, apt onu yutmasin
echo ">> Paketler kuruluyor (ilk seferde birkac dakika surer)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y </dev/null >/dev/null 2>&1 || true
apt-get -y -o Dpkg::Options::=--force-confnew full-upgrade </dev/null >/dev/null
apt-get install -y golang git curl ffmpeg ca-certificates net-tools procps termux-am </dev/null >/dev/null
if [ ! -x go2rtc ]; then
  # Hazir linux dosyasi Android'de DNS bulamiyor ve proot ile calismiyor (e_type 2);
  # Termux'un kendi Go'su ile telefona ozel derlenir.
  echo ">> go2rtc telefona derleniyor (3-10 dakika surebilir)..."
  GOBIN="$D" go install -ldflags="-s -w -checklinkname=0" github.com/AlexxIT/go2rtc@latest </dev/null
fi
[ -f go2rtc.yaml ] || echo "streams:" > go2rtc.yaml
# Sabit ayarlar ayri dosyada: go2rtc kamera eklerken sadece go2rtc.yaml'i degistirir. Sifre koy Wi-Fi'sindeki
# diger cihazlar icin; telefonun kendisi (localhost) sifresiz girer. Evim ayni sifreyi anahtardan hesaplar.
SIFRE=$(printf 'go2rtc:%s' "$ANAHTAR" | sha256sum | cut -c1-32)
(umask 077; cat > sabit.yaml <<EOS
api:
  listen: ":1984"
  username: "evim"
  password: "$SIFRE"
rtsp:
  listen: "127.0.0.1:8554"
webrtc:
  listen: ""
EOS
)

cat > nabiz.sh <<'EOS'
#!/data/data/com.termux/files/usr/bin/bash
# Dakikada bir Evim'e durum yollar. Evim'den gelebilecek tek emir "duzelt <no>"; gelen metin asla calistirilmaz.
cd "$HOME/go2rtc" && . ./evim.conf || exit 1
SON=$(cat son_emir 2>/dev/null); YOK=0; TSYOK=0; ONAR_T=-1800; TUR=0

ts_ip() { ifconfig 2>/dev/null | awk '/^[^ \t]/{a=$1} /inet /&&a~/^tun/{sub("addr:","",$2); print $2; exit}'; }
tailscale_ac() {
  # Etkinlik yolu uyuyan uygulamayi da uyandirir (Termux'a "diğer uygulamaların üzerinde göster" izni ister);
  # eski Tailscale surumunde yoksa yayin yolu calisir
  timeout 20 am start -a com.tailscale.ipn.CONNECT_VPN -n com.tailscale.ipn/.AutomationActivity >/dev/null 2>&1
  timeout 20 am broadcast -a com.tailscale.ipn.CONNECT_VPN -n com.tailscale.ipn/.IPNReceiver >/dev/null 2>&1
}
duzelt() {
  ONAR_T=$SECONDS
  echo "$(date '+%d.%m %H:%M') duzeltiliyor"
  timeout 20 am broadcast -a com.tailscale.ipn.DISCONNECT_VPN -n com.tailscale.ipn/.IPNReceiver >/dev/null 2>&1
  sleep 8
  tailscale_ac
  pkill -f "go2rtc -config" 2>/dev/null   # baslat.sh 5 sn sonra yeniden acar
}
# Acilista kendi baslamiyorsa sebebini uzaktan anlamak icin: model, acilis kaydi, uygulama engelleyebilecek hazir programlar
tani() {
  echo "$(getprop ro.product.model) | $(getprop ro.board.platform) | $(getprop ro.build.display.id) | sdk $(getprop ro.build.version.sdk)"
  for n in 1 3; do LD_LIBRARY_PATH= LD_PRELOAD= timeout 10 /system/bin/service call batteryproperties $n i32 4 2>&1 | head -c 200; done
  uptime 2>/dev/null; tail -n 5 acilis.log 2>/dev/null; ls "$HOME/.termux/boot"
  LD_LIBRARY_PATH= LD_PRELOAD= timeout 20 /system/bin/pm list packages 2>&1 | sed 's/^package://' \
    | grep -iE 'dura|manag|secur|guard|clean|boost|power|save|freeze|start|boot|optimi|termux|tailscale|denied|error' | sort | head -60
  cat "$HOME/go2rtc/dura.log" 2>/dev/null
}
# Pil: Android 10 dosyadan okutmuyor; uygulamalara acik "batteryproperties" servisinden sorulur (4 = yuzde, 6 = durum).
# Cevap: Parcel(istisna sonuc var deger ...). Islem numarasi surume gore 1 ya da 3. Olmazsa varsa Termux:API.
pil_sor() {
  local n v
  for n in 1 3; do
    v=$(LD_LIBRARY_PATH= LD_PRELOAD= timeout 10 /system/bin/service call batteryproperties $n i32 "$1" 2>/dev/null | tr '\n' ' ' \
      | sed -nE 's/.*Parcel\( *(0x0+: *)?0{8} 0{8} 0{7}1 ([0-9a-f]{8}).*/\2/p')
    [ -n "$v" ] && [ $((16#$v)) -le 100 ] && { echo $((16#$v)); return; }
  done
}
pil() {
  PIL=$(pil_sor 4); DURUM=$(pil_sor 6); SARJ=
  case "$DURUM" in 2|4|5) SARJ=1 ;; 3) SARJ=0 ;; esac
  if [ -z "$PIL" ] && command -v termux-battery-status >/dev/null; then
    local j; j=$(timeout 15 termux-battery-status 2>/dev/null)
    PIL=$(sed -nE 's/.*"percentage": *([0-9]+).*/\1/p' <<< "$j")
    case "$j" in *UNPLUGGED*) SARJ=0 ;; *PLUGGED*) SARJ=1 ;; esac
  fi
}
yolla() {
  pil
  local T=(); [ $((TUR % 10)) -eq 0 ] && T=(--data-urlencode "tani=$(tani 2>&1 | head -c 2500)")
  curl -s -f -m 20 -H "X-Koy-Telefon: $ANAHTAR" --data-urlencode "ip=$(ts_ip)" \
    --data "g2r=$(pgrep -f 'go2rtc -config' >/dev/null && echo 1 || echo 0)" --data "son=$SON" \
    --data "pil=$PIL" --data "sarj=$SARJ" "${T[@]}" "$EVIM/api/koy-telefon/nabiz"
}

while true; do
  if CEVAP=$(yolla); then
    YOK=0
    if [[ "$CEVAP" =~ ^duzelt\ ([0-9]+)$ && "${BASH_REMATCH[1]}" != "$SON" ]]; then
      SON="${BASH_REMATCH[1]}"; echo "$SON" > son_emir
      duzelt; sleep 15; continue
    fi
  else
    YOK=$((YOK + 1))
  fi
  # Tailscale kapanmis: iki kez ust uste gorulurse ac, sonra 5 dakikada bir dene
  if [ -n "$(ts_ip)" ]; then TSYOK=0; else
    TSYOK=$((TSYOK + 1)); [ $((TSYOK % 5)) -eq 2 ] && tailscale_ac
  fi
  # Internet var ama Evim'e 5 dakikadir ulasilamiyor: Tailscale acik gorunup trafigi yutuyor olabilir
  if [ $YOK -ge 5 ] && [ $((SECONDS - ONAR_T)) -ge 1800 ] && curl -s -m 10 -o /dev/null https://www.gstatic.com/generate_204; then duzelt; fi
  TUR=$((TUR + 1)); sleep 60
done
EOS

cat > baslat.sh <<'EOS'
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock 2>/dev/null || true
cd "$HOME/go2rtc" || exit 1
# onceki calisan varsa durdur (numara baska programa gecmis olabilir, adina da bak)
for p in $(cat calisan 2>/dev/null); do
  grep -aqE 'go2rtc/(baslat|nabiz)\.sh' "/proc/$p/cmdline" 2>/dev/null && kill "$p" 2>/dev/null
done
pkill -f "go2rtc -config" 2>/dev/null || true
export SSL_CERT_FILE=$PREFIX/etc/tls/cert.pem
bash "$HOME/go2rtc/nabiz.sh" >> nabiz.log 2>&1 &
echo "$$ $!" > calisan
while true; do
  ./go2rtc -config go2rtc.yaml -config sabit.yaml
  echo "go2rtc durdu, 5 sn sonra tekrar"; sleep 5
done
EOS
# MediaTek telefonlarda gizli "DuraSpeed" acilista Termux:Boot ve Tailscale'i engelliyor (Mert 2026-12-29). Ayar ekranini acar,
# izin telefondan elle verilir; hicbir sey degistirmez. Bulunanlar dura.log'a yazilir, Evim'e tani ile gider.
cat > dura.sh <<'EOS'
#!/data/data/com.termux/files/usr/bin/bash
P=com.mediatek.duraspeed
sis() { LD_LIBRARY_PATH= LD_PRELOAD= timeout 20 "/system/bin/$@" 2>&1; }
sis pm list packages "$P" | grep -q "$P" || { echo "DuraSpeed bu telefonda yok."; exit 0; }
{
  echo "dura $(date '+%d.%m %H:%M') ayar: $(sis settings get global setting.duraspeed.enabled) / $(sis settings get system setting.duraspeed.enabled)"
  getprop | grep -i duraspeed; sis pm list packages -d | grep -i dura | sed 's/^/kapali: /'
  L=$(sis cmd package query-activities --brief -p "$P" | grep -o "$P/[A-Za-z0-9_.\$]*" | sort -u)
  echo "ekranlar:" $L
  for a in $L; do
    C=$(timeout 20 am start -n "$a" 2>&1 | tail -n 2 | tr '\n' ' '); echo "$a -> $C"
    case "$C" in *rror*|*xception*|*enied*) ;; *) echo "acildi"; break ;; esac
  done
} > "$HOME/go2rtc/dura.log" 2>&1
grep -q '^acildi' "$HOME/go2rtc/dura.log" && echo "DuraSpeed ekrani acildi." || echo "DuraSpeed ekrani acilamadi, bilgisi Evim'e gonderiliyor."
EOS
chmod +x baslat.sh nabiz.sh dura.sh
# Elektrik gidip gelince: Termux:Boot uygulamasi (bir kez acilmis olmali) bunu telefon acilinca calistirir
mkdir -p "$HOME/.termux/boot"
printf '#!/data/data/com.termux/files/usr/bin/sh\ndate "+%%d.%%m %%H:%%M:%%S Termux:Boot baslatti" >> "$HOME/go2rtc/acilis.log"\nexec bash "$HOME/go2rtc/baslat.sh" >/dev/null 2>&1\n' > "$HOME/.termux/boot/evim-kamera"
chmod +x "$HOME/.termux/boot/evim-kamera"
# Yedek yol: Termux hangi yoldan acilirsa acilsin program calismiyorsa baslar
cat > ac.sh <<'EOS'
pgrep -f 'go2rtc/baslat\.sh' >/dev/null && return 0
date '+%d.%m %H:%M:%S Termux acilinca basladi' >> "$HOME/go2rtc/acilis.log"
nohup bash "$HOME/go2rtc/baslat.sh" >/dev/null 2>&1 </dev/null &
echo "Kamera programi basladi."
EOS
touch "$HOME/.bashrc"
grep -q 'go2rtc/ac\.sh' "$HOME/.bashrc" || echo '[ -f "$HOME/go2rtc/ac.sh" ] && . "$HOME/go2rtc/ac.sh"' >> "$HOME/.bashrc"
echo ""
echo "TAMAM. Kamera programi basladi. Termux'u arka plana al, bildirimdeki EXIT'e basma."
echo "Simdi telefonda Chrome'da ac:  http://localhost:1984"
echo ""
bash dura.sh </dev/null || true
exec bash "$HOME/go2rtc/baslat.sh"
