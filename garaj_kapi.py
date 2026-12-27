"""Koy garaj kapisi acik mi kapali mi, kumes kamerasindan (Mert 2026-12-27: kamerayi garaj kapisini gorecek sekilde cevirdi,
"ne zaman acildi kapandi veya acik kaldi gibi bildirimler, anlik").

Kapi yesil bir levha ve saga sola kayiyor; hemen solunda ayni yesil, sabit bir levha var. Kapali iken kapinin uc noktasi
sabit levhayla ayni parlaklik ve yesillikte, acik iken yerlerinde aydinlik yol gorunur. Karsilastirma ayni karenin icinde
oldugu icin gunes/bulut degisince sasmaz. Gece (siyah beyaz goruntu) henuz olculmedi: o sirada karar verilmez."""
import threading
import time

# 0-1 arasi kutular [x, y, w, h] (960x540 karede olculdu; 27 Aralik 14:50'de cam silinirken kamera kaydi, yeni yerine gore).
# Sonraki kucuk kaymalari program kendi izler (tanima.kayma_olc: kapinin net goruldugu bir kare veri/ klasorunde durur).
SABIT = [378 / 960, 48 / 540, 36 / 960, 90 / 540]      # sabit yesil levha
DIREK = [427 / 960, 118 / 540, 16 / 960, 40 / 540]     # iki levha arasindaki beyaz direk: kamera oynadi mi anlamak icin
KAPI = ([491 / 960, 40 / 540, 20 / 960, 48 / 540], [523 / 960, 40 / 540, 28 / 960, 48 / 540], [572 / 960, 40 / 540, 12 / 960, 48 / 540])
KUTULAR = [SABIT, DIREK, *KAPI]

ONAY = 2                         # ust uste bu kadar bakista ayni sonuc (bakis ~10 sn)
KOPUK_SN = 180                   # bu kadar sure karar verilemediyse arada ne oldugu bilinmez: saat soylenmez, bildirim gitmez
KAY_GUVEN = 0.15                 # kayma olcumune bu guvenin ustunde inanilir
GORMEDI_SN = 1200                # gunduz bu kadar suredir kapi secilemiyorsa Mert'e soylenir
ACIK_KALDI_DK = (10, 30, 60)     # acik kalinca kacinci dakikalarda hatirlatilir


def karar(olcum):
    """tanima.renk_olc cevabi -> ('acik' | 'kapali' | None, neden)."""
    if olcum["doygun"] < 8:
        return None, "gece görüntüsü"
    parlak = [max(1.0, sum(r) / 3) for r in olcum["r"]]
    yesil = [(r[1] - r[2]) / p for r, p in zip(olcum["r"], parlak)]      # r = [mavi, yesil, kirmizi]
    if yesil[0] < 0.07 or parlak[1] / parlak[0] < 1.2:
        return None, "kapı görünmüyor (kamera oynamış ya da önü kapalı olabilir)"
    acik = kapali = 0
    for p, y in zip(parlak[2:], yesil[2:]):
        oran = p / parlak[0]
        if oran > 1.4 or y < 0.05:
            acik += 1
        elif 0.7 <= oran <= 1.3 and y >= 0.08:
            kapali += 1
    if acik >= 2:
        return "acik", ""
    if kapali == 3:
        return "kapali", ""
    return None, "arada"


def sure_yaz(sn):
    dk = int(round(sn / 60))
    if dk < 1:
        return f"{max(1, int(sn))} sn"
    return f"{dk} dk" if dk < 60 else f"{dk // 60} saat" + (f" {dk % 60} dk" if dk % 60 else "")


class GarajKapi:
    """durum diske yazilir. bildir(baslik, metin) sadece ayar acikken cagrilir; saat(t) -> 'HH:MM'."""

    def __init__(self, yukle, yaz, bildir, saat):
        self.yaz_, self.bildir, self.saat = yaz, bildir, saat
        self.kilit = threading.Lock()
        k = yukle() or {}
        self.durum = k.get("durum")          # acik | kapali | None
        self.t = k.get("t") or 0             # bu duruma ne zaman gecti (0: bilinmiyor)
        self.hatirlat = k.get("hatirlat") or 0
        self.olaylar = k.get("olaylar") or []    # [t, durum], yeni sonda
        self.son_net = k.get("son_net") or 0     # son kesin bakis
        self.aday, self.aday_n, self.aday_t = None, 0, 0
        self.neden, self.olcum = "", None
        self.net_yok = 0         # kapi ne zamandan beri secilemiyor (0: seciliyor ya da gece)
        self.haber = False       # "kapiyi goremiyorum" denildi mi

    def _kaydet(self):
        self.yaz_({"durum": self.durum, "t": self.t, "hatirlat": self.hatirlat, "olaylar": self.olaylar[-200:], "son_net": self.son_net})

    def bak(self, olcum, now=None):
        now = now or time.time()
        with self.kilit:
            self.olcum = olcum
            yeni, self.neden = karar(olcum)
            if yeni is None and self.neden != "gece görüntüsü":
                self.net_yok = self.net_yok or now
                gun = 9 <= int(self.saat(now)[:2]) < 16      # alacakaranlikta secilememesi olagan
                if gun and not self.haber and now - self.net_yok > GORMEDI_SN:
                    self.haber = True
                    self.bildir("Garaj kapısını göremiyorum", "Kümes kamerasının açısı değişmiş ya da önü kapanmış olabilir")
            else:
                self.net_yok, self.haber = 0, self.haber and yeni is None
            if yeni is None:
                if self.neden != "arada":
                    self.aday_n = 0
                return
            if yeni != self.aday:
                self.aday, self.aday_n, self.aday_t = yeni, 0, now
            self.aday_n += 1
            if self.aday_n < ONAY:
                return
            kopuk = now - self.son_net > KOPUK_SN
            self.son_net = now
            if yeni != self.durum:
                eski, eski_t = self.durum, self.t
                bilinen = eski is not None and not kopuk
                self.durum, self.t, self.hatirlat = yeni, self.aday_t if bilinen else 0, 0
                if bilinen:
                    self.olaylar.append([int(self.t), yeni])
                self._kaydet()
                if bilinen and yeni == "acik":
                    self.bildir("Köy garaj kapısı açıldı", f"Saat {self.saat(self.t)}")
                elif bilinen:
                    self.bildir("Köy garaj kapısı kapandı", f"Saat {self.saat(self.t)}" + (f" · {sure_yaz(self.t - eski_t)} açık kaldı" if eski_t else ""))
            elif self.durum == "acik" and self.t and self.hatirlat < len(ACIK_KALDI_DK) and now - self.t >= ACIK_KALDI_DK[self.hatirlat] * 60:
                while self.hatirlat < len(ACIK_KALDI_DK) and now - self.t >= ACIK_KALDI_DK[self.hatirlat] * 60:
                    self.hatirlat += 1
                self._kaydet()
                self.bildir("Köy garaj kapısı açık kaldı", f"{sure_yaz(now - self.t)}dır açık (saat {self.saat(self.t)}'den beri)".replace("dkdır", "dakikadır").replace("saatdır", "saattir"))

    def kipirdadi(self):
        """Kapi acik ya da su an oynuyor. 10 dakikadan uzun acik kalirsa sik bakmaya gerek yok (laptop yorulmasin)."""
        with self.kilit:
            now = time.time()
            if now - self.son_net > KOPUK_SN:
                return False
            return (self.durum == "acik" and now - self.t < 600) or self.neden == "arada" or (self.aday == "acik" and self.durum == "kapali")

    def araba_ekle(self, t, renk, yon):
        with self.kilit:
            self.olaylar.append([int(t), f"{renk} araba {yon}"])
            self.olaylar.sort(key=lambda o: o[0])
            self._kaydet()

    def ozet(self):
        with self.kilit:
            return {"durum": self.durum, "t": self.t, "son_bakis": self.son_net, "neden": self.neden, "olaylar": self.olaylar[-60:][::-1],
                    "olcum": self.olcum}


# --- Kapidan gecen araba (Mert 2026-12-27: "iceri hangi renk araba girdi falan soylermisin")
KAPI_ESIK = 140 / 540      # kapinin esigi: kutusunun alti bundan asagida olan araba iceride (sokaktaki araba yukarida kalir)
ARABA_SOL = 0.345          # kapi ve ic yol karenin bu kisminin saginda
ARABA_P = 0.35             # kapi acikken; agac arkasinda ve kucuk gorundugu icin dusuk
ARABA_BITTI_SN = 15        # bu kadar sure yeni konumda gorulmezse gecis bitmis sayilir
YON_FARK = 0.03


def renk_adi(bgr):
    m, y, k = [max(0.0, float(v)) for v in bgr]
    en, az = max(m, y, k), min(m, y, k)
    doygun = (en - az) / en if en else 0
    if en < 55:
        return "siyah"
    if doygun < 0.22:
        return "beyaz" if en > 165 else "gri" if en > 85 else "siyah"
    import colorsys
    h = colorsys.rgb_to_hsv(k / 255, y / 255, m / 255)[0] * 360
    if h < 18 or h >= 335:
        return "kırmızı" if en > 90 else "bordo"
    if h < 45:
        return "turuncu" if en > 150 and doygun > 0.5 else "kahverengi"
    if h < 70:
        return "sarı"
    if h < 170:
        return "yeşil"
    if h < 260:
        return "mavi" if en > 100 else "lacivert"
    return "mor"


def _ayni_yer(a, b):
    return all(abs(x - y) < 0.025 for x, y in zip(a, b))


class Arabalar:
    """Kapi acikken (ve kapandiktan sonraki 30 sn) gorulen arabayi izler. renk_al(kare, kutu) -> [mavi, yesil, kirmizi];
    gecti(metin, renk, yon, t0, t1, p, kare) gecis bitince bir kez cagrilir."""

    def __init__(self, renk_al, gecti):
        self.renk_al, self.gecti = renk_al, gecti
        self.iz = []            # bu gecisteki gorulmeler: (t, kutu, p, renk, kare)
        self.park = []          # kapi kapaliyken duran arabalar: [kutu, t]
        self.kapandi_t = 0
        self.son = None

    def bak(self, liste, en, boy, acik, kare, now=None, kay=None):
        """kay: kameranin kaymasi [dx, dy, ..]. liste: tanima sonucu (piksel kutular); en, boy: karenin olcusu; acik: kapi su an kapali DEGIL mi."""
        now = now or time.time()
        if acik:
            self.kapandi_t = now
        aday = []
        for x in liste:
            if x["s"] not in ("car", "truck", "bus") or x["p"] < ARABA_P:
                continue
            a, b, w, h = x["k"]
            k = [a / en, b / boy, w / en, h / boy]
            kx, ky = (kay or (0, 0))[:2]
            if k[1] + k[3] > KAPI_ESIK + ky and k[0] + k[2] / 2 > ARABA_SOL + kx and k[2] > 0.04:
                aday.append((x["p"], k))
        self.park = [[k, t] for k, t in self.park if now - t < 6 * 3600]
        pencere = now - self.kapandi_t < 30
        for p, k in sorted(aday, key=lambda x: -x[0]):
            duran = next((d for d in self.park if _ayni_yer(d[0], k)), None)
            if duran:
                duran[1] = now
                continue
            if not pencere and not self.iz:
                self.park.append([k, now])
                continue
            if self.iz and _ayni_yer(self.iz[-1][1], k):     # durdu: gecis zamani uzamasin
                break
            orta = [k[0] + k[2] * .25, k[1] + k[3] * .45, k[2] * .5, k[3] * .3]      # govde; cam ve tekerlek disarida
            self.iz.append((now, k, p, self.renk_al(kare, orta), kare))
            break
        if self.iz and now - self.iz[-1][0] >= ARABA_BITTI_SN:
            self._bitir(now)

    def _bitir(self, now):
        iz, self.iz = self.iz, []
        self.park.append([iz[-1][1], now])       # iceride durduysa yeniden sayilmasin
        alt = [k[1] + k[3] for _, k, *_ in iz]
        fark = alt[-1] - alt[0]
        yon = "girdi" if fark > YON_FARK else "çıktı" if fark < -YON_FARK else "geçti"
        # renk: en buyuk goruldugu andaki; ayni ad en cok cikiyorsa o
        adlar = [renk_adi(r) for _, _, _, r, _ in iz]
        buyuk = max(range(len(iz)), key=lambda i: iz[i][1][2] * iz[i][1][3])
        renk = max(set(adlar), key=lambda a: (adlar.count(a), a == adlar[buyuk]))
        self.son = {"t": int(iz[0][0]), "renk": renk, "yon": yon, "gorulme": len(iz)}
        self.gecti(renk, yon, iz[0][0], iz[-1][0], max(x[2] for x in iz), iz[buyuk][4])
