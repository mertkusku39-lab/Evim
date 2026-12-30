"""Burcin'in telefonundan gelen butun fotograf ve videolari tek yerde toplar (Mert 2026-12-28: "tek dosyada birlestir, yeniden
eskiye; videolar icin bir klasor daha"). "... fotograf yedekleri" klasorunun icinde:
  Fotoğraflar            butun fotograflar (dosya zamani = cekim zamani, liste yeniden eskiye siralanir)
  Videolar               butun videolar
  Canlı foto parçaları   Live Photo'larin 2-3 saniyelik videolari ve ayar dosyalari (.AAE)
  Aynısı olanlar         birebir ayni ikinci kopyalar (silinmez, kenara konur)
Sadece TASIR: hicbir dosya silinmez, ustune yazilmaz. Sonradan gelenleri de 10 dakikada bir yerine koyar. Tasima listesi
"iPhone kabloyla/.tasima.json"da durur: yarida kalirsa oradan surer, geri almaya da yarar. .kopya-kaydi.json'a yeni yer yazilir,
boylece kablo kopyasi tekrar calisinca ayni dosyalari yeniden kopyalamaz."""
import calendar
import hashlib
import json
import os
import re
import time
import traceback

FOTO, VIDEO, CANLI, AYNI = "Fotoğraflar", "Videolar", "Canlı foto parçaları", "Aynısı olanlar"
KLASORLER = (FOTO, VIDEO, CANLI, AYNI)
_VIDEO = (".mov", ".mp4", ".m4v", ".3gp", ".avi", ".mkv")
_RESIM = (".heic", ".heif", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".dng", ".bmp", ".tif", ".tiff")
CANLI_EN_BUYUK = 40 * 10 ** 6      # Live Photo'nun kisa videosu bundan buyuk olmaz
_TARIH = re.compile(rb"(?<!\d)((?:19|20)\d\d)[:-](\d\d)[:-](\d\d)[ T](\d\d):(\d\d):(\d\d)")
_ELMA = re.compile(rb"((?:19|20)\d\d)-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)([+-]\d\d)")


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


def _an(y, a, g, s, d, sn, fark=3):
    """Yerel saatten zaman damgasi (fark: UTC'den kac saat ileri); gecersizse None."""
    try:
        time.strptime(f"{y}-{a}-{g}", "%Y-%m-%d")
    except ValueError:
        return None
    t = calendar.timegm((y, a, g, s, d, sn)) - fark * 3600
    return t if 788918400 < t < time.time() + 86400 else None      # 1995'ten bugune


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


def cekim_ani(p):
    """Dosyanin icindeki cekim zamani; yoksa None (o zaman dosyanin kendi zamani kalir)."""
    try:
        if os.path.splitext(p)[1].lower() in _VIDEO:
            m = _moov(p)
            for x in _ELMA.finditer(m):
                t = _an(*(int(v) for v in x.groups()))
                if t:
                    return t
            i = m.find(b"mvhd")
            if i > 0:
                t = int.from_bytes(m[i + 8:i + (16 if m[i + 4] == 1 else 12)], "big") - 2082844800
                return t if 788918400 < t < time.time() + 86400 else None
            return None
        with open(p, "rb") as f:
            bas = f.read(512 << 10)
        L = [t for t in (_an(*(int(v) for v in x.groups())) for x in _TARIH.finditer(bas)) if t]
        return min(L) if L else None      # duzenlenen fotografta sonraki tarihler de yazar, en eskisi cekim
    except (OSError, IndexError):
        return None


def _grup(ad):
    """Ayni fotografin parcalari: ayni klasorde ayni numara (HEIC + MOV, AAE, duzenlenmis hali)."""
    p = ad.split("/")
    if p[0] == "Duzenlenmis":
        p = p[1:]
    return "/".join(p[:-1]) + "/" + re.sub(r"^IMG_[EO](?=\d)", "IMG_", os.path.splitext(p[-1])[0]).lower()


def _sha1(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        while True:
            b = f.read(4 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)


def _yer(hedef_ad, ad, t):
    return t[2] if len(t) > 2 else hedef_ad + "/" + ad


def planla(ust, hedef_ad, kayit, durum=lambda v: None, bekle=600):
    """[[eski yer, yeni yer, zaman, kayittaki ad]]: henuz yerine konmamis dosyalar (ust'e gore yollar)."""
    kayitli = {_yer(hedef_ad, ad, t): ad for ad, t in kayit.items()}
    yeni, boylar, dolu = [], {}, {k: set() for k in KLASORLER}
    for dp, dns, fns in os.walk(ust):
        dns[:] = sorted(x for x in dns if not x.startswith("."))
        kl = os.path.relpath(dp, ust).replace(os.sep, "/")
        for f in sorted(fns):
            u = os.path.splitext(f)[1].lower()
            if f.startswith(".") or u not in _VIDEO + _RESIM + (".aae",):
                continue
            y = f if kl == "." else kl + "/" + f
            st = os.stat(os.path.join(dp, f))
            if kl in dolu:
                dolu[kl].add(f.lower())
                boylar.setdefault(st.st_size, []).append(y)
            elif st.st_size and time.time() - st.st_ctime > (0 if y in kayitli else bekle):   # gelmekte olana dokunma
                yeni.append((y, kayitli.get(y), st))
    if not yeni:
        return []
    # Live Photo: kisa videonun ayni numarali fotografi var mi (kablo kaydinda ya da ayni klasorde)
    fotolu = {_grup(a) for a in kayit if os.path.splitext(a)[1].lower() in _RESIM}
    fotolu |= {_grup(y) for y, ad, _ in yeni if not ad and os.path.splitext(y)[1].lower() in _RESIM}
    ozet = {}

    def oz(y):
        if y not in ozet:
            ad = kayitli.get(y)
            ozet[y] = kayit[ad][1] if ad else _sha1(os.path.join(ust, y))
        return ozet[y]
    plan = []
    yeni.sort(key=lambda x: (x[1] is None, x[0]))         # kablo kopyasi asil sayilir
    for n, (y, ad, st) in enumerate(yeni):
        kok, u = os.path.splitext(os.path.basename(ad or y))
        if ad and ad.startswith("Duzenlenmis/"):
            kok += " düzenlenmiş"
        ul, g = u.lower(), _grup(ad or y)
        if ul == ".aae" or (ul in _VIDEO and g in fotolu and st.st_size < CANLI_EN_BUYUK):
            kls = CANLI
        else:
            kls = VIDEO if ul in _VIDEO else FOTO
        if ul != ".aae" and any(oz(y) == oz(z) for z in boylar.get(st.st_size, [])):
            kls = AYNI
        else:
            boylar.setdefault(st.st_size, []).append(y)
        i = 1
        while (hedef := kok + (f"-{i}" if i > 1 else "") + u).lower() in dolu[kls]:
            i += 1
        dolu[kls].add(hedef.lower())
        plan.append([y, kls + "/" + hedef, int(cekim_ani(os.path.join(ust, y)) or st.st_mtime), ad])
        durum({"durum": "tarih", "n": n + 1, "toplam": len(yeni)})
    return plan


def _klas(ust):
    return {k: len(os.listdir(os.path.join(ust, k))) if os.path.isdir(os.path.join(ust, k)) else 0 for k in KLASORLER}


def _ayni_yer(ust, hedef_ad, kayit):
    """Telefonda birebir ayni iki dosya varsa ikisi de daha once gelen TEK dosyayi gosterir; o tasininca digerinin yeri eski kalir.
    Yeri bulunamayan kayda ayni icerikli dosyanin yerini yazar. (duzeltilen sayisi, hala bulunamayanlar)"""
    def var(t, ad):
        p = os.path.join(ust, _yer(hedef_ad, ad, t))
        return os.path.isfile(p) and os.path.getsize(p) == t[0]
    yok = [ad for ad, t in kayit.items() if not var(t, ad)]
    ayni, kalan = {}, []
    if yok:
        ara = {kayit[ad][1] for ad in yok}
        for ad, t in kayit.items():
            if t[1] in ara and t[1] not in ayni and var(t, ad):
                ayni[t[1]] = _yer(hedef_ad, ad, t)
    for ad in yok:
        if kayit[ad][1] in ayni:
            kayit[ad] = [kayit[ad][0], kayit[ad][1], ayni[kayit[ad][1]]]
        else:
            kalan.append(ad)
    return len(yok) - len(kalan), kalan


def topla(hedef, durum=lambda v: None, bekle=600):
    """hedef: ".../iPhone kabloyla". Donus: sonuc sozlugu; yapacak is yoksa None."""
    ust, hedef_ad = os.path.dirname(hedef), os.path.basename(hedef)
    ky, py = os.path.join(hedef, ".kopya-kaydi.json"), os.path.join(hedef, ".tasima.json")
    kayit = _json(ky)
    if kayit is None:
        raise OSError("kopya kaydı okunamadı")
    onar = _ayni_yer(ust, hedef_ad, kayit)
    if onar[0]:
        _yaz(ky, kayit)
    is_ = _json(py) or {}
    eski_plan = is_.get("plan") or []                      # ay klasorlerine tasirken yarida kalan ilk surum
    for a, y in eski_plan:
        if a in kayit and len(kayit[a]) == 2 and not os.path.exists(os.path.join(hedef, a)) and os.path.exists(os.path.join(hedef, y)):
            kayit[a] = [kayit[a][0], kayit[a][1], hedef_ad + "/" + y]
    if eski_plan:
        _yaz(ky, kayit)
        is_.update(plan=[], eski=(is_.get("eski") or []) + eski_plan)
        _yaz(py, is_)
    plan = is_.get("tasi")
    if not plan:
        plan = planla(ust, hedef_ad, kayit, durum, bekle)
        if not plan:
            return {"durum": "bitti", "tasinan": 0, "kayit": len(kayit), "yok": len(onar[1]), "eksikler": onar[1][:10], "klasorler": _klas(ust)} if onar[0] or onar[1] else None
        is_["tasi"] = plan
        _yaz(py, is_)
    hata, say = [], {}
    for k in KLASORLER:
        if any(p[1].startswith(k + "/") for p in plan):
            os.makedirs(os.path.join(ust, k), exist_ok=True)
    for i, (e, y, zaman, ad) in enumerate(plan):
        ey, yy = os.path.join(ust, e), os.path.join(ust, y)
        try:
            if os.path.exists(ey):
                if os.path.exists(yy):
                    raise OSError("yeni yerinde başka dosya var")
                os.rename(ey, yy)
            if ad and os.path.getsize(yy) != kayit[ad][0]:
                raise OSError("boyutu tutmuyor")
            os.utime(yy, (zaman, zaman))
            if ad:
                kayit[ad] = [kayit[ad][0], kayit[ad][1], y]
            k = y.split("/")[0]
            say[k] = say.get(k, 0) + 1
        except (OSError, KeyError) as x:
            hata.append(f"{e}: {getattr(x, 'strerror', None) or x}"[:120])
        durum({"durum": "tasi", "n": i + 1, "toplam": len(plan)})
    yok = _ayni_yer(ust, hedef_ad, kayit)[1]
    _yaz(ky, kayit)
    is_["bitti"] = (is_.get("bitti") or []) + plan
    is_["tasi"] = []
    _yaz(py, is_)
    for dp, _, _ in os.walk(hedef, topdown=False):         # bosalan klasorler; icinde bir sey kalan silinemez
        if dp != hedef:
            try:
                os.rmdir(dp)
            except OSError:
                pass
    return {"durum": "bitti", "tasinan": len(plan) - len(hata), "say": say, "hatali": len(hata), "hata": hata[:10], "kayit": len(kayit), "yok": len(yok), "eksikler": yok[:10], "klasorler": _klas(ust)}


def _basi_ayni(kisa, uzun, n):
    """kisa dosyanin butun icerigi, uzun dosyanin ilk n baytiyla ayni mi."""
    with open(kisa, "rb") as a, open(uzun, "rb") as b:
        while n > 0:
            x = a.read(min(4 << 20, n))
            if not x or x != b.read(len(x)):
                return False
            n -= len(x)
    return True


_bakilan = {}      # {yol: (boyut, zaman)}: asli bulunamayan yarim dosya gunde bir kez yeniden aranir


def yarimlar(ust, bekle=6 * 3600):
    """Internetten gelirken yarida kesilen gonderimlerin gizli artiklari (.oto-...; Mert 2026-12-28: klasor bos ama 1 GB yaziyor).
    Silinmesi icin asli bulunmus olmali: artik, saglam bir dosyanin basiyla bayt bayt ayniysa silinir, degilse durur."""
    L, boylar = [], []
    for dp, dns, fns in os.walk(ust):
        dns[:] = [x for x in dns if not x.startswith(".")]
        for f in fns:
            p = os.path.join(dp, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            if f.startswith(".oto-"):
                if time.time() - st.st_mtime > bekle:
                    L.append((p, st.st_size))
            elif not f.startswith("."):
                boylar.append((st.st_size, p))
    s = {"var": len(L), "b": sum(x[1] for x in L), "silinen": 0, "silinen_b": 0, "kalan": 0}
    for p, n in L:
        o = _bakilan.get(p)
        if o and o[0] == n and time.time() - o[1] < 86400:
            s["kalan"] += 1
            continue
        try:
            if n == 0 or any(_basi_ayni(p, y, n) for b, y in boylar if b >= n):
                os.remove(p)
                s["silinen"] += 1
                s["silinen_b"] += n
                continue
        except OSError:
            pass
        _bakilan[p] = (n, time.time())
        s["kalan"] += 1
    return s


def kalanlar(ust):
    """Toplama klasorleri disinda duranlar (ad yok: tur, boyut, saat); neden tasinmadigini anlamak icin."""
    out = []
    for dp, dns, fns in os.walk(ust):
        dns[:] = [x for x in dns if not x.startswith(".")]
        if os.path.relpath(dp, ust).split(os.sep)[0] in KLASORLER:
            dns[:] = []
            continue
        for f in fns:
            try:
                st = os.stat(os.path.join(dp, f))
                with open(os.path.join(dp, f), "rb") as g:
                    bas = g.read(12).hex()
            except OSError as e:
                st, bas = None, str(e.strerror)
            if st:
                out.append({"bas": bas, "kl": os.path.relpath(dp, ust), "tur": f[:5] if f.startswith(".") else os.path.splitext(f)[1], "b": st.st_size, "t": int(st.st_mtime), "ct": int(st.st_ctime)})
    return out[:30]


def bir_kez(veri, disk="/mnt/evim-disk", bekle=600):
    """Kablo kopyasi surmuyorsa calistirir. Durum: veri/iphone_ayla.json"""
    k, dy = _json(os.path.join(veri, "iphone_kopya.json")) or {}, os.path.join(veri, "iphone_ayla.json")
    if k.get("durum") not in ("bitti", "eksik", "durdu"):
        return "kablo kopyası sürüyor"
    if not os.path.ismount(disk):
        return "disk bağlı değil"
    hedef = os.path.join(disk, "Evim", k.get("yer") or "", "iPhone kabloyla")
    if not k.get("yer") or not os.path.isdir(os.path.dirname(hedef)):
        return "yedek klasörü yok"
    if not all(os.access(y, os.W_OK) for y in (hedef, os.path.dirname(hedef)) if os.path.isdir(y)):   # kopyayi root yazdi: bir kez chown gerekir
        _yaz(dy, {"durum": "izin", "t": int(time.time())})
        return "yazma izni yok"
    kayitsiz = not os.path.exists(os.path.join(hedef, ".kopya-kaydi.json"))   # bosalan klasor silinmis olabilir: kayit bos baslar, sonradan gelenler yine yerine konur
    if kayitsiz:
        os.makedirs(hedef, exist_ok=True)
        _yaz(os.path.join(hedef, ".kopya-kaydi.json"), {})
    son = [0.0]

    def durum(v):
        if time.time() - son[0] > 5:
            son[0] = time.time()
            _yaz(dy, {**v, "t": int(time.time())})
    try:
        s = topla(hedef, durum, bekle)
    except OSError as e:
        s = {"durum": "durdu", "neden": str(e)[:200]}
    if s:
        _yaz(dy, {**s, "t": int(time.time())})
    ust, yy = os.path.dirname(hedef), os.path.join(veri, "iphone_yarim.json")
    y = yarimlar(ust)
    if y["silinen"] or not os.path.exists(yy) or time.time() - os.path.getmtime(yy) > 1800:
        eski = _json(yy) or {}
        _yaz(yy, {**y, "toplam_silinen": eski.get("toplam_silinen", 0) + y["silinen"], "toplam_b": eski.get("toplam_b", 0) + y["silinen_b"],
                  "kalanlar": kalanlar(ust), "t": int(time.time())})
    return "kablo kaydı yoktu, boş başladı" if kayitsiz else None


_kume = {"iz": None, "v": set()}


def kablodan_geldi(veri, sha, disk="/mnt/evim-disk"):
    """Bu icerik kabloyla zaten kopyalandi mi (telefon ayni fotografi bir de internetten yollarsa ikinci kez kaydedilmesin)."""
    k = _json(os.path.join(veri, "iphone_kopya.json")) or {}
    hedef = os.path.join(disk, "Evim", k.get("yer") or "", "iPhone kabloyla")
    try:
        st = os.stat(os.path.join(hedef, ".kopya-kaydi.json"))
    except OSError:
        return False
    if _kume["iz"] != st.st_mtime_ns:
        _kume["v"] = {t[1]: (_yer("iPhone kabloyla", a, t), t[0]) for a, t in (_json(os.path.join(hedef, ".kopya-kaydi.json")) or {}).items()}
        _kume["iz"] = st.st_mtime_ns
    y = _kume["v"].get(sha)
    if not y:
        return False
    p = os.path.join(os.path.dirname(hedef), y[0])
    return os.path.isfile(p) and os.path.getsize(p) == y[1]


def _iz(veri, **v):
    """Son turun izi (veri/iphone_ayla_iz.json): dongu durursa nerede ve neden durdugu disaridan gorulsun."""
    try:
        _yaz(os.path.join(veri, "iphone_ayla_iz.json"), {"t": int(time.time()), **v})
    except OSError as e:
        print("iphone_ayla iz:", e)


def dongu(veri, acik=lambda: True):
    time.sleep(60)
    while True:
        try:
            a = bool(acik())
            _iz(veri, acik=a, adim="basladi" if a else "kapali")
            if a:
                neden = bir_kez(veri)
                _iz(veri, acik=a, adim="bitti", neden=neden)
        except Exception as e:  # noqa: BLE001
            print("iphone_ayla:", e)
            _iz(veri, adim="hata", hata=type(e).__name__, yer=[f"{x.name}:{x.lineno}" for x in traceback.extract_tb(e.__traceback__)][-4:])
        time.sleep(60 if (_json(os.path.join(veri, "iphone_ayla.json")) or {}).get("durum") == "izin" else 600)
