"""Zyxel modem (EX3501-T0 vb.) yonetim sayfasindan internet trafik sayaclarini okur.

Mert 2026-12-11: evin gunluk / aylik GB kullanimi ve anlik hizi. Sifre sadece veri/modem.json'da durur.
Zyxel'in yeni yazilimlari giris ve cevaplari sifreler: RSA acik anahtar (/getRSAPublickKey) ile
rastgele AES anahtari gonderilir, icerik AES-CBC. Eski yazilimlarda sifreleme yoksa duz JSON denenir.
"""
import base64
import re
import json
import os
import time

import requests
from cryptography.hazmat.primitives import padding, serialization
from cryptography.hazmat.primitives.asymmetric import padding as apad
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class ModemHata(Exception):
    pass


class ModemYok(ModemHata):
    """Modeme hic ulasilamadi (kapali / elektrik yok / kablo)."""


class Zyxel:
    def __init__(self, url, kullanici, sifre):
        self.url = (url or "http://192.168.1.1").rstrip("/")
        if not self.url.startswith("http"):
            self.url = "http://" + self.url
        self.kullanici = kullanici or "admin"
        self.sifre = sifre or ""
        self.s = None
        self.anahtar = None   # sessionkey
        self.rsa = None
        self.aes = os.urandom(32)
        self.iv = os.urandom(32)

    # --- sifreleme -------------------------------------------------------------------------------
    def _sifrele(self, veri):
        if not self.rsa:
            return veri
        pad = padding.PKCS7(128).padder()
        ham = pad.update(json.dumps(veri).encode()) + pad.finalize()
        enc = Cipher(algorithms.AES(self.aes), modes.CBC(self.iv[:16])).encryptor()
        icerik = enc.update(ham) + enc.finalize()
        key = serialization.load_pem_public_key(self.rsa.encode()).encrypt(base64.b64encode(self.aes), apad.PKCS1v15())
        return {"content": base64.b64encode(icerik).decode(), "key": base64.b64encode(key).decode(),
                "iv": base64.b64encode(self.iv).decode()}

    def _coz(self, veri):
        if not (isinstance(veri, dict) and "content" in veri):
            return veri
        iv = base64.b64decode(veri["iv"])[:16] if veri.get("iv") else self.iv[:16]   # iv gelmezse bizimki
        dec = Cipher(algorithms.AES(self.aes), modes.CBC(iv)).decryptor()
        ham = dec.update(base64.b64decode(veri["content"])) + dec.finalize()
        try:
            unpad = padding.PKCS7(128).unpadder()
            return json.loads(unpad.update(ham) + unpad.finalize())
        except ValueError as e:
            raise ValueError("şifre çözülemedi (modem başka bir anahtar kullanıyor)") from e

    # --- oturum ----------------------------------------------------------------------------------
    def giris(self):
        self.s = requests.Session()
        self.s.trust_env = False   # vekil (proxy) kullanma, modem yerel agda
        self.s.verify = False
        self.anahtar = None
        self.rsa = None
        self.aes, self.iv = os.urandom(32), os.urandom(32)   # her giriste taze anahtar
        # Mert 2026-12-15: RSA anahtari gelmeyince sifresiz giris yapiliyor, modem ise cevaplari bizim bilmedigimiz
        # anahtarla sifreliyordu ("bilgisini vermedi"). Anahtar gelene kadar 3 kez dene, gelmezse giris yapma.
        for _ in range(3):
            try:
                r = self.s.get(self.url + "/getRSAPublickKey", timeout=15)
                if r.ok:
                    self.rsa = (r.json() or {}).get("RSAPublicKey")
            except (requests.RequestException, ValueError):
                self.rsa = None
            if self.rsa:
                break
            time.sleep(2)
        if not self.rsa:
            raise ModemHata("Modemin şifreleme anahtarı alınamadı (getRSAPublickKey)")
        if not self.sifre:
            raise ModemHata("Modem şifresi girilmemiş")
        veri = {"Input_Account": self.kullanici, "Input_Passwd": base64.b64encode(self.sifre.encode()).decode(),
                "currLang": "en", "RememberPassword": 0, "SHA512_password": False}
        try:
            r = self.s.post(self.url + "/UserLogin", data=json.dumps(self._sifrele(veri)), timeout=10,
                            headers={"Content-Type": "application/json"})
        except requests.RequestException as e:
            raise ModemYok(f"Modeme ulaşılamadı ({self.url}): {e.__class__.__name__}") from e
        try:
            cevap = self._coz(r.json())
        except (ValueError, KeyError):
            cevap = {}
        if r.status_code != 200 or not isinstance(cevap, dict) or not cevap.get("sessionkey"):
            msg = cevap.get("result") or cevap.get("ReplyMsg") if isinstance(cevap, dict) else ""
            raise ModemHata(f"Modem girişi olmadı (HTTP {r.status_code}{', ' + str(msg) if msg else ''}). "
                            "Kullanıcı adı / şifre doğru mu?")
        self.anahtar = cevap["sessionkey"]

    def cikis(self):
        if self.s and self.anahtar:
            try:
                self.s.post(f"{self.url}/cgi-bin/UserLogout?sessionkey={self.anahtar}", timeout=5)
            except requests.RequestException:
                pass
        self.anahtar = None

    def dal(self, oid):
        """/cgi-bin/DAL?oid=... -> Object listesi. Oturum dusmusse bir kez yeniden girer."""
        for deneme in range(2):
            if not self.anahtar:
                self.giris()
            kod, ne = "?", ""
            try:
                r = self.s.get(f"{self.url}/cgi-bin/DAL?oid={oid}", timeout=10,
                               headers={"CSRFToken": str(self.anahtar)})
                kod = r.status_code
                ne = r.text[:120].replace("\n", " ")
                veri = self._coz(r.json()) if r.status_code == 200 else None
            except (requests.RequestException, ValueError, KeyError, TypeError) as e:
                veri = None
                ne = str(e)[:80] if "şifre" in str(e) else (ne or e.__class__.__name__)
            if isinstance(veri, dict) and veri.get("result", "ZCFG_SUCCESS") == "ZCFG_SUCCESS" and "Object" in veri:
                return veri["Object"]
            if isinstance(veri, dict):
                ne = str(veri.get("result") or veri.get("ReplyMsg") or ne)[:120]
            # Mert 2026-12-15: oturum dusunce eskisi kapatilmadan yenisi aciliyordu; modemin oturum sinirini doldurmasin
            self.cikis()
            self.s = None
            if deneme:
                raise ModemHata(f"Modem '{oid}' bilgisini vermedi (HTTP {kod}{', ' + ne if ne else ''}). "
                                "Modemin ayar sayfasına başka yerden giriş yapıldıysa çıkış yapın.")
        return None


def _sayi(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def sayac_adaylari(obj):
    """Traffic_Status icindeki her arayuz: ad + alinan / gonderilen bayt. ipIface[i] <-> ipIfaceSt[i] gibi eslesir."""
    out = []
    for o in obj or []:
        if not isinstance(o, dict):
            continue
        for k, liste in o.items():
            if not (isinstance(liste, list) and k.endswith("St")):
                continue
            adlar = o.get(k[:-2]) if isinstance(o.get(k[:-2]), list) else []
            for i, st in enumerate(liste):
                if not isinstance(st, dict):
                    continue
                rx, tx = _sayi(st.get("BytesReceived")), _sayi(st.get("BytesSent"))
                if rx is None or tx is None:
                    continue
                bilgi = adlar[i] if i < len(adlar) and isinstance(adlar[i], dict) else {}
                ad = " / ".join(str(bilgi.get(x)) for x in ("X_ZYXEL_SrvName", "Name", "X_ZYXEL_IfName", "Alias", "LowerLayers")
                                if bilgi.get(x)) or f"{k[:-2]}[{i}]"
                out.append({"tur": k[:-2], "i": i, "ad": ad, "rx": rx, "tx": tx, "durum": str(bilgi.get("Status") or ""),
                            "wan": bool(bilgi.get("X_ZYXEL_ConnectionType") or bilgi.get("X_ZYXEL_DefaultGatewayIface")
                                        or any(w in ad.lower() for w in ("wan", "ppp", "internet", "nas")))})
    return out


def wan_sec(adaylar, secili=None):
    """Internet tarafi sayaci: Mert'in sectigi, yoksa WAN/ppp adli en buyuk, yoksa en buyuk."""
    if secili:
        for a in adaylar:
            if f"{a['tur']}[{a['i']}]" == secili:
                return a
    wan = [a for a in adaylar if a["wan"] and "br" not in a["ad"].lower()]
    havuz = wan or [a for a in adaylar if "br0" not in a["ad"].lower()] or adaylar
    return max(havuz, key=lambda a: a["rx"] + a["tx"]) if havuz else None


def _yuru(o, f):
    if isinstance(o, dict):
        f(o)
        for v in o.values():
            _yuru(v, f)
    elif isinstance(o, list):
        for v in o:
            _yuru(v, f)


def cihaz_listesi(obj):
    """lanhosts -> [{mac, ad, ip, aktif, baglanti (wifi/kablo), bant, sinyal}]. Alan adlari yazilima gore degisir."""
    out = {}

    def bak(d):
        mac = str(d.get("PhysAddress") or d.get("MACAddress") or "").lower()
        if len(mac) != 17 or mac in out:
            return
        low = {k.lower(): v for k, v in d.items()}
        ad = ""
        for k in ("hostname", "x_zyxel_hostname", "devicename", "x_zyxel_devicename", "name"):
            if low.get(k) and str(low[k]).lower() not in ("unknown", "-", "*"):
                ad = str(low[k])
                break
        metin = " ".join(str(v) for k, v in low.items() if any(w in k for w in ("conn", "interface", "layer1", "type", "band", "ssid")))
        ml = metin.lower()
        wifi = any(w in ml for w in ("wi-fi", "wifi", "wlan", "802.11", "ssid", "wireless"))
        bant = ""
        for k, v in low.items():   # sadece "2.4GHz" / "5GHz" gibi degerler (bant genisligi / hiz degil)
            if "band" in k and v and re.search(r"(2[.,]4|\b5)\s*g", str(v).lower()):
                bant = "2.4 GHz" if re.search(r"2[.,]4", str(v)) else "5 GHz"
                break
        if not bant and wifi:
            if "5g" in ml or "5 g" in ml or "5ghz" in ml:
                bant = "5 GHz"
            elif "2.4" in ml or "2,4" in ml:
                bant = "2.4 GHz"
        sinyal = cubuk = None   # RSSI (dBm, eksi) ya da Zyxel cubuk sayisi (0-5)
        for k, v in low.items():
            if ("rssi" in k or "signal" in k) and v not in (None, ""):
                try:
                    n = int(float(v))
                except (TypeError, ValueError):
                    continue
                if n < 0:
                    sinyal = n
                elif 0 <= n <= 5 and cubuk is None:
                    cubuk = n
        aktif = low.get("active")
        out[mac] = {"mac": mac, "ad": ad, "ip": str(low.get("ipaddress") or ""),
                    "aktif": aktif in (True, 1, "1", "true", "True") if aktif is not None else True,
                    "baglanti": "wifi" if wifi or bant or sinyal is not None or cubuk is not None else ("kablo" if "ether" in ml or "lan" in ml else ""),
                    "bant": bant, "sinyal": sinyal, "cubuk": cubuk}
    _yuru(obj, bak)
    return list(out.values())


class Trafik:
    """Sayaclari dakikada bir okur, gunluk GB toplar (veri/modem_trafik.json), anlik hizi hesaplar."""

    def __init__(self, ayar_yolu, veri_yolu, yukle, kaydet):
        self.ayar_yolu, self.veri_yolu, self.yukle, self.kaydet = ayar_yolu, veri_yolu, yukle, kaydet
        self.modem = None
        self.hata = ""
        self.son = None          # {"t", "rx", "tx"}
        self.hiz = None          # (t, down_mbps, up_mbps)
        self.hizlar = []         # son 1 saat [t, down, up]
        self.adaylar = []
        self.veri = yukle(veri_yolu) or {}
        self.veri.setdefault("gunler", {})
        self.veri.setdefault("kesintiler", [])   # [{bas, bit, tur}] tur: modem / hat / internet / yeniden
        self.erisim = None       # modeme ulasildi mi (son okuma)
        self.hat = None          # internet hatti (WAN) Up mi
        self.cihazlar = []
        self.cihaz_t = 0

    def ayar(self):
        return self.yukle(self.ayar_yolu) or {}

    def ayar_kaydet(self, url, kullanici, sifre, sayac=None):
        a = self.ayar()
        a.update(url=url or a.get("url") or "http://192.168.1.1", kullanici=kullanici or a.get("kullanici") or "admin")
        if sifre:
            a["sifre"] = sifre
        if sayac is not None:
            a["sayac"] = sayac
        self.kaydet(self.ayar_yolu, a)
        if self.modem:
            self.modem.cikis()
        self.modem = None
        self.son = None

    def _modem(self):
        a = self.ayar()
        if not a.get("sifre"):
            return None
        if self.modem is None:
            self.modem = Zyxel(a.get("url"), a.get("kullanici"), a.get("sifre"))
        return self.modem

    def ham(self, oid="Traffic_Status"):
        m = self._modem()
        if not m:
            raise ModemHata("Modem şifresi girilmemiş")
        return m.dal(oid if oid and oid != "1" else "Traffic_Status")

    def oku(self):
        m = self._modem()
        if not m:
            self.hata = "ayar yok"
            return
        try:
            obj = m.dal("Traffic_Status")
            self.erisim = True
            self.adaylar = sayac_adaylari(obj)
            w = wan_sec(self.adaylar, self.ayar().get("sayac"))
            if not w:
                raise ModemHata("Modemde trafik sayacı bulunamadı")
            self.hata = ""
            self.hat = None if not w.get("durum") else w["durum"].lower() in ("up", "connected")
            self._ekle(time.time(), w["rx"], w["tx"])
            if time.time() - self.cihaz_t > 110:
                self.cihaz_t = time.time()
                try:
                    self.cihazlar = cihaz_listesi(m.dal("lanhosts"))
                except ModemHata:
                    pass
        except ModemYok as e:
            self.erisim = False
            self.hata = str(e)
        except ModemHata as e:
            self.hata = str(e)
        except Exception as e:  # noqa: BLE001
            self.hata = f"{e.__class__.__name__}: {e}"

    @staticmethod
    def _fark(yeni, eski):
        if yeni >= eski:
            return yeni - eski
        if eski < 2 ** 32 and eski > 2 ** 31:   # 32 bit sayac basa sardi
            return yeni + 2 ** 32 - eski
        return -yeni - 1   # modem yeniden basladi: sayac sifirdan (isaret: negatif)

    def _ekle(self, t, rx, tx):
        if self.son:
            dt = t - self.son["t"]
            drx, dtx = self._fark(rx, self.son["rx"]), self._fark(tx, self.son["tx"])
            if drx < 0 or dtx < 0:   # sayac sifirlandi = modem yeniden basladi
                drx, dtx = (rx if drx < 0 else drx), (tx if dtx < 0 else dtx)
                self.olay("yeniden", t)
            if 0 < dt < 900:
                gun = time.strftime("%Y-%m-%d", time.localtime(t))
                g = self.veri["gunler"].setdefault(gun, [0, 0])
                g[0] += drx
                g[1] += dtx
                down, up = drx * 8 / dt / 1e6, dtx * 8 / dt / 1e6
                self.hiz = (t, round(down, 2), round(up, 2))
                # gunun en yuksek hizi (Mert 2026-12-15: modemden gorulen en yuksek hiz, sadece Internet penceresinde)
                z = self.veri.setdefault("zirve", {}).setdefault(gun, [0, 0, 0, 0])
                if down > z[0]:
                    z[0], z[2] = round(down, 1), int(t)
                if up > z[1]:
                    z[1], z[3] = round(up, 1), int(t)
                for k in sorted(self.veri["zirve"])[:-60]:
                    del self.veri["zirve"][k]
                self.hizlar.append([int(t), round(down, 2), round(up, 2)])
                self.hizlar = [x for x in self.hizlar if x[0] > t - 3600]
                for k in sorted(self.veri["gunler"])[:-400]:
                    del self.veri["gunler"][k]
                self.kaydet(self.veri_yolu, self.veri)
        self.son = {"t": t, "rx": rx, "tx": tx}

    def olay(self, tur, t=None):
        """Tek seferlik olay (modem yeniden basladi)."""
        t = int(t or time.time())
        for x in self.veri["kesintiler"]:   # modem geri geldiyse acik kalan kesinti burada biter
            if x.get("bit") is None:
                x["bit"] = max(x["bas"], min(t, x.get("son") or t))
        self.veri["kesintiler"].append({"bas": t, "bit": t, "tur": tur})
        self._kes_kaydet()

    def kesinti(self, tur):
        """Dakikada bir: tur None = her sey yolunda, yoksa 'modem' / 'hat' / 'internet'. Acik kesinti uzar ya da kapanir."""
        k = self.veri["kesintiler"]
        now = int(time.time())
        # Acik kesinti listenin sonunda olmayabilir (arkasina "yeniden basladi" olayi eklenince eskisi acik kalip
        # "Su an: modem kapali" diye saatlerce uzuyordu, Mert 2026-12-12). Sonda olmayan acik kesinti son goruldugu anda kapanir.
        for x in k[:-1]:
            if x.get("bit") is None:
                x["bit"] = x.get("son") or x["bas"]
        acik = k[-1] if k and k[-1].get("bit") is None else None
        if acik and (tur is None or acik["tur"] != tur):
            acik["bit"] = now
            acik["son"] = now
        if tur and not (acik and acik["tur"] == tur):
            k.append({"bas": now, "bit": None, "tur": tur, "son": now})
        elif acik and tur == acik["tur"]:
            if now - acik.get("son", now) > 600:   # Evim kapaliyken kalmis kesinti: son goruldugu anda kapat
                acik["bit"] = acik.get("son")
                k.append({"bas": now, "bit": None, "tur": tur, "son": now})
            else:
                acik["son"] = now
        self._kes_kaydet()

    def _kes_kaydet(self):
        sinir = time.time() - 90 * 86400
        self.veri["kesintiler"] = [x for x in self.veri["kesintiler"] if (x.get("bit") or time.time()) > sinir][-300:]
        self.kaydet(self.veri_yolu, self.veri)

    def durum(self):
        a = self.ayar()
        k = self.veri.get("kesintiler", [])
        for x in k[:-1]:   # sonda olmayan acik kesinti: dongu beklemeden hemen kapat
            if x.get("bit") is None:
                x["bit"] = x.get("son") or x["bas"]
        bugun = time.strftime("%Y-%m-%d")
        ay = bugun[:7]
        gunler = self.veri.get("gunler", {})
        ay_top = [sum(v[0] for k, v in gunler.items() if k.startswith(ay)),
                  sum(v[1] for k, v in gunler.items() if k.startswith(ay))]
        son30 = [[k, v[0], v[1]] for k, v in sorted(gunler.items())[-30:]]
        return {"ayarli": bool(a.get("sifre")), "url": a.get("url") or "http://192.168.1.1",
                "kullanici": a.get("kullanici") or "admin", "hata": self.hata,
                "bugun": gunler.get(bugun, [0, 0]), "ay": ay_top, "gunler": son30,
                "hiz": self.hiz, "hizlar": self.hizlar[-60:],
                "zirve": [[k] + v for k, v in sorted(self.veri.get("zirve", {}).items())[-7:]],
                "sayac": a.get("sayac") or "", "erisim": self.erisim, "hat": self.hat,
                "kesintiler": [{"bas": x["bas"], "bit": x.get("bit"), "tur": x["tur"]}
                               for x in self.veri.get("kesintiler", [])[-40:]],
                "adaylar": [{"id": f"{x['tur']}[{x['i']}]", "ad": x["ad"], "gb": round((x["rx"] + x["tx"]) / 1e9, 2),
                             "wan": x["wan"]} for x in self.adaylar]}
