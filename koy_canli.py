"""Koy gorselindeki gercek arabalar ve insanlar (Mert 2026-12-29).

Bahce kamerasi araba yolunda iki yer gorur: "yakin" (evin yani, karenin sag kenari) ve "uzak" (kapi tarafi, cardagin alti).
Mert 2026-12-29: garaja 3, hatta 4 araba girebilir. Uzak tarafta iki araba birden secilirse sokaga yakin olan "kapi" yerindedir.
Evin yanindakinin de ilerisi ("ic") kameranin disinda kalir: garaj kapisindan giren / cikan sayisindan bulunur (_bekleyen).
Gri araba "gri", beyaz araba "beyaz" olarak tutulur; adlari ekranda yazilir. Kim oldugu taninmaz, insanlar sadece sayilir.
Kareler saklanmaz, burada yalnizca kutular ve renk olculeri vardir."""
import threading
import time

ARAC = ("car", "truck", "bus")
GOR, GIT = 3, 8          # araba icin: son 6 bakista 3 kez gorulurse var, ust uste 8 bakis (~2 dk) hic yoksa gitti
ARA = 12                 # araba olcumu arasi (sn)
KISI_SN = 20             # son gorulmeden sonra insan bu kadar kalir
BENZER = 0.55            # park yerinin eski karesiyle benzerligi: bunun ustu "hala orada"
AYDIN, GUNDUZ = 112, 8   # renk ve tanima sadece aydinlik, renkli karede; karanlikta yerin goruntusu eski kareyle karsilastirilir (_gece)
TEYIT, TEYIT_ESKISIZ = 3, 5   # Mert 2027-01-01: garaj kapisi kapandiktan sonra icerideki arabalar teyit edilir: ~35 sn; eski kare yoksa (yeni baslamis) ~1 dk
SABAH = 25               # karanliktan sonra elde eski kare yokken bu kadar bakis (~5 dk) beklenir
HIC = 150                # aydinlikta bu kadar bakis (~30 dk) hic taninmazsa benzerlige bakilmadan gitti
# Gece (Mert 2026-12-29: "gecede gorursun, renk onemli degil, sabah duzeltirsin"). Olculen kayitlar: siyah beyaz gece karesinde bos yer
# bos kareye 0.96-0.99, arabali yer 0.44-0.50 benziyor; lambalar yanikken araba gelince / gidince benzerlik 0.41'e, yoksa 0.94+.
YERLER = {"yakin": [845, 130, 115, 110], "uzak": [670, 70, 170, 95]}     # 960x540 karede
KONTROL = [420, 330, 260, 170]     # cim ve yol: burasi da degistiyse degisen araba degil isik ya da kamera acisidir
BOS, DOLU, AYNI, DURGUN = 0.88, 0.70, 0.75, 0.85
GECE_N = 5               # karar icin ust uste bu kadar ayni bakis (~1 dk)
AYRI = 0.055             # uzak taraftaki iki kutunun ortalari karenin bu kadarindan yakinsa ayni arabadir
GECE_GECIS_SN = 240      # karanlikta: kapidan girdigi kesin goruldu ama yerindeki degisim anlasilamadiysa bu surede yerine konur
GECIS_SN = 420           # kapidan gecen araba bu surede bir yerde gorunmezse goremedigimiz yerdedir
ARA_VERDI = 240          # bu kadar bakilamadiysa (laptop kapandi, kamera koptu) arada kapi acilmis olabilir: "gunduz bostu" bilgisi gecersiz
KAPI_SN = 900            # kapi kapandiktan sonra gelen araba yerine bu surede gecer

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


# Yeni kameralar (Mert 2026-12-29): agaclar, kaldirim, veranda kosesi ve ayni anda bahce kamerasinda da gorulen yurume ile olculdu (~0.5-1 m)
KAMERA_H = {"Kamera_1": [0.4616, 70.1137, -27.3056, -7.9041, 3.1749, -4.5160, -5.2578, 9.2869, 1.0],      # kamelya girisi: evin onu, basamaklar
            "Kamera_2": [149.4146, -293.8941, 5.2850, 143.8498, -127.0922, -135.5132, -0.2438, -40.5557, 1.0]}      # kumes onu cimler: yolun ucu ve cimin ortasi
KAMERA_UST = {"Kamera_1": 0.30, "Kamera_2": 0.22}      # ayak bundan yukaridaysa yer cok belirsiz: sayilmaz


def yer(x, y, H=None):
    """Kamera karesindeki ayak noktasi (0-1) -> gorselde yurunebilir yer (metre)."""
    y = max(0.2, y)
    a, b, c, d, e, f, g, h, k = H or _H
    w = g * x + h * y + k
    if abs(w) < 1e-6:
        w = 1e-6
    u, v = (a * x + b * y + c) / w, (d * x + e * y + f) / w
    if H and u > 5.0:      # yol gorselde gercektekinden kisa
        u, v = max(u, 6.2), v if v < 4.5 else min(6.7, 4.5 + (v - 4.5) * 0.35)
    return round(min(6.6 if v < 7 else 5.0, max(-6.3, u)), 2), round(min(10.8, max(-4.0, v)), 2)


# Mert 2027-01-01: "ablamin arabasini babaminkiyle ayirt edebilir misin". Ikisi de beyaz; ornek gorunuslere benzerlikten (araba_tip) bulunur.
# Olculen 66 kare: kendi ornegine 0.72-0.98, otekine 0.43-0.74, fark hep 0.14 ve ustu.
TIP_EN_AZ, TIP_FARK = 0.72, 0.09


def tip_adi(s):
    """{ad: benzerlik} -> ad; emin degilse None."""
    L = sorted((v, k) for k, v in (s or {}).items())
    return L[-1][1] if len(L) > 1 and L[-1][0] >= TIP_EN_AZ and L[-1][0] - L[-2][0] >= TIP_FARK else None


class KoyCanli:
    tip = None      # fn(kare, kutu) -> ad | None; ornek yoksa hic atanmaz ya da False dondurur

    def __init__(self, olc=None, kapi=None, bos=None, bos_yaz=None):
        self.olc = olc          # fn(kare, kutular, esler) -> {"r": [[b, g, r], ...], "b": [benzerlik | None, ...], "doygun": x, "isik": x}
        self.kilit = threading.Lock()
        self.yerler = {k: {"renk": None, "son": [], "yok": 0, "hic": 0, "oy": [], "ref": None, "kutu": None, "t": 0, "ad": None, "adoy": [], "adt": 0} for k in ("yakin", "uzak", "kapi")}
        self.ic = None          # evin yanindakinin ilerisinde, kameranin gormedigi araba: renk ya da None
        self.gecis = []         # kapidan gecip henuz yerine eslenmeyen arabalar [t, yon]
        self.bos_yakin = 0
        self.kisi = {"bahce": [], "kumes": [], **{k: [] for k in KAMERA_H}}   # [{x, y, t}]
        self.t_arac = self.t_bahce = 0
        self.gece = None
        self.kapi = kapi or (lambda: (None, None))      # fn() -> garaj kapisinin son (acilis, kapanis) ani
        self.bos, self.bos_yaz = dict(bos or {}), bos_yaz or (lambda k, kare: None)     # yer -> bos halinin siyah beyaz karesi
        self.g = {"mod": None, "ref": {}, "once": None, "say": {}, "kapi": {}, "cikti": 0, "not": {}}
        self.t_gunduz, self.sb_kare = 0, None
        self.t_bakis = 0        # arabalara son bakis (yeniden baslasa da saklanir)
        self.bos_eski = {}      # yer -> kac bakistir bos karesinin kontrol bolgesi tutmuyor (kamera oynamis)

    # ---- arabalar ----
    def _dagit(self, bulunan, W, H):
        """Bulunan arabalari yerlere dagitir -> {yer: bulgu}. Uzak tarafta soldaki (sokaga yakin) ikinci araba "kapi" olur."""
        en, uzak, orta = {}, [], lambda k: (k[0] + k[2] / 2) / W
        for q in sorted((q for q in bulunan if q["s"] in ARAC), key=lambda q: -q["p"]):
            k = self.hangi(q["k"], W, H)
            if k == "yakin":
                en.setdefault(k, q)
            elif k and len(uzak) < 2 and all(abs(orta(q["k"]) - orta(u["k"])) >= AYRI for u in uzak):
                uzak.append(q)
        uzak.sort(key=lambda q: -orta(q["k"]))
        if len(uzak) == 2:
            en["uzak"], en["kapi"] = uzak
        elif uzak:      # tek kutu: iki yer de doluysa kendi eski yerine en yakin olan
            q, y = uzak[0], self.yerler
            fark = {k: abs(orta(y[k]["kutu"]) - orta(q["k"])) for k in ("uzak", "kapi") if y[k]["renk"] and y[k]["kutu"]}
            en["kapi" if "kapi" in fark and fark["kapi"] < fark.get("uzak", AYRI) else "uzak"] = q
        return en

    def gecti(self, yon, t):
        """Garaj kapisindan araba gecti (kayittan): yon "girdi" | "çıktı"."""
        with self.kilit:
            self.gecis = (self.gecis + [[t, yon]])[-8:]

    def _bekleyen(self, now):
        """Kapidan gecen arabayi yerlerdeki degisimle eslestirir; esi yoksa kameranin goremedigi yerde sayar. Kilit icinde cagrilir."""
        y = self.yerler
        self.bos_yakin = 0 if y["yakin"]["renk"] or self.gece else self.bos_yakin or now
        if self.ic and self.bos_yakin and now - self.bos_yakin > 1800:      # evin yani yarim saattir bossa ilerisi de bostur
            self.ic = None
        while self.gecis and now - self.gecis[0][0] > (GECE_GECIS_SN if self.gece else GECIS_SN):
            t, yon = self.gecis.pop(0)
            giren = yon == "girdi"
            es = next((k for k in y if y[k]["t"] >= t - 60 and bool(y[k]["renk"]) == giren and y[k].get("es") != y[k]["t"]), None)
            if es:
                y[es]["es"] = y[es]["t"]
                continue
            ters = next((g for g in self.gecis if g[1] != yon and g[0] - t < 600), None)      # cikip hemen geri giren
            if ters:
                self.gecis.remove(ters)
            elif not giren:
                self.ic = None if not self.gece else self.ic      # karanlikta cikani _gece bosaltir
            elif self.gece and (bos := next((k for k in ("uzak", "yakin", "kapi") if not y[k]["renk"]), None)):
                y[bos].update(ad=None, adoy=[], renk="belirsiz", oy=[], yok=0, hic=0, kutu=None, ref=None, son=[], t=int(now), es=int(now))
            elif y["yakin"]["renk"]:
                self.ic = "belirsiz"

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
        if self.t_bakis and now - self.t_bakis > ARA_VERDI:
            self.t_gunduz = 0
        self.t_bakis = now
        en = self._dagit(bulunan, W, H)
        kutular = [(en[k]["k"] if k in en else self.yerler[k]["kutu"]) for k in self.yerler]
        o = self.olc(kare, kutular, [self.yerler[k]["ref"] for k in self.yerler])
        karanlik = o["doygun"] < GUNDUZ or o["isik"] < AYDIN
        if karanlik:
            self._gece(kare, "sb" if o["doygun"] < 3 else "lamba", W, H, now)
            return
        self._gun_dogdu(now)
        tipler = {}
        for k, q in en.items():     # kim oldugu belli olduktan sonra 5 dakikada bir bakilir
            y = self.yerler[k]
            if self.tip and y["renk"] == "beyaz" and q["p"] >= 0.15 and (not y["ad"] or len(y["adoy"]) < 7 or now - y["adt"] > 300):
                a = self.tip(kare, q["k"])
                if a is not False:
                    tipler[k] = a
        with self.kilit:
            for k, a in tipler.items():
                y = self.yerler[k]
                y.update(adoy=(y["adoy"] + [a])[-7:], adt=now)
                y["ad"] = self._ad(y["adoy"])
            self.gece = False
            kapandi = (self.kapi() or (None, None))[1]
            teyit = bool(kapandi) and 0 <= now - kapandi < KAPI_SN
            for i, k in enumerate(self.yerler):
                y, q, benzer = self.yerler[k], en.get(k), o["b"][i]
                y["son"] = (y["son"] + [1 if q else 0])[-6:]
                if q:
                    y["kutu"] = q["k"]
                    if o["r"][i]:
                        y["oy"] = (y["oy"] + ["beyaz" if min(o["r"][i]) >= 140 else "gri"])[-7:]
                if y["renk"] is None:
                    if sum(y["son"]) >= GOR:
                        y.update(renk=self._renk(y), yok=0, hic=0, t=int(now), ref=kare)
                    elif not any(y["son"]):
                        y.update(oy=[], kutu=None, ref=None)
                    continue
                if y["renk"] == "belirsiz" or len(y["oy"]) >= 3:
                    y["renk"] = self._renk(y) if y["oy"] else y["renk"]
                duruyor = bool(q) or (benzer is not None and benzer >= BENZER)
                y["yok"], y["hic"] = 0 if duruyor else y["yok"] + 1, 0 if q else y["hic"] + 1
                if q or (benzer is not None and benzer >= 0.8):
                    y["ref"] = kare
                if y["yok"] >= ((TEYIT if y["ref"] else TEYIT_ESKISIZ) if teyit else GIT if y["ref"] else SABAH) or y["hic"] >= HIC:
                    self._bosalt(y, now)
            self._bekleyen(now)

    @staticmethod
    def _ad(oy):
        """En az 3 bakista ayni ad ve karsi oy en cok dortte biri kadarsa o ad."""
        L = [a for a in oy if a]
        ad = max(set(L), key=L.count) if L else None
        return ad if ad and L.count(ad) >= 3 and len(L) - L.count(ad) <= L.count(ad) / 4 else None

    @staticmethod
    def _bosalt(y, now):
        y.update(ad=None, adoy=[], adt=0, renk=None, yok=0, hic=0, oy=[], ref=None, kutu=None, son=[], t=int(now))

    @staticmethod
    def _renk(y):
        return max(set(y["oy"]), key=y["oy"].count) if y["oy"] else "belirsiz"

    # ---- gece ----
    def _gece(self, kare, mod, W, H, now):
        """Karanlikta araba taninmaz (golgeyi araba saniyor), yerin goruntusu karsilastirilir. Siyah beyaz karede bos yerin karesi
        varsa kesin bakilir; yoksa ve lambalar yanikken yalnizca garaj kapisi acildiysa "degisti" sayilir."""
        g, ac = self.g, (self.kapi() or (None, None))
        acilis, kapanis = ac
        if g["mod"] != mod or not self.gece:
            g.update(mod=mod, ref={}, once=None, say={})
        adlar = list(YERLER) + ["kontrol"]
        olcek = lambda k: [int(k[0] * W / 960), int(k[1] * H / 540), int(k[2] * W / 960), int(k[3] * H / 540)]  # noqa: E731
        kutu = {a: olcek(YERLER.get(a, KONTROL)) for a in adlar}
        ist = [("ref", a, g["ref"].get(a)) for a in adlar] + [("once", a, g["once"]) for a in YERLER]
        if mod == "sb":
            ist += [("bos", a, self.bos.get(a)) for a in YERLER] + [("bosk", a, self.bos.get(a)) for a in YERLER]
        o = self.olc(kare, [kutu["kontrol"] if n == "bosk" else kutu[a] for n, a, _ in ist], [e for _, _, e in ist], 3)
        b = {(n, a): v for (n, a, _), v in zip(ist, o["b"])}
        with self.kilit:
            self.gece = True
            self.yerler["kapi"]["ref"] = None
            if mod == "sb":
                self.sb_kare = kare
            isik = b["ref", "kontrol"] is not None and b["ref", "kontrol"] < AYNI      # lamba yandi / sondu ya da kamera dondu
            if isik or b["ref", "kontrol"] is None or b["ref", "kontrol"] >= 0.9:
                g["ref"]["kontrol"] = kare
            for a in YERLER:
                y, dolu = self.yerler[a], self.yerler[a]["renk"] is not None
                y["ref"], yeni = None, None
                durgun = b["once", a] is not None and b["once", a] >= DURGUN
                son_kapi = (kapanis or acilis or 0)
                kapi_yeni = bool(acilis) and g["kapi"].get(a) != acilis and now - son_kapi < KAPI_SN
                kesin = b.get(("bos", a)) if (b.get(("bosk", a)) or 0) >= DURGUN else None
                g["not"][a] = [mod, kesin, b["ref", a], b["ref", "kontrol"]]
                if kesin is not None:
                    # gelen araba icin kapinin bu yer bosaldigindan beri acilmis olmasi gerekir; giden icin gerekmez
                    yeni = "bos" if kesin >= BOS and dolu else "dolu" if kesin <= DOLU and not dolu and son_kapi >= y["t"] - 180 and acilis else None
                elif b["ref", a] is not None and b["ref", a] < AYNI and not isik and kapi_yeni:
                    yeni = "bos" if dolu else "dolu"
                if isik:
                    g["ref"][a], g["say"][a] = kare, 0
                    if kesin is None:
                        continue
                if yeni and durgun:
                    g["say"][a] = g["say"].get(a, 0) + 1
                    if g["say"][a] >= GECE_N:
                        if yeni == "bos":
                            self._bosalt(y, now)
                        else:
                            y.update(ad=None, adoy=[], renk="belirsiz", oy=[], yok=0, hic=0, kutu=None, t=int(now))
                        g["kapi"][a], g["cikti"] = acilis, 0
                        g["ref"][a], g["say"][a] = kare, 0
                    continue
                g["say"][a] = 0
                if b["ref", a] is None or b["ref", a] >= AYNI or (durgun and not kapi_yeni):
                    g["ref"][a] = kare
                # bos karesi yoksa: gunduzden beri kapi hic acilmadiysa ve gunduz bossa bu kare bostur
                # Mert 2027-01-01: kamera oynayinca eski bos kare hic tutmuyordu, giden araba silinmedi: tutmayan kare de yenilenir
                bosk = b.get(("bosk", a))
                self.bos_eski[a] = self.bos_eski.get(a, 0) + 1 if bosk is not None and bosk < DURGUN and (b["ref", "kontrol"] or 0) >= 0.9 else 0
                if mod == "sb" and (a not in self.bos or self.bos_eski[a] >= GECE_N) and not dolu and self.t_gunduz and son_kapi < self.t_gunduz - 180:
                    self._bos_ogren(a, kare)
            g["once"] = kare
            if g["cikti"] and now - g["cikti"] > 240:      # kayit "araba cikti" dedi ama yerlerde degisim gorulemedi: kapi tarafindaki gider
                k = next((k for k in ("kapi", "uzak", "yakin") if self.yerler[k]["renk"]), None)
                if not k:
                    self.ic = None
                else:
                    self._bosalt(self.yerler[k], now)
                    g["ref"].pop(k, None)
                    g["kapi"][k] = acilis
                g["cikti"] = 0
            self._bekleyen(now)

    def bos_koy(self, kare):
        """Araba yokken cekildigi gozle gorulmus siyah beyaz kare: iki yerin de bos hali olur."""
        with self.kilit:
            for a in YERLER:
                self._bos_ogren(a, kare)

    def _bos_ogren(self, a, kare):
        self.bos[a] = kare
        self.bos_eski[a] = 0
        self.bos_yaz(a, kare)

    def _gun_dogdu(self, now):
        """Aydinlik bakis. Gece karesinden ~10 dk sonra yer hala bossa ve kapi acilmadiysa o gece karesi "bos yer" olarak saklanir."""
        ilk = self.t_gunduz
        self.t_gunduz = now
        self.g["cikti"] = 0
        if self.gece:
            self.t_sabah = now
        if not (ilk and self.sb_kare and not self.gece and now - getattr(self, "t_sabah", now) > 600):
            return
        acilis, kapanis = self.kapi() or (None, None)
        if (kapanis or acilis or 0) < self.t_sabah - 300:
            for a in YERLER:
                if self.yerler[a]["renk"] is None and not any(self.yerler[a]["son"]):
                    self._bos_ogren(a, self.sb_kare)
        self.sb_kare = None

    def cikti(self, now=None):
        """Garaj kapisindan karanlikta bir araba cikti (kayittan). Hangi yerin bosaldigina _gece bakar; goremezse 4 dk sonra kapi tarafindaki gider."""
        now = now or time.time()
        with self.kilit:
            acilis = (self.kapi() or (None, None))[0]
            if self.gece and not (acilis and acilis in self.g["kapi"].values()):
                self.g["cikti"] = now

    # ---- insanlar ----
    def insanlar(self, kam, bulunan, W=960, H=540, now=None):
        """kam: bahce | kumes | Kamera_1 | Kamera_2. Yeni gorulen, daha once hic kipirdamamis zayif bulgu sayilmaz (gece saksi insan sanilmasin)."""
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
            elif kam in KAMERA_H:
                q8 = KAMERA_H[kam]
                ufuk = (q8[6] * (x + w / 2) / W + q8[7] * (y + h) / H + 1) * (q8[6] * 0.5 + q8[7] + 1)      # eksi: zemin degil
                if h < 0.08 * H or (y + h) / H < KAMERA_UST[kam] or ufuk <= 0:
                    continue
                p = yer((x + w / 2) / W, min(1, (y + h) / H), KAMERA_H[kam])
            else:
                p = KUMES_UZAK if (y + h) / H < 0.5 else KUMES_YAKIN
            yeni.append({"x": p[0], "y": p[1], "p": q["p"], "k": q["k"], "t": now})
        with self.kilit:
            if kam == "bahce":
                self.t_bahce = now
            sure = KISI_SN if kam in ("bahce", "kumes") else KISI_SN + 12      # yeni kameralara daha seyrek bakiliyor
            eski, out, bos = [e for e in self.kisi[kam] if now - e["t"] < sure], [], None
            diger = [e for k, l in self.kisi.items() if k not in (kam, "kumes") for e in l if kam != "kumes" and e.get("ok") and now - e["t"] < KISI_SN]
            for n in sorted(yeni, key=lambda n: -n["p"]):
                bos = min((e for e in eski if e not in [o.get("e") for o in out]),
                          key=lambda e: (e["x"] - n["x"]) ** 2 + (e["y"] - n["y"]) ** 2, default=None)
                esik = 0.45 if bos and bos.get("ok") else 0.6
                if n["p"] < esik and not (bos and n["p"] >= 0.45):
                    continue
                # baska kameranin az once gordugu, buraya yakin kisi ayni kisidir: gorselde ziplamasin, yurumeye devam etsin
                es = None if bos else next((e for e in diger if (e["x"] - n["x"]) ** 2 + (e["y"] - n["y"]) ** 2 < 9 and e["no"] not in [o["no"] for o in out]), None)
                n["ok"], n["e"], n["no"] = bool(bos or es) or n["p"] >= 0.75, bos, (bos or es or {}).get("no") or int(now * 10) % 100000 + len(out)
                out.append(n)
            alinan = [o.pop("e") for o in out]
            self.kisi[kam] = out + [e for e in eski if e not in alinan]

    def durum(self, now=None):
        now = now or time.time()
        with self.kilit:
            arac = {k: y["renk"] for k, y in self.yerler.items()}
            adlar = {k: y["ad"] if y["renk"] == "beyaz" else None for k, y in self.yerler.items()} if self.tip else None
            if arac["kapi"] and not arac["uzak"]:       # tek araba varsa gorselde cardagin altinda durur
                arac.update(uzak=arac["kapi"], kapi=None)
                if adlar:
                    adlar.update(uzak=adlar["kapi"], kapi=None)
            arac["ic"] = self.ic
            kisi = [e for e in self.kisi["bahce"] if e.get("ok") and now - e["t"] < KISI_SN]
            for kam in KAMERA_H:      # ayni kisiyi iki kamera gorurse tek figur; yeni gorulen yer gecerli
                kendi = []
                for e in self.kisi[kam]:
                    if not e.get("ok") or now - e["t"] >= KISI_SN + 12:
                        continue
                    ayni = next((b for b in kisi if b["no"] == e["no"] or (e["x"] - b["x"]) ** 2 + (e["y"] - b["y"]) ** 2 < 6.25), None)
                    if ayni is None:
                        kendi.append(e)
                    elif e["t"] > ayni["t"] + 6:
                        kisi[kisi.index(ayni)] = dict(e, no=ayni["no"])
                kisi += kendi
            for e in self.kisi["kumes"]:
                if e.get("ok") and now - e["t"] < KISI_SN and all((e["x"] - b["x"]) ** 2 + (e["y"] - b["y"]) ** 2 > 9 for b in kisi):
                    kisi.append(e)
            # Evim yeniden baslayinca ya da kamera kopunca son bilinen durum gosterilir (var=False iken ekran eski, arabali resmi cizer)
            return {"var": True, "arac": arac, "arac_ad": adlar,
                    "kisi": [[e["no"], e["x"], e["y"]] for e in kisi][:6]}

    def sakla(self):
        with self.kilit:
            return dict({k: {"renk": y["renk"], "kutu": y["kutu"], "oy": y["oy"], "t": y["t"], "ad": y["ad"], "adoy": y["adoy"]} for k, y in self.yerler.items()}, ic=self.ic, t_gunduz=int(self.t_gunduz), t_bakis=int(self.t_bakis))

    def yukle(self, d):
        self.ic = (d or {}).get("ic")
        self.t_gunduz, self.t_bakis = (d or {}).get("t_gunduz") or 0, (d or {}).get("t_bakis") or 0
        for k, y in (d or {}).items():
            if k in self.yerler and isinstance(y, dict):
                self.yerler[k].update(renk=y.get("renk"), kutu=y.get("kutu"), oy=y.get("oy") or [], t=y.get("t") or 0, ad=y.get("ad"), adoy=y.get("adoy") or [])
