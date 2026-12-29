"""Koy gorselindeki gercek arabalar ve insanlar (Mert 2026-12-29).

Bahce kamerasi araba yolunda iki yer gorur: "yakin" (evin yani, karenin sag kenari) ve "uzak" (kapi tarafi, cardagin alti).
Gri araba "gri", beyaz araba "beyaz" olarak tutulur; adlari ekranda yazilir. Kim oldugu taninmaz, insanlar sadece sayilir.
Kareler saklanmaz, burada yalnizca kutular ve renk olculeri vardir."""
import threading
import time

ARAC = ("car", "truck", "bus")
GOR, GIT = 3, 8          # araba icin: son 6 bakista 3 kez gorulurse var, ust uste 8 bakis (~2 dk) hic yoksa gitti
ARA = 12                 # araba olcumu arasi (sn)
KISI_SN = 20             # son gorulmeden sonra insan bu kadar kalir
BENZER = 0.55            # park yerinin eski karesiyle benzerligi: bunun ustu "hala orada"
AYDIN, GUNDUZ = 112, 8   # renk ve "gitti" karari sadece aydinlik, renkli karede; karanlikta son durum tutulur, cikisi garaj kapisi soyler
SABAH = 25               # karanliktan sonra elde eski kare yokken bu kadar bakis (~5 dk) beklenir
HIC = 150                # aydinlikta bu kadar bakis (~30 dk) hic taninmazsa benzerlige bakilmadan gitti

# bahce karesi (0-1) -> dunya metresi (static/koy3d.js pr() ile ayni eksenler). Karsilikli dort nokta: tasli yolun kenari ve cimin uclari
_KARE = ((715 / 960, 1.0), (490 / 960, 172 / 540), (700 / 960, 118 / 540), (1.0, 235 / 540))
_DUNYA = ((5.1, -4.6), (5.1, 7.4), (-4.2, 10.6), (-4.2, -3.2))
KUMES_YAKIN, KUMES_UZAK = (7.35, 7.2), (-5.4, 10.6)   # kumes kamerasinin gordugu insan: kumesin onu ya da garaj kapisinin yani


def _homografi(a, b):
    m = []
    for (x, y), (u, v) in zip(a, b):
        m.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        m.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    for i in range(8):   # Gauss-Jordan
        p = max(range(i, 8), key=lambda r: abs(m[r][i]))
        m[i], m[p] = m[p], m[i]
        d = m[i][i]
        m[i] = [q / d for q in m[i]]
        for r in range(8):
            if r != i:
                k = m[r][i]
                m[r] = [q - k * w for q, w in zip(m[r], m[i])]
    return [m[i][8] for i in range(8)] + [1.0]


_H = _homografi(_KARE, _DUNYA)


def yer(x, y):
    """Bahce karesindeki ayak noktasi (0-1) -> gorselde yurunebilir yer (metre)."""
    y = max(0.2, y)
    a, b, c, d, e, f, g, h, k = _H
    w = g * x + h * y + k
    if abs(w) < 1e-6:
        w = 1e-6
    u, v = (a * x + b * y + c) / w, (d * x + e * y + f) / w
    return round(min(6.6 if v < 7 else 5.0, max(-6.3, u)), 2), round(min(10.8, max(-4.0, v)), 2)


class KoyCanli:
    def __init__(self, olc=None):
        self.olc = olc          # fn(kare, kutular, esler) -> {"r": [[b, g, r], ...], "b": [benzerlik | None, ...], "doygun": x, "isik": x}
        self.kilit = threading.Lock()
        self.yerler = {k: {"renk": None, "son": [], "yok": 0, "hic": 0, "oy": [], "ref": None, "kutu": None, "t": 0} for k in ("yakin", "uzak")}
        self.kisi = {"bahce": [], "kumes": []}   # [{x, y, t}]
        self.t_arac = self.t_bahce = 0
        self.gece = None

    # ---- arabalar ----
    @staticmethod
    def hangi(kutu, W, H):
        x, y, w, h = kutu
        ox, alt = (x + w / 2) / W, (y + h) / H
        if ox < 0.70 or y / H > 0.36 or not 0.18 < alt < 0.62 or not 0.05 < w / W < 0.2:
            return None
        return "yakin" if ox > 0.885 else "uzak"

    def arabalar(self, kare, bulunan, W=960, H=540, now=None):
        now = now or time.time()
        if now - self.t_arac < ARA:
            return
        self.t_arac = now
        en = {}
        for q in bulunan:
            if q["s"] in ARAC:
                k = self.hangi(q["k"], W, H)
                if k and (k not in en or q["p"] > en[k]["p"]):
                    en[k] = q
        kutular = [(en[k]["k"] if k in en else self.yerler[k]["kutu"]) for k in self.yerler]
        o = self.olc(kare, kutular, [self.yerler[k]["ref"] for k in self.yerler])
        karanlik = o["doygun"] < GUNDUZ or o["isik"] < AYDIN
        with self.kilit:
            self.gece = karanlik
            for i, k in enumerate(self.yerler):
                y, q, benzer = self.yerler[k], en.get(k), o["b"][i]
                y["son"] = (y["son"] + [1 if q else 0])[-6:]
                if q:
                    y["kutu"] = q["k"]
                    if not karanlik and o["r"][i]:
                        y["oy"] = (y["oy"] + ["beyaz" if min(o["r"][i]) >= 140 else "gri"])[-7:]
                if y["renk"] is None:
                    if sum(y["son"]) >= GOR:
                        y.update(renk=self._renk(y), yok=0, hic=0, t=int(now), ref=None if karanlik else kare)
                    elif not any(y["son"]):
                        y.update(oy=[], kutu=None, ref=None)
                    continue
                if y["renk"] == "belirsiz" or len(y["oy"]) >= 3:
                    y["renk"] = self._renk(y) if y["oy"] else y["renk"]
                if karanlik:
                    y["ref"] = None
                    continue
                duruyor = bool(q) or (benzer is not None and benzer >= BENZER)
                y["yok"], y["hic"] = 0 if duruyor else y["yok"] + 1, 0 if q else y["hic"] + 1
                if q or (benzer is not None and benzer >= 0.8):
                    y["ref"] = kare
                if y["yok"] >= (GIT if y["ref"] else SABAH) or y["hic"] >= HIC:
                    self._bosalt(y, now)

    @staticmethod
    def _bosalt(y, now):
        y.update(renk=None, yok=0, hic=0, oy=[], ref=None, kutu=None, son=[], t=int(now))

    @staticmethod
    def _renk(y):
        return max(set(y["oy"]), key=y["oy"].count) if y["oy"] else "belirsiz"

    def cikti(self, now=None):
        """Garaj kapisindan karanlikta bir araba cikti: en son giren (kapi tarafindaki) gider."""
        now = now or time.time()
        with self.kilit:
            k = "uzak" if self.yerler["uzak"]["renk"] else "yakin"
            if self.gece and self.yerler[k]["renk"]:
                self._bosalt(self.yerler[k], now)

    # ---- insanlar ----
    def insanlar(self, kam, bulunan, W=960, H=540, now=None):
        """kam: bahce | kumes. Yeni gorulen, daha once hic kipirdamamis zayif bulgu sayilmaz (gece saksi insan sanilmasin)."""
        now = now or time.time()
        yeni = []
        for q in bulunan:
            if q["s"] != "person":
                continue
            x, y, w, h = q["k"]
            if kam == "bahce":
                if h < 0.06 * H or (y + h) / H < 0.2:   # catidaki ve cok uzaktaki sayilmaz
                    continue
                p = yer((x + w / 2) / W, min(1, (y + h) / H))
            else:
                p = KUMES_UZAK if (y + h) / H < 0.5 else KUMES_YAKIN
            yeni.append({"x": p[0], "y": p[1], "p": q["p"], "k": q["k"], "t": now})
        with self.kilit:
            if kam == "bahce":
                self.t_bahce = now
            eski, out, bos = [e for e in self.kisi[kam] if now - e["t"] < KISI_SN], [], None
            for n in sorted(yeni, key=lambda n: -n["p"]):
                bos = min((e for e in eski if e not in [o.get("e") for o in out]),
                          key=lambda e: (e["x"] - n["x"]) ** 2 + (e["y"] - n["y"]) ** 2, default=None)
                esik = 0.45 if bos and bos.get("ok") else 0.6
                if n["p"] < esik and not (bos and n["p"] >= 0.45):
                    continue
                n["ok"], n["e"], n["no"] = bool(bos) or n["p"] >= 0.75, bos, (bos or {}).get("no") or int(now * 10) % 100000 + len(out)
                out.append(n)
            alinan = [o.pop("e") for o in out]
            self.kisi[kam] = out + [e for e in eski if e not in alinan]

    def durum(self, now=None):
        now = now or time.time()
        with self.kilit:
            arac = {k: y["renk"] for k, y in self.yerler.items()}
            kisi = [e for e in self.kisi["bahce"] if e.get("ok") and now - e["t"] < KISI_SN]
            for e in self.kisi["kumes"]:
                if e.get("ok") and now - e["t"] < KISI_SN and all((e["x"] - b["x"]) ** 2 + (e["y"] - b["y"]) ** 2 > 9 for b in kisi):
                    kisi.append(e)
            return {"var": bool(self.t_arac) and now - self.t_arac < 900, "arac": arac,
                    "kisi": [[e["no"], e["x"], e["y"]] for e in kisi][:6]}

    def sakla(self):
        with self.kilit:
            return {k: {"renk": y["renk"], "kutu": y["kutu"], "oy": y["oy"], "t": y["t"]} for k, y in self.yerler.items()}

    def yukle(self, d):
        for k, y in (d or {}).items():
            if k in self.yerler and isinstance(y, dict):
                self.yerler[k].update(renk=y.get("renk"), kutu=y.get("kutu"), oy=y.get("oy") or [], t=y.get("t") or 0)
