"""Laptopun kendi kamerasi (/dev/video0): ffmpeg ile MJPEG. Biri izlerken acik, kimse bakmazsa 15 sn sonra kapanir
(kamera isigi bosuna yanmasin)."""
import os
import subprocess
import threading
import time


class LaptopKamera:
    def __init__(self, cihaz="/dev/video0", test=False):
        self.cihaz = cihaz
        self.test = test                 # gelistirme: gercek kamera yerine deneme goruntusu
        self.kare = None
        self.kare_no = 0
        self.son_istek = 0
        self.hata = None
        self.proc = None
        self.kilit = threading.Lock()
        self.yeni = threading.Condition()

    def var(self):
        if self.test or os.path.exists(self.cihaz):
            return True
        # /dev/video0 yoksa diger numaralari dene (Mert 2026-12-12: tus gorunmuyordu)
        for i in range(1, 10):
            if os.path.exists(f"/dev/video{i}"):
                self.cihaz = f"/dev/video{i}"
                return True
        return False

    @staticmethod
    def teshis():
        """Kamera neden yok: /dev/video*, /sys/class/video4linux, USB listesi, uvcvideo surucusu."""
        import glob
        out = {"dev": sorted(glob.glob("/dev/video*")), "v4l": {}, "usb": [], "uvcvideo": os.path.exists("/sys/module/uvcvideo")}
        for d in sorted(glob.glob("/sys/class/video4linux/*")):
            try:
                out["v4l"][os.path.basename(d)] = open(os.path.join(d, "name")).read().strip()
            except OSError:
                pass
        try:
            out["usb"] = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=5).stdout.strip().splitlines()
        except Exception as e:  # noqa: BLE001
            out["usb"] = [f"lsusb yok: {e}"]
        return out

    def _komut(self):
        giris = (["-f", "lavfi", "-i", "testsrc=size=640x480:rate=10"] if self.test else
                 ["-f", "v4l2", "-framerate", "10", "-video_size", "640x480", "-i", self.cihaz])
        return ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"] + giris + \
               ["-an", "-r", "8", "-f", "mjpeg", "-q:v", "6", "pipe:1"]

    def _calis(self):
        try:
            p = subprocess.Popen(self._komut(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except Exception as e:  # noqa: BLE001
            self.hata = f"ffmpeg başlatılamadı: {e}"
            with self.kilit:
                self.proc = None
            return
        with self.kilit:
            self.proc = p
        tampon = b""
        try:
            while time.time() - self.son_istek < 15:
                parca = p.stdout.read1(65536) if hasattr(p.stdout, "read1") else p.stdout.read(4096)
                if not parca:
                    break
                tampon += parca
                while True:
                    a = tampon.find(b"\xff\xd8")
                    b = tampon.find(b"\xff\xd9", a + 2) if a >= 0 else -1
                    if a < 0 or b < 0:
                        if len(tampon) > 4_000_000:
                            tampon = b""
                        break
                    with self.yeni:
                        self.kare = tampon[a:b + 2]
                        self.kare_no += 1
                        self.yeni.notify_all()
                    self.hata = None
                    tampon = tampon[b + 2:]
        finally:
            p.kill()
            try:
                err = p.stderr.read().decode("utf-8", "replace").strip().splitlines()
            except Exception:  # noqa: BLE001
                err = []
            p.wait()
            if self.kare is None or time.time() - self.son_istek < 15:
                if err:
                    e = err[-1]
                    if "Permission denied" in e:
                        e += " (Evim'in kameraya izni yok)"
                    elif "busy" in e.lower():
                        e += " (kamerayı başka bir program kullanıyor)"
                    self.hata = e[:300]
            with self.kilit:
                self.proc = None
            self.kare = None

    def iste(self):
        """Bir izleyici kare istiyor: kamera kapaliysa ac."""
        self.son_istek = time.time()
        with self.kilit:
            if self.proc is None and self.var():
                self.proc = True   # yer tutucu (iki kez baslamasin)
                threading.Thread(target=self._calis, daemon=True).start()

    def bekle(self, son_no, sure=5):
        with self.yeni:
            self.yeni.wait_for(lambda: self.kare_no != son_no and self.kare is not None, timeout=sure)
            return self.kare_no, self.kare


class HafifKamera(LaptopKamera):
    """Tuya kamerasinin 1080p yayini eski tabletleri kasiyor (Mert 2026-12-14): Evim ffmpeg ile kucultup
    640 px, 6 kare/sn MJPEG olarak verir. Tablet sadece JPEG gosterir, video cozmek zorunda kalmaz."""

    def __init__(self, adres_al):
        super().__init__("tuya")
        self.adres_al = adres_al         # her baslangicta taze yayin adresi (Tuya adresi ~10 dk gecerli)

    def var(self):
        return True

    def _komut(self):
        url = self.adres_al()
        if not url:
            raise RuntimeError("kamera yayın adresi alınamadı")
        return ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2",
                "-rw_timeout", "15000000", "-i", url,
                "-an", "-vf", "scale=640:-2", "-r", "6", "-f", "mjpeg", "-q:v", "7", "pipe:1"]
