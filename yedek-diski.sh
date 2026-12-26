#!/bin/bash
# Evim - gece yedegi + annemin babamin fotograflari icin disk (fotograflar Dosyalarim'da ayri klasorde gorunur).
# Evim - 40-80 GB'lik USB diski SILIP gece yedegi diski yapar (Mert 2026-12-26). Baska hicbir diske dokunmaz:
# sistem diski, /mnt/evim-disk (Burçin'in fotograflari) ve boyutu tutmayan diskler elenir; tek aday yoksa durur.
set -euo pipefail
YER=/mnt/evim-yedek; ENAZ=${ENAZ:-40000000000}; ENCOK=${ENCOK:-80000000000}
[ "$(id -u)" = 0 ] || { echo "sudo ile çalıştır."; exit 1; }
for k in lsblk wipefs sfdisk mkfs.ext4 blkid; do command -v $k >/dev/null || { echo "$k eksik, hiçbir şey silinmedi."; exit 1; }; done
KUL=$(systemctl show -p User --value evim 2>/dev/null || true); [ -n "$KUL" ] || KUL="${SUDO_USER:-root}"
FOTO="Annem babam fotoğraflar"; DD="$(getent passwd "$KUL" | cut -d: -f6)/evim/veri/dosyalar"
[ -d "$DD" ] || { echo "Dosyalarım klasörü bulunamadı: $DD. Hiçbir şey silinmedi."; exit 1; }
[ -z "$(ls -A "$DD/$FOTO" 2>/dev/null)" ] || mountpoint -q "$DD/$FOTO" || { echo "\"$FOTO\" klasörü zaten var ve dolu. Hiçbir şey silinmedi."; exit 1; }

korunan() {   # bu diskte kullanilan bir yer var mi? (/media altindaki kendiliginden baglanan yerler haric)
  local d=$1 m u
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    case "$m" in /media/*|/run/media/*) ;; *) return 0 ;; esac
  done < <(lsblk -rno MOUNTPOINT "$d")
  while IFS= read -r u; do   # fstab'da kayitli disk (takili ama bagli olmasa bile)
    [ -n "$u" ] && grep -v "^#" /etc/fstab | grep -v " $YER " | grep -qF "$u" && return 0
  done < <(lsblk -rno UUID "$d")
  return 1
}
ADAY=()
while read -r ad boy tran tip; do
  [ "$tip" = disk ] && [ "$tran" = usb ] || continue
  [ "$boy" -ge "$ENAZ" ] && [ "$boy" -le "$ENCOK" ] || continue
  korunan "$ad" && { echo "$ad kullanımda, atlandı."; continue; }
  ADAY+=("$ad")
done < <(lsblk -dbrpno NAME,SIZE,TRAN,TYPE)
if [ ${#ADAY[@]} -ne 1 ]; then
  echo "Silinecek tek bir 64 GB USB disk bulunamadı (${#ADAY[@]} aday). Hiçbir şey silinmedi."
  lsblk -o NAME,SIZE,MODEL,FSTYPE,LABEL,TRAN,MOUNTPOINT; exit 1
fi
D=${ADAY[0]}
echo; echo "SİLİNECEK DİSK:"; lsblk -o NAME,SIZE,MODEL,FSTYPE,LABEL,MOUNTPOINT "$D"; echo
read -r -p "İçindeki her şey silinecek, geri gelmez. Onaylıyorsan büyük harfle SIL yaz: " c </dev/tty
[ "$c" = SIL ] || [ "$c" = SİL ] || { echo "İptal. Hiçbir şey silinmedi."; exit 0; }
for p in $(lsblk -rpno NAME "$D"); do   # aygit adiyla birak: yer adinda bosluk/Turkce harf olabilir ("Sistem Ayrıldı")
  while findmnt -rno TARGET -S "$p" >/dev/null 2>&1; do umount "$p" || { echo "$p bırakılamadı (açık pencereleri kapat). Hiçbir şey silinmedi."; exit 1; }; done
done
for p in $(lsblk -rpno NAME "$D" | tac); do wipefs -aq "$p"; done
echo 'label: gpt
type=linux' | sfdisk -q "$D"; udevadm settle; sleep 1
P=$(lsblk -rpno NAME,TYPE "$D" | awk '$2=="part"{print $1;exit}'); [ -n "$P" ] || { echo "Bölüm açılamadı."; exit 1; }
mkfs.ext4 -q -F -m 0 -L EVIM-YEDEK "$P"; udevadm settle
U=$(blkid -s UUID -o value "$P"); [ -n "$U" ] || { echo "Disk kimliği okunamadı."; exit 1; }
cp /etc/fstab /etc/fstab.evim-yedek2
KAC() { printf '%s' "$1" | sed 's/ /\\040/g'; }
{ grep -v " $YER " /etc/fstab.evim-yedek2 | grep -vF "$YER/" || true; } > /etc/fstab
echo "UUID=$U $YER ext4 defaults,noatime,nofail,x-systemd.device-timeout=10s 0 2" >> /etc/fstab
mkdir -p "$YER"; systemctl daemon-reload; mountpoint -q "$YER" || mount "$YER"
mkdir -p "$YER/Evim yedek"; chown "$KUL:" "$YER" "$YER/Evim yedek"; chmod 700 "$YER/Evim yedek"
mkdir -p "$YER/$FOTO/Annem" "$YER/$FOTO/Babam"; chown -R "$KUL:" "$YER/$FOTO"
mkdir -p "$DD/$FOTO"; mountpoint -q "$DD/$FOTO" || { chown root: "$DD/$FOTO"; chmod 555 "$DD/$FOTO"; }   # disk takili degilken fotograflar laptopa dolmasin
echo "$(KAC "$YER/$FOTO") $(KAC "$DD/$FOTO") none bind,nofail,x-systemd.requires-mounts-for=$YER 0 0" >> /etc/fstab
systemctl daemon-reload; mountpoint -q "$DD/$FOTO" || mount --bind "$YER/$FOTO" "$DD/$FOTO"
echo; echo "TAMAM ✓ Yedek diski hazır: $(df -h --output=avail "$YER" | tail -1 | tr -d ' ') boş. İlk yedek 10-15 dakika içinde alınır."
