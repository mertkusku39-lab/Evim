"""Kamera kayitlari: kameralar SUREKLI kaydedilir, hareket anlari ayrica isaretlenir (zaman cubugunda kirmizi).

- Her kamera icin ayri is parcacigi: Tuya Smart yolundan HLS adresi alir, ffmpeg ile PARCA_SN (5 dk) parcalar yazar
  (kodlama yok, -c copy: laptop yorulmaz). Adres her parcada yenilenir (Tuya adresleri ~10 dk gecerli).
- Dosyalar: <evim>/kayitlar/<kamera id>/<YYYYmmdd-HHMMSS>.mp4 ; hareketler <kamera id>/hareket.json.
  GitHub'a ve yedege girmez.
- Silme: SAKLA_GUN'den eskiler, ayrica diskte MIN_BOS_GB'tan az yer kalirsa en eski parcalar.
- Gelistirici kotasini kullanmaz (adres veren fonksiyon disaridan verilir).
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time

PARCA_SN = 300
SAKLA_GUN = 7
MIN_BOS_GB = 20
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
_DOSYA_RE = re.compile(r"^\d{8}-\d{6}\.mp4$")


def _zaman(dosya):
    return time.mktime(time.strptime(dosya[:15], "%Y%m%d-%H%M%S"))


class Kayitci:
    def __init__(self, kok, url_al, kameralar, log=print):
        self.kok = kok                  # kayitlar klasoru
        self.url_al = url_al            # fn(kamera_id) -> HLS adresi
        self.kameralar = kameralar      # fn() -> [(id, ad)] kaydedilecek (cevrim ici) kameralar
        self.log = log
        self.aktif = {}                 # kamera id -> {"basla": t (bu parca), "dosya": yol}
        self.isler = {}                 # kamera id -> Thread
        self.hatalar = {}               # kamera id -> son hata metni
        self.adlar = {}                 # kamera id -> ad
        self.istenen = set()
        self.kilit = threading.Lock()
        self._hareket_son = {}          # ayni hareketi tekrar tekrar yazmamak icin
        self._temizlik = 0
        os.makedirs(kok, exist_ok=True)
        self._ad_yolu = os.path.join(kok, "adlar.json")
        try:
            with open(self._ad_yolu, encoding="utf-8") as f:
                self.adlar = json.load(f)
        except Exception:  # noqa: BLE001
            self.adlar = {}

    @staticmethod
    def ffmpeg_var():
        return shutil.which("ffmpeg") is not None

    # ---- yonetici: hangi kameralar kaydedilsin ----
    def baslat(self):
        threading.Thread(target=self._yonetici, daemon=True).start()

    def _yonetici(self):
        time.sleep(30)   # Evim acilirken cihaz listesi gelsin
        while True:
            try:
                kams = self.kameralar() or []
                self.istenen = {k for k, _ in kams}
                degisti = False
                for kid, ad in kams:
                    if not _ID_RE.match(kid):
                        continue
                    if ad and self.adlar.get(kid) != ad:
                        self.adlar[kid] = ad
                        degisti = True
                    t = self.isler.get(kid)
                    if (t is None or not t.is_alive()) and self.ffmpeg_var():
                        t = threading.Thread(target=self._kamera_dongu, args=(kid,), daemon=True)
                        self.isler[kid] = t
                        t.start()
                if degisti:
                    with open(self._ad_yolu, "w", encoding="utf-8") as f:
                        json.dump(self.adlar, f, ensure_ascii=False)
                self.temizle()
            except Exception as e:  # noqa: BLE001
                self.log(f"[kayit] yonetici: {e}")
            time.sleep(60)

    def _kamera_dongu(self, kid):
        bekle = 20
        while kid in self.istenen:
            ok = self._bir_parca(kid)
            if ok:
                bekle = 20
            else:
                time.sleep(bekle)                 # kamera kapali / adres yok: giderek seyrek dene (en fazla 5 dk)
                bekle = min(bekle * 2, 300)
        self.aktif.pop(kid, None)

    def _bir_parca(self, kid):
        try:
            url = self.url_al(kid)
        except Exception as e:  # noqa: BLE001
            self.hatalar[kid] = f"görüntü adresi alınamadı: {e}"[:300]
            return False
        if not url:
            self.hatalar[kid] = "görüntü adresi boş geldi"
            return False
        klasor = os.path.join(self.kok, kid)
        os.makedirs(klasor, exist_ok=True)
        basla = time.time()
        ad = time.strftime("%Y%m%d-%H%M%S", time.localtime(basla))
        gecici = os.path.join(klasor, "." + ad + ".mp4")
        son = os.path.join(klasor, ad + ".mp4")
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
               "-rw_timeout", "20000000", "-i", url, "-t", str(PARCA_SN),
               "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy", "-c:a", "aac", "-b:a", "48k",
               "-movflags", "+faststart", gecici]
        self.aktif[kid] = {"basla": basla, "dosya": son}
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=PARCA_SN + 90)
            err = (p.stderr or "").strip().splitlines()
        except subprocess.TimeoutExpired:
            err = ["ffmpeg zaman aşımı"]
        if not os.path.exists(gecici) or os.path.getsize(gecici) < 20000:
            try:
                os.remove(gecici)
            except OSError:
                pass
            self.aktif.pop(kid, None)
            self.hatalar[kid] = (err[-1] if err else "kayıt boş çıktı")[:300]
            self.log(f"[kayit] {self.adlar.get(kid, kid)}: {self.hatalar[kid]}")
            return False
        os.replace(gecici, son)
        self.aktif.pop(kid, None)
        self.hatalar.pop(kid, None)
        try:   # dosya saati = kaydin bitis ani (zaman cubugunda dogru uzunluk icin)
            p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", son],
                               capture_output=True, text=True, timeout=30)
            sure = float(p.stdout.strip())
            if 0 < sure < PARCA_SN + 60:
                os.utime(son, (basla + sure, basla + sure))
        except Exception:  # noqa: BLE001
            pass
        return True

    # ---- hareket isaretleri ----
    def hareket(self, kid, ad=""):
        if not _ID_RE.match(kid or ""):
            return
        now = time.time()
        if now - self._hareket_son.get(kid, 0) < 10:
            return
        self._hareket_son[kid] = now
        if ad:
            self.adlar.setdefault(kid, ad)
        yol = os.path.join(self.kok, kid, "hareket.json")
        with self.kilit:
            os.makedirs(os.path.dirname(yol), exist_ok=True)
            liste = self._hareketler(kid)
            liste = [t for t in liste if now - t < (SAKLA_GUN + 1) * 86400] + [int(now)]
            tmp = yol + ".tmp"
            with open(tmp, "w") as f:
                json.dump(liste, f)
            os.replace(tmp, yol)

    def _hareketler(self, kid):
        try:
            with open(os.path.join(self.kok, kid, "hareket.json")) as f:
                return [int(t) for t in json.load(f)]
        except Exception:  # noqa: BLE001
            return []

    # ---- silme ----
    def temizle(self, zorla=False):
        now = time.time()
        if not zorla and now - self._temizlik < 300:
            return
        self._temizlik = now
        dosyalar = []
        for kid in os.listdir(self.kok):
            klasor = os.path.join(self.kok, kid)
            if not os.path.isdir(klasor):
                continue
            for f in os.listdir(klasor):
                yol = os.path.join(klasor, f)
                try:
                    m = os.path.getmtime(yol)
                except OSError:
                    continue
                if f.startswith(".") and f.endswith(".mp4") and now - m > PARCA_SN + 600:   # yarim kalmis
                    os.remove(yol)
                elif _DOSYA_RE.match(f):
                    if now - m > SAKLA_GUN * 86400:
                        os.remove(yol)
                    else:
                        dosyalar.append((m, yol))
        dosyalar.sort()
        while dosyalar and shutil.disk_usage(self.kok).free < MIN_BOS_GB * 1024 ** 3:
            _, yol = dosyalar.pop(0)
            try:
                os.remove(yol)
            except OSError:
                pass

    # ---- ekran icin ----
    def parcalar(self, kid, gun_basi, gun_sonu):
        """O gunun parcalari: [{dosya, t, sure}] (sure = dosyanin bitis zamani - baslangic)."""
        out = []
        klasor = os.path.join(self.kok, kid)
        if not _ID_RE.match(kid or "") or not os.path.isdir(klasor):
            return out
        for f in os.listdir(klasor):
            if not _DOSYA_RE.match(f):
                continue
            try:
                t = _zaman(f)
                sure = max(1, min(PARCA_SN + 30, os.path.getmtime(os.path.join(klasor, f)) - t))
            except (OSError, ValueError):
                continue
            if t + sure >= gun_basi and t < gun_sonu:
                out.append({"dosya": f, "t": int(t), "sure": int(sure)})
        a = self.aktif.get(kid)
        if a and gun_basi <= time.time() < gun_sonu + 1:
            out.append({"dosya": None, "t": int(a["basla"]), "sure": int(time.time() - a["basla"]), "simdi": True})
        out.sort(key=lambda x: x["t"])
        return out

    def gunler(self, kid):
        """Kaydi olan gunler (YYYY-mm-dd), yeniden eskiye."""
        klasor = os.path.join(self.kok, kid)
        if not _ID_RE.match(kid or "") or not os.path.isdir(klasor):
            return []
        g = {f"{f[0:4]}-{f[4:6]}-{f[6:8]}" for f in os.listdir(klasor) if _DOSYA_RE.match(f)}
        return sorted(g, reverse=True)

    def hareketler(self, kid, gun_basi, gun_sonu):
        return [t for t in self._hareketler(kid) if gun_basi <= t < gun_sonu]

    def kamera_listesi(self):
        ids = set(self.istenen)
        for kid in os.listdir(self.kok):
            if os.path.isdir(os.path.join(self.kok, kid)) and _ID_RE.match(kid):
                ids.add(kid)
        return sorted(({"id": k, "ad": self.adlar.get(k, k), "kaydediyor": k in self.aktif,
                        "hata": self.hatalar.get(k)} for k in ids), key=lambda x: x["ad"].lower())

    def yol(self, kid, dosya):
        if not _ID_RE.match(kid or "") or not _DOSYA_RE.match(dosya or ""):
            return None
        yol = os.path.join(self.kok, kid, dosya)
        return yol if os.path.isfile(yol) else None

    def durum(self):
        try:
            du = shutil.disk_usage(self.kok)
            bos = round(du.free / 1024 ** 3, 1)
        except OSError:
            bos = None
        boyut, en_eski = 0, None
        for kid in os.listdir(self.kok):
            klasor = os.path.join(self.kok, kid)
            if not os.path.isdir(klasor):
                continue
            for f in os.listdir(klasor):
                if _DOSYA_RE.match(f):
                    try:
                        boyut += os.path.getsize(os.path.join(klasor, f))
                        t = _zaman(f)
                        en_eski = t if en_eski is None else min(en_eski, t)
                    except (OSError, ValueError):
                        pass
        return {"ffmpeg": self.ffmpeg_var(), "bos_gb": bos, "kayit_gb": round(boyut / 1024 ** 3, 1),
                "en_eski": int(en_eski) if en_eski else None, "sakla_gun": SAKLA_GUN, "min_bos_gb": MIN_BOS_GB}
