#!/bin/bash
# Evim - USB harici diski kendiliginden bagli tutar (Mert 2026-12-22).
# Disk sonradan takilirsa / elektrik gidip gelirse her dakika kontrol eder ve yeniden baglar.
# Disk cikarilirsa bagi kaldirir (yuklemeler laptop diskine duser), disk gelince onlari diske tasir.
# Calistir:  wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/disk-izle-kur.sh | sudo bash
set -e
cat > /usr/local/bin/evim-disk-izle <<'SH'
#!/bin/bash
D=/mnt/evim-disk
SATIR=$(grep -E "^[^#].*[[:space:]]$D[[:space:]]" /etc/fstab | head -1)
[ -n "$SATIR" ] || exit 0
UUID=$(echo "$SATIR" | awk '{print $1}' | sed 's/^UUID=//')
DEV=$(blkid -U "$UUID" 2>/dev/null || true)
coz() { printf '%b' "${1//\\040/ }"; }
BAGLAR=$(awk -v d="$D" '$0 !~ /^#/ && $3 == "none" && index($1, d "/") == 1 {print $1 "\t" $2}' /etc/fstab)

if [ -z "$DEV" ]; then
  # disk yok: eski baglari birak ki Dosyalarim hata vermesin
  while IFS=$'\t' read -r k h; do [ -n "$h" ] || continue; h=$(coz "$h"); mountpoint -q "$h" && umount -l "$h"; done <<< "$BAGLAR"
  mountpoint -q "$D" && umount -l "$D"
  exit 0
fi

# disk var: bagli degilse (ya da masaustu baska yere baglamissa) bagla
if ! mountpoint -q "$D" || [ "$(findmnt -rn -o SOURCE "$D" | head -1)" != "$DEV" ]; then
  mountpoint -q "$D" && umount -l "$D"
  for m in $(findmnt -rn -o TARGET -S "$DEV" 2>/dev/null); do umount "$m" 2>/dev/null || true; done
  if ! mount "$D" 2>/dev/null; then
    # elektrik kesilince NTFS "kirli" kalir, ntfs3 baglamaz: isareti temizle, tekrar dene
    if [ "$(blkid -o value -s TYPE "$DEV")" = "ntfs" ] && command -v ntfsfix >/dev/null; then
      ntfsfix -d "$DEV" >/dev/null 2>&1 || true
      logger -t evim-disk "ntfsfix -d calisti"
    fi
    mount "$D" || exit 1
  fi
  logger -t evim-disk "USB disk yeniden baglandi"
fi
while IFS=$'\t' read -r k h; do
  [ -n "$h" ] || continue
  k=$(coz "$k"); h=$(coz "$h")
  mkdir -p "$k" "$h"
  if ! mountpoint -q "$h"; then
    # disk yokken laptopa dusen dosyalari diske tasi
    if [ -n "$(ls -A "$h" 2>/dev/null)" ]; then
      rsync -rt --remove-source-files "$h/" "$k/" 2>/dev/null || true
      find "$h" -mindepth 1 -type d -empty -delete 2>/dev/null || true
    fi
    mount --bind "$k" "$h" && logger -t evim-disk "klasor baglandi: $h"
  fi
done <<< "$BAGLAR"
SH
chmod +x /usr/local/bin/evim-disk-izle
command -v rsync >/dev/null || apt-get install -y rsync >/dev/null
command -v ntfsfix >/dev/null || apt-get install -y ntfs-3g >/dev/null

cat > /etc/systemd/system/evim-disk-izle.service <<'U'
[Unit]
Description=Evim USB disk kontrolu
[Service]
Type=oneshot
ExecStart=/usr/local/bin/evim-disk-izle
U
cat > /etc/systemd/system/evim-disk-izle.timer <<'U'
[Unit]
Description=Evim USB disk kontrolu (her dakika)
[Timer]
OnBootSec=30
OnUnitActiveSec=60
AccuracySec=5
[Install]
WantedBy=timers.target
U
systemctl daemon-reload
systemctl enable --now evim-disk-izle.timer >/dev/null
/usr/local/bin/evim-disk-izle || true
echo
if findmnt /mnt/evim-disk >/dev/null; then echo "TAMAM ✓  USB disk bağlı. Artık her dakika kendiliğinden kontrol ediliyor."
else echo "Kurulum tamam ✓ ama USB disk şu an bulunamadı. Diski tak, 1 dakika içinde kendiliğinden bağlanır."; fi
findmnt | grep evim-disk || true
