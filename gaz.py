"""Burgaz ev dogalgaz faturasi (Mert 2026-12-26): son faturadan bu yana sayac degerine gore tutar.

Faturadaki hesap: sayac m3'u x katsayi = kWh. Kademe takvim ayina gore: donemin gunluk ortalamasi (Sm3) o ayin il
sinirinin gunluk payini asarsa, o aya dusen tuketimin TAMAMI yuksek fiyattan yazilir (sadece asan kisim degil).
Donem iki aya yayilirsa tuketim gun sayisina gore bolunur. Mert'in degerleri depoda degil, veri/gaz.json icinde.
"""
import calendar
import datetime as dt
import json
import os
import threading

SM3_KWH = 10.64   # 1 Sm3 = 10,64 kWh (faturadaki "duzeltilmis hacim" bununla hesapli)
# Kirklareli aylik kademe-1 siniri (Sm3). Kasim-Aralik 2026 guncel liste; ocak ve sonrasi yaz basinda aciklanan liste, degisebilir.
SINIR = {1: 280.12, 2: 268.85, 3: 341.29, 4: 183.89, 5: 101.62, 6: 38.31, 7: 20.39, 8: 18.60, 9: 19.02, 10: 39.88,
         11: 219.35, 12: 348.86}
KESIN = {"2026-11", "2026-12"}
_kilit = threading.Lock()


def _oku(yol):
    try:
        with open(yol, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _yaz(yol, veri):
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    with open(yol + ".tmp", "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False)
    os.replace(yol + ".tmp", yol)


def _bir_ay_sonra(g):
    y, m = (g.year + 1, 1) if g.month == 12 else (g.year, g.month + 1)
    return dt.date(y, m, min(g.day, calendar.monthrange(y, m)[1]))


def gunluk_sinir(ay, ek=None):
    """'2026-12' -> o ayin gunluk Sm3 siniri."""
    y, m = int(ay[:4]), int(ay[5:])
    return round((ek or {}).get(ay, SINIR[m]) / calendar.monthrange(y, m)[1], 2)


def hesapla(bas, son, m3, katsayi, dusuk, yuksek, ek=None):
    """[bas, son) gunleri icin tutar. Donus: kwh, tl, aylar=[{ay, gun, kwh, pahali}]"""
    gun = max((son - bas).days, 1)
    kwh = m3 * katsayi
    ort = kwh / SM3_KWH / gun
    say = {}
    for i in range(gun):
        a = (bas + dt.timedelta(days=i)).strftime("%Y-%m")
        say[a] = say.get(a, 0) + 1
    aylar = [{"ay": a, "gun": n, "kwh": kwh * n / gun, "pahali": ort > gunluk_sinir(a, ek)} for a, n in sorted(say.items())]
    return {"kwh": kwh, "tl": sum(x["kwh"] * (yuksek if x["pahali"] else dusuk) for x in aylar), "aylar": aylar}


class Gaz:
    def __init__(self, yol):
        self.yol = yol

    def fatura_ekle(self, j):
        f = {"bas": dt.date.fromisoformat(j["bas"]).isoformat(), "son": dt.date.fromisoformat(j["son"]).isoformat()}
        for k in ("ilk", "endeks", "kwh", "dusuk", "yuksek", "tutar"):
            f[k] = float(j[k])
        if not (f["bas"] < f["son"] and 0 < f["ilk"] < f["endeks"] and f["kwh"] > 0 and 0 < f["dusuk"] <= f["yuksek"] and f["tutar"] >= 0):
            raise ValueError("Fatura bilgisi tutarsız")
        with _kilit:
            v = _oku(self.yol)
            v["faturalar"] = sorted([x for x in v.get("faturalar", []) if x["son"] != f["son"]] + [f], key=lambda x: x["son"])[-36:]
            _yaz(self.yol, v)

    def okuma_ekle(self, endeks, simdi):
        """simdi: 'YYYY-MM-DDTHH:MM' ya da datetime"""
        try:
            endeks = float(str(endeks).replace(",", ".").strip())
        except ValueError:
            raise ValueError("Sayaç değerini sayı olarak yaz") from None
        t = (dt.datetime.fromisoformat(simdi) if isinstance(simdi, str) else simdi).strftime("%Y-%m-%dT%H:%M")
        with _kilit:
            v = _oku(self.yol)
            fs, os_ = v.get("faturalar") or [], v.get("okumalar") or []
            if not fs:
                raise ValueError("Önce bir fatura gerekli")
            eski = max([fs[-1]["endeks"]] + [o["endeks"] for o in os_ if o["t"] < t and o["t"][:10] >= fs[-1]["son"]])
            if not eski <= endeks <= eski + 2000:
                raise ValueError(f"Sayaç {eski:.0f} ile {eski + 2000:.0f} arasında olmalı (kırmızı rakamlar virgülden sonrası)")
            v["okumalar"] = sorted([o for o in os_ if o["t"] != t] + [{"t": t, "endeks": endeks}], key=lambda o: o["t"])[-200:]
            _yaz(self.yol, v)

    def durum(self):
        v = _oku(self.yol)
        fs = v.get("faturalar") or []
        if not fs:
            return {"var": False}
        ek, f = v.get("sinir") or {}, fs[-1]
        katsayi = f["kwh"] / (f["endeks"] - f["ilk"])
        out = {"var": True, "dusuk": f["dusuk"], "yuksek": f["yuksek"],
               "gecmis": [{"bas": x["bas"], "son": x["son"], "m3": round(x["endeks"] - x["ilk"], 1), "tl": x["tutar"]} for x in reversed(fs)][:12]}
        bas = dt.date.fromisoformat(f["son"])
        son = _bir_ay_sonra(bas)
        out.update(bas=bas.isoformat(), son=son.isoformat(), ilk=f["endeks"])
        ok = [o for o in v.get("okumalar") or [] if o["t"][:10] >= f["son"]]
        if not ok:
            return out
        o = ok[-1]
        t = dt.datetime.fromisoformat(o["t"])
        m3 = o["endeks"] - f["endeks"]
        gecen = (t - dt.datetime.combine(bas, dt.time(14))).total_seconds() / 86400   # okuma ogleden sonra yapiliyor
        h = hesapla(bas, max(t.date(), bas + dt.timedelta(days=1)), m3, katsayi, f["dusuk"], f["yuksek"], ek)
        out["okuma"] = {"t": o["t"], "endeks": o["endeks"], "m3": round(m3, 1), "tl": round(h["tl"]),
                        "pahali": h["aylar"][-1]["pahali"], "ay": h["aylar"][-1]["ay"]}
        if gecen < 2:
            return out
        son = max(son, t.date() + dt.timedelta(days=1))
        gun, hiz = (son - bas).days, m3 / gecen
        tam = hesapla(bas, son, hiz * gun, katsayi, f["dusuk"], f["yuksek"], ek)
        ana = max(tam["aylar"], key=lambda x: x["gun"])   # donemin cogunun gectigi ay
        ust = gunluk_sinir(ana["ay"], ek) * SM3_KWH / katsayi
        kalan = gun - gecen
        out["okuma"].update(gunluk=round(hiz, 1), tahmin_m3=round(hiz * gun), tahmin_tl=round(tam["tl"]))
        out["sinir"] = {"ay": ana["ay"], "gunluk": round(ust, 1), "toplam": round(ust * gun),
                        "hedef": round((ust * gun - m3) / kalan, 1) if kalan >= 1 and ust * gun > m3 else None,
                        "kesin": all(x["ay"] in KESIN or x["ay"] in ek for x in tam["aylar"])}
        return out
