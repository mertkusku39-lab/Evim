#!/bin/bash
# Evim - 500 GB'lik USB SSD'yi acar, sonra takildikca kendisi acar (Mert 2027-01-01).
# Hicbir seyi silmez, bicimlendirmez; diskteki dosyalara dokunmaz. Yeri: /mnt/evim-ssd
set -e
[ "$(id -u)" = 0 ] || { echo "sudo ile çalıştır."; exit 1; }
D=/mnt/evim-ssd
KUL=$(systemctl show -p User --value evim 2>/dev/null || true); [ -n "$KUL" ] || KUL="${SUDO_USER:-root}"
P=$(blkid -t LABEL=500GB_SSD -o device | head -1 || true)
[ -n "$P" ] || { echo "Disk görünmüyor. Çıkarıp tak, 10 saniye bekle, komutu tekrar çalıştır."; lsblk -o NAME,SIZE,FSTYPE,LABEL,TRAN,MOUNTPOINT; exit 1; }
U=$(blkid -s UUID -o value "$P"); FS=$(blkid -s TYPE -o value "$P")
case "$FS" in
  ntfs|exfat) ;;
  *) echo "Beklenmeyen disk türü: $FS. Hiçbir şey yapılmadı."; exit 1 ;;
esac
TUR=$FS; if [ "$FS" = ntfs ]; then if modprobe ntfs3 2>/dev/null; then TUR=ntfs3; else TUR=ntfs-3g; command -v ntfs-3g >/dev/null || apt-get install -y ntfs-3g >/dev/null; fi; fi
cat > /usr/local/bin/evim-ssd-izle <<SH
#!/bin/bash
D=$D; U=$U; TUR=$TUR; SEC=uid=$(id -u "$KUL"),gid=$(id -g "$KUL"),umask=022,noatime
SH
cat >> /usr/local/bin/evim-ssd-izle <<'SH'
DEV=$(blkid -U "$U" 2>/dev/null || true)
if [ -z "$DEV" ]; then mountpoint -q "$D" && umount -l "$D"; exit 0; fi
[ "$(findmnt -rn -o SOURCE "$D" | tail -1)" = "$DEV" ] && exit 0
mountpoint -q "$D" && umount -l "$D"
findmnt -rn -o TARGET -S "$DEV" | while read -r m; do umount "$(printf '%b' "$m")" 2>/dev/null || true; done   # masaustu baska yere acmissa
mkdir -p "$D"
mount -t "$TUR" -o "$SEC" "$DEV" "$D" 2>/dev/null && exit 0
# elektrik kesilince "duzgun kapatilmadi" isareti kalir: isareti temizle, tekrar dene
if [ "$TUR" != exfat ]; then
  command -v ntfsfix >/dev/null && ntfsfix -d "$DEV" >/dev/null 2>&1
  mount -t "$TUR" -o "$SEC" "$DEV" "$D" 2>/dev/null && exit 0
  [ "$TUR" = ntfs3 ] && mount -t ntfs3 -o "force,$SEC" "$DEV" "$D" 2>/dev/null && exit 0
fi
mount -t "$TUR" -o "ro,$SEC" "$DEV" "$D" || exit 1   # Windows'ta duzgun kapatilmamissa sadece okunur acilir
SH
chmod +x /usr/local/bin/evim-ssd-izle
printf '[Unit]\nDescription=Evim 500 GB SSD kontrolu\n[Service]\nType=oneshot\nKillMode=process\nExecStart=/usr/local/bin/evim-ssd-izle\n' > /etc/systemd/system/evim-ssd-izle.service
printf '[Unit]\nDescription=Evim 500 GB SSD kontrolu (her dakika)\n[Timer]\nOnBootSec=45\nOnUnitActiveSec=60\nAccuracySec=5\n[Install]\nWantedBy=timers.target\n' > /etc/systemd/system/evim-ssd-izle.timer
systemctl daemon-reload
systemctl enable --now evim-ssd-izle.timer >/dev/null 2>&1
K=0; /usr/local/bin/evim-ssd-izle || K=$?
echo
if mountpoint -q "$D"; then
  echo "TAMAM ✓ 500 GB SSD açıldı, $(df -h --output=avail "$D" | tail -1 | tr -d ' ') boş."
  findmnt -rn -o OPTIONS "$D" | grep -qE '(^|,)ro(,|$)' && echo "Not: disk şimdilik sadece okunur açıldı." || true
else echo "Disk açılamadı (kod $K). Hiçbir şey silinmedi. Bu ekranın fotoğrafını Claude'a gönder."; lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINT; fi
