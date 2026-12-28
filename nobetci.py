"""Laptop nobetcisi (Mert 2026-12-28: "virus, disari veri cekilmesi"). Sadece bakar: hicbir programi durdurmaz, dosya silmez.

Dakikada bir: internete kurulu baglantilardan giden veri, adres basina (ss). 10 dakikada bir: aga acik yeni kapi, kendiliginden
baslayan yeni kayit, gecici klasorden calisan / madenci adli program, Evim dosyalarinda disaridan degisiklik.
Ilk bakista gorulenler "bilinen" sayilir; sonra cikan yeni sey iki bakista ust uste gorulurse bir kez haber verilir.
Antivirus degildir; baska kullanicinin programlarinin sadece adi gorulur, UDP ile giden veri adres basina sayilamaz.
"""
import hashlib
import ipaddress
import json
import os
import re
import subprocess
import threading
import time

GUN_SAKLA = 9
COK_VERI = 5 * 1024 ** 3        # tek adrese bir gunde bu kadar giderse haber ver
GECICI = ("/tmp/", "/var/tmp/", "/dev/shm/")
MADENCI = re.compile(r"xmrig|minerd|cpuminer|kinsing|kdevtmpfsi|cryptonight|ccminer", re.I)
YERLER = ("/etc/systemd/system", "/etc/cron.d", "/etc/cron.hourly", "/etc/cron.daily", "/etc/crontab", "/etc/rc.local",
          "/etc/ld.so.preload", "/etc/sudoers.d", "~/.config/autostart", "~/.config/systemd/user", "~/.ssh/authorized_keys",
          "~/.bashrc", "~/.profile")
SNAP = re.compile(r"/snap[-.][^/]*$")     # her snap guncellemesinde adi degisen Ubuntu kayitlari
SURUM = 2                       # kayit bicimi degisince ilk liste yeniden alinir
BASLIK = {"kapi": "Laptopta ağa açık yeni bir kapı", "acilis": "Laptopta kendiliğinden başlayan kayıt değişti",
          "program": "Laptopta şüpheli program çalışıyor", "kod": "Evim'in dosyaları dışarıdan değişti",
          "veri": "Laptoptan dışarı çok veri gitti"}


def _calistir(*k):
    return subprocess.run(k, capture_output=True, text=True, timeout=30).stdout


def _adres(s):
    """'[::ffff:1.2.3.4%eth0]:443' -> (ip nesnesi, kapi)"""
    a, _, p = s.rpartition(":")
    a = a.strip("[]").split("%")[0]
    ip = ipaddress.ip_address("0.0.0.0" if a == "*" else a)
    return getattr(ip, "ipv4_mapped", None) or ip, p


def baglantilar(metin):
    """ss -Htni ciktisi -> {(yerel, uzak): (uzak ip, giden bayt)}; sadece internetteki adresler."""
    out, son = {}, None
    for satir in metin.splitlines():
        if satir[:1].strip():
            p, son = satir.split(), None
            try:
                ip, _ = _adres(p[4])
                son = (p[3], p[4], str(ip)) if ip.is_global else None
            except (IndexError, ValueError):
                pass
        if son:
            m = re.search(r"\bbytes_sent:(\d+)", satir) or re.search(r"\bbytes_acked:(\d+)", satir)
            if m:
                out[son[:2]] = (son[2], int(m[1]))
    return out


def kapilar(metin):
    """ss -Htlnp ciktisi -> aga acik TCP kapilari. Tailscale'in kendi adresindeki rastgele kapilar sayilmaz."""
    out = set()
    for satir in metin.splitlines():
        p = satir.split()
        try:
            ip, kapi = _adres(p[3])
        except (IndexError, ValueError):
            continue
        if ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10") or ip in ipaddress.ip_network("fd7a:115c:a1e0::/48"):
            continue
        ad = re.search(r'\(\("([^"]+)"', satir)
        out.add(f"TCP {kapi}" + (f" ({ad[1]})" if ad else ""))
    return sorted(out)


def acilis():
    """Kendiliginden baslayan / giris yetkisi veren kayitlar: yol + icerik ozeti. Icerik disari verilmez."""
    out = set()
    for yer in YERLER:
        yer = os.path.expanduser(yer)
        dosyalar = [yer]
        if os.path.isdir(yer):
            dosyalar = [os.path.join(dp, f) for dp, _, fs in os.walk(yer) for f in fs]
        for f in dosyalar:
            if SNAP.search(f):
                continue
            if os.path.islink(f):      # Ubuntu guncellemesi hedefin icini degistirir: kisayolun nereye gittigi yeter
                out.add(f"{f} [->{os.readlink(f)}]")
                continue
            try:
                with open(f, "rb") as h:
                    oz = hashlib.sha256(h.read(1 << 20)).hexdigest()[:10]
            except FileNotFoundError:
                continue
            except OSError:
                oz = "okunamadi"
            out.add(f"{f} [{oz}]")
    try:
        with open("/etc/passwd", encoding="utf-8") as h:
            for s in h:
                p = s.strip().split(":")
                if len(p) > 6 and (p[2] == "0" or not p[6].endswith(("nologin", "false", "sync"))):
                    out.add(f"kullanici {p[0]} ({p[2]}) {p[6]}")
    except OSError:
        pass
    return sorted(out)


def programlar():
    """Gecici klasorden calisan ya da madenci adli programlar. Komutun parametreleri yazilmaz (sifre icerebilir)."""
    out = set()
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            with open(f"/proc/{p}/cmdline", "rb") as h:
                yol = h.read(4096).split(b"\0")[0].decode("utf-8", "replace")
            try:
                yol = os.readlink(f"/proc/{p}/exe")
            except OSError:
                pass
        except OSError:
            continue
        if (yol.startswith(GECICI) and not yol.startswith("/tmp/.mount_")) or MADENCI.search(os.path.basename(yol)):
            out.add(yol[:200])
    return sorted(out)


class Nobetci:
    def __init__(self, dizin, kod, haber, simdi):
        """haber(baslik, metin): telefona bildirim; simdi(): Turkiye saati."""
        self.yol, self.kod, self.haber, self.simdi = os.path.join(dizin, "nobetci.json"), kod, haber, simdi
        self.kilit = threading.Lock()
        self.onceki, self.aday, self.hata = None, {}, {}
        try:
            with open(self.yol, encoding="utf-8") as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}
        for k, v in (("bilinen", {}), ("gunler", {}), ("olaylar", [])):
            self.d.setdefault(k, v)
        if self.d.get("surum") != SURUM:
            self.d["bilinen"].pop("acilis", None)
            self.d["surum"] = SURUM

    def _gun(self):
        g = self.simdi().strftime("%Y-%m-%d")
        if g not in self.d["gunler"]:
            self.d["gunler"][g] = {"adres": {}, "yanlis_pin": 0}
            for x in sorted(self.d["gunler"])[:-GUN_SAKLA]:
                del self.d["gunler"][x]
        return self.d["gunler"][g]

    def _yaz(self):
        os.makedirs(os.path.dirname(self.yol), exist_ok=True)
        with open(self.yol + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(self.yol + ".tmp", self.yol)

    def _olay(self, tur, metin):
        self.d["olaylar"] = (self.d["olaylar"] + [{"t": self.simdi().strftime("%Y-%m-%d %H:%M"), "tur": tur, "ne": metin}])[-80:]
        self.haber(BASLIK[tur], metin[:160])

    def yanlis_pin(self):
        with self.kilit:
            self._gun()["yanlis_pin"] += 1

    def veri(self, metin=None):
        su = baglantilar(_calistir("ss", "-Htni") if metin is None else metin)
        with self.kilit:
            g, once = self._gun(), self.onceki
            self.onceki = su
            if once is None:        # Evim yeni acildi: baglantilarin eski toplamini bugune yazma
                return
            for k, (ip, n) in su.items():
                e = once.get(k, (ip, 0))[1]
                fark = n - e if n >= e else n
                if fark:
                    v = g["adres"].get(ip, 0)
                    g["adres"][ip] = v + fark
                    if v <= COK_VERI < v + fark:
                        self._olay("veri", f"Bugün {ip} adresine {(v + fark) / 1024 ** 3:.1f} GB. Dışarıdan kamera izlediysen ya da dosya indirdiysen normal.")
            if len(g["adres"]) > 400:
                g["adres"] = dict(sorted(g["adres"].items(), key=lambda x: -x[1])[:200])

    def _kod(self):
        r = subprocess.run(["git", "-C", self.kod, "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise OSError(r.stderr.strip()[:120])
        return sorted(s[3:] for s in r.stdout.splitlines())

    def bak(self):
        for tur, fn in (("kapi", lambda: kapilar(_calistir("ss", "-Htlnp"))), ("acilis", acilis), ("program", programlar), ("kod", self._kod)):
            try:
                su = fn()
                self.hata.pop(tur, None)
            except Exception as e:  # noqa: BLE001
                self.hata[tur] = str(e)[:120]
                continue
            with self.kilit:
                eski = self.d["bilinen"].get(tur)
                if eski is None:            # ilk bakis: suphelisi varsa yine soyle
                    self.d["bilinen"][tur] = su if tur in ("kapi", "acilis") else []
                    eski = self.d["bilinen"][tur]
                yeni = [x for x in su if x not in eski]
                kesin = [x for x in yeni if x in self.aday.get(tur, ())]
                self.aday[tur] = yeni
                # kaybolan unutulur: geri gelirse yeniden haber verilir. Kapida unutulmaz (program kapanip acilabilir)
                self.d["bilinen"][tur] = (eski if tur == "kapi" else [x for x in eski if x in su]) + kesin
                if kesin:
                    self._olay(tur, ", ".join(re.sub(r" \[.*\]$", "", x) for x in kesin))
        with self.kilit:
            self.d["son"] = self.simdi().strftime("%Y-%m-%d %H:%M")
            self._yaz()

    def ozet(self):
        with self.kilit:
            gun = {g: {"toplam_mb": round(sum(v["adres"].values()) / 1e6, 1), "yanlis_pin": v["yanlis_pin"],
                       "adresler_mb": {a: round(n / 1e6, 1) for a, n in sorted(v["adres"].items(), key=lambda x: -x[1])[:15]}}
                   for g, v in self.d["gunler"].items()}
            return {"son_bakis": self.d.get("son"), "hata": dict(self.hata), "olaylar": list(self.d["olaylar"]),
                    "bilinen": dict(self.d["bilinen"]), "gunler": gun}

    def dongu(self, acik):
        time.sleep(90)
        n = 0
        while True:
            if acik():
                try:
                    self.veri()
                    self.hata.pop("veri", None)
                except Exception as e:  # noqa: BLE001
                    self.hata["veri"] = str(e)[:120]
                if n % 10 == 0:
                    try:
                        self.bak()
                    except Exception as e:  # noqa: BLE001
                        self.hata["bak"] = str(e)[:120]
                n += 1
            else:
                self.onceki = None
            time.sleep(60)
