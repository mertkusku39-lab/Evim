"""Koy garaj kapisi acik mi kapali mi, kumes kamerasindan (Mert 2026-12-27: kamerayi garaj kapisini gorecek sekilde cevirdi,
"ne zaman acildi kapandi veya acik kaldi gibi bildirimler, anlik").

Kapi yesil bir levha ve saga sola kayiyor; hemen solunda ayni yesil, sabit bir levha var. Kapali iken kapinin uc noktasi
sabit levhayla ayni parlaklik ve yesillikte, acik iken yerlerinde aydinlik yol gorunur. Karsilastirma ayni karenin icinde
oldugu icin gunes/bulut degisince sasmaz. Gece (siyah beyaz goruntu) ve alacakaranlikta renk ise yaramaz, yandaki lamba
da sabit levhayi parlatir: orada kapinin duzgunlugune bakilir (gece_karar)."""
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
GECE_GUVEN = 0.08                # gece goruntusu gunduz karesine az benzer; kayma da yok denecek kadar kucukse bu guven yeter
GORMEDI_SN = 1200                # gunduz bu kadar suredir kapi secilemiyorsa Mert'e soylenir
# gece: kapali levha dumduz (yayilim 3-17), acikken yerinde sokak, ev, arabalar var (79-108); 27 Aralik 18:11 acilisinda olculdu
GECE_DUZ, GECE_KARISIK = 28, 45
GECE_ONAY_SN = 22                # gece "acildi" icin bu kadar sure acik gorunmeli: 1 Ocak 02:50'de sokaktan gecen farlar 19 sn yaniltti, en kisa gercek acilis 32 sn
KARISIK = 40                     # kapi yerindeki parlaklik yayilimi bunun ustundeyse arkadaki sokak gorunuyor
ACIK_KALDI_DK = (10, 30, 60)     # acik kalinca kacinci dakikalarda hatirlatilir


def gece_karar(olcum):
    """Soldaki kutu agacin arkasinda, yalniz sagdaki iki kutuya bakilir. Kamera yerindeyse (kayma guveni) inanilir."""
    yay, kay = olcum.get("yay"), olcum.get("kay")
    if not yay or not kay or kay[2] < GECE_GUVEN or (kay[2] < KAY_GUVEN and max(abs(kay[0]), abs(kay[1])) > 0.01):
        return None, "gece kapı seçilemiyor"
    if min(yay[3:]) >= GECE_KARISIK:
        return "acik", ""
    if max(yay[3:]) <= GECE_DUZ:
        return "kapali", ""
    return None, "arada"


def karar(olcum):
    """tanima.renk_olc cevabi -> ('acik' | 'kapali' | None, neden)."""
    if olcum["doygun"] < 8:
        return gece_karar(olcum)
    parlak = [max(1.0, sum(r) / 3) for r in olcum["r"]]
    yesil = [(r[1] - r[2]) / p for r, p in zip(olcum["r"], parlak)]      # r = [mavi, yesil, kirmizi]
    oran = [p / parlak[0] for p in parlak]
    yay = olcum.get("yay") or [0] * 5
    # Mert 2026-12-29: ogleden sonra gunes kameraya vurunca goruntu soluyor, yesil secilmiyor ve kapali kapi "acildi" saniliyordu.
    # Kapali kapi duz bir levhadir; acilinca arkasindaki sokak hem cok daha parlak hem karisik gorunur (olculen: duz 3-8, sokak 60-100).
    if oran[1] >= 1.2 and sum(1 for o, y in zip(oran[2:], yay[2:]) if o > 1.6 and y >= KARISIK or o > 2) >= 2:
        return "acik", ""
    # Mert 2027-01-02 13:37: gunes camda yayilinca acik kapinin arkasi da solgun (1,5 kat, yayilim 15-50) gorunuyor, acilis kacmisti.
    # Kapali kapi ayni solgunlukta en cok 1,36 kat (29 Aralik ogleden sonra ve 2 Ocak kayitlari, 130 kare).
    if oran[1] >= 1.15 and min(oran[3:]) >= 1.45 and yay[3] >= 14 and yay[2] >= 30:
        return "acik", ""
    if oran[1] >= 1.15 and all(0.9 <= o <= 1.2 for o in oran[2:]) and yay[2] <= 25 and max(yay[3:]) <= 10:
        return "kapali", ""       # solgun ama levha dumduz ve direk secilebiliyor
    duz = all(0.7 <= o <= 1.55 for o in oran[2:]) and yay[3] <= 15 and yay[4] <= 22 and yay[2] <= 38
    if yesil[0] < 0.07 or oran[1] < 1.2:
        if oran[1] >= 1.35 and duz:       # solgun goruntu: direk yerinde, levha duz
            return "kapali", ""
        if oran[1] >= 1.2 and gece_karar(olcum)[0]:   # direk yerinde ama yesil secilmiyor: aksam alacakaranligi
            return gece_karar(olcum)
        return None, "kapı görünmüyor (kamera oynamış ya da önü kapalı olabilir)"
    if duz or all(0.7 <= o <= 1.3 and y >= 0.08 for o, y in zip(oran[2:], yesil[2:])):
        return "kapali", ""
    return None, "arada"


def sure_yaz(sn):
    dk = int(round(sn / 60))
    if dk < 1:
        return f"{max(1, int(sn))} sn"
    return f"{dk} dk" if dk < 60 else f"{dk // 60} saat" + (f" {dk % 60} dk" if dk % 60 else "")


# 01.01.2027 02:50: sokaktan farli araba gecmis, kapi kapaliydi (kayda bakildi)
# 29.12.2026 ogleden sonra gunesin solgun gosterdigi kapali kapi "acildi" diye yazilmisti (goruntulerine tek tek bakildi)
YANLIS = ((1798549400, 1798549430), (1798549850, 1798549860), (1798549985, 1798550035), (1798550055, 1798550135), (1798550985, 1798551010), (1798761000, 1798761030))

# 31 Aralik ve 1 Ocak araba satirlari (kayitlara bakildi): iki yon ters, iki satirda gecen araba yok (None), bir cikis yazilmamis
ARABA_DUZELT = {(1798723379, "beyaz araba çıktı"): "beyaz araba girdi", (1798814738, "beyaz araba girdi"): "beyaz araba çıktı",
                (1798723438, "beyaz araba geçti"): None, (1798815043, "beyaz araba geçti"): None}
ARABA_EKSIK = ((1798804756, "beyaz araba çıktı"), (1798886220, "acik"), (1798886222, "mavi araba çıktı"), (1798886280, "kapali"))   # 2 Ocak 13:37: solgun goruntude kacan acilis


def olay_duzelt(L):
    L = [[o[0], ARABA_DUZELT.get((o[0], o[1]), o[1])] for o in L]
    if L and L[0][0] < ARABA_EKSIK[0][0]:
        L += [list(e) for e in ARABA_EKSIK if list(e) not in L]
    return sorted([o for o in L if o[1]], key=lambda o: o[0])


class GarajKapi:
    """durum diske yazilir. bildir(baslik, metin) sadece ayar acikken cagrilir; saat(t) -> 'HH:MM'."""

    def __init__(self, yukle, yaz, bildir, saat):
        self.yaz_, self.bildir, self.saat = yaz, bildir, saat
        self.kilit = threading.Lock()
        k = yukle() or {}
        self.durum = k.get("durum")          # acik | kapali | None
        self.t = k.get("t") or 0             # bu duruma ne zaman gecti (0: bilinmiyor)
        self.hatirlat = k.get("hatirlat") or 0
        self.olaylar = olay_duzelt([o for o in k.get("olaylar") or [] if not any(a <= o[0] <= b for a, b in YANLIS)])    # [t, durum], yeni sonda
        self.son_net = k.get("son_net") or 0     # son kesin bakis
        self.aday, self.aday_n, self.aday_t = None, 0, 0
        self.yazildi = 0         # diske son yazma
        self.neden, self.olcum = "", None
        self.net_yok = 0         # kapi ne zamandan beri secilemiyor (0: seciliyor ya da gece)
        self.haber = False       # "kapiyi goremiyorum" denildi mi

    def _kaydet(self):
        self.yazildi = time.time()
        self.yaz_({"durum": self.durum, "t": self.t, "hatirlat": self.hatirlat, "olaylar": self.olaylar[-200:], "son_net": self.son_net})

    def bak(self, olcum, now=None):
        now = now or time.time()
        with self.kilit:
            self.olcum = olcum
            yeni, self.neden = karar(olcum)
            if yeni is None and self.neden != "gece kapı seçilemiyor":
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
            if yeni == "acik" and self.durum == "kapali" and olcum.get("doygun", 99) < 8 and now - self.aday_t < GECE_ONAY_SN:
                return
            kopuk = now - self.son_net > KOPUK_SN
            self.son_net = now
            if now - self.yazildi > 300:      # yeniden baslayinca son bakis saati eski kalmasin
                self._kaydet()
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

    def son_acilis(self):
        """(son acilis ani, ondan sonraki kapanis ani) ya da (acilis, None); hic yoksa (None, None)."""
        with self.kilit:
            ac = next((o[0] for o in reversed(self.olaylar) if o[1] == "acik"), None)
            return ac, next((o[0] for o in self.olaylar if ac and o[1] == "kapali" and o[0] >= ac), None)

    def canli(self, now=None):
        """Koy gorseli icin: acik True / False / None ve son acilis ani. Mert 2026-12-29 "durumu yok": yeniden baslayinca ve
        alacakaranlikta da son bilinen "kapali" yazilir, 15 dakikadan eskiyse ne zaman bakildigi da (bak). Kapi kendi kapandigi icin eski "acik" soylenmez."""
        now = now or time.time()
        ac = self.son_acilis()[0]
        with self.kilit:
            taze = now - self.son_net < 900
            acik = None if not self.durum or (self.durum == "acik" and not taze) else self.durum == "acik"
            return {"acik": acik, "t": ac, "bak": None if taze or acik is None else int(self.son_net) or None}

    def acilislar(self, sinir=0, now=None):
        """[{t, kapandi, arabalar}], yeni basta. Araba, kapi acikken ya da hemen once / sonra gecmisse yazilir."""
        with self.kilit:
            L = list(self.olaylar)
        out = []
        for i, (t, ne) in enumerate(L):
            if ne != "acik" or t < sinir:
                continue
            kapa = next((o[0] for o in L[i + 1:] if o[1] == "kapali"), None)
            son = min([kapa or t + 600] + [o[0] - 20 for o in L[i + 1:] if o[1] == "acik"])
            out.append({"t": t, "kapandi": kapa, "arabalar": [o[1] for o in L if o[1] not in ("acik", "kapali") and t - 20 <= o[0] <= son + 15]})
        return out[::-1]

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
KAPI_ESIK = 135 / 540      # kutusunun alti en az bir kez bundan asagi inen araba kapidan gecmistir
SOKAK_ALT = 108 / 540      # karsida park edenlerin alti ~98'de kalir
ARABA_SOL = 0.345          # kapi ve ic yol karenin bu kisminin saginda
ARABA_P = 0.3              # agac ve telin arkasinda gorundugu icin dusuk
ARABA_BITTI_SN = 12        # bu kadar sure gorulmezse gecis bitmis sayilir
DURAN_KARE = 5             # ayni yerde bu kadar karede gorulen araba park etmistir
YON_FARK = 0.08             # kapi solda, ev sagda: saga giden girer, sola giden cikar. Kutunun altina bakmak 31 Aralik ve 1 Ocak'ta ters cikti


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


# Gece araba taninmaz, farin ve koyu govdenin yer degistirmesi izlenir (29 Aralik 20:40 giris ve 21:25 cikis kayitlari).
SERIT = [470 / 960, 24 / 540, 430 / 960, 126 / 540]      # kapi acikligi (solda) ile evin yanina giden yol (sagda)
SERIT_AZ, SERIT_COK, SERIT_SN = 0.05, 0.2, 4             # kapi kanadinin kendi hareketi 0.03'u gecmiyor


def gece_gecisi(seri):
    """seri: [(t, degisen oran, yatay yer 0-1)], saniyede bir -> [(t0, t1, yon, en hareketli an)]. Sadece sokaktan gecen araba sayilmaz."""
    gruplar = []
    for t, n, x in seri:
        if n >= SERIT_AZ:
            if gruplar and t - gruplar[-1][-1][0] <= 4:
                gruplar[-1].append((t, n, x))
            else:
                gruplar.append([(t, n, x)])
    out = []
    for g in gruplar:
        if g[-1][0] - g[0][0] < SERIT_SN or max(n for _, n, _ in g) < SERIT_COK:
            continue
        ucte = max(2, len(g) // 3)
        bas, son = (sum(n * x for _, n, x in b) / sum(n for _, n, _ in b) for b in (g[:ucte], g[-ucte:]))
        yon = "girdi" if son - bas > 0.12 and son > 0.5 else "çıktı" if bas - son > 0.12 and son < 0.35 else None
        if yon:
            out.append((g[0][0], g[-1][0], yon, max(g, key=lambda q: q[1])[0]))
    return out


def gecisler(bakislar, en, boy, renk_al, kay=(0, 0)):
    """Kapi acikken saniyede bir alinan karelerden gecen arabalar -> [{t0, t1, renk, yon, p, kare}].
    bakislar: [(t, kare, tanima listesi)]; renk_al(kare, kutu) -> [mavi, yesil, kirmizi].
    Araba kapidan ~8 saniyede gecip saga, iceri dogru gidiyor (27 Aralik 15:11 kaydi). Sokakta park edenler ayni yerde
    durduklari icin, sokaktan gecenler de esigin bu yanina hic inmedikleri icin sayilmaz."""
    hepsi = []
    for i, (t, _, liste) in enumerate(bakislar):
        for x in liste:
            if x["s"] in ("car", "truck", "bus") and x["p"] >= ARABA_P:
                a, b, w, h = x["k"]
                hepsi.append((i, t, x["p"], [a / en, b / boy, w / en, h / boy]))
    iz = {}
    for i, t, p, k in hepsi:
        if k[1] + k[3] < SOKAK_ALT + kay[1] or k[0] + k[2] / 2 < ARABA_SOL + kay[0] or k[2] < 0.04:
            continue
        if len({j for j, _, _, q in hepsi if j != i and _ayni_yer(k, q)}) >= DURAN_KARE:
            continue
        if i not in iz or p > iz[i][1]:
            iz[i] = (t, p, k)
    gruplar = []
    for i in sorted(iz):
        if gruplar and iz[i][0] - gruplar[-1][-1][1][0] <= ARABA_BITTI_SN:
            gruplar[-1].append((i, iz[i]))
        else:
            gruplar.append([(i, iz[i])])
    out = []
    for g in gruplar:
        alt = [k[1] + k[3] for _, (_, _, k) in g]
        if max(alt) < KAPI_ESIK + kay[1]:
            continue
        orta_x = [k[0] + k[2] / 2 for _, (_, _, k) in g]
        u = 2 if len(g) >= 4 else 1
        fark = sum(orta_x[-u:]) / u - sum(orta_x[:u]) / u
        if max(orta_x) - min(orta_x) < YON_FARK:      # yerinden oynamayan araba gecmemistir (iceride duran iki kez "gecti" yazildi)
            continue
        i, (_, p, k) = max(g, key=lambda x: x[1][2][2] * x[1][2][3])      # en buyuk goruldugu an
        kare = bakislar[i][1]
        orta = [k[0] + k[2] * .25, k[1] + k[3] * .45, k[2] * .5, k[3] * .3]      # govde; cam ve tekerlek disarida
        out.append({"t0": g[0][1][0], "t1": g[-1][1][0], "renk": renk_adi(renk_al(kare, orta)), "p": max(x[1][1] for x in g),
                    "yon": "girdi" if fark > YON_FARK else "çıktı" if fark < -YON_FARK else "geçti", "kare": kare, "n": len(g)})
    return out
