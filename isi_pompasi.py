"""Koydeki isi pompasinin Optolink okuyucusu (ESP32) - Mert 2026-12-31. Kart laptopa USB ile takilinca program kendiliginden
yuklenir (esptool, veri/esptool icine bir kez iner), adres ve anahtar USB'den yazilir. Koyde kart Evim'e kendisi baglanir ve
SADECE okur: kart programinda (esp32/isi-pompasi) yazma komutu yoktur. Wi-Fi sifresi laptopta saklanmaz, dogrudan karta gider."""
import glob
import grp
import hashlib
import hmac
import json
import os
import re
import secrets
import select
import subprocess
import sys
import termios
import threading
import time
import tty

HERE = os.path.dirname(os.path.abspath(__file__))
HAZIR = os.path.join(HERE, "esp32", "hazir")
PAKET = ["esptool==4.8.1", "bitstring==4.0.2", "ecdsa==0.19.0", "six==1.17.0", "reedsolo==1.7.0", "intelhex==2.3.0", "pyserial==3.5"]
PARCALAR = (("0x1000", "bootloader.bin"), ("0x8000", "partitions.bin"), ("0xe000", "boot_app0.bin"), ("0x10000", "program.bin"))
ILK_OKU = [["00F8", 8]]        # cihaz kimligi


def test_yorum(s):
    """Kartin isik testi: 'kapali acik dogru/40' -> (iyi mi, yazi)."""
    m = re.fullmatch(r"(\d+) (\d+) (\d+)/40", s or "")
    if not m:
        return None
    k, a, n = map(int, m.groups())
    if k > 40:
        return False, "Alıcı hep ışık görüyor. Lambadan ve güneşten uzak tut. Değişmezse siyah alıcının bağlantısına bakalım."
    if n >= 38 and a >= 60:
        return True, "Verici ile alıcı çalışıyor."
    if a >= 30 or n:
        return False, "Alıcı ışığı zayıf görüyor. İkisini birbirine yaklaştırıp tam karşı karşıya tut, tekrar dene."
    return False, "Alıcı vericinin ışığını görmüyor. Uçları birbirine baksın. Olmazsa siyah alıcının iki bacağını yer değiştir, yine olmazsa şeffaf vericininkini."


class IsiPompasi:
    def __init__(self, yol, adres, bildir=None, araclar=None):
        self.yol, self.adres, self.bildir = yol, adres, bildir or (lambda *a: None)
        self.araclar = araclar or os.path.join(os.path.dirname(yol), "esptool")
        self.kilit, self.hat = threading.RLock(), threading.Lock()
        self.usb = {"takili": False, "hal": "yok", "yazi": ""}
        self.kod = None
        self.bitti, self.yukle_iste, self.test_iste = None, False, False
        try:
            with open(yol, encoding="utf-8") as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault("anahtar", secrets.token_urlsafe(32))
        self.d.setdefault("oku", ILK_OKU)

    def _yaz(self):
        tmp = self.yol + ".tmp"
        os.makedirs(os.path.dirname(self.yol), exist_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(tmp, self.yol)

    @staticmethod
    def surum():
        try:
            with open(os.path.join(HAZIR, "surum.txt")) as f:
                return int(f.read())
        except (OSError, ValueError):
            return 0

    @staticmethod
    def izin():
        try:
            return os.geteuid() == 0 or grp.getgrnam("dialout").gr_gid in os.getgroups()
        except KeyError:
            return False

    # --- USB --------------------------------------------------------------------------------------------------
    @staticmethod
    def port():
        """CP210x / CH340 USB-seri cevirici (ESP32 kartlarinin takildigi)."""
        for p in sorted(glob.glob("/sys/class/tty/ttyUSB*")):
            y = os.path.realpath(os.path.join(p, "device"))
            for _ in range(4):
                y = os.path.dirname(y)
                try:
                    with open(os.path.join(y, "idVendor")) as f:
                        if f.read().strip() in ("10c4", "1a86"):
                            return "/dev/" + os.path.basename(p)
                        break
                except OSError:
                    continue
        return None

    @staticmethod
    def usb_liste():
        """Laptopa takili USB cihazlari (kart gorunmuyorsa sebebi anlasilsin): 'satici:urun ad surucu'."""
        out = []
        for y in sorted(glob.glob("/sys/bus/usb/devices/*/idVendor")):
            k = os.path.dirname(y)

            def al(ad):
                try:
                    with open(os.path.join(k, ad)) as f:
                        return f.read().strip()
                except OSError:
                    return ""
            surucu = {os.path.basename(os.path.realpath(x)) for x in glob.glob(k + "/*:*/driver")}
            if al("idVendor") != "1d6b":
                out.append(f"{al('idVendor')}:{al('idProduct')} {al('manufacturer')} {al('product')} [{','.join(sorted(surucu)) or 'surucu yok'}]")
        return out

    def komut(self, port, satirlar, bekle=6):
        """Karta satir yollar, 'EVIM <komut>\\t...' cevaplarini doner ({komut: cevap}); cevap yoksa eksik kalir."""
        fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        out = {}
        try:
            tty.setraw(fd)
            a = termios.tcgetattr(fd)
            a[2] = (a[2] | termios.CLOCAL | termios.CREAD) & ~termios.HUPCL & ~termios.CRTSCTS
            a[4] = a[5] = termios.B115200
            termios.tcsetattr(fd, termios.TCSANOW, a)
            time.sleep(1.2)           # port acilinca kart yeniden baslayabilir
            tampon = b""
            for s, sn in [(x, bekle) if isinstance(x, str) else x for x in satirlar]:
                ad = s.split("\t")[0]
                termios.tcflush(fd, termios.TCIFLUSH)
                os.write(fd, (s + "\n").encode())
                son = time.time() + sn
                while time.time() < son and ad not in out:
                    if select.select([fd], [], [], .3)[0]:
                        tampon += os.read(fd, 4096)
                    *L, tampon = tampon.split(b"\n")
                    for x in L:
                        m = re.fullmatch(r"EVIM (\w+)\t(.*)", x.decode("utf-8", "replace").strip("\r"))
                        if m and m[1] == ad:
                            out[ad] = m[2]
            return out
        finally:
            os.close(fd)

    def _kim(self, port):
        for _ in range(2):
            m = re.fullmatch(r"IP (\w+) (\d+)", self.komut(port, ["KIM"], 4).get("KIM", ""))
            if m:
                return m[1], int(m[2])
        return None

    def _esptool(self, *arg, sn=300):
        ort = dict(os.environ, PYTHONPATH=self.araclar)
        r = subprocess.run([sys.executable, "-m", "esptool", *arg], capture_output=True, text=True, timeout=sn, env=ort, cwd=self.araclar)
        return r.returncode, (r.stdout + r.stderr)[-1500:]

    def _arac_hazirla(self):
        if os.path.isdir(os.path.join(self.araclar, "esptool")):
            return
        self._hal("arac", "Yükleme aracı iniyor")
        tmp = self.araclar + ".tmp"
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--upgrade", "--target", tmp, *PAKET], capture_output=True, text=True, timeout=600)
        if r.returncode:
            raise RuntimeError("Yükleme aracı inmedi: " + r.stderr.strip()[-200:])
        os.rename(tmp, self.araclar)

    def _hal(self, hal, yazi, **ek):
        self.usb = dict({"takili": True, "hal": hal, "yazi": yazi, "t": time.time()}, **ek)

    def yukle(self, port):
        self._arac_hazirla()
        self._hal("yukleniyor", "Program karta yükleniyor")
        for hiz in ("460800", "115200"):
            kod, yazi = self._esptool("--chip", "esp32", "--port", port, "--baud", hiz, "--before", "default_reset", "--after", "hard_reset", "write_flash", "-z",
                                      "--flash_mode", "dio", "--flash_freq", "80m", "--flash_size", "4MB", *[x for a, b in PARCALAR for x in (a, os.path.join(HAZIR, b))])
            if kod == 0 and yazi.count("Hash of data verified") == len(PARCALAR):
                time.sleep(2)
                return
        s = next((x for x in reversed(yazi.splitlines()) if "rror" in x or "ailed" in x), yazi[-150:])
        raise RuntimeError("Program yüklenemedi: " + s.strip()[:200])

    def ayarla(self, port):
        """Adres + anahtar karta yazilir (Wi-Fi ayri)."""
        with self.kilit:
            self._yaz()
        c = self.komut(port, ["ADRES\t" + self.adres() + "/api/isi-pompasi", "ANAHTAR\t" + self.d["anahtar"], ("DURUM", 60)], 60)
        if c.get("ADRES") != "OK" or c.get("ANAHTAR") != "OK":
            raise RuntimeError("Kart cevap vermiyor")
        return c.get("DURUM")

    def usb_adim(self):
        p = self.port()
        if not p:
            self.bitti = None
            self.usb = {"takili": False, "hal": "yok", "yazi": "Kart laptopa takılı değil"}
            return
        kimlik = (p, os.stat(p).st_ino, os.stat(p).st_ctime)
        if self.bitti == kimlik and not self.yukle_iste:
            return
        if not os.access(p, os.R_OK | os.W_OK):
            self._hal("izin", "Kart takılı ama Evim'in USB izni yok")
            return
        with self.hat:
            self.bitti = kimlik
            zorla, self.yukle_iste = self.yukle_iste, False
            try:
                self._hal("bakiyor", "Karta bakılıyor")
                k = self._kim(p)
                if zorla or not k or k[1] < self.surum():
                    self.yukle(p)
                    k = self._kim(p)
                    if not k:
                        raise RuntimeError("Program yüklendi ama kart cevap vermiyor")
                    yeni = True
                else:
                    yeni = False
                dr = self.ayarla(p)
                self._hal("hazir", "Program yüklü, kart hazır", kart=k[0], surum=k[1], durum=dr)
                if yeni:
                    self.bildir("Isı pompası okuyucusu", "Program karta yüklendi. Sırada ışık testi ve Wi-Fi var.")
            except Exception as e:  # noqa: BLE001
                self._hal("hata", str(e)[:250] or type(e).__name__)

    def dongu(self):
        while True:
            try:
                self.usb_adim()
            except Exception as e:  # noqa: BLE001
                print("isi pompasi usb:", type(e).__name__)
            time.sleep(4)

    def usb_is(self, satir, sn):
        """Sayfadaki dugmeler: tek komut, cevabi doner."""
        p = self.port()
        if not p or self.usb.get("hal") != "hazir":
            raise RuntimeError("Kart laptopa takılı ve hazır değil")
        if not self.hat.acquire(timeout=5):
            raise RuntimeError("Kart meşgul, birazdan dene")
        try:
            ad = satir.split("\t")[0]
            c = self.komut(p, [(satir, sn), ("DURUM", 40)])
            if c.get("DURUM"):
                self.usb["durum"] = c["DURUM"]
            if ad not in c:
                raise RuntimeError("Kart cevap vermedi")
            return c[ad]
        finally:
            self.hat.release()

    # --- baska bilgisayardan yukleme (/kart-yukle) ---------------------------------------------------------------
    @staticmethod
    def dosyalar():
        out = []
        for yer, ad in PARCALAR:
            with open(os.path.join(HAZIR, ad), "rb") as f:
                b = f.read()
            out.append({"ad": ad, "yer": int(yer, 16), "boy": len(b), "md5": hashlib.md5(b).hexdigest()})
        return out

    def kod_ver(self):
        """10 dakika gecerli, bir kez kullanilan kod; 5 yanlista olur."""
        with self.kilit:
            self.kod = [f"{secrets.randbelow(10 ** 6):06d}", time.time() + 600, 5]
            return self.kod[0]

    def kod_dene(self, k):
        with self.kilit:
            if not self.kod or time.time() > self.kod[1]:
                self.kod = None
                return False
            if hmac.compare_digest(k.encode(), self.kod[0].encode()):
                self.kod = None
                return True
            self.kod[2] -= 1
            if self.kod[2] <= 0:
                self.kod = None
            return False

    def anahtar(self):
        with self.kilit:
            self._yaz()
            return self.d["anahtar"]

    # --- karttan gelen (koyden, https) ----------------------------------------------------------------------------
    def yetki(self, k):
        return hmac.compare_digest((k or "").encode(), self.d["anahtar"].encode())

    def program(self):
        with open(os.path.join(HAZIR, "program.bin"), "rb") as f:
            return f.read()

    def gelen(self, metin, now=None):
        now, surum = now or time.time(), 0
        with self.kilit:
            kart, veri, hata = {"t": now}, self.d.setdefault("veri", {}), self.d.setdefault("hata", {})
            for s in metin[:20000].splitlines():
                p = s.split(" ")
                try:
                    if p[0] == "KIM":
                        kart["kart"], surum = p[1][:12], int(p[2])
                        kart["surum"] = surum
                    elif p[0] == "HAL":
                        kart.update(zip(("dil", "enq", "iyi", "hatali", "rssi", "acik"), map(int, p[1:7])))
                    elif p[0] == "TEST" and p[1] != "-":
                        self.d["test"] = {"t": now, "s": " ".join(p[1:])[:40]}
                    elif p[0] == "V" and re.fullmatch(r"[0-9A-F]{4}", p[1]) and re.fullmatch(r"([0-9a-f]{2}){1,64}", p[2]):
                        veri[p[1]] = [int(now), p[2]]
                        hata.pop(p[1], None)
                    elif p[0] == "H" and re.fullmatch(r"[0-9A-F]{4}", p[1]):
                        hata[p[1]] = [int(now), int(p[2])]
                except (IndexError, ValueError):
                    continue
            self.d["kart"] = kart
            self._yaz()
            out = ["EVIM", "SURE %d" % self.d.get("sure", 60)] + ["OKU %s %d" % (a, n) for a, n in self.d["oku"]]
            if self.test_iste:
                self.test_iste = False
                out.append("TEST")
        if 0 < surum < self.surum():
            b = self.program()
            out.append("PROGRAM %s %d" % (hashlib.sha256(b).hexdigest(), len(b)))
        return "\n".join(out) + "\n"

    def liste_koy(self, L, sure=None):
        T = [[str(a).upper(), int(n)] for a, n in L]
        if not T or len(T) > 60 or any(not re.fullmatch(r"[0-9A-F]{4}", a) or not 1 <= n <= 64 for a, n in T):
            raise ValueError("liste")
        with self.kilit:
            self.d["oku"] = T
            if sure:
                self.d["sure"] = max(10, min(3600, int(sure)))
            self._yaz()

    def durum(self, now=None):
        now = now or time.time()
        k, t = self.d.get("kart"), self.d.get("test")
        return {"usb": dict(self.usb), "izin": self.izin(), "surum": self.surum(), "kart": k and dict(k, once=int(now - k["t"])), "test": t and dict(t, yorum=test_yorum(t["s"]))}
