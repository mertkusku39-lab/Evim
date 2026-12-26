"""iPhone'daki butun foto ve videolari kabloyla USB diske kopyalar (Mert 2026-12-26: telefon dolu, silmeden once kopya).
iphone-kopya.sh telefonu SALT OKUNUR baglar ve bunu arka planda baslatir. Telefonda hicbir sey degismez ve silinmez.
Yarida kalirsa ayni komutla kaldigi yerden devam eder. Durum: veri/iphone_kopya.json"""
import hashlib
import json
import os
import re
import sys
import time

KAYNAK, HEDEF, DURUM = sys.argv[1:4]
PARCA = 4 << 20
YER_PAYI = 5 * 10 ** 9     # hedefte en az bu kadar bos kalsin
d = {"durum": "liste", "basladi": int(time.time()), "dosya": 0, "toplam_dosya": 0, "b": 0, "toplam_b": 0, "atlanan": 0, "hata": [], "hatali": 0}
_son = [0.0]


def yaz(zorla=False):
    if not zorla and time.time() - _son[0] < 4:
        return
    _son[0] = time.time()
    d["t"] = int(time.time())
    with open(DURUM + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.chmod(DURUM + ".tmp", 0o644)
    os.replace(DURUM + ".tmp", DURUM)


def listele():
    """[(kaynak yolu, hedefteki yol, boyut, zaman)]: DCIM'in tamami + duzenlenmis fotograflarin son hali."""
    L, hatalar = [], []
    for dp, dns, fns in os.walk(os.path.join(KAYNAK, "DCIM"), onerror=lambda e: hatalar.append(str(e))):
        dns[:] = sorted(x for x in dns if not x.startswith("."))
        for f in sorted(fns):
            if not f.startswith("."):
                L.append((os.path.join(dp, f), os.path.relpath(os.path.join(dp, f), os.path.join(KAYNAK, "DCIM"))))
    mut = os.path.join(KAYNAK, "PhotoData", "Mutations", "DCIM")
    for dp, dns, fns in os.walk(mut):
        for f in fns:
            m = re.match(r"FullSizeRender\.(\w+)$", f)
            if m:
                p = os.path.relpath(dp, mut).split(os.sep)      # 100APPLE/IMG_0001/Adjustments
                L.append((os.path.join(dp, f), os.path.join("Duzenlenmis", p[0], (p[1] if len(p) > 1 else "foto") + "." + m.group(1))))
    out = []
    for k, h in L:
        st = os.stat(k)
        out.append((k, h, st.st_size, st.st_mtime))
    if hatalar:
        raise OSError(hatalar[0])
    return out


def oku_ozet(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        while True:
            b = f.read(PARCA)
            if not b:
                return h.hexdigest()
            h.update(b)


def kopyala(k, h, boy, zaman):
    os.makedirs(os.path.dirname(h), exist_ok=True)
    gec, oz, n = h + ".yarim", hashlib.sha1(), 0
    with open(k, "rb") as a, open(gec, "wb") as b:
        while True:
            p = a.read(PARCA)
            if not p:
                break
            b.write(p)
            oz.update(p)
            n += len(p)
            d["b"] += len(p)
            yaz()
        b.flush()
        os.fsync(b.fileno())
        os.posix_fadvise(b.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)   # kontrol onbellekten degil diskten okusun
    if n != boy or oku_ozet(gec) != oz.hexdigest():
        d["b"] -= n
        os.remove(gec)
        raise ValueError(f"kopya asılla aynı çıkmadı ({n} / {boy})")
    os.utime(gec, (zaman, zaman))
    os.replace(gec, h)
    return oz.hexdigest()


def main():
    yaz(True)
    L = listele()
    d.update(durum="kopya", toplam_dosya=len(L), toplam_b=sum(x[2] for x in L))
    kayit = os.path.join(HEDEF, ".kopya-kaydi.json")      # {hedef: [boyut, sha1]}: sadece dogrulanmis olanlar
    os.makedirs(HEDEF, exist_ok=True)
    try:
        with open(kayit, encoding="utf-8") as f:
            tamam = json.load(f)
    except (OSError, ValueError):
        tamam = {}

    def kaydet():
        with open(kayit + ".tmp", "w", encoding="utf-8") as f:
            json.dump(tamam, f)
        os.replace(kayit + ".tmp", kayit)
    eksik = sum(x[2] for x in L if (tamam.get(x[1]) or [0])[0] != x[2])
    st = os.statvfs(HEDEF)
    if eksik + YER_PAYI > st.f_bavail * st.f_frsize:
        d.update(durum="durdu", neden=f"USB diskte yer yetmiyor: {eksik // 10**9} GB gerekli")
        return yaz(True)
    son, ustuste = time.time(), 0
    for k, ad, boy, zaman in L:
        h = os.path.join(HEDEF, ad)
        try:
            if (tamam.get(ad) or [None])[0] == boy and os.path.exists(h) and os.path.getsize(h) == boy:
                d["atlanan"] += 1
                d["b"] += boy
            else:
                tamam[ad] = [boy, kopyala(k, h, boy, zaman)]
            d["dosya"] += 1
            ustuste = 0
        except (OSError, ValueError) as e:
            d["hatali"] += 1
            d["hata"] = (d["hata"] + [f"{ad}: {e}"[:160]])[-20:]
            ustuste += 1
            if ustuste >= 5 or not os.path.isdir(os.path.join(KAYNAK, "DCIM")):
                kaydet()
                d.update(durum="durdu", neden="telefonla bağlantı koptu")
                return yaz(True)
        if time.time() - son > 30:
            son = time.time()
            kaydet()
        yaz()
    kaydet()
    # son kontrol: telefondaki her dosya diskte ayni boyutta duruyor mu
    yok = [ad for _, ad, boy, _ in listele() if not os.path.exists(os.path.join(HEDEF, ad)) or os.path.getsize(os.path.join(HEDEF, ad)) != boy]
    d.update(durum="bitti" if not yok else "eksik", eksik=len(yok), eksikler=yok[:20], bitti=int(time.time()))
    yaz(True)


try:
    main()
except Exception as e:  # noqa: BLE001
    d.update(durum="durdu", neden=str(e)[:200])
    yaz(True)
    sys.exit(1)
