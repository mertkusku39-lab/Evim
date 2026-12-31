#!/bin/bash
# Evim'in USB'ye takilan ESP32 karta program yukleyebilmesi icin izin. Kullanim: sudo bash usb-izin.sh
set -e
KUL=$(systemctl show -p User --value evim.service)
[ -n "$KUL" ] || { echo "Evim servisi bulunamadi"; exit 1; }
usermod -aG dialout "$KUL"
systemctl restart evim.service
echo "Tamam. Karti takabilirsin."
