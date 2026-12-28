"""Koydeki eski Android telefon: Xiaomi kameralarin koprusu (Mert 2026-12-28: "Tailscale kendi kendine cikis yapiyor,
bu telefona uzaktan baglanip acabilecegimiz bir sey yapalim").

Telefon dakikada bir normal internetten (Tailscale'siz) nabiz yollar, cevapta tek sabit emir alabilir: "duzelt".
Telefon emri kendi betigindeki islerle eslestirir (Tailscale'i kapat ac, go2rtc'yi yeniden baslat); buradan komut metni gitmez.
Anahtar ilk kurulumda uretilir, sadece veri/koy_telefon.json'da durur (repo herkese acik)."""
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time

PORT = 1984
SESSIZ = 600            # bu kadar nabiz gelmezse telefon susmus sayilir
KOPUK_ONAR = 300        # nabiz var ama Tailscale'den ulasilamiyor: bu kadar bekle, sonra onar
KOPUK_HABER = 1200      # onarma ise yaramadiysa haber ver
ONAR_ARA = 1800
EMIR_OMUR = 900         # telefon kapaliyken basilan dugme saatler sonra calismasin
_TS = ipaddress.ip_network("100.64.0.0/10")


def g2r_sifre(anahtar):
    """go2rtc sifresi anahtardan turer: telefon da ayni hesabi yapar, sifre hicbir yere yazilmaz."""
    return hashlib.sha256(("go2rtc:" + anahtar).encode()).hexdigest()[:32]


def ts_ip(s):
    try:
        return s if ipaddress.ip_address(s) in _TS else ""
    except ValueError:
        return ""


def _ulas(ip):
    try:
        with socket.create_connection((ip, PORT), timeout=6):
            return True
    except OSError:
        return False


class KoyTelefon:
    def __init__(self, dizin, bildir, ayar, simdi=time.time, ulas=_ulas):
        self.yol, self.g2r_yol = os.path.join(dizin, "koy_telefon.json"), os.path.join(dizin, "go2rtc.json")
        self.bildir, self.ayar, self.simdi, self.ulas = bildir, ayar, simdi, ulas
        self.kilit, self.basladi = threading.Lock(), simdi()
        try:
            with open(self.yol, encoding="utf-8") as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}

    @staticmethod
    def _yaz(yol, veri):
        tmp = f"{yol}.{threading.get_ident()}.tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(veri, f)
        os.replace(tmp, yol)

    def _kaydet(self):
        self._yaz(self.yol, self.d)

    def anahtar(self):
        """Kurulum komutundaki anahtar; ayni telefon tekrar kurulabilsin diye degismez."""
        with self.kilit:
            if not self.d.get("anahtar"):
                self.d["anahtar"] = secrets.token_hex(24)
                os.makedirs(os.path.dirname(self.yol), exist_ok=True)
                self._kaydet()
            return self.d["anahtar"]

    def yetki(self, k):
        return bool(self.d.get("anahtar")) and hmac.compare_digest(str(k).encode(), self.d["anahtar"].encode())

    def giris(self, adres):
        """go2rtc istegi icin (ad, sifre): sadece bu telefonun adresine gider."""
        if self.d.get("anahtar") and self.d.get("ip") and adres == f"http://{self.d['ip']}:{PORT}":
            return "evim", g2r_sifre(self.d["anahtar"])
        return None

    def nabiz(self, b):
        """Telefondan gelen durum. Donen metin: "yok" ya da "duzelt <no>"."""
        t, haber = self.simdi(), None
        with self.kilit:
            d = self.d
            ip = ts_ip(str(b.get("ip") or ""))
            pil = str(b.get("pil") or "")
            d.update(t=t, ts=bool(ip), g2r=str(b.get("g2r")) == "1", pil=int(pil) if re.fullmatch(r"\d{1,3}", pil) else None)
            if ip and ip != d.get("ip"):
                d["ip"] = ip
                self._yaz(self.g2r_yol, {"adres": f"http://{ip}:{PORT}"})
            e = d.get("emir")
            if e and (str(b.get("son")) == str(e["no"]) or t - e["t"] > EMIR_OMUR):
                if str(b.get("son")) == str(e["no"]):
                    d["onarildi"] = t
                d["emir"] = e = None
            if d.pop("sessiz_haber", None):
                haber = ("Köy telefonu geri geldi", "Yeniden haberleşiyor.")
            self._kaydet()
        if haber and self.ayar("koy_telefon_sessiz"):
            self.bildir(*haber)
        return f"duzelt {e['no']}" if e else "yok"

    def duzelt(self):
        with self.kilit:
            t = self.simdi()
            self.d["emir"] = {"no": int(t), "t": t}
            self.d["onar_t"] = t
            self._kaydet()

    def bak(self):
        """Dakikada bir: sustu mu, Tailscale'den ulasiliyor mu."""
        d, t = self.d, self.simdi()
        if not d.get("t"):
            return
        # Evim kapaliyken gecen sure telefonun susmasi sayilmaz
        if t - max(d["t"], self.basladi) > SESSIZ:
            with self.kilit:
                yeni = not d.get("sessiz_haber")
                d.update(sessiz_haber=True, kopuk_t=None)
                if yeni:
                    self._kaydet()
            if yeni and self.ayar("koy_telefon_sessiz"):
                self.bildir("Köy telefonundan ses yok", "10 dakikadır haber gelmiyor. Köyde elektrik ya da internet kesik olabilir, telefon da kapanmış olabilir.")
            return
        if t - d["t"] > 180 or not d.get("ip"):
            return
        # go2rtc kapaliyken de port kapali olur: telefon onu kendi yeniden baslatir, Tailscale kopmasi sayilmasin
        ok = self.ulas(d["ip"]) if d.get("ts") and d.get("g2r") else bool(d.get("ts"))
        haber = onar = False
        with self.kilit:
            if ok:
                d.update(kopuk_t=None, kopuk_haber=False)
                return
            d["kopuk_t"] = d.get("kopuk_t") or t
            sure = t - d["kopuk_t"]
            onar = sure >= KOPUK_ONAR and t - (d.get("onar_t") or 0) >= ONAR_ARA
            if sure >= KOPUK_HABER and not d.get("kopuk_haber"):
                d["kopuk_haber"] = haber = True
                self._kaydet()
        if onar and self.ayar("koy_telefon_onar"):
            self.duzelt()
        if haber and self.ayar("koy_telefon_sessiz"):
            self.bildir("Köy telefonunda Tailscale bağlı değil", "Telefon çalışıyor ama Tailscale 20 dakikadır açılmıyor. Girişi düşmüş olabilir.")

    def durum(self):
        """Ekran ve ozet icin: anahtar ve adres yok."""
        d, t = self.d, self.simdi()
        if not d.get("t"):
            return {"kurulu": False}
        return {"kurulu": True, "t": int(d["t"]), "sessiz": t - d["t"] > 180, "tailscale": bool(d.get("ts")) and not d.get("kopuk_t"),
                "kamera": bool(d.get("g2r")), "pil": d.get("pil"), "bekleyen": bool(d.get("emir")) and t - d["emir"]["t"] <= EMIR_OMUR,
                "onarildi": int(d["onarildi"]) if d.get("onarildi") else None}

    def dongu(self):
        while True:
            time.sleep(60)
            try:
                self.bak()
            except Exception as e:  # noqa: BLE001
                print("koy telefonu:", e)
