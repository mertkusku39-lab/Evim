"""Kamera kayitlari: kameralar SUREKLI kaydedilir, hareket anlari ayrica isaretlenir (zaman cubugunda kirmizi).

- Her kamera icin ayri is parcacigi: Tuya Smart yolundan HLS adresi alir, ffmpeg ile PARCA_SN (5 dk) parcalar yazar
  (kodlama yok, -c copy: laptop yorulmaz). Adres her parcada yenilenir (Tuya adresleri ~10 dk gecerli).
- Dosyalar: <evim>/kayitlar/<kamera id>/<YYYYmmdd-HHMMSS>.mp4 ; hareketler <kamera id>/hareket.json.
  GitHub'a ve yedege girmez.
- Silme: SAKLA_GUN'den eskiler, ayrica diskte MIN_BOS_GB'tan az yer kalirsa en eski parcalar.
- Ikinci disk (Mert 2027-01-01): secilen kameralarin kayitlari 64 GB'lik USB diske yazilir, eskileri yavasca tasinir. Disk
  cikarsa kayit kesilmez, laptopa yazilir; takilinca geri tasinir. Hareket isaretleri hep laptoptadir.
- Gelistirici kotasini kullanmaz (adres veren fonksiyon disaridan verilir).
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

PARCA_SN = 300
DONUK_SN = 40             # dosya bu kadar sn buyumezse yayin donmus sayilir
SAKLA_GUN = 5   # Mert 2027-01-01 16:35: "5 gunluk kayit yap her seyi", hepsi 500 GB SSD'de
MIN_BOS_GB = 20
IKINCI_BOS_GB = 8         # ikinci diskte Evim yedegine ve aile fotograflarina kalan yer
KONTROL_EN_COK = 40       # bir temizlikte (5 dk) en fazla bu kadar kayit ffprobe ile acilir
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
_DOSYA_RE = re.compile(r"^\d{8}-\d{6}\.mp4$")


def _zaman(dosya):
    return time.mktime(time.strptime(dosya[:15], "%Y%m%d-%H%M%S"))


class Kayitci:
    def __init__(self, kok, url_al, kameralar, log=print, basarisiz=None, ikincil=lambda kid: False,
                 ikinci_kok=lambda: None, ikincide=lambda kid: False, sakla=lambda kid: SAKLA_GUN, eski_kokler=lambda: []):
        self.eski_kokler = eski_kokler  # fn() -> artik yazilmayan disklerdeki klasorler: okunur, kayitlari ikinci diske tasinir
        self.sakla = sakla              # fn(kamera_id) -> kac gun saklansin
        self.ikinci_kok = ikinci_kok    # fn() -> ikinci diskteki klasor; disk takili degilse None
        self.ikincide = ikincide        # fn(kamera_id): bu kamera ikinci diske yazilsin mi
        self.ikincil = ikincil          # fn(kamera_id): yer azalinca once bunun eski kayitlari silinir
        self.kok = kok                  # kayitlar klasoru
        self.url_al = url_al            # fn(kamera_id) -> HLS adresi
        self.kameralar = kameralar      # fn() -> [(id, ad)] kaydedilecek (cevrim ici) kameralar
        self.log = log
        self.basarisiz = basarisiz      # fn(kamera_id): bu yoldan kayit olmadi (ornegin RTSP yerine HLS denensin)
        self.aktif = {}                 # kamera id -> {"basla": t (bu parca), "dosya": yol}
        self.surec = {}                 # kamera id -> calisan ffmpeg
        self.isler = {}                 # kamera id -> Thread
        self.hatalar = {}               # kamera id -> son hata metni
        self.adlar = {}                 # kamera id -> ad
        self.istenen = set()
        self.kilit = threading.Lock()
        self._hareket_son = {}          # ayni hareketi tekrar tekrar yazmamak icin
        self._temizlik = 0
        # Saglam oldugu bilinen kayitlar ("kamera/dosya") diske de yazilir. 2026-12-25: sadece bellekteyken her yeniden
        # baslamada binlerce kayit bastan aciliyor, laptop saatlerce %60 calisip 87 dereceye cikiyordu.
        os.makedirs(kok, exist_ok=True)
        self._saglam_yolu = os.path.join(kok, "saglam.json")
        try:
            with open(self._saglam_yolu, encoding="utf-8") as f:
                self._saglam = set(json.load(f))
        except Exception:  # noqa: BLE001
            self._saglam = set()
        self._ad_yolu = os.path.join(kok, "adlar.json")
        try:
            with open(self._ad_yolu, encoding="utf-8") as f:
                self.adlar = json.load(f)
        except Exception:  # noqa: BLE001
            self.adlar = {}

    # ---- klasorler: laptop + (takiliysa) ikinci disk ----
    @staticmethod
    def _ls(klasor):
        try:
            return os.listdir(klasor)
        except OSError:
            return []

    def _kokler(self):
        k2 = self._ikinci()
        return [self.kok] + ([k2] if k2 else []) + self.eski_kokler()

    def _ikinci(self):
        try:
            return self.ikinci_kok()
        except OSError:
            return None

    def klasorler(self, kid):
        """Bu kameranin kayit klasorleri (var olanlar)."""
        if not _ID_RE.match(kid or ""):
            return []
        return [y for y in (os.path.join(k, kid) for k in self._kokler()) if os.path.isdir(y)]

    def _kayitlar(self, kid):
        """{dosya adi: yol}; ayni parca iki diskte birden gorunurse (tasinirken) bir kez."""
        out = {}
        for klasor in self.klasorler(kid):
            for f in self._ls(klasor):
                if _DOSYA_RE.match(f):
                    out.setdefault(f, os.path.join(klasor, f))
        return out

    def _yazilacak(self, kid):
        """Yeni parcanin klasoru. Ikinci disk takili, yazilabilir ve dolu degilse orasi, yoksa laptop."""
        k2 = self._ikinci()
        if k2 and self.ikincide(kid):
            klasor = os.path.join(k2, kid)
            dene = os.path.join(klasor, ".dene")
            try:
                os.makedirs(klasor, exist_ok=True)
                with open(dene, "w") as f:
                    f.write("1")
                os.remove(dene)
                if shutil.disk_usage(klasor).free > 2 * 1024 ** 3:
                    return klasor
            except OSError as e:
                self.log(f"[kayit] ikinci disk: {e}")
        klasor = os.path.join(self.kok, kid)
        os.makedirs(klasor, exist_ok=True)
        return klasor

    def _tasiyici(self, ara=1.0):
        """Secilen kameralarin laptoptaki ve eski diskteki bitmis kayitlarini ikinci diske tasir: kopyala, boyunu dogrula, sonra oncekini sil."""
        time.sleep(240)
        while True:
            try:
                self.tasi(ara)
            except Exception as e:  # noqa: BLE001
                self.log(f"[kayit] tasima: {e}")
            time.sleep(300)

    def tasi(self, ara=0):
        n = 0
        for kaynak, kid in [(k, x) for k in [self.kok] + self.eski_kokler() for x in self._ls(k)]:
            if not _ID_RE.match(kid) or not os.path.isdir(os.path.join(kaynak, kid)) or not self.ikincide(kid):
                continue
            for f in sorted(self._ls(os.path.join(kaynak, kid)), reverse=True):   # yeniler once
                if not _DOSYA_RE.match(f):
                    continue
                k2, eski = self._ikinci(), os.path.join(kaynak, kid, f)
                if not k2:
                    return n
                klasor = os.path.join(k2, kid)
                try:
                    st = os.stat(eski)
                except OSError:
                    continue
                if time.time() - st.st_mtime < 120:      # yeni bitti, saati daha duzeltiliyor olabilir
                    continue
                os.makedirs(klasor, exist_ok=True)
                if shutil.disk_usage(klasor).free < IKINCI_BOS_GB * 1024 ** 3 + st.st_size:
                    return n
                gec, yeni = os.path.join(klasor, ".tasi-" + f), os.path.join(klasor, f)
                try:
                    with open(eski, "rb") as a, open(gec, "wb") as b:
                        shutil.copyfileobj(a, b, 1 << 20)
                        b.flush()
                        os.fsync(b.fileno())
                    if os.path.getsize(gec) != st.st_size:
                        raise OSError("boy tutmadi")
                    os.utime(gec, (st.st_mtime, st.st_mtime))
                    os.replace(gec, yeni)
                except OSError:
                    if os.path.exists(gec):
                        os.remove(gec)
                    raise
                os.remove(eski)
                n += 1
                time.sleep(ara)
        return n

    @staticmethod
    def ffmpeg_var():
        return shutil.which("ffmpeg") is not None

    # ---- yonetici: hangi kameralar kaydedilsin ----
    def baslat(self):
        threading.Thread(target=self._yonetici, daemon=True).start()
        threading.Thread(target=self._tasiyici, daemon=True).start()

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
                self._yarimlari_kurtar()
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
                time.sleep(bekle)                 # kamera kapali / adres yok: giderek seyrek dene (en fazla 2 dk)
                bekle = min(bekle * 2, 120)
        self.aktif.pop(kid, None)

    def _bir_parca(self, kid):
        try:
            url = self.url_al(kid)
        except Exception as e:  # noqa: BLE001
            self.hatalar[kid] = re.sub(r"\S+://\S+", "kamera adresi", f"görüntü adresi alınamadı: {e}")[:300]
            return False
        if not url:
            self.hatalar[kid] = "görüntü adresi boş geldi"
            return False
        klasor = self._yazilacak(kid)
        basla = time.time()
        ad = time.strftime("%Y%m%d-%H%M%S", time.localtime(basla))
        ham = os.path.join(klasor, "." + ad + ".ts")       # once MPEG-TS: yarida kesilse de okunur
        gecici = os.path.join(klasor, "." + ad + ".mp4")
        son = os.path.join(klasor, ad + ".mp4")
        giris = (["-rtsp_transport", "tcp", "-timeout", "20000000"] if url.lower().startswith("rtsp")
                 else ["-rw_timeout", "20000000"])
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-fflags", "+genpts"] + giris + \
              ["-i", url, "-t", str(PARCA_SN),
               "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy", "-c:a", "aac", "-b:a", "48k",
               "-f", "mpegts", ham]
        self.aktif[kid] = {"basla": basla, "dosya": son}
        err = []
        try:
            with tempfile.TemporaryFile() as ef:
                p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=ef)
                self.surec[kid] = p
                self._bekle(p, ham, basla)
                ef.seek(0)
                err = ef.read()[-4000:].decode(errors="replace").strip().splitlines()
        except Exception as ex:  # noqa: BLE001
            err = [str(ex)]
        finally:
            self.surec.pop(kid, None)
        return self._bitir(kid, ham, basla, err)

    @staticmethod
    def _bekle(p, ham, basla):
        """Parca bitene kadar bekle. Yayin donarsa (dosya DONUK_SN buyumezse) durdur ki hemen yeniden baglanilsin:
        2026-12-25'e kadar donan yayinda 6 dk bekleniyor, geriye 8 sn'lik kayit kaliyordu."""
        boy, degisti = -1, time.time()
        while True:
            try:
                p.wait(timeout=2)
                return
            except subprocess.TimeoutExpired:
                pass
            now = time.time()
            try:
                b = os.path.getsize(ham)
            except OSError:
                b = -1
            if b != boy:
                boy, degisti = b, now
            if now - degisti > DONUK_SN or now - basla > PARCA_SN + 60:
                p.send_signal(2)   # nazikce: dosya kapanabilsin
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
                return

    def _bitir(self, kid, ham, basla, err=(), kurtarma=False):
        """Ham .ts -> .mp4; bos ise sil. Evim yeniden baslayinca yarim kalan .ts icin de kullanilir (kurtarma)."""
        gecici = ham[:-3] + ".mp4"
        son = os.path.join(os.path.dirname(ham), os.path.basename(gecici)[1:])

        def sil(*yollar):
            for y in yollar:
                try:
                    os.remove(y)
                except OSError:
                    pass

        def hata(metin):
            if not kurtarma:
                self.aktif.pop(kid, None)
                self.hatalar[kid] = re.sub(r"\S+://\S+", "kamera adresi", metin)[:300]   # adreste sifre olabilir
                self.log(f"[kayit] {self.adlar.get(kid, kid)}: {self.hatalar[kid]}")
            return False

        if not os.path.exists(ham) or os.path.getsize(ham) < 50000:
            sil(ham)
            if self.basarisiz and not kurtarma:
                try:
                    self.basarisiz(kid)
                except Exception:  # noqa: BLE001
                    pass
            return hata(err[-1] if err else "kayıt boş çıktı")
        # MP4'e cevir (kodlama yok, sadece kutu degisir): tarayicida ileri sarilabilsin; H.265 ise "hvc1" etiketi
        hevc = (self.bilgi_yol(ham) or {}).get("video") in ("hevc", "h265")
        r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-fflags", "+genpts", "-i", ham,
                            "-map", "0", "-c", "copy", "-avoid_negative_ts", "make_zero"] + (["-tag:v", "hvc1"] if hevc else []) +
                           ["-movflags", "+faststart", gecici], capture_output=True, text=True, timeout=180)
        sil(ham)
        if r.returncode != 0 or not os.path.exists(gecici) or os.path.getsize(gecici) < 50000:
            sil(gecici)
            return hata("MP4'e çevrilemedi: " + (r.stderr or "").strip()[-200:])
        os.replace(gecici, son)
        if not kurtarma:
            self.aktif.pop(kid, None)
            self.hatalar.pop(kid, None)
        try:   # dosya saati = kaydin bitis ani (zaman cubugunda dogru uzunluk icin)
            p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", son],
                               capture_output=True, text=True, timeout=30)
            sure = float(p.stdout.strip())
            if 0 < sure < PARCA_SN + 60:
                os.utime(son, (basla + sure, basla + sure))
            if sure > 0:
                self._saglam.add(self._kisa(son))   # az once acildi, tekrar kontrol gerekmez
        except Exception:  # noqa: BLE001
            pass
        return True

    def _yarimlari_kurtar(self):
        """Evim yeniden baslayinca sahipsiz kalan .ts parcalarini izlenebilir kayda cevir (eskiden 5 dk'ya kadar kayit kayboluyordu)."""
        for kid, klasor in [(k, os.path.join(kok, k)) for kok in self._kokler() for k in self._ls(kok)]:
            if not _ID_RE.match(kid) or not os.path.isdir(klasor):
                continue
            for f in sorted(self._ls(klasor)):
                if not (f.startswith(".") and f.endswith(".ts") and _DOSYA_RE.match(f[1:-3] + ".mp4")):
                    continue
                a, yol = self.aktif.get(kid), os.path.join(klasor, f)
                try:
                    if (a and os.path.basename(a["dosya"]) == f[1:-3] + ".mp4") or time.time() - os.path.getmtime(yol) < 60:
                        continue
                    self._bitir(kid, yol, _zaman(f[1:]), kurtarma=True)
                except Exception as e:  # noqa: BLE001
                    self.log(f"[kayit] yarim parca {f}: {e}")

    def durdur(self):
        """Evim yeniden baslamadan once: ffmpeg'ler dosyayi kapatip ciksin (yoksa sahipsiz calisip yayini mesgul ediyorlar)."""
        self.istenen = set()
        ps = list(self.surec.values())
        for p in ps:
            try:
                p.send_signal(2)
            except Exception:  # noqa: BLE001
                pass
        son = time.time() + 5
        for p in ps:
            try:
                p.wait(timeout=max(0.1, son - time.time()))
            except Exception:  # noqa: BLE001
                p.kill()

    @staticmethod
    def _kisa(yol):
        return "/".join(os.path.normpath(yol).split(os.sep)[-2:])

    @staticmethod
    def bilgi_yol(yol):
        """Dosyanin video/ses bicimi, cozunurlugu, suresi (ffprobe)."""
        try:
            p = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                "stream=codec_type,codec_name,codec_tag_string,width,height,avg_frame_rate,bit_rate,start_time:format=duration,size,bit_rate,start_time",
                                "-of", "json", yol], capture_output=True, text=True, timeout=30)
            j = json.loads(p.stdout or "{}")
        except Exception:  # noqa: BLE001
            return None
        out = {"sure": float(j.get("format", {}).get("duration") or 0), "mb": round(int(j.get("format", {}).get("size") or 0) / 1048576, 1),
               "kbps": int(int(j.get("format", {}).get("bit_rate") or 0) / 1000)}
        for st in j.get("streams", []):
            if st.get("codec_type") == "video" and "video" not in out:
                out["v_basla"] = float(st.get("start_time") or 0)
                out.update(video=st.get("codec_name"), etiket=st.get("codec_tag_string"),
                           genislik=st.get("width"), yukseklik=st.get("height"), fps=st.get("avg_frame_rate"))
            elif st.get("codec_type") == "audio" and "ses" not in out:
                out["ses"] = st.get("codec_name")
        return out

    @staticmethod
    def anahtar_kareler(yol):
        """Goruntunun tam (anahtar) karelerinin zamanlari: ilki gec ise o zamana kadar siyah gorunur."""
        try:
            p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", yol],
                               capture_output=True, text=True, timeout=60)
            out = []
            for line in p.stdout.splitlines():
                parca = line.split(",")
                if len(parca) >= 2 and "K" in parca[1] and parca[0] not in ("", "N/A"):
                    out.append(round(float(parca[0]), 1))
            return out[:50]
        except Exception:  # noqa: BLE001
            return []

    def hvc1_duzelt(self, yol):
        b = self.bilgi_yol(yol) or {}
        if b.get("video") != "hevc" or b.get("etiket") == "hvc1":
            return
        g2 = os.path.join(os.path.dirname(yol), ".duz-" + os.path.basename(yol))
        m = os.path.getmtime(yol)
        r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", yol,
                            "-map", "0", "-c", "copy", "-tag:v", "hvc1", "-movflags", "+faststart", g2],
                           capture_output=True, timeout=120)
        if r.returncode == 0 and os.path.exists(g2) and os.path.getsize(g2) > 20000:
            os.replace(g2, yol)
            os.utime(yol, (m, m))
        elif os.path.exists(g2):
            os.remove(g2)

    def bilgi(self, kid, dosya):
        yol = self.yol(kid, dosya)
        return self.bilgi_yol(yol) if yol else None

    def canli_yol(self, kid):
        """Su an yazilan parcanin ham dosyasi (goruntu tanima son karesini buradan okur, kameraya ayrica baglanilmaz)."""
        a = self.aktif.get(kid)
        yol = a and os.path.join(os.path.dirname(a["dosya"]), "." + os.path.basename(a["dosya"])[:-4] + ".ts")
        return yol if yol and os.path.exists(yol) else None

    def olcu(self, kid, sn=86400):
        """Son sn saniyede biten parcalar: (GB, saat)."""
        gb = saat = 0
        for p in self.parcalar(kid, time.time() - sn, time.time()):
            if p.get("dosya"):
                try:
                    gb += os.path.getsize(self.yol(kid, p["dosya"]) or "") / 1e9
                    saat += p["sure"] / 3600
                except OSError:
                    pass
        return round(gb, 3), round(saat, 2)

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
        dosyalar, kokler = [], self._kokler()
        for klasor in [os.path.join(kok, k) for kok in kokler for k in self._ls(kok)]:
            if not os.path.isdir(klasor):
                continue
            gun = self.sakla(os.path.basename(klasor))
            for f in self._ls(klasor):
                yol = os.path.join(klasor, f)
                try:
                    m = os.path.getmtime(yol)
                except OSError:
                    continue
                if f.startswith(".") and f.endswith((".mp4", ".ts")) and now - m > PARCA_SN + 600:   # yarim kalmis
                    os.remove(yol)
                elif _DOSYA_RE.match(f):
                    if now - m > gun * 86400:
                        os.remove(yol)
                    else:
                        dosyalar.append((m, yol))
        bakilan = 0
        for _, yol in sorted(dosyalar, reverse=True):   # acilamayan (yarim kapanmis) kayitlari bir kez kontrol et, bozuksa sil
            if self._kisa(yol) in self._saglam:
                continue
            if bakilan >= KONTROL_EN_COK:
                break   # kalani sonraki turlarda
            bakilan += 1
            b = self.bilgi_yol(yol)
            if b is not None and not b.get("video"):
                try:
                    os.remove(yol)
                except OSError:
                    pass
            elif b is not None:
                self._saglam.add(self._kisa(yol))
        dosyalar = [x for x in dosyalar if os.path.exists(x[1])]
        self._saglam &= {self._kisa(y) for _, y in dosyalar}
        gec = self._saglam_yolu + ".tmp"
        with open(gec, "w", encoding="utf-8") as f:
            json.dump(sorted(self._saglam), f)
        os.replace(gec, self._saglam_yolu)
        dosyalar.sort(key=lambda x: (not self.ikincil(os.path.basename(os.path.dirname(x[1]))), x[0]))
        for kok, sinir in zip(kokler, [MIN_BOS_GB] + [IKINCI_BOS_GB] * len(kokler)):   # her disk kendi kayitlariyla bosaltilir
            burada = [y for _, y in dosyalar if y.startswith(kok + os.sep)]
            while burada and shutil.disk_usage(kok).free < sinir * 1024 ** 3:
                try:
                    os.remove(burada.pop(0))
                except OSError:
                    pass

    # ---- ekran icin ----
    def parcalar(self, kid, gun_basi, gun_sonu):
        """O gunun parcalari: [{dosya, t, sure}] (sure = dosyanin bitis zamani - baslangic)."""
        out = []
        if not _ID_RE.match(kid or ""):
            return out
        for f, yol in self._kayitlar(kid).items():
            try:
                t = _zaman(f)
                sure = max(1, min(PARCA_SN + 30, os.path.getmtime(yol) - t))
            except (OSError, ValueError):
                continue
            if t + sure >= gun_basi and t < gun_sonu:
                out.append({"dosya": f, "t": int(t), "sure": int(sure)})
        a = self.aktif.get(kid)
        if a and a["basla"] < gun_sonu and time.time() >= gun_basi:   # 2026-12-29: gecmis aralikta suren parca atlaniyordu
            out.append({"dosya": None, "t": int(a["basla"]), "sure": int(time.time() - a["basla"]), "simdi": True})
        out.sort(key=lambda x: x["t"])
        return out

    def gunler(self, kid):
        """Kaydi olan gunler (YYYY-mm-dd), yeniden eskiye."""
        g = {f"{f[0:4]}-{f[4:6]}-{f[6:8]}" for f in self._kayitlar(kid)}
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

    def toplu_sil(self, kid, t0=None, t1=None, hareket_kalsin=False):
        """Bir kameranin kayitlarini sil (t0-t1 araligi ya da hepsi). Su an yazilan parca silinmez. Silinen sayisi."""
        klasor = os.path.join(self.kok, kid or "")
        if not _ID_RE.match(kid or "") or not os.path.isdir(klasor):
            return 0
        n = 0
        for f, yol in [(f, os.path.join(k, f)) for k in self.klasorler(kid) for f in self._ls(k) if _DOSYA_RE.match(f)]:
            try:
                t = _zaman(f)
            except ValueError:
                continue
            if t0 is not None and not (t0 <= t < t1):
                continue
            try:
                os.remove(yol)
                n += 1
            except OSError:
                pass
        if hareket_kalsin:     # raporlardaki hareket saatleri dursun (Mert 2027-01-01)
            return n
        with self.kilit:   # hareket isaretleri de
            yol = os.path.join(klasor, "hareket.json")
            liste = [t for t in self._hareketler(kid) if t0 is not None and not (t0 <= t < t1)]
            try:
                with open(yol + ".tmp", "w") as f:
                    json.dump(liste, f)
                os.replace(yol + ".tmp", yol)
            except OSError:
                pass
        return n

    def yol(self, kid, dosya):
        if not _ID_RE.match(kid or "") or not _DOSYA_RE.match(dosya or ""):
            return None
        return next((y for y in (os.path.join(k, dosya) for k in self.klasorler(kid)) if os.path.isfile(y)), None)

    def durum(self):
        try:
            du = shutil.disk_usage(self.kok)
            bos = round(du.free / 1024 ** 3, 1)
        except OSError:
            bos = None
        boyut, en_eski = 0, None
        for kid in self._ls(self.kok):
            for f, yol in self._kayitlar(kid).items():
                try:
                    boyut += os.path.getsize(yol)
                    t = _zaman(f)
                    en_eski = t if en_eski is None else min(en_eski, t)
                except (OSError, ValueError):
                    pass
        return {"ffmpeg": self.ffmpeg_var(), "bos_gb": bos, "kayit_gb": round(boyut / 1024 ** 3, 1),
                "en_eski": int(en_eski) if en_eski else None, "sakla_gun": SAKLA_GUN, "min_bos_gb": MIN_BOS_GB}
