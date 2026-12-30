"""Aile notlarim (Mert 2026-12-31): Notlar icinde aile bireylerinin bilgileri; cocuklarda asi takvimi.

Kayitlar SADECE sunucuda veri/aile.json icinde durur (depo herkese acik: isim, dogum tarihi, saglik bilgisi buraya yazilmaz).
Kisi: {id, ad, tur: cocuk | yetiskin | aile, dogum, asi: {kod: {t, not}}, asi_iz, asilar: [], olcum: [], saglik: [], bilgi: [], ilk: []}
"""
import datetime
import re

from odeme import ay_ekle, id_uygun

# Saglik Bakanligi cocukluk donemi asi takvimi (1 Eylul 2026'daki hali; 6'li karma Nisan 2025'te, 48. ay sucicegi Eylul 2026'da geldi).
# (ay, yas yazisi, [(kod, ad, neye karsi)])
ASI = [
    (0, "Doğumda", [("hepb1", "Hepatit B", "Tek doz, ilk gün")]),
    (2, "2. ay", [("bcg", "BCG (verem)", "Tek doz"), ("kpa1", "KPA (zatürre) 1. doz", "Pnömokok"), ("k61", "6'lı karma 1. doz", "Difteri, boğmaca, tetanos, çocuk felci, Hib, hepatit B")]),
    (4, "4. ay", [("kpa2", "KPA (zatürre) 2. doz", "Pnömokok"), ("k62", "6'lı karma 2. doz", "Difteri, boğmaca, tetanos, çocuk felci, Hib, hepatit B")]),
    (6, "6. ay", [("k63", "6'lı karma 3. doz", "Difteri, boğmaca, tetanos, çocuk felci, Hib, hepatit B"), ("opa1", "OPA (çocuk felci damlası) 1. doz", "Ağızdan")]),
    (9, "9. ay", [("kkk0", "KKK ek doz", "Kızamık, kızamıkçık, kabakulak")]),
    (12, "12. ay", [("kpa3", "KPA (zatürre) pekiştirme", "Pnömokok"), ("kkk1", "KKK 1. doz", "Kızamık, kızamıkçık, kabakulak"), ("suc1", "Suçiçeği 1. doz", "")]),
    (18, "18. ay", [("k64", "6'lı karma pekiştirme", "Difteri, boğmaca, tetanos, çocuk felci, Hib, hepatit B"), ("opa2", "OPA (çocuk felci damlası) 2. doz", "Ağızdan"), ("hepa1", "Hepatit A 1. doz", "")]),
    (24, "24. ay", [("hepa2", "Hepatit A 2. doz", "")]),
    (48, "4 yaş", [("kkk2", "KKK 2. doz", "Kızamık, kızamıkçık, kabakulak"), ("suc2", "Suçiçeği 2. doz", ""), ("k4", "4'lü karma pekiştirme", "Difteri, boğmaca, tetanos, çocuk felci")]),
    (156, "13 yaş", [("td", "Td pekiştirme", "Tetanos, difteri")]),
]
KODLAR = {k for _, _, L in ASI for k, _, _ in L}
TURLER = ("cocuk", "yetiskin", "aile")
# liste: (tarih zorunlu mu, alanlar)
LISTE = {"asilar": (True, ("ad", "not", "yapildi")), "olcum": (True, ("boy", "kilo", "bas", "not")), "saglik": (True, ("tip", "ad", "not")),
         "bilgi": (False, ("ad", "deger")), "ilk": (True, ("ad", "not"))}
SINIR = {"boy": (20, 250), "kilo": (0.3, 300), "bas": (15, 80)}
UYARI_GUN = 7          # asidan bir hafta once ve gununde; isaretlenmezse haftada bir


def tarih(s, bos=False, bugun=None):
    s = str(s or "").strip()
    if not s and bos:
        return ""
    try:
        g = datetime.date.fromisoformat(s)
    except ValueError:
        raise ValueError("Tarihi seç") from None
    if not 1900 <= g.year <= 2200:
        raise ValueError("Tarih geçersiz")
    if bugun and g > bugun:
        raise ValueError("Bu tarih daha gelmedi")
    return g.isoformat()


def yazi(v, n):
    return str(v or "").strip()[:n]


def takvim(k):
    """Cocugun asi takvimi: [{ay, yas, gun, asilar: [{kod, ad, acik, t, not, tamam}]}]"""
    if k.get("tur") != "cocuk" or not k.get("dogum"):
        return []
    d, a = datetime.date.fromisoformat(k["dogum"]), k.get("asi") or {}
    return [{"ay": ay, "yas": yas, "gun": (ay_ekle(d, ay) if ay else d).isoformat(),
             "asilar": [{"kod": kod, "ad": ad, "acik": acik, "tamam": kod in a, **(a.get(kod) or {})} for kod, ad, acik in L]} for ay, yas, L in ASI]


def _bul(L, i, ad="Kayıt"):
    x = next((x for x in L if x.get("id") == i), None)
    if x is None:
        raise ValueError(ad + " bulunamadı")
    return x


def islem(kisiler, b, bugun, yeni_id):
    """Telefondan gelen degisikligi uygular; hatada ValueError."""
    ne = b.get("islem")
    if ne == "kisi" and not b.get("id"):
        if len(kisiler) >= 30:
            raise ValueError("En fazla 30 kişi eklenir")
        k = {"id": yeni_id(), "asi": {}, **{x: [] for x in LISTE}}
    else:
        k = _bul(kisiler, b.get("id") if ne in ("kisi", "kisi_sil") else b.get("kisi"), "Kişi")
    if ne == "kisi":
        ad, tur = yazi(b.get("ad"), 60), b.get("tur") if b.get("tur") in TURLER else "yetiskin"
        if not ad:
            raise ValueError("Adını yaz")
        dogum = "" if tur == "aile" else tarih(b.get("dogum"), bos=tur != "cocuk", bugun=bugun)
        k.update(ad=ad, tur=tur, dogum=dogum)
        if k not in kisiler:
            kisiler.append(k)
    elif ne == "kisi_sil":
        kisiler.remove(k)
    elif ne == "asi":
        kodlar = [x for x in b.get("kodlar") or [] if x in KODLAR]
        if not kodlar:
            raise ValueError("Aşı bulunamadı")
        for kod in kodlar:
            if b.get("tamam"):
                k["asi"][kod] = {"t": tarih(b.get("t"), bos=True, bugun=bugun), "not": yazi(b.get("not"), 300)}
            else:
                k["asi"].pop(kod, None)
    elif ne in ("kayit", "kayit_sil"):
        liste = b.get("liste")
        if liste not in LISTE:
            raise ValueError("Geçersiz istek")
        L = k.setdefault(liste, [])
        if ne == "kayit_sil":
            L.remove(_bul(L, b.get("kayit")))
            return k
        zorunlu, alanlar = LISTE[liste]
        y = {"t": tarih(b.get("t"), bos=not zorunlu)} if liste != "bilgi" else {}
        for a in alanlar:
            if a in SINIR:
                v = b.get(a)
                if v in (None, ""):
                    y[a] = None
                    continue
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise ValueError("Ölçüyü sayı olarak yaz") from None
                if not SINIR[a][0] <= v <= SINIR[a][1]:
                    raise ValueError({"boy": "Boyu cm olarak yaz", "kilo": "Kiloyu kg olarak yaz", "bas": "Baş çevresini cm olarak yaz"}[a])
                y[a] = round(v, 2)
            elif a == "yapildi":
                y[a] = bool(b.get(a))
            else:
                y[a] = yazi(b.get(a), 3000 if a in ("not", "deger") else 120)
        if liste == "olcum" and not any(y[a] for a in SINIR):
            raise ValueError("Boy ya da kilo yaz")
        if "ad" in y and not y["ad"]:
            raise ValueError("Adını yaz")
        if b.get("kayit"):
            _bul(L, b["kayit"]).update(y)
        else:
            if len(L) >= 1000:
                raise ValueError("Liste doldu")
            L.append(dict(y, id=yeni_id()))
    else:
        raise ValueError("Bilinmeyen işlem")
    return k


def disari(k):
    return dict(k, takvim=takvim(k))


def gelenler(kisiler, bugun, gecmis=False):
    """Bugun bildirilecek asilar: 1 hafta kala, gununde, isaretlenmezse haftada bir (en cok 8 hafta). Basamaklari isaretler."""
    out = []
    for k in kisiler:
        iz = k.setdefault("asi_iz", {})
        olay = [(x["gun"], str(x["ay"]), x["yas"] + " aşıları" if x["ay"] else "doğum aşısı", [a["ad"] for a in x["asilar"] if not a["tamam"]]) for x in takvim(k)]
        olay += [(x["t"], x["id"], x["ad"], [x["ad"]]) for x in k.get("asilar") or [] if not x.get("yapildi")]
        for gun, kim, ad, eksik in olay:
            kalan = (datetime.date.fromisoformat(gun) - bugun).days
            if not eksik or kalan > UYARI_GUN or kalan < -56 or (gecmis and kalan >= 0):
                continue
            basamak = f"{gun}/" + ("once" if kalan > 0 else "g%d" % (-kalan // 7))
            if iz.get(kim) == basamak:
                continue
            iz[kim] = basamak
            ne = "bugün" if kalan == 0 else "yarın" if kalan == 1 else f"{kalan} gün sonra" if kalan > 0 else "günü geçti, işaretlenmedi"
            out.append(f"{k['ad']}: {ad} {ne}" + (f" ({', '.join(eksik)})" if eksik != [ad] else ""))
    return out


def sus(k, bugun):
    """Yeni girilen kisi / tarih icin gecmis asilar hemen bildirim olmasin."""
    gelenler([k], bugun, gecmis=True)
