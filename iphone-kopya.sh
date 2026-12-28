#!/bin/bash
# iPhone'daki butun foto ve videolari kabloyla USB diske kopyalar (Mert 2026-12-26). Telefona yazmaz, telefondan silmez.
# Calistir:  wget -qO- https://raw.githubusercontent.com/mertkusku39-lab/evim/<surum>/iphone-kopya.sh | sudo bash -s <surum>
set -e
KUL=$(systemctl show -p User --value evim 2>/dev/null || true)
[ -z "$KUL" ] && KUL="${SUDO_USER:-root}"
EV="$(getent passwd "$KUL" | cut -d: -f6)/evim"
YER=/mnt/iphone; DISK=/mnt/evim-disk; BIRIM=evim-iphone; DURUM="$EV/veri/iphone_kopya.json"
# Kopyalayan program komuttaki surumle gelir (Evim'in guncellenmesini beklemesin): ... | sudo bash -s <surum>
PROG=/usr/local/lib/evim-iphone/iphone_kopya.py
[[ "$1" =~ ^[0-9a-f]{40}$ ]] || { echo "Komut eksik kopyalanmış, tamamını tekrar yapıştır."; exit 1; }
mkdir -p "$(dirname $PROG)"
wget -qO $PROG.yeni "https://raw.githubusercontent.com/mertkusku39-lab/evim/$1/iphone_kopya.py" && python3 -m py_compile $PROG.yeni || { echo "Program indirilemedi, interneti kontrol edip tekrar dene."; exit 1; }
mv $PROG.yeni $PROG
mountpoint -q "$DISK" || { echo "USB disk ($DISK) takılı değil."; exit 1; }
if systemctl is-active -q $BIRIM; then echo "Kopyalama zaten sürüyor."; else
  if ! command -v ifuse >/dev/null || ! command -v idevicepair >/dev/null; then
    echo "Gerekli programlar kuruluyor (1-2 dakika)..."; apt-get update -qq </dev/null; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ifuse libimobiledevice-utils usbmuxd >/dev/null </dev/null
  fi
  systemctl start usbmuxd 2>/dev/null || true
  echo; echo "iPhone'u kabloyla laptopa tak ve kilidini aç."
  for i in $(seq 1 90); do [ -n "$(idevice_id -l 2>/dev/null)" ] && break; sleep 2; done
  [ -n "$(idevice_id -l 2>/dev/null)" ] || { echo "iPhone görünmüyor. Kabloyu çıkarıp tak, başka USB girişi dene, sonra aynı komutu tekrar çalıştır."; exit 1; }
  echo "iPhone bulundu. Telefonda \"Bu Bilgisayara Güvenilsin mi?\" çıkarsa GÜVEN'e bas ve parolayı gir."
  TAMAM=""
  for i in $(seq 1 60); do
    if idevicepair validate >/dev/null 2>&1 </dev/null || idevicepair pair >/dev/null 2>&1 </dev/null; then TAMAM=1; break; fi
    sleep 3
  done
  [ -n "$TAMAM" ] || { echo "Telefon izin vermedi:"; idevicepair pair || true; exit 1; }
  mkdir -p "$YER"; mountpoint -q "$YER" && { umount -l "$YER" || true; }
  ifuse -o ro,allow_other "$YER"
  [ -d "$YER/DCIM" ] || { echo "Telefon bağlandı ama fotoğraf klasörü görünmüyor. Kilidi açık mı? Tekrar dene."; umount -l "$YER"; exit 1; }
  HEDEF=$(find "$DISK/Evim" -maxdepth 1 -type d -name 'Bur*fotograf yedekleri' 2>/dev/null | head -1)
  [ -n "$HEDEF" ] || HEDEF=$(find "$DISK/Evim" -maxdepth 1 -type d -name '*fotograf yedekleri' 2>/dev/null | head -1)
  [ -n "$HEDEF" ] || HEDEF="$DISK/Evim"
  HEDEF="$HEDEF/iPhone kabloyla"
  echo "Kopyalanacak yer: $HEDEF"
  rm -f "$DURUM"
  systemctl reset-failed $BIRIM 2>/dev/null || true
  systemd-run -q --unit=$BIRIM -p Nice=10 -p "ExecStopPost=-/bin/umount -l $YER" -p "ExecStopPost=-/bin/chown -R $KUL: \"$HEDEF\"" /usr/bin/python3 $PROG "$YER" "$HEDEF" "$DURUM"
  echo "Kopyalama başladı. Bu pencereyi kapatabilirsin, arkada sürer. Kabloyu ÇIKARMA."
fi
# birkac dakika ilerleme goster
for i in $(seq 1 40); do
  sleep 3
  [ -f "$DURUM" ] || continue
  python3 - "$DURUM" <<'P' || true
import json,sys
d=json.load(open(sys.argv[1]));g=lambda b:f"{b/1e9:.1f} GB"
print("\r"+{"liste":"Fotoğraflar sayılıyor...","kopya":f"{d['dosya']} / {d['toplam_dosya']} dosya, {g(d['b'])} / {g(d['toplam_b'])}","bitti":"TAMAM: hepsi kopyalandı ve kontrol edildi.","eksik":f"Bitti ama {d.get('eksik')} dosya eksik.","durdu":"Durdu: "+d.get("neden","")}[d["durum"]]+"        ",end="",flush=True)
P
  systemctl is-active -q $BIRIM || break
done
echo
