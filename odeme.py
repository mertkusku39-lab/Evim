"""Odemelerim (Mert 2026-12-25): vergi, sigorta, muayene, fatura gibi tarihli isler.

Kayitlar Burgaz ekranindaki "Hatirlatmalar" ile ayni dosyada (veri/hatirlatma.json): birine yazilan digerinde de gorunur.
Kayit: {id, text, ait, date, time, cat, g, tur, repeat, before, uyar: [gun...], tutar, not, gun0, asama, snooze, bitti,
        gecmis: [{t, tarih, tutar}]}
"""
import datetime
import re

AYLIK = {"month": 1, "3ay": 3, "6ay": 6, "year": 12, "2yil": 24}
# Kanundaki son gunler (ay, gun, ad). Hafta sonuna gelirse ilk is gunune uzar (son_gun; resmi tatiller hesaba katilmaz).
SABIT = {
    "mtv": [(1, 31, "1. taksit"), (7, 31, "2. taksit")],
    "emlak": [(5, 31, "1. taksit"), (11, 30, "2. taksit")],
    "kira": [(3, 31, "beyan ve 1. taksit"), (7, 31, "2. taksit")],
}
TEKRAR = ("none",) + tuple(AYLIK) + tuple(SABIT)
GRUPLAR = ("araba", "ev", "fatura", "kisisel", "diger")
KATLAR = ("arac", "vergi", "sigorta", "fatura", "saglik", "diger")
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def gun_oku(s):
    return datetime.date.fromisoformat(str(s))


def id_uygun(s):
    return bool(_ID.match(str(s or "")))


def ay_ekle(gun, n, asil=None):
    """n ay sonrasi; asil: ayin asil gunu (31'inde odenen, subattan sonra yine 31'e doner)."""
    y, m = divmod(gun.month - 1 + n, 12)
    for g in range(asil or gun.day, 27, -1):
        try:
            return datetime.date(gun.year + y, m + 1, g)
        except ValueError:
            continue
    return datetime.date(gun.year + y, m + 1, min(asil or gun.day, 28))


def sonraki(it):
    """Tekrarlayan kaydin bir sonraki son gunu; tekrar yoksa None."""
    gun, r = gun_oku(it["date"]), it.get("repeat")
    if r in AYLIK:
        return ay_ekle(gun, AYLIK[r], it.get("gun0") or gun.day)
    if r in SABIT:
        aday = [datetime.date(y, a, g) for y in (gun.year, gun.year + 1) for a, g, _ in SABIT[r]]
        return min(d for d in aday if d > gun)
    return None


def taksit(it):
    gun = gun_oku(it["date"])
    return next((ad for a, g, ad in SABIT.get(it.get("repeat"), ()) if (a, g) == (gun.month, gun.day)), "")


def son_gun(it):
    """Gercek son gun: kanundaki gun cumartesi / pazarsa pazartesi."""
    gun = gun_oku(it["date"])
    return gun + datetime.timedelta(days=max(0, 7 - gun.weekday())) if taksit(it) and gun.weekday() >= 5 else gun


def asama(it, bugun):
    """Hatirlatma basamagi: her basamakta bir kez bildirilir. Suresi gecen her gun yeni basamaktir (odendi denene kadar)."""
    kalan = (son_gun(it) - bugun).days
    if kalan < 0 and "uyar" in it:
        return f"{it['date']}/g/{bugun.isoformat()}"
    basamak = [x for x in (it["uyar"] if "uyar" in it else [it.get("before") or 0]) + [0] if x >= kalan]
    return f"{it['date']}/{min(basamak)}" if basamak else None


def tutar_oku(v):
    if v in (None, ""):
        return None
    v = float(v)
    if not 0 <= v < 1e9:
        raise ValueError("Tutar geçersiz")
    return round(v, 2)


def kaydet(items, b, bugun, yeni_id):
    """Telefon formundan ekle / duzenle. Kaydi doner, hatada ValueError."""
    eski = next((x for x in items if x.get("id") == b.get("id")), None) if b.get("id") else None
    text = str(b.get("text") or "").strip()[:200]
    if not text:
        raise ValueError("Ne olduğunu yaz")
    try:
        gun = gun_oku(b.get("date"))
    except ValueError:
        raise ValueError("Son günü seç") from None
    rep = b.get("repeat") if b.get("repeat") in TEKRAR else "none"
    uyar = sorted({int(x) for x in b.get("uyar") or [] if 0 < int(x) <= 90}, reverse=True)[:8]
    yeni = {"text": text, "ait": str(b.get("ait") or "").strip()[:80], "date": gun.isoformat(),
            "cat": b.get("cat") if b.get("cat") in KATLAR else "diger", "g": b.get("g") if b.get("g") in GRUPLAR else "diger",
            "tur": re.sub(r"[^a-z0-9]", "", str(b.get("tur") or ""))[:20], "repeat": rep, "uyar": uyar,
            "before": max([x for x in uyar if x <= 7] or [0]),   # Burgaz ekranindaki turuncu kutu en erken 1 hafta kala
            "tutar": tutar_oku(b.get("tutar")), "not": str(b.get("not") or "").strip()[:1000]}
    if eski:
        if eski["date"] != yeni["date"] or "gun0" not in eski:
            yeni["gun0"] = gun.day
            eski.pop("snooze", None)
        eski.update(yeni)
        it = eski
    else:
        it = dict(yeni, id=yeni_id, time="", gun0=gun.day, gecmis=[])
        items.append(it)
    it["asama"] = asama(it, bugun)   # simdi yazildi: bugunku basamak icin ayrica bildirim gelmesin
    return it


def ode(it, tutar, simdi_ms, bugun):
    """Odendi / yapildi: gecmise yaz, sonraki tarihe gec (tekrar yoksa bitir)."""
    it.setdefault("gecmis", []).append({"t": simdi_ms, "tarih": it["date"], "tutar": tutar})
    it["gecmis"] = it["gecmis"][-60:]
    it.pop("snooze", None)
    yeni = sonraki(it)
    if yeni:
        it["date"] = yeni.isoformat()
    else:
        it["bitti"] = simdi_ms
    it["asama"] = asama(it, bugun)


def geri(it, bugun):
    if not it.get("gecmis"):
        raise ValueError("Geri alınacak ödeme yok")
    it["date"] = it["gecmis"].pop()["tarih"]
    it.pop("bitti", None)
    it["asama"] = asama(it, bugun)


def gelenler(items, simdi):
    """Bildirilecek kayitlar (basamaklari isaretler)."""
    bugun, out = simdi.date(), []
    for it in items:
        if it.get("bitti"):
            continue
        a = asama(it, bugun)
        if not a or a == it.get("asama"):
            continue
        if str(it.get("snooze") or "") > simdi.isoformat():
            continue
        it["asama"] = a
        out.append(it)
    return sorted(out, key=lambda x: x["date"])


def satir(it, bugun):
    gun = son_gun(it)
    n = (gun - bugun).days
    ne = f"{-n} gün geçti" if n < 0 else "bugün son gün" if n == 0 else "yarın son gün" if n == 1 else f"{n} gün kaldı"
    ad = " ".join(x for x in (it["text"], taksit(it)) if x) + (f" · {it['ait']}" if it.get("ait") else "")
    para = f" · {it['tutar']:,.0f} TL".replace(",", ".") if it.get("tutar") else ""
    return f"{ad}: {ne} ({gun.day} {AYLAR[gun.month - 1]}){para}"
