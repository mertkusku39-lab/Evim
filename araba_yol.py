"""Arabanin guzergahi (Mert 2027-01-01: "nereleri gezmis, kac km gitmis, araba 6 litre yakiyor ona gore ucret cikarsin").

Her yeni konum veri/araba_yol.jsonl dosyasina yazilir (yalniz laptopta). Yolculuklar bu noktalardan hesaplanir.
Yolun kendisi bilinmez, iki nokta arasi duz cizgidir: km icin yol payi eklenir, sonuc yaklasiktir."""
import html
import json
import os
import re
import threading
import time

import requests

from smarttag import uzaklik

SAKLA = 400 * 86400
DUR = 600                 # bir yerde bu kadar kalinca yolculuk biter
KIPIRTI = 150             # metre + iki konumun hata payi
KABA = 500                # hata payi bundan buyuk konum sayilmaz
HIZLI = 60                # m/s: bundan hizli gorunen tek nokta konum hatasidir
YAKIT = {"benzin": "Benzin", "motorin": "Motorin", "lpg": "LPG"}
ILK_FIYAT = {"benzin": 78.70, "motorin": 85.70, "lpg": 46.50}      # Luleburgaz, 1 Ocak 2027 (doviz.com); site okunamazsa
FIYAT_URL = "https://www.doviz.com/akaryakit-fiyatlari/kirklareli/luleburgaz"
FIYAT_ARA = 12 * 3600


def yol_metre(m):
    """Kus ucusu mesafeden yol: noktalar seyreldikce yolun kivrimi daha cok kacar."""
    return m * (1.08 if m < 2000 else 1.14 if m < 6000 else 1.2)


def fiyat_oku(sayfa):
    """Sayfadaki dagiticilarin orta degeri {benzin, motorin, lpg}. Satir: ad, benzin, motorin, lpg ('-' olabilir), tarih."""
    y = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", sayfa)))
    s = r"(?:₺ ?)?(\d{2,3}[.,]\d{2}|-)(?: ?(?:₺|TL))?"
    K = {k: [] for k in YAKIT}
    for x in re.findall(s + " " + s + " " + s + r" (?=\d{2}\.\d{2}\.\d{4})", y):
        for k, v in zip(YAKIT, x):
            if v != "-":
                K[k].append(float(v.replace(",", ".")))
    if len(K["benzin"]) < 3 or len(K["motorin"]) < 3:
        raise ValueError("fiyat yok")
    return {k: sorted(v)[len(v) // 2] for k, v in K.items() if v}


class ArabaYol:
    def __init__(self, yol, ayar_yol, yerler_yol, yer_adi):
        self.yol, self.ayar_yol, self.yer_adi, self.kilit = yol, ayar_yol, yer_adi, threading.RLock()
        self.n, self.a, self.sehir = [], {}, []
        try:
            with open(yol, encoding="utf-8") as f:
                for s in f:
                    try:
                        t, lat, lon, h = json.loads(s)
                        self.n.append((float(t), float(lat), float(lon), float(h)))
                    except (ValueError, TypeError):      # yarim kalmis satir
                        pass
        except OSError:
            pass
        n = sorted(set(self.n))
        self.n = [x for x in n if x[0] > time.time() - SAKLA]
        if len(self.n) < len(n):
            self._yaz(self.yol, "".join(json.dumps(x) + "\n" for x in self.n))
        try:
            with open(ayar_yol, encoding="utf-8") as f:
                self.a = json.load(f)
        except (OSError, ValueError):
            pass
        try:
            with open(yerler_yol, encoding="utf-8") as f:
                for s in f:
                    if s[0] != "#":
                        ad, lat, lon = s.strip().split(";")
                        self.sehir.append((ad, float(lat), float(lon)))
        except (OSError, ValueError):
            pass

    @staticmethod
    def _yaz(yol, yazi):
        fd = os.open(yol + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(yazi)
        os.replace(yol + ".tmp", yol)

    def ekle(self, K):
        """Yeni konumlar (eskiden yeniye). Eski ya da kaba olan alinmaz."""
        with self.kilit:
            yeni = []
            for k in sorted(K, key=lambda k: k["t"]):
                if k["hassas"] <= KABA and k["t"] > (self.n[-1][0] if self.n else 0):
                    yeni.append((round(k["t"]), round(k["lat"], 5), round(k["lon"], 5), round(k["hassas"])))
                    self.n.append(yeni[-1])
            if yeni:
                fd = os.open(self.yol, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as f:
                    f.write("".join(json.dumps(x) + "\n" for x in yeni))

    # --- yolculuklar --------------------------------------------------------------------------------------------
    def yolculuklar(self, bas=0, son=None):
        """bas ile son arasinda baslayan yolculuklar: [{bas, son, nokta: [[lat, lon]], m, suruyor}]"""
        with self.kilit:
            N = [x for x in self.n if x[0] > bas - 2 * 86400]

        def m(a, b):
            return uzaklik(a[1], a[2], b[1], b[2])

        def ayri(a, b):
            return m(a, b) > KIPIRTI + min(a[3], 300) + min(b[3], 300)
        out, P, dur, yol, atla = [], None, None, None, 0      # P: son yer, dur: P'de son gorulme, yol: suren yolculuk
        for x in N:
            if P is None:
                P, dur = x, x[0]
                continue
            if not ayri(P, x):
                dur = x[0]
                if yol and dur - P[0] >= DUR:      # durdu: varis = oraya ilk gelis
                    out.append(yol)
                    yol = None
                elif not yol and x[3] < P[3]:
                    P = x
                continue
            if m(P, x) / max(1, x[0] - dur) > HIZLI and atla < 2:
                atla += 1
                continue
            atla = 0
            if not yol:
                if x[0] - dur > 1200:      # etiket uzun sure gorunmemis: cikis saati yoldan tahmin edilir (60 km/s)
                    dur = max(dur, x[0] - yol_metre(m(P, x)) / 16.7)
                yol = {"bas": round(dur), "nokta": [[P[1], P[2]]], "m": 0}
            yol["m"] += yol_metre(m(P, x))
            yol["nokta"].append([x[1], x[2]])
            yol["son"] = x[0]
            P, dur = x, x[0]
        if yol:
            out.append(dict(yol, suruyor=True))
        return [y for y in out if y["bas"] >= bas and (son is None or y["bas"] < son)]

    def yer(self, lat, lon):
        ad = self.yer_adi({"lat": lat, "lon": lon})
        if ad:
            return ad
        Y = min(((uzaklik(lat, lon, a, b), n) for n, a, b in self.sehir if abs(a - lat) < .3 and abs(b - lon) < .4), default=None)
        return None if not Y or Y[0] > 15000 else Y[1] if Y[0] <= 4000 else Y[1] + " yakını"

    def ozet(self, bas, son=None, now=None):
        now, a, F = now or time.time(), self.ayar(), []
        L = self.yolculuklar(bas, son)
        for y in L:
            G = []
            for p in y["nokta"]:
                ad = self.yer(*p)
                if ad and (not G or G[-1] != ad):
                    G.append(ad)
            uc = [self.yer(*y["nokta"][0]) or "?", self.yer(*y["nokta"][-1]) or "?"]
            ara = []
            for ad in G:
                if ad not in uc and ad not in ara and not ad.endswith(" yakını"):
                    ara.append(ad)
            if y.get("suruyor") and now - y["son"] > 3600:      # etiket sustu: yolculuk bitmis sayilir
                y.pop("suruyor")
            lt = y["m"] / 100000 * a["tuketim"]
            F.append({"bas": y["bas"], "son": y["son"], "suruyor": bool(y.get("suruyor")), "yer": uc, "ara": ara[:6], "km": round(y["m"] / 1000, 1),
                      "lt": round(lt, 2), "tl": round(lt * a["fiyat"]), "nokta": [[round(v, 5) for v in p] for p in y["nokta"]]})
        km = sum(y["m"] for y in L) / 1000
        lt = km / 100 * a["tuketim"]
        return {"yol": F[::-1], "km": round(km, 1), "lt": round(lt, 1), "tl": round(lt * a["fiyat"]), "ayar": a, "ilk": self.n[0][0] if self.n else None}

    # --- yakit --------------------------------------------------------------------------------------------------
    def ayar(self):
        y = self.a.get("yakit") if self.a.get("yakit") in YAKIT else "benzin"
        elle = (self.a.get("elle") or {}).get(y)
        return {"tuketim": self.a.get("tuketim") or 6, "yakit": y, "secildi": bool(self.a.get("yakit")), "elle": bool(elle),
                "fiyat": elle or (self.a.get("fiyat") or {}).get(y) or ILK_FIYAT[y], "fiyat_t": self.a.get("fiyat_t")}

    def ayar_yaz(self, b):
        """Donus: hata yazisi ya da None."""
        def sayi(v, az, cok):
            try:
                v = float(str(v).replace(",", "."))
            except ValueError:
                return None
            return v if az <= v <= cok else None
        with self.kilit:
            if b.get("yakit") is not None:
                if b["yakit"] not in YAKIT:
                    return "?"
                self.a["yakit"] = b["yakit"]
            if b.get("tuketim") is not None:
                v = sayi(b["tuketim"], 1, 40)
                if not v:
                    return "Litre 1 ile 40 arası olmalı"
                self.a["tuketim"] = v
            if "fiyat" in b:      # bos: yeniden siteden
                v = sayi(b["fiyat"], 1, 1000) if str(b["fiyat"] or "").strip() else 0
                if v is None:
                    return "Fiyat anlaşılmadı"
                E = self.a.setdefault("elle", {})
                E[self.ayar()["yakit"]] = v
            self._yaz(self.ayar_yol, json.dumps(self.a, ensure_ascii=False))

    def fiyat_bak(self, now=None):
        now = now or time.time()
        if now - self.a.get("fiyat_t", 0) < FIYAT_ARA or now - self.a.get("fiyat_dene", 0) < 3600:
            return
        self.a["fiyat_dene"] = now
        try:
            r = requests.get(FIYAT_URL, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            f = fiyat_oku(r.text)
            self.a.pop("fiyat_hata", None)
            with self.kilit:
                self.a.update(fiyat=f, fiyat_t=now)
        except (requests.RequestException, ValueError) as e:
            self.a["fiyat_hata"] = "%s %s" % (type(e).__name__, str(e)[:40] if isinstance(e, ValueError) else "")
        with self.kilit:
            self._yaz(self.ayar_yol, json.dumps(self.a, ensure_ascii=False))
