"""Telefondaki "Ajanlar" sayfasi (Mert 2026-12-30: "ajanlar diye bolum acalim, ofis gibi, rapor vermesine kac dakika kaldigini yaz").

Zamanli ajanlar Claude tarafinda calisir; burada sadece saatleri durur. Mert sohbette bir saati degistirirse ZAMANLI da degismeli.
gun: calistigi ay gunleri (None = her gun). ay: calistigi aylar (yoksa butun yil). bas: ise basladigi, bit: raporun hazir oldugu yaklasik saat (Turkiye saati)."""
import datetime

TR = datetime.timezone(datetime.timedelta(hours=3))
ZAMANLI = [
    {"id": "aksam", "bas": (20, 47), "bit": (21, 0), "gun": None},
    {"id": "gece", "bas": (9, 52), "bit": (10, 2), "gun": None},
    {"id": "kanarya", "bas": (21, 9), "bit": (21, 16), "gun": None},
    {"id": "foto", "bas": (13, 22), "bit": (13, 30), "gun": None},
    {"id": "guvenlik", "bas": (19, 13), "bit": (19, 25), "gun": range(1, 29, 3)},
    {"id": "durum", "bas": (13, 11), "bit": (13, 18), "gun": range(1, 30, 2)},
    {"id": "mudur", "bas": (21, 30), "bit": (21, 40), "gun": None},
    {"id": "bahce", "bas": (12, 40), "bit": (12, 50), "gun": None, "ay": (6, 7, 8, 9)},
]
GEC = 1500          # rapor saatinden sonra bu kadar sn daha "calisiyor" sayilir, sonra siradaki tur gosterilir


def turlar(a, now):
    """(onceki tur, siradaki tur): her biri (baslangic, rapor saati). Rapor saati + GEC gecmeyen tur siradakidir."""
    gun0 = datetime.datetime.fromtimestamp(now, TR).replace(hour=0, minute=0, second=0, microsecond=0)
    onceki = None
    for i in range(-8, 9) if not a.get("ay") else range(-280, 281):
        g = gun0 + datetime.timedelta(days=i)
        if a["gun"] is not None and g.day not in a["gun"]:
            continue
        if a.get("ay") and g.month not in a["ay"]:
            continue
        t = tuple(int((g + datetime.timedelta(hours=h, minutes=m)).timestamp()) for h, m in (a["bas"], a["bit"]))
        if now < t[1] + GEC:
            return onceki, t
        onceki = t
    return onceki, None


def durum(a, now, son=None):
    """son: bu ajandan gelen son sonucun zamani (biliniyorsa)."""
    onceki, sira = turlar(a, now)
    if sira and son and son >= sira[0] - 120:       # bu turun raporu geldi: siradakine gec
        onceki, sira = sira, turlar(a, sira[1] + GEC + 1)[1]
    return {"id": a["id"], "bas": sira and sira[0], "bit": sira and sira[1], "onceki": onceki and onceki[1], "calisiyor": bool(sira and sira[0] <= now)}
