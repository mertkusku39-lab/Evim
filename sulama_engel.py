"""Sulama icin calisma engeli (Mert 2026-12-30: "bazen yazin cimlerde oturuyoruz veya malzeme birakiyoruz, onlari gorurse o bolge
acilmasin, ertele; hangi kameradan nereye bakacagini seceriz").

Bolge basina: kamera + parmakla cizilen alan + neye bakilsin (insan / malzeme) + en cok ne kadar ertelensin. Program saati gelince
3 kare alinir. Insan ve bilinen esyalar (sandalye, masa, bisiklet...) tanimayla, digerleri alanin bos halinin kareleriyle
karsilastirilarak bulunur (tanima.engel_olc). Mert "burasi bos" derse o kare de bos hali olarak ogrenilir.
Bos kareler sadece laptopta, veri/sulama_engel/ icinde durur."""
import os
import threading
import time

ESYA = {"chair": "sandalye", "couch": "koltuk", "bench": "bank", "dining_table": "masa", "umbrella": "şemsiye", "backpack": "çanta", "handbag": "çanta",
        "suitcase": "bavul", "bicycle": "bisiklet", "sports_ball": "top", "motorcycle": "motosiklet", "car": "araba", "truck": "araba", "laptop": "bilgisayar",
        "bottle": "şişe", "cup": "bardak", "teddy_bear": "oyuncak", "skateboard": "kaykay", "bed": "yatak"}
INSAN_P, INSAN_KESIN, ESYA_P = 0.45, 0.65, 0.4
REF_EN_COK = 6            # gunduz ve gece ayri ayri
HATA_EN_COK = 3           # kamera bu kadar denemede goruntu vermezse sulama yapilir, Mert'e haber gider
TEKRAR = 300              # ertelenen bolgeye bu kadar sn'de bir yeniden bakilir
EN_COK = (30, 60, 120, 180)


def icinde(x, y, alan):
    ic, j = False, len(alan) - 1
    for i in range(len(alan)):
        (xi, yi), (xj, yj) = alan[i], alan[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            ic = not ic
        j = i
    return ic


def _ust_uste(a, b):
    w, h = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h / (a[2] * a[3] + b[2] * b[3] - w * h) if w > 0 and h > 0 else 0.0


def _alanda(q, alan, kisi):
    """Kutu alanda mi. Insanda ayaginin bastigi yere bakilir: kameranin onunden gecen, goruntude alanin ustune binse de alanda degildir
    (Mert 2026-12-30). Kutu resmin altindan tasiyorsa ayaklar gorunmuyor, kisi kameraya yakindir: alan alt kenara kadar iniyorsa sayilir."""
    x, alt = q[0] + q[2] / 2, q[1] + q[3]
    if not kisi:
        return icinde(x, min(.999, q[1] + q[3] * .97), alan) or icinde(x, q[1] + q[3] / 2, alan)
    if alt >= .98:
        return icinde(x, .995, alan)
    return any(icinde(q[0] + q[2] * a, alt - q[3] * b, alan) for a in (.25, .5, .75) for b in (.03, .1))


def karar(olcumler, alan, insan=True, malzeme=True, bilinen=()):
    """3 karenin olcumu -> {"ne": "insan" | "malzeme" | "", "ad", "kutu"}. bilinen: alan bosken de taninan (yanlis) kutular."""
    kisi, esya, leke = [], [], []
    for o in olcumler:
        W, H = o["boy"]
        k, e = None, None
        for x in sorted(o["ok"], key=lambda x: -x["p"]):
            q = [x["k"][0] / W, x["k"][1] / H, x["k"][2] / W, x["k"][3] / H]
            if not _alanda(q, alan, x["s"] == "person") or any(_ust_uste(q, b) > .5 for b in bilinen):
                continue
            if x["s"] == "person" and x["p"] >= INSAN_P:
                k = k or (x["p"], q)
            elif x["s"] in ESYA and x["p"] >= ESYA_P:
                e = e or (x["p"], q, ESYA[x["s"]])
        if k:
            kisi.append(k)
        if e:
            esya.append(e)
        if o.get("leke", 0) >= o.get("sinir", 1e9):
            leke.append(o["kutu"])
    n = min(2, len(olcumler))
    if insan and kisi and (len(kisi) >= n or max(kisi)[0] >= INSAN_KESIN):
        return {"ne": "insan", "ad": "insan", "kutu": max(kisi)[1]}
    if malzeme and len(esya) >= n:
        return {"ne": "malzeme", "ad": max(esya)[2], "kutu": max(esya)[1]}
    # esya yerinde durur: leke iki karede ayni yerde olmali (Mert 2026-12-30: gecen tavuk, konan kus ertelemesin)
    dur = [b for b in leke if sum(_ust_uste(b, c) > .25 for c in leke) >= n]
    if malzeme and dur:
        return {"ne": "malzeme", "ad": "eşya", "kutu": dur[-1]}
    return {"ne": "", "ad": "", "kutu": None}


class Engel:
    def __init__(self, klasor, yukle, yaz, kareler, olc, taze=None):
        """kareler(kamera) -> [jpeg, ...] (yeniden eskiye degil, sirayla); olc(jpeg, [bos jpeg], alan) -> isci cevabi"""
        self.klasor, self.yaz, self.kareler, self.olc = klasor, yaz, kareler, olc
        self.kilit = threading.RLock()
        self.bak_kilit = threading.Lock()      # ayni anda tek kamera: laptop yorulmasin
        self.d = None
        self._yukle = yukle
        self.son = {}                          # bolge -> {"t", "ne", "ad", "kutu", "hata", "kare"}
        self.calisan = set()
        self.taze = taze or kareler            # kamera -> su anki kare(ler): sulama surerken gecikmesin
        self._onceki = {}                      # bolge -> (zaman, son olcum)
        self.izle = {}                         # sulama surerken insan var mi: bolge -> {"t", "ne", "ad", "kutu", "hata", "kare"}

    def _oku(self):
        if self.d is None:
            v = self._yukle()
            self.d = v if isinstance(v, dict) else {}
        return self.d

    def al(self, zid):
        with self.kilit:
            v = self._oku().get(zid)
            return dict(v) if v else None

    def hepsi(self):
        with self.kilit:
            return {z: dict({k: v[k] for k in ("kam", "alan", "insan", "malzeme", "en_cok")}, izle=bool(v.get("izle"))) for z, v in self._oku().items()}

    def kaydet(self, zid, kam, alan, insan, malzeme, en_cok, kare=None, izle=False):
        with self.kilit:
            eski = self._oku().get(zid) or {}
            ayni = eski.get("kam") == kam and eski.get("alan") == alan
            if not ayni:
                self._ref_sil(eski)
            self.d[zid] = {"kam": kam, "alan": alan, "insan": bool(insan), "malzeme": bool(malzeme), "en_cok": en_cok, "izle": bool(izle), "ref": eski.get("ref", []) if ayni else []}
            self.son.pop(zid, None)
            self.yaz(self.d)
        if kare and not ayni:
            self.ogren(zid, kare)

    def sil(self, zid):
        with self.kilit:
            self._ref_sil(self._oku().pop(zid, None) or {})
            self.son.pop(zid, None)
            self.yaz(self.d)

    def _ref_sil(self, v):
        for x in v.get("ref") or []:
            try:
                os.remove(os.path.join(self.klasor, os.path.basename(x["f"])))
            except OSError:
                pass

    def _refler(self, v):
        out = []
        for x in v.get("ref") or []:
            try:
                with open(os.path.join(self.klasor, os.path.basename(x["f"])), "rb") as f:
                    out.append(f.read())
            except OSError:
                pass
        return out

    def ogren(self, zid, kare, olcum=None):
        """Bu karede alan bos: karsilastirma karelerine ekle."""
        v = self.al(zid)
        if not v or not kare:
            return
        o = olcum or self.olc(kare, [], v["alan"])
        W, H = o["boy"]
        ad = f"{''.join(c for c in zid if c.isalnum())[:20]}-{int(time.time() * 1000)}.jpg"
        os.makedirs(self.klasor, exist_ok=True)
        with open(os.path.join(self.klasor, ad), "wb") as f:
            f.write(kare)
        with self.kilit:
            v = self._oku().get(zid)
            if v is None:
                return
            v["ref"].append({"f": ad, "gun": bool(o.get("gunduz")), "t": int(time.time()),
                             "kutu": [[round(a / b, 4) for a, b in zip(x["k"], (W, H, W, H))] for x in o["ok"] if x["s"] == "person" or x["s"] in ESYA]})
            ayni = [x for x in v["ref"] if x["gun"] == bool(o.get("gunduz"))]
            if len(ayni) > REF_EN_COK:         # ilk kare (Mert'in cizdigi an) kalir, sonrakilerin en eskisi gider
                self._ref_sil({"ref": [ayni[1]]})
                v["ref"].remove(ayni[1])
            self.yaz(self.d)

    def bak(self, zid):
        """Kameraya bak (en cok ~40 sn surer); sonucu self.son[zid]'e yazar."""
        v = self.al(zid)
        if not v:
            return None
        with self.bak_kilit:
            son = {"t": time.time(), "ne": "", "ad": "", "kutu": None, "hata": "", "kare": None}
            try:
                kareler = [k for k in self.kareler(v["kam"]) or [] if k][-3:]
                if not kareler:
                    raise RuntimeError("görüntü yok")
                refler = self._refler(v)
                olcum = [self.olc(k, refler, v["alan"]) for k in kareler]
                son["kare"] = kareler[-1]
                bilinen = [b for x in v["ref"] for b in x.get("kutu") or []]
                son.update(karar(olcum, v["alan"], v["insan"], v["malzeme"], bilinen))
                # sadece insana (ya da esyaya) bakilsa da oburu alandayken cekilen kare bos hali diye ogrenilmez
                bos = not karar(olcum, v["alan"], True, True, bilinen)["ne"]
                o = olcum[-1]
                son["gunduz"], son["olcu"] = o.get("gunduz"), [x.get("leke") for x in olcum] + [o.get("sinir")]
                # bu isikta (gunduz / gece) ilk kez bakiliyor: karsilastiracak bos kare yok. Kimse / bilinen esya yoksa bu kare bos hali sayilir.
                son["ilk"] = not o.get("ref")
                if bos and (son["ilk"] or .5 * o.get("sinir", 1e9) < o.get("leke", 0) < o.get("sinir", 1e9)):
                    self.ogren(zid, kareler[-1], o)
            except Exception as e:  # noqa: BLE001
                son["hata"] = str(e)[:120] or "görüntü alınamadı"
            son["bitti"] = time.time()
            self.son[zid] = son
            return son

    def insana_bak(self, zid):
        """Sulama surerken: alanda insan var mi. Islak cim karsilastirmayi bozar, bu yuzden esyaya bakilmaz ve hicbir sey ogrenilmez."""
        v = self.al(zid)
        if not v:
            return None
        with self.bak_kilit:
            son = {"t": time.time(), "ne": "", "ad": "", "kutu": None, "hata": "", "kare": None}
            try:
                kare = ([k for k in self.taze(v["kam"]) or [] if k] or [None])[-1]
                if not kare:
                    raise RuntimeError("görüntü yok")
                # tek taze kare (laptop yorulmasin): cok eminse hemen, az eminse bir onceki bakista da gorulduyse insan sayilir
                o, eski = self.olc(kare, [], v["alan"]), self._onceki.get(zid)
                self._onceki[zid] = (son["t"], o)
                once = eski[1] if eski and son["t"] - eski[0] < 25 else dict(o, ok=[])
                son.update(karar([once, o], v["alan"], True, False, [b for x in v["ref"] for b in x.get("kutu") or []]))
                son["kare"] = kare
            except Exception as e:  # noqa: BLE001
                son["hata"] = str(e)[:120] or "görüntü alınamadı"
            self.izle[zid] = son
            return son

    def arkada(self, zid, is_=None):
        """Bakis kamerayi beklerken vanalarin zamanlayicisi durmasin: ayri is parcaciginda."""
        bak = is_ or self.bak
        with self.kilit:
            if zid in self.calisan:
                return
            self.calisan.add(zid)

        def is_():
            try:
                bak(zid)
            finally:
                with self.kilit:
                    self.calisan.discard(zid)
        threading.Thread(target=is_, daemon=True).start()
