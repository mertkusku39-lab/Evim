#!/bin/bash
# Evim - 64 GB'lik yedek diskini takilinca kendiliginden acar (Mert 2026-12-30).
# Hicbir seyi silmez, bicimlendirmez: sadece /etc/fstab'da kayitli /mnt/evim-yedek diskini her dakika kontrol edip baglar.
# Calistir:  wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/yedek-izle-kur.sh | sudo bash
set -e
[ "$(id -u)" = 0 ] || { echo "sudo ile çalıştır."; exit 1; }
cat > /usr/local/bin/evim-yedek-izle <<'SH'
#!/bin/bash
D=/mnt/evim-yedek
SATIR=$(grep -E "^[^#].*[[:space:]]$D[[:space:]]" /etc/fstab | head -1)
[ -n "$SATIR" ] || { echo "Disk kayıtlı değil."; exit 2; }
UUID=$(echo "$SATIR" | awk '{print $1}' | sed 's/^UUID=//')
DEV=$(blkid -U "$UUID" 2>/dev/null || true)
coz() { printf '%b' "${1//\\040/ }"; }
BAGLAR=$(awk -v d="$D" '$0 !~ /^#/ && $3 == "none" && index($1, d "/") == 1 {print $1 "\t" $2}' /etc/fstab)
birak() {
  while IFS=$'\t' read -r k h; do [ -n "$h" ] || continue; h=$(coz "$h"); if mountpoint -q "$h"; then umount -l "$h"; fi; done <<< "$BAGLAR"
  if mountpoint -q "$D"; then umount -l "$D"; fi
}
if [ -z "$DEV" ]; then birak; exit 0; fi
if ! mountpoint -q "$D" || [ "$(findmnt -rn -o SOURCE "$D" | tail -1)" != "$DEV" ]; then
  birak
  for m in $(findmnt -rn -o TARGET -S "$DEV" 2>/dev/null); do umount "$(printf '%b' "$m")" 2>/dev/null || true; done   # masaustu baska yere baglamissa
  mkdir -p "$D"
  mount "$D" 2>/dev/null || { e2fsck -p "$DEV" >/dev/null 2>&1; mount "$D" || exit 1; }   # aniden cikarilmissa once onar
  logger -t evim-yedek "64 GB disk baglandi"
fi
while IFS=$'\t' read -r k h; do
  [ -n "$h" ] || continue
  k=$(coz "$k"); h=$(coz "$h")
  if [ -d "$k" ] && [ -d "$h" ] && ! mountpoint -q "$h"; then mount --bind "$k" "$h"; fi
done <<< "$BAGLAR"
exit 0
SH
chmod +x /usr/local/bin/evim-yedek-izle
cat > /etc/systemd/system/evim-yedek-izle.service <<'U'
[Unit]
Description=Evim 64 GB disk kontrolu
[Service]
Type=oneshot
ExecStart=/usr/local/bin/evim-yedek-izle
U
cat > /etc/systemd/system/evim-yedek-izle.timer <<'U'
[Unit]
Description=Evim 64 GB disk kontrolu (her dakika)
[Timer]
OnBootSec=40
OnUnitActiveSec=60
AccuracySec=5
[Install]
WantedBy=timers.target
U
systemctl daemon-reload
systemctl enable --now evim-yedek-izle.timer >/dev/null 2>&1
K=0; /usr/local/bin/evim-yedek-izle || K=$?
echo
if mountpoint -q /mnt/evim-yedek; then echo "TAMAM ✓ 64 GB disk açıldı, $(df -h --output=avail /mnt/evim-yedek | tail -1 | tr -d ' ') boş. Bundan sonra takınca 1 dakikada kendisi açılır."
elif [ "$K" = 0 ]; then echo "Kurulum tamam ama disk şu an görünmüyor. Çıkarıp tak, 1 dakika bekle."
else echo "Disk açılamadı (kod $K). Hiçbir şey silinmedi. Bu ekranın fotoğrafını Claude'a gönder."; lsblk -o NAME,SIZE,FSTYPE,LABEL,UUID,MOUNTPOINT; grep evim-yedek /etc/fstab || true; fi
