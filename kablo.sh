#!/bin/bash
# Laptopu kabloya tasi (Mert 2026-12-22: "Ethernet'le modeme bagladim, alisverisi hizlandiralim").
# Laptopun evdeki sabit adresi (orn. 192.168.1.173) kablo takiliyken KABLODA, kablo cikinca otomatik Wi-Fi'da olur
# (Mert: "kabloyu arada cikartabilirim, Wi-Fi'dan devam eder mi?"). Tabletler, FolderSync, iPhone, DJI hep ayni adresi kullanir.
# Bekci: NetworkManager dispatcher (kablo takilinca/cikinca hemen) + 30 sn'lik systemd zamanlayici (yedek).
# Calistir:  wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/kablo.sh | sudo bash
# Geri al:   ... | sudo bash -s geri   (adres tamamen Wi-Fi'a doner, bekci kaldirilir)
set -u
KCON="Evim kablo"
CONF=/etc/evim-adres.conf
BIN=/usr/local/bin/evim-adres
DISP=/etc/NetworkManager/dispatcher.d/90-evim-adres
ETH=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="ethernet" {print $1; exit}')
WCON=$(nmcli -t -f NAME,TYPE connection show --active | awk -F: '$2=="802-11-wireless" {print $1; exit}')
[ -n "$WCON" ] || WCON=$(nmcli -t -f NAME,TYPE connection show | awk -F: '$2=="802-11-wireless" {print $1; exit}')
WDEV=$(nmcli -t -f DEVICE,TYPE,STATE device | awk -F: '$2=="wifi" && $3=="connected" {print $1; exit}')

if [ "${1:-}" = "geri" ]; then
  [ -f "$CONF" ] && . "$CONF"
  systemctl disable --now evim-adres.timer >/dev/null 2>&1
  rm -f "$DISP" "$BIN" /etc/systemd/system/evim-adres.service /etc/systemd/system/evim-adres.timer; systemctl daemon-reload
  nmcli connection delete "$KCON" >/dev/null 2>&1
  if [ -n "${IP:-}" ] && [ -n "${WCON:-}" ]; then
    nmcli connection modify "$WCON" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" ipv4.dns "$DNS" ipv4.route-metric -1
    nmcli connection up "$WCON" >/dev/null 2>&1
  fi
  rm -f "$CONF"
  echo ">>> Eski haline dondu: adres ${IP:-?} yine sadece Wi-Fi'da."; exit 0
fi

[ -n "$ETH" ] || { echo "!!! Kablolu ag karti bulunamadi."; exit 1; }
[ -n "$WCON" ] || { echo "!!! Wi-Fi ayari bulunamadi."; exit 1; }

# Sabit adres: daha once kuruluysa ordan, yoksa Wi-Fi ayarindan, o da yoksa Wi-Fi'nin su anki adresinden
IP=""; GW=""; DNS=""
[ -f "$CONF" ] && . "$CONF"
if [ -z "$IP" ] && nmcli -t -f NAME connection show | grep -qxF "$KCON"; then   # ilk surum calistirildiysa adres kablo ayarinda
  IP=$(nmcli -g ipv4.addresses connection show "$KCON" | cut -d, -f1 | tr -d ' ')
  GW=$(nmcli -g ipv4.gateway connection show "$KCON")
  DNS=$(nmcli -g ipv4.dns connection show "$KCON" | tr ',' ' ')
fi
if [ -z "$IP" ] && [ "$(nmcli -g ipv4.method connection show "$WCON")" = manual ]; then
  IP=$(nmcli -g ipv4.addresses connection show "$WCON" | cut -d, -f1 | tr -d ' ')
  GW=$(nmcli -g ipv4.gateway connection show "$WCON")
  DNS=$(nmcli -g ipv4.dns connection show "$WCON" | tr ',' ' ')
fi
if [ -z "$IP" ] && [ -n "$WDEV" ]; then
  IP=$(nmcli -g IP4.ADDRESS device show "$WDEV" | head -1)
  GW=$(nmcli -g IP4.GATEWAY device show "$WDEV")
fi
[ -n "$IP" ] && [ -n "$GW" ] || { echo "!!! Laptopun evdeki adresi okunamadi."; exit 1; }
[ -n "$DNS" ] || DNS="1.1.1.1 8.8.8.8"
echo ">>> Adres: $IP  modem: $GW  kablo: $ETH  Wi-Fi: $WCON"
cat > "$CONF" <<EOF
IP="$IP"
GW="$GW"
DNS="$DNS"
ETH="$ETH"
WCON="$WCON"
KCON="$KCON"
EOF

# Bekci: kablo takili ve bagliysa adres kabloda (Wi-Fi modemden baska adres alir), degilse adres Wi-Fi'da
cat > "$BIN" <<'EOF'
#!/bin/bash
exec 9>/run/evim-adres.lock; flock -w 30 9 || exit 0
. /etc/evim-adres.conf
car=$(cat /sys/class/net/$ETH/carrier 2>/dev/null || echo 0)
aktif() { nmcli -t -f NAME connection show --active | grep -qxF "$1"; }
if [ "$car" = 1 ] && ! aktif "$KCON"; then nmcli --wait 20 connection up "$KCON" >/dev/null 2>&1; fi
wm=$(nmcli -g ipv4.method connection show "$WCON" 2>/dev/null)
if [ "$car" = 1 ] && aktif "$KCON"; then
  if [ "$wm" = manual ]; then
    nmcli connection modify "$WCON" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns "$DNS" ipv4.ignore-auto-dns yes ipv4.route-metric 600
    nmcli connection up "$WCON" >/dev/null 2>&1
    logger -t evim-adres "kablo takili: $IP kabloda, Wi-Fi yedek"
  fi
else
  if [ "$wm" != manual ]; then
    nmcli connection modify "$WCON" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" ipv4.dns "$DNS" ipv4.route-metric 600
    nmcli connection up "$WCON" >/dev/null 2>&1
    logger -t evim-adres "kablo yok: $IP Wi-Fi'a tasindi"
  fi
fi
EOF
chmod 755 "$BIN"
mkdir -p "$(dirname "$DISP")"
cat > "$DISP" <<EOF
#!/bin/sh
case "\$2" in up|down|connectivity-change) (sleep 2; $BIN) >/dev/null 2>&1 & ;; esac
EOF
chmod 755 "$DISP"; chown root:root "$DISP"
cat > /etc/systemd/system/evim-adres.service <<EOF
[Unit]
Description=Evim adresi kabloda/Wi-Fi'da
[Service]
Type=oneshot
ExecStart=$BIN
EOF
cat > /etc/systemd/system/evim-adres.timer <<'EOF'
[Unit]
Description=Evim adres bekcisi
[Timer]
OnBootSec=20
OnUnitActiveSec=30
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload; systemctl enable --now evim-adres.timer >/dev/null 2>&1

# Kablo ayari (sabit adres, oncelikli)
nmcli connection delete "$KCON" >/dev/null 2>&1
nmcli connection add type ethernet con-name "$KCON" ifname "$ETH" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" \
  ipv4.dns "$DNS" ipv4.route-metric 100 ipv6.method auto connection.autoconnect yes connection.autoconnect-priority 10 >/dev/null

if [ "$(cat /sys/class/net/$ETH/carrier 2>/dev/null)" != "1" ]; then
  $BIN
  echo ""; echo ">>> KURULDU. Kablo su an takili gorunmuyor: adres $IP Wi-Fi'da. Kabloyu takinca kendiliginden kabloya gecer."
  exit 0
fi
$BIN
sleep 4
if ping -c 2 -W 3 "$GW" >/dev/null 2>&1 && ping -c 2 -W 4 1.1.1.1 >/dev/null 2>&1 && nmcli -t -f NAME connection show --active | grep -qxF "$KCON"; then
  HIZ=$(cat /sys/class/net/$ETH/speed 2>/dev/null)
  echo ""; echo ">>> TAMAM. Laptop artik KABLO ile bagli, adres ayni: $IP  (kablo hizi: ${HIZ:-?} Mbit)"
  echo ">>> Kabloyu cikarirsan adres ~10 sn icinde Wi-Fi'a gecer, takinca yine kabloya doner."
  exit 0
fi
echo "!!! Kablo ile baglanamadi, eski haline donuluyor."
systemctl disable --now evim-adres.timer >/dev/null 2>&1
rm -f "$DISP" "$BIN" /etc/systemd/system/evim-adres.service /etc/systemd/system/evim-adres.timer "$CONF"; systemctl daemon-reload
nmcli connection delete "$KCON" >/dev/null 2>&1
nmcli connection modify "$WCON" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" ipv4.dns "$DNS" ipv4.route-metric -1
nmcli connection up "$WCON"
exit 1
