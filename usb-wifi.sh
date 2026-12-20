#!/bin/bash
# USB Wi-Fi'ye gecis (Mert 2026-12-20, TP-Link TL-WN722N). Laptopun evdeki adresi (simdiki IP) aynen kalir:
# DJI kamera, FolderSync ve iPhone ayni adresi kullanmaya devam eder. Ic Wi-Fi kapatilir.
# Calistir: wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/usb-wifi.sh | sudo bash
# Geri almak: ... | sudo bash -s geri
set -u
IC=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="wifi" && $1!~/^wlx/ {print $1; exit}')
USB=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="wifi" && $1~/^wlx/ {print $1; exit}')
if [ "${1:-}" = "geri" ]; then
  CON=$(nmcli -t -f NAME,TYPE connection show | awk -F: '$2=="802-11-wireless" {print $1; exit}')
  nmcli connection modify "$CON" connection.interface-name "" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns ""
  nmcli device set "$IC" autoconnect yes; nmcli connection up "$CON" ifname "$IC"
  echo ">>> Eski haline dondu (ic Wi-Fi)."; exit 0
fi
[ -n "$USB" ] || { echo "!!! USB Wi-Fi bulunamadi. Takili mi?"; exit 1; }
[ -n "$IC" ] || { echo "!!! Ic Wi-Fi bulunamadi."; exit 1; }
CON=$(nmcli -g GENERAL.CONNECTION device show "$IC")
IP=$(nmcli -g IP4.ADDRESS device show "$IC" | head -1)
GW=$(nmcli -g IP4.GATEWAY device show "$IC")
DNS=$(nmcli -g IP4.DNS device show "$IC" | tr '\n' ' ' | sed 's/|/ /g;s/ *$//')
[ -n "$CON" ] && [ -n "$IP" ] && [ -n "$GW" ] || { echo "!!! Ic Wi-Fi bagli degil, bilgiler okunamadi."; exit 1; }
[ -n "$DNS" ] || DNS="$GW"
echo ">>> Ag: $CON  adres: $IP  modem: $GW"
echo ">>> USB Wi-Fi: $USB   ic Wi-Fi: $IC (kapatilacak)"
nmcli connection modify "$CON" connection.interface-name "$USB" ipv4.method manual ipv4.addresses "$IP" ipv4.gateway "$GW" ipv4.dns "$DNS" connection.autoconnect yes
nmcli device disconnect "$IC" >/dev/null 2>&1
nmcli device set "$IC" autoconnect no
if nmcli --wait 40 connection up "$CON" ifname "$USB"; then
  sleep 5
  if ping -c 2 -W 3 "$GW" >/dev/null 2>&1; then
    echo ""; echo ">>> TAMAM. Laptop artik USB Wi-Fi ile bagli, adres ayni: $IP"
    iw dev "$USB" link 2>/dev/null | grep -E "SSID|signal|tx bitrate"
    exit 0
  fi
fi
echo "!!! USB Wi-Fi baglanamadi, ic Wi-Fi'ye geri donuluyor."
nmcli connection modify "$CON" connection.interface-name "" ipv4.method auto ipv4.addresses "" ipv4.gateway "" ipv4.dns ""
nmcli device set "$IC" autoconnect yes
nmcli connection up "$CON" ifname "$IC"
exit 1
