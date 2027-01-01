"""Mudurun kamera yanlislarini duzeltmesi (Mert 2027-01-01: "ayni kamera ayni hata yapiyorsa direkt duzelttirsin mudur").

Ayni kamera ayni yerde ayni seyi (cali, sandalye, golge) tekrar tekrar insan / kedi / kopek sanmissa o yer ogrenilir: ayni sey
ayni yerde, ayni buyuklukte ve o kadar emin gorulurse sayilmaz. Baska yerdeki, baska boydaki ya da cok daha net gorulen
gercek insan yine bildirilir. Kamera hicbir zaman tumuyle susturulmaz; her duzeltme 30 gun sonra kendiliginden duser."""
import threading
import time

from tanima import _ortusme

SINIF = ("person", "cat", "dog")
SURE = 30 * 86400
GERI_BEKLE = 14 * 86400       # Mert geri aldiysa bu kadar sure ayni yer yeniden eklenmez
ENAZ_OLAY = 2
AYNI_YER = 0.5                # olaylarin kutulari birbirine en az bu kadar ortusmeli
SAY_YER = 0.6                 # bakarken kutu ogrenilen yere en az bu kadar ortusurse ayni seydir
PAY = 0.08                    # ogrenilen en yuksek puandan bu kadar daha emin gorulen sey sayilir (gercek olabilir)
EN_BUYUK = 0.2                # karenin bundan buyuk parcasi kapatilamaz
EN_COK = 4                    # kamera basina


class Duzelt:
    def __init__(self, yukle, yaz):
        self.yaz_, self.kilit = yaz, threading.Lock()
        d = yukle() or {}
        self.L, self.geri = d.get("liste") or [], d.get("geri") or []

    def _kaydet(self):
        self.yaz_({"liste": self.L, "geri": self.geri})

    def liste(self, now=None):
        now = now or time.time()
        return [dict(x) for x in self.L if now - x["t"] < SURE]

    def yanlis(self, cid, sinif, puan, kutu, now=None):
        """Bu bulgu ogrenilmis bir yanlis mi?"""
        return any(x["cid"] == cid and x["sinif"] == sinif and puan <= x["puan"] + PAY and _ortusme(kutu, x["kutu"]) >= SAY_YER for x in self.liste(now))

    def ekle(self, cid, ad, sinif, olaylar, neden, now=None):
        """olaylar: [{t, puan, kutu}] mudurun yanlis dedikleri. Duzeltme ya da ValueError (neden olmadigi)."""
        now = now or time.time()
        if sinif not in SINIF:
            raise ValueError("Sadece insan, kedi ve köpek yanlışı böyle düzeltilir")
        if len({o["t"] for o in olaylar}) < ENAZ_OLAY:
            raise ValueError("Aynı yanlış en az 2 kez görülmeli")
        ks = [o["kutu"] for o in olaylar]
        if any(_ortusme(a, b) < AYNI_YER for a in ks for b in ks):
            raise ValueError("Yanlışlar aynı yerde değil, kodda düzeltmek gerekir")
        kutu = [round(sorted(k[i] for k in ks)[len(ks) // 2], 4) for i in range(4)]
        if kutu[2] * kutu[3] > EN_BUYUK:
            raise ValueError("Yer çok büyük, kamera kör kalır; kodda düzeltmek gerekir")
        with self.kilit:
            self.geri = [g for g in self.geri if now - g["t"] < GERI_BEKLE]
            if any(g["cid"] == cid and g["sinif"] == sinif and _ortusme(g["kutu"], kutu) >= AYNI_YER for g in self.geri):
                raise ValueError("Mert bunu geri aldı, 14 gün bekle")
            self.L = self.liste(now)
            ayni = next((x for x in self.L if x["cid"] == cid and x["sinif"] == sinif and _ortusme(x["kutu"], kutu) >= AYNI_YER), None)
            if not ayni and sum(x["cid"] == cid for x in self.L) >= EN_COK:
                raise ValueError("Bu kamerada çok düzeltme var, kodda düzeltmek gerekir")
            if ayni:
                self.L = [x for x in self.L if x is not ayni]
            r = {"id": str(int(now * 1000)), "cid": cid, "ad": ad, "sinif": sinif, "kutu": kutu, "t": int(now), "neden": str(neden or "")[:120],
                 "puan": round(max([o["puan"] for o in olaylar] + ([ayni["puan"]] if ayni else [])), 2)}
            self.L.append(r)
            self._kaydet()
        return r

    def geri_al(self, kimlik, now=None):
        with self.kilit:
            x = next((x for x in self.L if x["id"] == kimlik), None)
            if x:
                self.L = [y for y in self.L if y is not x]
                self.geri.append(dict(x, t=int(now or time.time())))
                self._kaydet()
        return bool(x)
