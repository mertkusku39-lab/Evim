#!/bin/bash
# Laptopu kabloya tasi (Mert 2026-12-22: "Ethernet'le modeme bagladim, alisverisi hizlandiralim").
# Laptopun evdeki sabit adresi (simdi Wi-Fi'da, orn. 192.168.1.173) KABLOYA tasinir: tabletler, FolderSync, iPhone,
# DJI kamera ayni adresi kullanmaya devam eder ama veri artik kablodan gider. Wi-Fi yedek olarak acik kalir
# (modemden kendi adresini alir; kablo cikarsa internet ve Tailscale Wi-Fi'dan devam eder).
# Calistir:  wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/kablo.sh | sudo bash
# Geri al:   ... | sudo bash -s geri
set -u
KCON="Evim kablo"
ETH=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="ethernet" {print $1; exit}')
WCON=$(nmcli -t -f NAME,TYPE connection show | awk -F: '$2=="802-11-wireless" {print $1; exit}')
WDEV=$(nmcli -t -f DEVICE,TYPE,STATE device | awk -F: '$2=="wifi" && $3=="connected" {print $1; exit}')

if [ "${1:-}" = "geri" ]; then
  IP=$(nmcli -g ipv4.addresses connection show "$KCON" 2>/dev/null)
  GW=$(nmcli -g ipv4.gateway connection show "$KCON" 2>/dev/null)
  DNS=$(nmcli -g ipv4.dns connection show "$KCON" 2>/dev/null | tr ',' ' ')
  nmcli connection delete "$KCON" >/dev/null 2>&1
  if [ -n "$IP" ] && [ -n "$WCON" ]; then
    nmcli connection modify "$WCON" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" ipv4.dns "${DNS:-$GW}" ipv4.route-metric -1
    nmcli connection up "$WCON" >/dev/null 2>&1
  fi
  echo ">>> Eski haline dondu: adres ${IP:-?} yine Wi-Fi'da."; exit 0
fi

[ -n "$ETH" ] || { echo "!!! Kablolu ag karti bulunamadi."; exit 1; }
CARRIER=$(cat /sys/class/net/$ETH/carrier 2>/dev/null)
[ "$CARRIER" = "1" ] || { echo "!!! Kablo takili gorunmuyor ($ETH). Kablonun iki ucunu da kontrol et, modemin sari LAN girisine takili olsun."; exit 1; }
[ -n "$WCON" ] || { echo "!!! Wi-Fi ayari bulunamadi."; exit 1; }

# Sabit adres: Wi-Fi ayarinda yaziliysa onu, yoksa Wi-Fi'nin su anki adresini kullan
IP=$(nmcli -g ipv4.addresses connection show "$WCON" | cut -d, -f1)
GW=$(nmcli -g ipv4.gateway connection show "$WCON")
DNS=$(nmcli -g ipv4.dns connection show "$WCON" | tr ',' ' ')
if [ -z "$IP" ] && [ -n "$WDEV" ]; then
  IP=$(nmcli -g IP4.ADDRESS device show "$WDEV" | head -1)
  GW=$(nmcli -g IP4.GATEWAY device show "$WDEV")
fi
[ -n "$IP" ] && [ -n "$GW" ] || { echo "!!! Laptopun evdeki adresi okunamadi."; exit 1; }
[ -n "$DNS" ] || DNS="1.1.1.1 8.8.8.8"
echo ">>> Adres: $IP  modem: $GW  kablo: $ETH  Wi-Fi: $WCON"

# 1) Wi-Fi adresini birakir, modemden baska adres alir (yedek, daha dusuk oncelik)
nmcli connection modify "$WCON" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns "1.1.1.1 8.8.8.8" ipv4.ignore-auto-dns yes ipv4.route-metric 600 connection.interface-name ""
nmcli connection up "$WCON" >/dev/null 2>&1 &
# 2) Kablo eski adresi alir
nmcli connection delete "$KCON" >/dev/null 2>&1
nmcli connection add type ethernet con-name "$KCON" ifname "$ETH" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" \
  ipv4.dns "$DNS" ipv4.route-metric 100 ipv6.method auto connection.autoconnect yes connection.autoconnect-priority 10 >/dev/null
sleep 3
if nmcli --wait 30 connection up "$KCON" >/dev/null && sleep 4 && ping -c 2 -W 3 "$GW" >/dev/null 2>&1 && ping -c 2 -W 4 1.1.1.1 >/dev/null 2>&1; then
  wait
  HIZ=$(cat /sys/class/net/$ETH/speed 2>/dev/null)
  echo ""; echo ">>> TAMAM. Laptop artik KABLO ile bagli, adres ayni: $IP  (kablo hizi: ${HIZ:-?} Mbit)"
  echo ">>> Wi-Fi yedek olarak acik. Kablo cikarsa internet Wi-Fi'dan devam eder."
  [ "${HIZ:-0}" = "100" ] && echo ">>> Not: kablo 100 Mbit'te calisiyor (laptopun karti bu kadar destekliyor olabilir)."
  exit 0
fi
echo "!!! Kablo ile baglanamadi, eski haline donuluyor."
nmcli connection delete "$KCON" >/dev/null 2>&1
nmcli connection modify "$WCON" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" ipv4.dns "$DNS" ipv4.route-metric -1
nmcli connection up "$WCON"
exit 1
