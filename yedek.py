"""Gece yedegi (Mert 2026-12-26): 64 GB'lik ayri USB diske notlar, ayarlar ve enerji kayitlari.
Disk /mnt/evim-yedek'e baglanir (yedek-diski.sh). Her gece 03:00'ten sonra tarihli bir zip yazilir, son 30 gun ile her ayin
ilk yedegi (12 ay) kalir. Fotograflar, kamera kayitlari ve sifreli klasor yedege girmez."""
import os
import re
import time
import zipfile

YER = "/mnt/evim-yedek"
IKINCI = "/mnt/evim-disk"      # Mert 2026-12-29: 64 GB'lik disk cikinca yedek buyuk USB diskte kendi klasorune yazilir; oteki dosyalara dokunulmaz
KLASOR = "Evim yedek"
ATLA_KLASOR = {"dosyalar", "dosyalar_cop", "dosyalar_kucuk", "rapor_kare", "kayitlar", "koy3d", "ev3d", "ev3dk"}
ATLA_SON = (".onnx", ".tmp", ".yedek", "samsung_bul.json", "yuz.json")      # samsung_bul: hesabin kalici izni laptoptan disari kopyalanmaz
AD = re.compile(r"^evim-(\d{4})-(\d{2})-(\d{2})\.zip$")
GUN, AY = 30, 12
ENCOK = 2 * 1024 ** 3   # butun yedekler toplami (Mert: "cok yer kaplayacak seyler yapma"); dolunca en eskisi silinir
durum = {"hata": None}


def takili():
    """64 GB'lik yedek diski takili mi."""
    return os.path.ismount(YER)


def yer():
    """Yedegin yazilacagi disk: once yedek diski, yoksa buyuk USB disk, o da yoksa None."""
    return YER if takili() else IKINCI if os.path.isdir(YER) and os.path.ismount(IKINCI) else None


def klasor():
    return os.path.join(yer() or YER, KLASOR)


def liste():
    try:
        return sorted(f for f in os.listdir(klasor()) if AD.match(f))
    except OSError:
        return []


def bilgi():
    """Dosyalarim'daki satir icin: None = yedek diski hic kurulmamis."""
    if not yer():
        return {"yok": True} if os.path.isdir(YER) else None
    son = (liste() or [None])[-1]
    out = {"hata": durum["hata"], "ikinci": not takili()}
    if son:
        p = os.path.join(klasor(), son)
        try:
            out.update(son=int(os.path.getmtime(p)), boyut=os.path.getsize(p), adet=len(liste()))
        except OSError:
            pass
    return out


def al(kok, gun, atla_yol=lambda p: False):
    """kok = Evim klasoru, gun = 'YYYY-AA-GG'. Once .yarim dosyaya yazar, saglamsa adini verir."""
    hedef = klasor()
    os.makedirs(hedef, exist_ok=True)
    son, gec = os.path.join(hedef, f"evim-{gun}.zip"), os.path.join(hedef, ".yarim.zip")
    veri = os.path.join(kok, "veri")
    try:
        with zipfile.ZipFile(gec, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            for ad in ("config.json", "energy_log.json", "fiyat.json"):
                if os.path.exists(os.path.join(kok, ad)):
                    z.write(os.path.join(kok, ad), ad)
            for dp, dns, fns in os.walk(veri):
                if dp == veri:
                    dns[:] = [d for d in dns if d not in ATLA_KLASOR]
                dns[:] = [d for d in dns if not atla_yol(os.path.join(dp, d))]
                for f in fns:
                    if f.endswith(ATLA_SON):
                        continue
                    p = os.path.join(dp, f)
                    try:
                        z.write(p, os.path.relpath(p, kok).replace(os.sep, "/"))
                    except FileNotFoundError:      # tam o sirada yer degistiren dosya
                        pass
        with zipfile.ZipFile(gec) as z:
            bozuk = z.testzip()
            if bozuk or not z.namelist():
                raise OSError(f"yedek bozuk: {bozuk}")
        with open(gec, "rb+") as f:
            os.fsync(f.fileno())
        os.replace(gec, son)
    finally:
        if os.path.exists(gec):
            os.remove(gec)
    eskit()
    return son


def eskit(kls=None):
    """Son 30 yedek + her ayin ilk yedeginden 12 tane kalir. Sadece kendi yazdigi adlara dokunur."""
    kls, aylar = kls or klasor(), {}
    L = liste()
    for f in L:
        aylar.setdefault(f[:12], f)
    tut = set(L[-GUN:]) | {aylar[a] for a in sorted(aylar)[-AY:]}
    for f in L:
        if f not in tut:
            os.remove(os.path.join(kls, f))
    L = liste()
    while len(L) > 1 and sum(os.path.getsize(os.path.join(kls, f)) for f in L) > ENCOK:
        os.remove(os.path.join(kls, L.pop(0)))


def dongu(kok, simdi, atla_yol=lambda p: False, bekle=600):
    time.sleep(120)
    while True:
        try:
            if yer():
                t = simdi()
                gun = t.strftime("%Y-%m-%d")
                L = liste()
                if not L or (t.hour >= 3 and L[-1] < f"evim-{gun}.zip"):
                    al(kok, gun, atla_yol)
                    durum["hata"] = None
        except Exception as e:  # noqa: BLE001
            durum["hata"] = str(e)[:160]
        time.sleep(bekle)
