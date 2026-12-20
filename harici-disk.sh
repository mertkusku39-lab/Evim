#!/bin/bash
# Evim - Dosyalarim'daki bir klasoru USB harici diske tasir (Mert 2026-12-20).
# Klasor Dosyalarim'da ayni yerde gorunur; icerigi harici diskte durur (bind mount).
# Calistir:  wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/main/harici-disk.sh | sudo bash
# Baska ad:  ... | sudo bash -s "Klasor adi"
set -e
AD="${1:-Burçin yedekler 20.12.2026}"
ESKI_ARA="${2:-}"     # istege bagli: tasinacak eski klasorun adinin basi (or. "Burçin fotograf")
DISK_YER=/mnt/evim-disk

KUL=$(systemctl show -p User --value evim 2>/dev/null || true)
[ -z "$KUL" ] && KUL="${SUDO_USER:-$(logname 2>/dev/null || echo root)}"
EV="$(getent passwd "$KUL" | cut -d: -f6)/evim"
DD="$EV/veri/dosyalar"
[ -d "$EV" ] || { echo "Evim klasoru bulunamadi: $EV"; exit 1; }
UID_=$(id -u "$KUL"); GID_=$(id -g "$KUL")
sor() { local c; read -r -p "$1 (e/h): " c </dev/tty; [ "$c" = "e" ] || [ "$c" = "E" ]; }

echo "== USB diskler aranıyor =="
SECIM=""; BUYUK=0
while read -r ad tran tip; do
  [ "$tip" = "disk" ] && [ "$tran" = "usb" ] || continue
  while read -r p fs boy; do
    [ -n "$fs" ] || continue
    [ "$boy" -gt "$BUYUK" ] && { BUYUK=$boy; SECIM=$p; }
  done < <(lsblk -rpbno NAME,FSTYPE,SIZE "$ad" | awk 'NF==3')
done < <(lsblk -rpno NAME,TRAN,TYPE)
[ -n "$SECIM" ] || { echo "USB disk bulunamadı. Diski tak, 10 sn bekle, tekrar çalıştır."; lsblk -o NAME,SIZE,FSTYPE,TRAN,MOUNTPOINT; exit 1; }
FS=$(lsblk -no FSTYPE "$SECIM"); UUID=$(lsblk -no UUID "$SECIM"); ETK=$(lsblk -no LABEL "$SECIM")
echo "Bulunan: $SECIM  $(lsblk -no SIZE "$SECIM")  tür=$FS  etiket=$ETK"
echo "Klasör: \"$AD\"  (diskteki mevcut dosyalara dokunulmaz, Evim/ klasörü açılır)"
sor "Bu diski kullanayım mı?" || { echo "İptal."; exit 0; }

case "$FS" in
  ntfs)  if modprobe -n ntfs3 2>/dev/null; then TUR=ntfs3; SEC="uid=$UID_,gid=$GID_,umask=022,windows_names"
         else apt-get install -y ntfs-3g >/dev/null; TUR=ntfs-3g; SEC="uid=$UID_,gid=$GID_,umask=022"; fi ;;
  exfat) TUR=exfat; SEC="uid=$UID_,gid=$GID_,umask=022" ;;
  vfat)  TUR=vfat;  SEC="uid=$UID_,gid=$GID_,umask=022,utf8" ;;
  *)     TUR=$FS;   SEC="defaults" ;;
esac

# masaustunun kendiliginden bagladigi yeri birak
for m in $(lsblk -rno MOUNTPOINT "$SECIM"); do [ "$m" != "$DISK_YER" ] && umount "$m" || true; done
mkdir -p "$DISK_YER"
cp /etc/fstab /etc/fstab.evim-yedek
grep -v "evim-disk" /etc/fstab.evim-yedek > /etc/fstab
echo "UUID=$UUID $DISK_YER $TUR $SEC,nofail,x-systemd.device-timeout=10s 0 0" >> /etc/fstab
systemctl daemon-reload
mountpoint -q "$DISK_YER" || mount "$DISK_YER" || {
  if [ "$TUR" = "ntfs3" ]; then
    echo "ntfs3 olmadı, ntfs-3g deneniyor..."; apt-get install -y ntfs-3g >/dev/null
    sed -i "s| $DISK_YER ntfs3 | $DISK_YER ntfs-3g |; s|,windows_names||" /etc/fstab; systemctl daemon-reload; mount "$DISK_YER"
  else exit 1; fi; }
mountpoint -q "$DISK_YER" || { echo "Disk bağlanamadı."; cp /etc/fstab.evim-yedek /etc/fstab; exit 1; }
echo "Disk bağlandı: $DISK_YER"

# ad tam yazilmadiysa ayni basla baslayan mevcut klasoru kullan (or. "Burçin fotograf")
if [ ! -d "$DD/$AD" ]; then
  for k in "$DD/$AD"*; do [ -d "$k" ] && { AD=$(basename "$k"); break; }; done
fi
H="$DISK_YER/Evim/$AD"; L="$DD/$AD"
# baska (bos) harici disk klasorlerini kaldir: Mert 2026-12-21 "üsttekini yok et"
while IFS= read -r m; do
  case "$m" in "$DD"/*) ;; *) continue ;; esac
  [ "$m" = "$L" ] && continue
  if [ -z "$(ls -A "$m" 2>/dev/null)" ]; then
    kaynak="$DISK_YER/Evim/$(basename "$m")"
    umount "$m" && rmdir "$m" && echo "Boş klasör kaldırıldı: $(basename "$m")"
    rmdir "$kaynak" 2>/dev/null || true
  else
    echo "UYARI: $(basename "$m") boş değil, dokunulmadı."
  fi
done < <(findmnt -ln -o TARGET | grep -F "$DD/" || true)
mkdir -p "$H"; chown -R "$KUL:" "$DISK_YER/Evim" 2>/dev/null || true
command -v rsync >/dev/null || apt-get install -y rsync >/dev/null
systemctl stop evim || true

# daha once yerel olan ayni adli klasor + iPhone yukleme klasoru diske tasinir, link bozulmaz
ESKI=$(python3 - "$EV" "$AD" "$ESKI_ARA" <<'PY'
import json, os, sys
ev, ad, ara = sys.argv[1], sys.argv[2], sys.argv[3]
dd = os.path.join(ev, "veri", "dosyalar")
p = os.path.join(ev, "veri", "dosyalar_oto.json")
try: d = json.load(open(p, encoding="utf-8"))
except Exception: d = {}
if ara:
    eski = sorted(k for k in os.listdir(dd) if k.startswith(ara) and k != ad and os.path.isdir(os.path.join(dd, k)))[:1]
else:
    eski = sorted({v.get("yol") for v in d.values() if v.get("yol") and v.get("yol") != ad and "/" not in v.get("yol")})
if len(eski) == 1 and os.path.isdir(os.path.join(dd, eski[0])):
    for v in d.values():
        if v.get("yol") == eski[0]: v["yol"] = ad
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(eski[0])
PY
)
for kaynak in "$L" ${ESKI:+"$DD/$ESKI"}; do
  if [ -d "$kaynak" ] && ! mountpoint -q "$kaynak"; then
    echo "Taşınıyor: $kaynak -> disk"
    rsync -rt --remove-source-files "$kaynak/" "$H/"
    find "$kaynak" -mindepth 1 -type d -empty -delete
  fi
done
[ -n "$ESKI" ] && [ "$DD/$ESKI" != "$L" ] && rmdir "$DD/$ESKI" 2>/dev/null && echo "iPhone linki artık \"$AD\" klasörüne yüklüyor."
mkdir -p "$L"; chown "$KUL:" "$L"

KAC() { printf '%s' "$1" | sed 's/ /\\040/g'; }
echo "$(KAC "$H") $(KAC "$L") none bind,nofail,x-systemd.requires-mounts-for=$DISK_YER 0 0" >> /etc/fstab
systemctl daemon-reload
mountpoint -q "$L" || mount --bind "$H" "$L"
systemctl start evim || true

echo
mountpoint -q "$L" && echo "TAMAM ✓  \"$AD\" klasörü harici diskte." || echo "HATA: klasör bağlanamadı"
df -h "$DISK_YER" | tail -1 | awk '{print "Harici disk: " $3 " dolu, " $4 " boş"}'
echo "Disk hep takılı kalsın; laptop yeniden açılınca kendiliğinden bağlanır."
