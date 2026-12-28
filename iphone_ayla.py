"""Kabloyla kopyalanan iPhone fotograflarini cekim tarihine gore yil / ay klasorlerine tasir (Mert 2026-12-27: 100APPLE...181APPLE
klasorleri cok karisik). Sadece TASIR: hicbir dosya silinmez, ustune yazilmaz. Kopya bittikten sonra bir kez calisir, yeni kopyadan
sonra yeni gelenler icin yine calisir. Tasima listesi hedefteki .tasima.json'da durur: yarida kalirsa oradan surer, geri almaya da yarar.
.kopya-kaydi.json'a yeni yer yazilir, boylece kablo kopyasi tekrar calisinca ayni dosyalari yeniden kopyalamaz."""
import json
import os
import re
import time

AYLAR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
_VIDEO = (".mov", ".mp4", ".m4v", ".3gp")
_TARIH = re.compile(rb"(?<!\d)((?:19|20)\d\d)[:-](\d\d)[:-](\d\d)[ T](\d\d):\d\d:\d\d")
_ELMA = re.compile(rb"((?:19|20)\d\d)-(\d\d)-(\d\d)T(\d\d):\d\d:\d\d[+-]\d\d")


def _json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _yaz(p, v):
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(p + ".tmp", p)


def _gecerli(y, a, g=1):
    return 1995 <= y <= time.gmtime().tm_year + 1 and 1 <= a <= 12 and 1 <= g <= 31 and (y, a) <= time.localtime(time.time() + 86400)[:2]


def _moov(p):
    """Videonun bilgi kutusu (dosyanin tamami okunmaz)."""
    with open(p, "rb") as f:
        boy, yer = os.fstat(f.fileno()).st_size, 0
        while yer + 8 <= boy:
            f.seek(yer)
            b = f.read(16)
            n = int.from_bytes(b[:4], "big")
            if n == 1:
                n = int.from_bytes(b[8:16], "big")
            elif n == 0:
                n = boy - yer
            if n < 8:
                return b""
            if b[4:8] == b"moov":
                f.seek(yer)
                return f.read(min(n, 32 << 20))
            yer += n
    return b""


def cekim_ayi(p):
    """(yil, ay) dosyanin icindeki cekim tarihinden; yoksa None."""
    try:
        if os.path.splitext(p)[1].lower() in _VIDEO:
            m = _moov(p)
            for x in _ELMA.finditer(m):
                y, a, g = (int(v) for v in x.groups()[:3])
                if _gecerli(y, a, g):
                    return y, a
            i = m.find(b"mvhd")
            if i > 0:
                v1 = m[i + 4] == 1
                t = int.from_bytes(m[i + 8:i + (16 if v1 else 12)], "big") - 2082844800
                if t > 0:
                    z = time.gmtime(t + 3 * 3600)
                    if _gecerli(z.tm_year, z.tm_mon):
                        return z.tm_year, z.tm_mon
            return None
        with open(p, "rb") as f:
            bas = f.read(512 << 10)
        L = [tuple(int(v) for v in x.groups()) for x in _TARIH.finditer(bas)]
        L = [x for x in L if _gecerli(*x[:3])]
        return min(L)[:2] if L else None      # duzenlenen fotografta sonraki tarihler de yazar, en eskisi cekim
    except (OSError, IndexError):
        return None


def _grup(ad):
    """Birlikte kalacaklar: ayni klasorde ayni numara (Live Photo HEIC + MOV, AAE, duzenlenmis hali)."""
    p = ad.split("/")
    duz = p[0] == "Duzenlenmis"
    if duz:
        p = p[1:]
    kok = os.path.splitext(p[-1])[0]
    return "/".join(p[:-1]) + "/" + re.sub(r"^IMG_[EO](?=\d)", "IMG_", kok).lower(), duz


def planla(hedef, kayit, ilerle=lambda n: None):
    gruplar = {}
    for ad, t in kayit.items():
        if len(t) == 2:                       # 3. deger: yeri zaten baska (eskiden gelen ya da tasinmis)
            p = os.path.join(hedef, ad)
            if os.path.isfile(p) and os.path.getsize(p) == t[0]:
                gruplar.setdefault(_grup(ad)[0], []).append(ad)
    plan, dolu, n = [], {}, 0
    for g in sorted(gruplar):
        L = sorted(gruplar[g], key=lambda a: (_grup(a)[1], os.path.splitext(a)[1].lower() in _VIDEO, a))   # once asil foto
        z = None
        for a in L:
            z = z or cekim_ayi(os.path.join(hedef, a))
        if not z:
            m = time.localtime(min(os.path.getmtime(os.path.join(hedef, a)) for a in L))
            z = (m.tm_year, m.tm_mon)
        kls = f"{z[0]}/{z[0]}-{z[1]:02d} {AYLAR[z[1] - 1]}"
        if kls not in dolu:
            y = os.path.join(hedef, kls)
            dolu[kls] = {x.lower() for x in os.listdir(y)} if os.path.isdir(y) else set()
        adlar = []
        for a in L:
            k, u = os.path.splitext(os.path.basename(a))
            adlar.append((k + (" düzenlenmiş" if _grup(a)[1] else ""), u))
        i = 1
        while True:      # ayni adli baska foto varsa grubun hepsi -2, -3 ... olur
            yeni = [k + (f"-{i}" if i > 1 else "") + u for k, u in adlar]
            if not any(x.lower() in dolu[kls] for x in yeni) and len({x.lower() for x in yeni}) == len(yeni):
                break
            i += 1
        dolu[kls].update(x.lower() for x in yeni)
        plan += [[a, kls + "/" + y] for a, y in zip(L, yeni)]
        n += len(L)
        ilerle(n)
    return plan


def ayla(hedef, durum):
    """durum(sozluk): ilerlemeyi yazar. Donus: sonuc sozlugu."""
    ky, py = os.path.join(hedef, ".kopya-kaydi.json"), os.path.join(hedef, ".tasima.json")
    kayit = _json(ky)
    if not kayit:
        raise OSError("kopya kaydı okunamadı")
    onek = os.path.basename(hedef) + "/"
    is_ = _json(py) or {"plan": [], "eski": []}
    if not is_["plan"]:
        toplam = sum(len(t) == 2 for t in kayit.values())
        is_["plan"] = planla(hedef, kayit, lambda n: durum({"durum": "tarih", "n": n, "toplam": toplam}))
        _yaz(py, is_)
    hata, plan = [], is_["plan"]
    for i, (a, y) in enumerate(plan):
        e, h = os.path.join(hedef, a), os.path.join(hedef, y)
        try:
            if os.path.exists(e):
                if os.path.exists(h):
                    raise OSError("yeni yerinde başka dosya var")
                os.makedirs(os.path.dirname(h), exist_ok=True)
                os.rename(e, h)
            if os.path.getsize(h) != kayit[a][0]:
                raise OSError("boyutu tutmuyor")
            kayit[a] = [kayit[a][0], kayit[a][1], onek + y]
        except (OSError, KeyError) as x:
            hata.append(f"{a}: {getattr(x, 'strerror', None) or x}"[:120])
        durum({"durum": "tasi", "n": i + 1, "toplam": len(plan)})
    _yaz(ky, kayit)
    is_ = {"plan": [], "eski": is_["eski"] + plan}
    _yaz(py, is_)
    for dp, _, _ in os.walk(hedef, topdown=False):     # bosalan APPLE klasorleri; dolu olan silinemez
        if re.search(r"/(Duzenlenmis|\d{3}[A-Z0-9_]{5})(/|$)", dp[len(hedef):]):
            try:
                os.rmdir(dp)
            except OSError:
                pass
    ust = os.path.dirname(hedef)
    yok = 0
    for ad, t in kayit.items():
        p = os.path.join(ust, t[2]) if len(t) > 2 else os.path.join(hedef, ad)
        yok += not (os.path.isfile(p) and os.path.getsize(p) == t[0])
    return {"durum": "bitti", "tasinan": len(plan) - len(hata), "hatali": len(hata), "hata": hata[:10], "kayit": len(kayit), "yok": yok,
            "aylar": len({os.path.dirname(y) for _, y in is_["eski"]})}


def bir_kez(veri, disk="/mnt/evim-disk"):
    """Bitmis kopya varsa ve henuz ayrilmadiysa calistirir. Durum: veri/iphone_ayla.json"""
    k, dy = _json(os.path.join(veri, "iphone_kopya.json")) or {}, os.path.join(veri, "iphone_ayla.json")
    if k.get("durum") not in ("bitti", "eksik") or (_json(dy) or {}).get("kopya") == k.get("bitti") or not os.path.ismount(disk):
        return
    hedef = os.path.join(disk, "Evim", k.get("yer") or "", "iPhone kabloyla")
    if not os.path.isfile(os.path.join(hedef, ".kopya-kaydi.json")):
        return
    son = [0.0]

    def durum(v):
        if time.time() - son[0] > 5:
            son[0] = time.time()
            _yaz(dy, {**v, "t": int(time.time())})
    try:
        s = ayla(hedef, durum)
        s["kopya"] = k.get("bitti")
    except OSError as e:
        s = {"durum": "durdu", "neden": str(e)[:200]}
    _yaz(dy, {**s, "t": int(time.time())})


def dongu(veri):
    time.sleep(60)
    while True:
        try:
            bir_kez(veri)
        except Exception as e:  # noqa: BLE001
            print("iphone_ayla:", e)
        time.sleep(600)
