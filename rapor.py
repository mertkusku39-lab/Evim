"""Aksam kamera raporu (Mert 2026-12-25).

Laptop tanima olaylarinin fotografini ve gunde birkac kez her kameradan bir kare saklar (veri/rapor_kare, 2 gun).
Claude ajani her aksam bunlari ozetle birlikte tek zip olarak alir, yorumlar ve raporu geri yazar (veri/raporlar.json).
Sadece bahce, kumes, kanarya ve koydeki uc Xiaomi kamerasi (Mert 2026-12-29); salon kamerasi hicbir zaman girmez.
"""
import io
import json
import os
import re
import threading
import time
import zipfile

KAMERALAR = ("bahce", "kumes", "kanarya", "kamelya giris", "arka giris", "guvercin")
YASAK = ("salon", "bebek")
KARE_SAATLERI = (2, 5, 8, 11, 14, 17, 20, 23)   # TR (gece olanlar sabah raporu icin); her kameradan duzenli kare
SAKLA_SN = 2 * 86400
OLAY_ARA_SN = 300                       # ayni kamerada olay karesi en fazla 5 dk'da bir (insan 1 dk)
INSAN_ARA_SN = {"kumes": 15}            # Mert 2026-12-25: "insan ne yaptiysa onu da yaz" -> kumeste sik kare (yoksa 1 dk)
EN_COK_OLAY = 48                        # zip'e giren olay karesi
EN_COK_INSAN = 18                       # kamera basina insan karesi (bahce kumesi, kumes bahceyi disarida birakmasin)
RAPOR_SAKLA = 28                        # gunde iki rapor: aksam + gece (sabah 10)
BAHCE_AYLARI, BAHCE_SAATI = (6, 7, 8, 9), 11     # Mert 2026-12-30: bahcivan yalniz haziran-eylul bakar
BAHCE_KAM = ("bahce", "kamelya giris", "cimler")
_AD = re.compile(r"^(\d+)-(o|d|s)-([0-9a-zA-Z_]+)-([a-z_]*)\.jpg$")


def _ascii(s):
    return (s or "").lower().translate(str.maketrans("çğıöşüâî", "cgiosuai")).replace("i̇", "i")


def izinli_kamera(ad):
    a = _ascii(ad)
    return any(w in a for w in KAMERALAR) and not any(w in a for w in YASAK)


class Rapor:
    def __init__(self, veri_dir):
        self.dizin = os.path.join(veri_dir, "rapor_kare")
        self.dosya = os.path.join(veri_dir, "raporlar.json")
        self.kilit = threading.Lock()
        self.hata = {}     # kamera adi -> son kare hatasi
        self.son_hemen = 0
        self.son = {}      # (cid, insan mi) -> son olay karesi zamani

    @staticmethod
    def saat(t):
        return time.strftime("%d.%m %H:%M", time.gmtime(t + 3 * 3600))

    def _kaydet(self, t, tur, cid, ne, kare):
        os.makedirs(self.dizin, exist_ok=True)
        ad = f"{int(t)}-{tur}-{re.sub(r'[^0-9a-zA-Z_]', '', cid)}-{ne}.jpg"
        gec = os.path.join(self.dizin, "." + ad)
        with open(gec, "wb") as f:
            f.write(kare)
        os.replace(gec, os.path.join(self.dizin, ad))
        self._temizle()

    def _temizle(self):
        for ad in os.listdir(self.dizin):
            p = os.path.join(self.dizin, ad)
            try:
                if time.time() - os.path.getmtime(p) > SAKLA_SN:
                    os.remove(p)
            except OSError:
                pass

    def olay_kare(self, cid, ad, bulunan, kare, t):
        """Tanima olayi: fotografi sakla. Hata tanimayi durdurmasin."""
        try:
            if not kare or not bulunan or not izinli_kamera(ad):
                return
            insan = "person" in bulunan
            if t - self.son.get((cid, insan), 0) < (next((v for w, v in INSAN_ARA_SN.items() if w in _ascii(ad) and "cim" not in _ascii(ad)), 60)
                                                        if insan else OLAY_ARA_SN):
                return
            self.son[(cid, insan)] = t
            self._kaydet(t, "o", cid, max(bulunan, key=lambda k: (k == "person", bulunan[k])), kare)
        except Exception:  # noqa: BLE001
            pass

    def _duzenli(self, cid, ad, adres):
        from tanima import kare_al
        try:
            a = adres(cid)   # Xiaomi kameralarinda kare hazir gelir (kayittan)
            k = a if isinstance(a, bytes) else kare_al(a, 1, sure=40)[-1]
            self._kaydet(time.time(), "d", cid, "", k)
            self._bahce_sakla(cid, ad, k)
            self.hata.pop(ad, None)
            return True
        except Exception as e:  # noqa: BLE001
            self.hata[ad] = f"{self.saat(time.time())} {e}"[:200]
            return False

    def _bahce_sakla(self, cid, ad, kare, t=None):
        """Yazin her gun ogle karesi saklanir (gunde 3 kucuk resim): cim gunden gune sarariyor mu, bununla karsilastirilir."""
        s = time.gmtime((t or time.time()) + 3 * 3600)
        if s.tm_mon not in BAHCE_AYLARI or s.tm_hour != BAHCE_SAATI or not any(w in _ascii(ad) for w in BAHCE_KAM):
            return
        d = os.path.join(os.path.dirname(self.dosya), "bahce_kare")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{time.strftime('%Y-%m-%d', s)}-{re.sub(r'[^0-9a-zA-Z_]', '', cid)}.jpg"), "wb") as f:
            f.write(kare)
        for x in sorted(os.listdir(d))[:-3 * 130]:      # bir yazdan fazlasi kalmaz
            os.remove(os.path.join(d, x))

    def bahce_paket(self, ozet, adlar):
        """ozet.json + son gun, 1, 3, 7, 14, 30 gun onceki ogle kareleri -> BytesIO zip."""
        d, buf, liste = os.path.join(os.path.dirname(self.dosya), "bahce_kare"), io.BytesIO(), []
        ls = sorted(x for x in (os.listdir(d) if os.path.isdir(d) else []) if x.endswith(".jpg"))
        gun = sorted({x[:10] for x in ls})
        sec = {gun[-1 - i] for i in (0, 1, 3, 7, 14, 30) if i < len(gun)}
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            for x in ls:
                if x[:10] in sec:
                    z.write(os.path.join(d, x), x)
                    liste.append({"dosya": x, "gun": x[:10], "kamera": adlar.get(x[11:-4], "?")})
            z.writestr("ozet.json", json.dumps(dict(ozet, fotograflar=liste), ensure_ascii=False, indent=1))
        buf.seek(0)
        return buf

    def hemen(self, kameralar, adres):
        """Rapor oncesi taze kareler (en fazla 5 dk'da bir)."""
        if time.time() - self.son_hemen < 300:
            return
        self.son_hemen = time.time()

        def is_():
            for cid, ad, salon in kameralar():
                if not salon and izinli_kamera(ad):
                    self._duzenli(cid, ad, adres)
        threading.Thread(target=is_, daemon=True).start()

    def kare_dongusu(self, kameralar, adres):
        """Belirli saatlerde her kameradan bir kare (kapi acik mi, yem var mi). Olmazsa 5 dk sonra, en fazla 3 kez denenir."""
        tamam, deneme = set(), {}
        while True:
            time.sleep(60)
            try:
                s = time.gmtime(time.time() + 3 * 3600)
                if s.tm_hour not in KARE_SAATLERI:
                    continue
                for cid, ad, salon in kameralar():
                    k = (s.tm_yday, s.tm_hour, cid)
                    if salon or not izinli_kamera(ad) or k in tamam or deneme.get(k, 0) >= 3 or s.tm_min < deneme.get(k, 0) * 5:
                        continue
                    deneme[k] = deneme.get(k, 0) + 1
                    if self._duzenli(cid, ad, adres):
                        tamam.add(k)
                if len(tamam) > 200:
                    tamam, deneme = set(), {}
            except Exception:  # noqa: BLE001
                pass

    def _sec(self, t0):
        duzenli, olay, suluk = [], [], []
        for ad in sorted(os.listdir(self.dizin)) if os.path.isdir(self.dizin) else []:
            m = _AD.match(ad)
            if m and int(m.group(1)) >= t0:
                {"d": duzenli, "o": olay, "s": suluk}[m.group(2)].append((int(m.group(1)), m.group(3), m.group(4), ad))
        # once insan, sonra arac/hayvan, en son kuslar; her grupta gune esit yayilarak
        sec = []
        insan = [[o for o in olay if o[2] == "person" and o[1] == c] for c in sorted({o[1] for o in olay})]
        for grup in ([g[i * len(g) // n] for g in insan for n in [min(len(g), EN_COK_INSAN)] for i in range(n)], [o for o in olay if o[2] not in ("person", "bird")],
                     [o for o in olay if o[2] == "bird"]):
            n = min(len(grup), EN_COK_OLAY - len(sec), 3 if grup and grup[0][2] == "bird" else EN_COK_OLAY)
            sec += [grup[i * len(grup) // n] for i in range(n)]
        return sorted(duzenli[-54:] + sec + suluk[-3:])

    def paket(self, ozet, t0):
        """ozet.json + secilen fotograflar -> BytesIO zip."""
        buf = io.BytesIO()
        adlar = {re.sub(r"[^0-9a-zA-Z_]", "", k["cid"]): k["ad"] for k in ozet["kameralar"] + [
            {"cid": o["cid"], "ad": o["kamera"]} for o in ozet["olaylar"]]}
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            liste = []
            for t, cid, ne, ad in self._sec(t0):
                try:
                    with open(os.path.join(self.dizin, ad), "rb") as f:
                        z.writestr(ad, f.read())
                except OSError:
                    continue
                liste.append({"dosya": ad, "t": t, "saat": self.saat(t), "cid": cid, "kamera": adlar.get(cid, "?"),
                              "tur": ne or ("suluk" if "-s-" in ad else "duzenli kare")})
            z.writestr("ozet.json", json.dumps(dict(ozet, fotograflar=liste), ensure_ascii=False, indent=1))
        buf.seek(0)
        return buf

    def yaz(self, b):
        """{ozet, maddeler: [{metin, t?, cid?, onem?}]} -> dogrulanmis rapor, kaydedilir."""
        if not isinstance(b, dict) or not str(b.get("ozet") or "").strip():
            raise ValueError("özet boş")
        mad = []
        for m in b.get("maddeler") or []:
            if not isinstance(m, dict) or not str(m.get("metin") or "").strip():
                raise ValueError("madde boş")
            x = {"metin": str(m["metin"]).strip()[:500], "onem": bool(m.get("onem"))}
            if m.get("t"):
                x["t"] = int(m["t"])
            if re.fullmatch(r"[0-9A-Za-z_]{1,64}", str(m.get("cid") or "")):
                x["cid"] = str(m["cid"])
            mad.append(x)
        r = {"t": int(time.time()), "tur": "gece" if b.get("tur") == "gece" else "aksam",
             "ozet": str(b["ozet"]).strip()[:600], "maddeler": mad[:30]}
        with self.kilit:
            lst = (self.liste()[::-1] + [r])[-RAPOR_SAKLA:]
            gec = self.dosya + ".tmp"
            os.makedirs(os.path.dirname(self.dosya), exist_ok=True)
            with open(gec, "w", encoding="utf-8") as f:
                json.dump({"raporlar": lst}, f, ensure_ascii=False)
            os.replace(gec, self.dosya)
        return r

    def liste(self):
        """En yeni basta."""
        try:
            with open(self.dosya, encoding="utf-8") as f:
                return json.load(f)["raporlar"][::-1]
        except (OSError, ValueError, KeyError):
            return []
