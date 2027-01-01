"""Burcin'in fotograflarinin ikinci kopyasi (Mert 2027-01-01): buyuk USB disk -> 500 GB SSD (/mnt/evim-ssd, ssd-bagla.sh).
Sadece kopyalar. Iki diskten de hicbir sey silmez: kaynakta silinen dosya kopyada kalir, degisen dosyanin eski hali de saklanir.
Her dosya yazildiktan sonra SSD'den geri okunup SHA-1 ile karsilastirilir. Evim ayri, dusuk oncelikli bir surec olarak calistirir."""
import hashlib
import json
import os
import sys
import time

KAYNAK_DISK, HEDEF_DISK = "/mnt/evim-disk", "/mnt/evim-ssd"
KLASORLER = ("Evim/Burçin fotograf yedekleri",)
HEDEF = "Evim fotograf kopyasi"
BOS_KALSIN = 10 * 1024 ** 3
TAZE = 3600          # sn: yeni gelen dosya once yerine dizilsin (iphone_ayla.py)
YARIM = ".evim-yarim"


def dosyalar(kok):
    def hata(e):
        raise e
    for dp, dns, fns in os.walk(kok, onerror=hata):
        dns[:] = sorted(d for d in dns if not d.startswith("."))
        for f in sorted(fns):
            if not f.startswith("."):
                yield os.path.join(dp, f)


def ayni(st, hedef):
    try:
        h = os.stat(hedef)
    except FileNotFoundError:
        return False
    return h.st_size == st.st_size and abs(h.st_mtime - st.st_mtime) <= 2


def ozet(yol):
    h = hashlib.sha1()
    with open(yol, "rb") as f:
        try:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)      # bellekten degil diskten okunsun
        except (AttributeError, OSError):
            pass
        while True:
            b = f.read(1 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)


def kopyala(kaynak, hedef, st, dinlen=lambda sn: None):
    os.makedirs(os.path.dirname(hedef), exist_ok=True)
    gec = os.path.join(os.path.dirname(hedef), YARIM)
    h = hashlib.sha1()
    with open(kaynak, "rb") as a, open(gec, "wb") as b:
        while True:
            t = time.time()
            x = a.read(4 << 20)
            if not x:
                break
            h.update(x)
            b.write(x)
            dinlen(time.time() - t)
        b.flush()
        os.fsync(b.fileno())
    os.utime(gec, (st.st_mtime, st.st_mtime))
    if os.path.getsize(gec) != st.st_size or ozet(gec) != h.hexdigest():
        os.remove(gec)
        raise OSError("yazilan dosya aynisi degil")
    if os.path.exists(hedef):      # kaynakta degismis: eski hali de kalir
        kok, uz = os.path.splitext(hedef)
        os.replace(hedef, "%s (eski %s)%s" % (kok, time.strftime("%Y%m%d-%H%M%S"), uz))
    os.replace(gec, hedef)


def sicaklik():
    en = 0
    try:
        for d in os.listdir("/sys/class/thermal"):
            if d.startswith("thermal_zone"):
                with open("/sys/class/thermal/%s/temp" % d) as f:
                    en = max(en, int(f.read()) / 1000)
    except (OSError, ValueError):
        pass
    return en


def calis(durum_yolu, kaynak_disk=KAYNAK_DISK, hedef_disk=HEDEF_DISK, takili=os.path.ismount, taze=TAZE, dinlenme=1.0):
    d = {"durum": "sayiliyor", "basla": int(time.time()), "n": 0, "b": 0, "hata_n": 0, "yeni": 0}
    try:
        with open(durum_yolu, encoding="utf-8") as f:
            d["son"] = json.load(f).get("son")
    except (OSError, ValueError):
        pass
    son_yaz = [0]

    def yaz(zorla=False):
        if zorla or time.time() - son_yaz[0] > 15:
            son_yaz[0] = time.time()
            d["t"] = int(time.time())
            with open(durum_yolu + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(durum_yolu + ".tmp", durum_yolu)

    sic = [0, 0]

    def dinlen(sn):
        if time.time() - sic[0] > 10:
            sic[:] = [time.time(), sicaklik()]
        time.sleep(min(20, sn * dinlenme * (6 if sic[1] >= 92 else 2 if sic[1] >= 88 else 1)))
        yaz()

    def bitir(durum, hata=None):
        d["durum"] = durum
        if hata:
            d["hata"] = hata
        yaz(True)
        return d

    if not takili(kaynak_disk) or not takili(hedef_disk):
        return bitir("disk_yok")
    try:
        L = []
        for k in KLASORLER:
            kok = os.path.join(kaynak_disk, k)
            for p in dosyalar(kok):
                st = os.stat(p)
                if not st.st_size or 0 <= time.time() - st.st_ctime < taze:
                    continue
                L.append((p, os.path.join(hedef_disk, HEDEF, os.path.relpath(p, kaynak_disk)), st))
        d.update(durum="kopya", toplam_n=len(L), toplam_b=sum(x[2].st_size for x in L))
        yaz(True)
        for p, h, st in L:
            if not takili(kaynak_disk) or not takili(hedef_disk):
                return bitir("disk_yok")
            if not ayni(st, h):
                sv = os.statvfs(hedef_disk)
                if sv.f_bavail * sv.f_frsize < BOS_KALSIN + st.st_size:
                    return bitir("hata", "SSD doldu")
                try:
                    kopyala(p, h, st, dinlen)
                    d["yeni"] += 1
                except FileNotFoundError:
                    if os.path.exists(p):
                        raise
                    continue      # o sirada yeri degisti, sonraki turda
                except OSError as e:
                    d["hata_n"] += 1
                    d["hata"] = "%s (%s)" % (type(e).__name__, e.errno or "okuma farkli")
                    if e.errno in (5, 30, 28) and d["hata_n"] >= 20 or e.errno == 30:      # disk gitti / salt okunur
                        return bitir("hata", "SSD'ye yazılamıyor" if e.errno == 30 else d["hata"])
                    continue
            d["n"] += 1
            d["b"] += st.st_size
            yaz()
        if not d["hata_n"]:
            d["son"] = int(time.time())
        return bitir("bitti" if not d["hata_n"] else "eksik")
    except OSError as e:
        return bitir("hata", "%s (%s)" % (type(e).__name__, e.errno))


if __name__ == "__main__":
    calis(sys.argv[1])
