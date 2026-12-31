"""Arabam (Mert 2026-12-31): arabadaki Samsung SmartTag'in konumu.

Samsung'un resmi yolu yok; giris ve konum adresleri https://github.com/PixelShober/HA-SmartThings-Find (MIT, (c) 2024 Benedikt Frey)
projesinden uyarlandi. Sifre Evim'e girilmez: kisi Samsung'un kendi sayfasinda girer, cikan ms-app:// adresini yapistirir.
Anahtarlar SADECE sunucuda veri/smarttag.json icinde durur; hata yazilarina ve disari verilen duruma konmaz.
"""
import base64
import hashlib
import json
import math
import os
import re
import secrets
import threading
import time
import urllib.parse
import uuid

import requests
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.asymmetric import padding as asym
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.serialization import load_der_public_key

GIRIS = "https://account.samsung.com/accounts/ANDROIDSDK/getEntryPoint"
KIM_GIRIS, KIM_ST = "yfrtglt53o", "6iado3s6jc"
SURUM = "1.8.21.28"
PIL = {"FULL": 100, "MEDIUM": 50, "LOW": 15, "VERY_LOW": 5}
ICERI, DISARI = 300, 600          # metre: bir yere vardi / oradan ayrildi (arasi: durum degismez)
FAV_ICERI = 200                    # favori yerler birbirine yakin olabilir
KIPIRTI = 150                      # park yerinden bu kadar + iki konumun hata payi kadar uzaklasinca "hareket etti"
TAZE = 45 * 60                    # bundan eski konum icin bildirim gitmez, sadece listeye yazilir
YERLER = {"ev": "Evde", "koy": "Köyde"}


class GirisGerek(Exception):
    """Samsung anahtari gecersiz: yeniden giris gerekir."""


class Hata(Exception):
    """Kisiye gosterilebilir hata."""


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _dogrula():
    v = _b64(os.urandom(32))
    return v, _b64(hashlib.sha256(v.encode()).digest())


def _coz(deger, anahtar):
    """Giris adresindeki sifreli alanlar (AES-ECB, anahtar = bizim urettigimiz state)."""
    try:
        d = Cipher(algorithms.AES(anahtar.encode()[:16].ljust(16, b"\0")), modes.ECB()).decryptor()
        ham = d.update(bytes.fromhex(deger)) + d.finalize()
        u = padding.PKCS7(128).unpadder()
        return (u.update(ham) + u.finalize()).decode()
    except Exception:  # noqa: BLE001
        return None


def _paketle(metin, n, acik_anahtar):
    tuz, iv = os.urandom(16), os.urandom(16)
    k = hashlib.pbkdf2_hmac("sha256", base64.b64encode(hashlib.sha256(str(n).encode()).digest()), tuz, n, dklen=16)
    p = padding.PKCS7(128).padder()
    e = Cipher(algorithms.AES(k), modes.CBC(iv)).encryptor()
    veri = e.update(p.update(metin.encode()) + p.finalize()) + e.finalize()
    # karsi taraf anahtari svcEncKY icinden alir, tuzu bilmesi gerekmez
    d = {"chkDoNum": str(n), "svcEncParam": base64.b64encode(veri).decode(),
         "svcEncKY": base64.b64encode(acik_anahtar.encrypt(base64.b64encode(k), asym.PKCS1v15())).decode(), "svcEncIV": iv.hex()}
    return urllib.parse.quote(base64.b64encode(json.dumps(d).encode()).decode())


def adres_bul(metin):
    """Yapistirilan yazidan ms-app://... adresini cikarir (konsoldaki butun satir da yapistirilabilir)."""
    m = re.search(r"ms-app://[^\s'\"<>\u2018\u2019\u201c\u201d]+", str(metin or ""))
    return m.group(0).rstrip(".,;)") if m else None


def _samsung_adresi(u):
    """Anahtar yalniz Samsung'un sunucularina yollanir (yapistirilan adres baska yeri gostermesin)."""
    p = urllib.parse.urlparse(u if u.startswith("http") else "https://" + u)
    h = (p.hostname or "").lower()
    if p.scheme != "https" or not (h.endswith(".samsung.com") or h.endswith(".samsungosp.com")) or p.username or p.port not in (None, 443):
        raise Hata("Bu adres Samsung'un giriş adresine benzemiyor")
    return "https://" + h


def uzaklik(a, b, c, d):
    r = math.radians
    x = math.sin(r(c - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c)) * math.sin(r(d - b) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(x))


class SmartTag:
    def __init__(self, yol, bildir=None, istek=None):
        self.yol, self.bildir, self.s = yol, bildir or (lambda *a: None), istek or requests.Session()
        self.kilit, self.bekleyen, self.mesgul = threading.RLock(), None, threading.Lock()
        self.yol_ekle = None              # araba_yol.ArabaYol.ekle: guzergah
        self.izin = None                  # samsung_bul.Bul.izin_al: hesabin kalici izni burada degil orada saklanir
        try:
            with open(yol, encoding="utf-8") as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}

    def _yaz(self):
        tmp = self.yol + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(tmp, self.yol)

    # --- giris --------------------------------------------------------------------------------------------
    def giris_adresi(self, dil="en", ad="Google Pixel 8 Pro", ulke="tr", bekle=True):
        try:
            r = self.s.get(GIRIS, timeout=20)
            j = r.json()
            n, acik = int(j["chkDoNum"]), load_der_public_key(base64.b64decode(j["pkiPublicKey"]))
            taban = j["signInURI"]
        except Exception as e:  # noqa: BLE001
            raise Hata("Samsung'un giriş sayfasına ulaşılamadı") from e
        dogru, meydan = _dogrula()
        state = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789") for _ in range(20))
        cihaz = self.d.get("cihaz") or secrets.token_hex(16)
        p = {"clientId": KIM_GIRIS, "code_challenge": meydan, "code_challenge_method": "S256", "competitorDeviceYNFlag": "Y", "countryCode": ulke,
             "deviceInfo": "Google|com.android.chrome", "deviceModelID": "Pixel 8 Pro", "deviceName": ad, "deviceOSVersion": "35",
             "devicePhysicalAddressText": "ANID:" + cihaz, "deviceType": "APP", "deviceUniqueID": cihaz,
             "redirect_uri": "ms-app://s-1-15-2-4027708247-2189610-1983755848-2937435718-1578786913-2158692839-1974417358",
             "replaceableClientConnectYN": "N", "replaceableClientId": "", "replaceableDevicePhysicalAddressText": "",
             "responseEncryptionType": "1", "responseEncryptionYNFlag": "Y", "scope": "", "state": state, "svcIptLgnID": "", "iosYNFlag": "Y"}
        with self.kilit:
            if bekle:
                self.bekleyen = {"state": state, "dogru": dogru, "cihaz": cihaz, "t": time.time()}
        return f"{taban}?locale={dil}&svcParam={_paketle(json.dumps(p), n, acik)}&mode=C"

    def giris_tani(self):
        """Giris sayfasi neden hemen "result=false" donuyor (Mert 2027-01-01)? Birkac bicimi giris yapmadan acar; yalniz adres yollari ve sonuc doner."""
        out, masa = [], "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
        tel = "Mozilla/5.0 (Linux; Android 15; Pixel 8 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36"
        for adi, ua, kw in (("eski", masa, {"dil": "tr", "ad": "Evim"}), ("yeni", masa, {}), ("yeni-us", masa, {"dil": "en-US", "ulke": "us"}), ("telefon", tel, {})):
            x = {"bicim": adi, "yol": []}
            try:
                s, u = requests.Session(), self.giris_adresi(bekle=False, **kw)
                for _ in range(8):
                    r = s.get(u, headers={"User-Agent": ua, "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8", "Accept": "text/html"}, timeout=20, allow_redirects=False)
                    p = urllib.parse.urlparse(u)
                    x["yol"].append([r.status_code, p.netloc + p.path])
                    y = r.headers.get("location")
                    if not y:
                        x["red"], x["ms"], x["boy"] = "result=false" in r.text, "ms-app:" in r.text, len(r.text)
                        x["baslik"] = (re.findall(r"<title[^>]*>([^<]{0,80})", r.text) or [""])[0].strip()
                        x["parola"] = "password" in r.text.lower()
                        break
                    u = urllib.parse.urljoin(u, y)
                    if not u.startswith("https://"):
                        x["red"], x["ms"] = "result=false" in u, u.startswith("ms-app:")
                        break
            except (Hata, requests.RequestException) as e:
                x["hata"] = type(e).__name__
            out.append(x)
        return out

    def giris_bitir(self, metin):
        b = self.bekleyen
        if not b or time.time() - b["t"] > 3600:
            raise Hata("Önce giriş sayfasını aç")
        u = adres_bul(metin)
        if not u:
            raise Hata("Yapıştırdığın yazıda ms-app:// ile başlayan adres yok")
        p = urllib.parse.urlparse(u)
        q = {**urllib.parse.parse_qs(p.query), **urllib.parse.parse_qs(p.fragment)}
        al = lambda k: q.get(k, [""])[0]  # noqa: E731
        sunucu, kod, kim = al("auth_server_url"), al("code"), al("retValue")
        if al("state"):
            k = _coz(al("state"), b["state"])
            if not k:
                raise Hata("Bu adres eski bir girişten. Giriş sayfasını yeniden aç")
            sunucu, kod, kim = _coz(sunucu, k) or sunucu, _coz(kod, k) or kod, _coz(kim, k) or kim
        if al("result") == "false":
            raise Hata("Samsung bu girişi kabul etmedi. Giriş sayfasını yeniden hazırla, bağlantıyı bir kez aç ve sayfayı yenileme")
        if not (sunucu and kod and kim):
            raise Hata("Adres yarım kopyalanmış, hepsini kopyala")
        sunucu = _samsung_adresi(sunucu)
        j = self._al(sunucu + "/auth/oauth2/authenticate", {"grant_type": "authorization_code", "serviceType": "M", "client_id": KIM_GIRIS, "code": kod,
                     "code_verifier": b["dogru"], "username": kim, "physical_address_text": b["cihaz"]}, "Samsung girişi kabul etmedi, yeniden dene")
        ana, uid, ad = j.get("userauth_token") or j.get("userAuthToken"), j.get("userId") or j.get("user_id"), j.get("loginId") or j.get("login_id") or kim
        if not ana or not uid:
            raise Hata("Samsung'dan beklenen cevap gelmedi")
        dogru, meydan = _dogrula()
        a = {"response_type": "code", "client_id": KIM_ST, "scope": "iot.client", "code_challenge": meydan, "code_challenge_method": "S256", "userauth_token": ana,
             "serviceType": "M", "childAccountSupported": "Y", "physical_address_text": b["cihaz"], "login_id": ad}
        kod2 = None
        for _ in range(2):
            try:
                r = self.s.get(sunucu + "/auth/oauth2/v2/authorize", params=a, timeout=25)
                kod2 = r.json().get("code") if r.status_code == 200 else None
            except (requests.RequestException, ValueError):
                kod2 = None
            if kod2 or not a.pop("login_id", None):
                break
        if not kod2:
            raise Hata("Samsung SmartThings izni vermedi")
        t = self._al(sunucu + "/auth/oauth2/token", {"grant_type": "authorization_code", "client_id": KIM_ST, "code": kod2, "code_verifier": dogru,
                     "physical_address_text": b["cihaz"]}, "SmartThings anahtarı alınamadı")
        if not t.get("access_token") or not t.get("refresh_token"):
            raise Hata("SmartThings anahtarı alınamadı")
        with self.kilit:   # hesabin kalici izni (userauth_token) bu dosyaya yazilmaz
            self.bekleyen = None
            self.d.update(cihaz=b["cihaz"], sunucu=sunucu, uid=uid, anahtar=t["access_token"], yenile=t["refresh_token"], kopuk=False, hata=None)
            for k in ("uygulama", "st_uid"):
                self.d.pop(k, None)
            self._yaz()

        if self.izin:
            self.izin(sunucu, ana, uid, ad, b["cihaz"])

    def _al(self, url, veri, mesaj):
        try:
            r = self.s.post(url, data=veri, timeout=25)
            if r.status_code == 200:
                return r.json()
        except (requests.RequestException, ValueError):
            pass
        raise Hata(mesaj)

    def cikis(self):
        with self.kilit:
            for k in ("anahtar", "yenile", "uid", "sunucu", "uygulama", "st_uid", "etiket", "etiketler", "kopuk", "hata", "son", "yer", "aday", "fav_yer", "fav_aday", "park", "durak"):
                self.d.pop(k, None)
            self._yaz()

    # --- SmartThings istekleri ------------------------------------------------------------------------------
    def _yenile(self):
        r = self.s.post(self.d["sunucu"] + "/auth/oauth2/token", data={"grant_type": "refresh_token", "refresh_token": self.d["yenile"], "client_id": KIM_ST}, timeout=25)
        if r.status_code in (400, 401, 403):
            raise GirisGerek()
        j = r.json() if r.status_code == 200 else {}
        if not j.get("access_token"):
            raise requests.RequestException("yenileme %s" % r.status_code)
        with self.kilit:
            self.d["anahtar"] = j["access_token"]
            self.d["yenile"] = j.get("refresh_token") or self.d["yenile"]
            self._yaz()

    def _bas(self):
        return {"Authorization": "Bearer " + self.d["anahtar"], "Accept": "application/vnd.smartthings+json;v=1", "Accept-Language": "tr-TR",
                "User-Agent": f"Android/OneApp/{SURUM}/Main (Google Pixel 8 Pro; Android 14/14) SmartKit/4.423.1", "X-St-Client-Appversion": SURUM,
                "X-St-Client-Devicemodel": "Google Pixel 8 Pro", "X-St-Client-Os": "Android 14", "X-St-Correlation": str(uuid.uuid4())}

    def _iste(self, url, govde=None):
        for i in range(2):
            r = self.s.post(url, json=govde(), headers=self._bas(), timeout=25) if govde else self.s.get(url, headers=self._bas(), timeout=25)
            if r.status_code in (401, 403) and not i:
                self._yenile()
                continue
            if r.status_code != 200:
                raise requests.RequestException("cevap %s" % r.status_code)
            return r.json()

    def _uygulama(self):
        if self.d.get("uygulama"):
            return self.d["uygulama"]
        ben, url, L = self._iste("https://auth.api.smartthings.com/users/me").get("uuid"), "https://api.smartthings.com/installedapps?allowed=true", []
        for _ in range(20):
            j = self._iste(url)
            L += [x for x in j.get("items") or [] if (x.get("ui") or {}).get("pluginId") == "com.samsung.android.plugin.fme"]
            url = ((j.get("_links") or {}).get("next") or {}).get("href")
            if not url or not url.startswith("https://api.smartthings.com/"):
                break
        x = next((x for x in L if (x.get("owner") or {}).get("ownerId") == ben), None) or (L or [None])[0]
        if not x:
            raise Hata("SmartThings'te \"Find\" açılmamış. Telefonda SmartThings Find'ı bir kez aç")
        self.d["uygulama"] = x["installedAppId"]
        return self.d["uygulama"]

    def _find(self, uri, **ek):
        app = self._uygulama()

        def govde():
            return {"client": {"displayMode": "LIGHT", "language": "tr-TR", "mobileDeviceId": self.d["cihaz"], "os": "Android", "samsungAccountId": self.d["uid"],
                               "supportedTemplates": ["BASIC_V%d" % i for i in range(1, 8)], "timeZoneOffset": "UTC+03:00", "version": SURUM},
                    "parameters": dict({"requester": self.d["uid"], "requesterToken": self.d["anahtar"], "clientType": "aPlugin", "clientVersion": "1",
                                        "method": "GET", "uri": uri, "extraUri": None, "encodedHeaders": "", "encodedBody": ""}, **ek)}
        for i in range(2):
            j = self._iste(f"https://api.smartthings.com/installedapps/{app}/execute", govde)
            if (j.get("statusCode") == 401 or j.get("errorCode") == "UnauthorizedError") and not i:
                self._yenile()
                continue
            if j.get("statusCode") != 200 or not isinstance(j.get("message"), dict):
                raise requests.RequestException("find %s" % j.get("statusCode"))
            return j["message"]

    def etiketler(self):
        out = [{"id": x.get("stDid") or x.get("deviceId"), "ad": x.get("stDevName") or x.get("deviceName") or "Etiket"} for x in self._find("/devices").get("devices") or []
               if str(x.get("locationType") or x.get("deviceType") or "").upper() == "TRACKER"]
        var = {x["id"] for x in out}
        url = ("https://client.smartthings.com/devices?includeAllowedActions=true&includeMfuLocations=true&includeUserDevices=false"
               "&excludeLocationDevices=false&includeGroups=true&includeHidden=true&exclusiveToHidden=false")
        try:      # Find listesinde cikmayan etiketler (bazi hesaplarda)
            for _ in range(20):
                j = self._iste(url)
                for x in j.get("items") or []:
                    if x.get("ocfDeviceType") == "x.com.st.d.tag" and x.get("deviceId") not in var:
                        sahip = (((x.get("bleD2D") or {}).get("metadata") or {}).get("onboardedBy") or {}).get("saGuid")
                        if sahip == self.d["uid"]:
                            out.append({"id": x["deviceId"], "ad": x.get("label") or x.get("name") or "Etiket"})
                            var.add(x["deviceId"])
                url = ((j.get("_links") or {}).get("next") or {}).get("href")
                if not url or not url.startswith("https://client.smartthings.com/"):
                    break
        except requests.RequestException:
            pass
        return [x for x in out if x["id"]]

    def konum(self, eid):
        L = self._find("/trackers/geolocation", stDids=eid).get("items") or []
        x = next((x for x in L if eid in (x.get("deviceId"), x.get("stDid"), x.get("fmmDevId"))), L[0] if len(L) == 1 else None)
        g = x and (x.get("geolocations") or x.get("geoLocations") or x.get("geoLocation"))
        G = [g] if isinstance(g, dict) else g or []
        out = []
        for g in G:
            try:
                t = int(g.get("lastUpdateTime") or g.get("lastUpdateAt")) / 1000
                lat, lon = float(g["latitude"]), float(g["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
                continue
            pil = g.get("battery") if g.get("battery") is not None else g.get("batteryLevel")
            try:
                pil = PIL[pil] if pil in PIL else int(pil)
            except (TypeError, ValueError):
                pil = None
            try:
                hassas = float(g.get("accuracy") or 0)
            except (TypeError, ValueError):
                hassas = 0
            out.append({"t": t, "lat": lat, "lon": lon, "hassas": hassas, "pil": pil})
        if self.yol_ekle and out:
            self.yol_ekle(out)
        return max(out, key=lambda k: k["t"]) if out else None

    # --- dongu ------------------------------------------------------------------------------------------------
    def bagli(self):
        return bool(self.d.get("anahtar") and self.d.get("yenile"))

    def bak(self, now=None):
        """Yeni konumu alir. Donus: durum degisti mi."""
        if not self.bagli() or self.d.get("kopuk") or not self.mesgul.acquire(blocking=False):
            return
        try:
            now = now or time.time()
            if not self.d.get("etiketler") or not self.d.get("etiket") or now - self.d.get("liste_t", 0) > 86400:
                L = self.etiketler()
                with self.kilit:
                    self.d.update(etiketler=L, liste_t=now)
                    if self.d.get("etiket") not in [x["id"] for x in L]:
                        self.d["etiket"] = L[0]["id"] if len(L) == 1 else None
            if not self.d["etiketler"]:
                raise Hata("Bu Samsung hesabında SmartTag bulunamadı")
            if self.d.get("etiket"):
                k = self.konum(self.d["etiket"])
                if not k:
                    raise Hata("Etiketin konumu gelmiyor. SmartThings Find'da şifreli konum açıksa kapat")
                self.isle(k, now)
            with self.kilit:
                self.d.update(hata=None, bakis=now)
                self._yaz()
        except GirisGerek:
            with self.kilit:
                self.d.update(kopuk=True, hata="Samsung girişi düştü, yeniden bağla")
                self._yaz()
            self.bildir("kopuk", "Arabam", "Samsung girişi düştü, SmartTag'ın yeri artık gelmiyor. Arabam sayfasından yeniden bağla.")
        except Hata as e:
            with self.kilit:
                self.d.update(hata=str(e), bakis=now)
                self._yaz()
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            with self.kilit:      # ayrinti yazilmaz: adreslerde anahtar olabilir
                self.d["hata"] = "Samsung'a şu an ulaşılamıyor" + (" (%s)" % e if re.fullmatch(r"(cevap|find|yenileme) \w+", str(e)) else "")
        finally:
            self.mesgul.release()

    def yer_bul(self, k):
        """k'nin icinde oldugu kayitli yer (yoksa None)."""
        once = self.d.get("yer")
        for ad, y in (self.d.get("yerler") or {}).items():
            m = uzaklik(k["lat"], k["lon"], y["lat"], y["lon"])
            if m <= ICERI or (ad == once and m <= DISARI):
                return ad
        return None

    def isle(self, k, now):
        with self.kilit:
            son = self.d.get("son")
            if son and k["t"] <= son["t"]:
                return False
            self.d["son"] = k
            if k["hassas"] > 500:
                return True         # cok kaba konum yer degistirtmez
        self._hareket(k, now)
        self._favori_bak(k, now)
        with self.kilit:
            if not self.d.get("yerler"):
                return True
            once, yeni = self.d.get("yer"), self.yer_bul(k)
            if "yer" not in self.d:
                self.d["yer"] = yeni
                return True
            if yeni == once:
                self.d.pop("aday", None)
                return True
            if yeni is None and not self.d.get("aday"):      # ayrilma: tek bir sicrama yetmez, ikinci konum da disarida olmali
                self.d["aday"] = k["t"]
                return True
            t = self.d.pop("aday", None) or k["t"]        # evden cikis saati = disarida ilk gorulme
            self.d["yer"] = yeni
            O = self.d.setdefault("olaylar", [])
            if once and not yeni:     # dogrudan oteki yerde gorulduyse cikis saati bilinmez, yazilmaz
                O.append({"t": t, "ne": "cikti", "yer": once})
            if yeni:
                O.append({"t": k["t"], "ne": "vardi", "yer": yeni})
            self.d["olaylar"] = [o for o in O if o["t"] > now - 30 * 86400][-300:]
        if now - k["t"] <= TAZE:
            if yeni == "koy":
                self.bildir("koy", "Araba köye vardı", "Saat {saat}'te köyde göründü.", k["t"])
            elif once == "ev":
                self.bildir("ev", "Araba evden ayrıldı", "Saat {saat}'te evden uzakta göründü.", t)
        return True

    # --- ilk hareket (Mert 2027-01-01: "hareket edince haber et") ---
    def _hareket(self, k, now):
        """Park yerinden ilk uzaklasmada bir kez haber verir; araba bir yerde 10 dk durunca yeniden kurulur."""
        def uzak(a):
            return uzaklik(k["lat"], k["lon"], a["lat"], a["lon"]) > KIPIRTI + min(k["hassas"], 300) + min(a["hassas"], 300)
        with self.kilit:
            d, n = self.d, {x: k[x] for x in ("t", "lat", "lon", "hassas")}
            if not d.get("park") and not d.get("durak"):
                d["park"] = n
            elif d.get("park"):
                if not uzak(d["park"]):
                    if k["hassas"] < d["park"]["hassas"]:
                        d["park"] = n
                    return
                d["park"], d["durak"] = None, n
                if now - k["t"] <= TAZE:
                    self.bildir("hareket", "Araba hareket etti", "Saat {saat}'te park ettiği yerden uzakta göründü.", k["t"])
            elif uzak(d["durak"]):
                d["durak"] = n
            elif k["t"] - d["durak"]["t"] >= 600:
                d["park"], d["durak"] = d["durak"], None

    # --- favori yerler (Mert 2027-01-01: "favori yer olarak kaydet koy") ---
    def _favori_bul(self, k):
        if self.yer_bul(k):         # ev ve koyun kendi yazisi var
            return None
        F = [(uzaklik(k["lat"], k["lon"], f["lat"], f["lon"]), f) for f in self.d.get("favori") or []]
        F = [x for x in F if x[0] <= FAV_ICERI or (x[1]["id"] == self.d.get("fav_yer") and x[0] <= DISARI)]
        return min(F, key=lambda x: x[0])[1] if F else None

    def _favori_bak(self, k, now):
        with self.kilit:
            ilk, once, f = "fav_yer" not in self.d, self.d.get("fav_yer"), self._favori_bul(k)
            yeni = f and f["id"]
            if ilk or yeni == once:
                self.d["fav_yer"] = yeni
                self.d.pop("fav_aday", None)
                return
            if yeni is None and not self.d.get("fav_aday"):      # tek sicrama ayrilma sayilmaz
                self.d["fav_aday"] = k["t"]
                return
            t = self.d.pop("fav_aday", None) or k["t"]
            self.d["fav_yer"] = yeni
            O, eski = self.d.setdefault("olaylar", []), next((x for x in self.d["favori"] if x["id"] == once), None)
            if eski and not yeni:
                O.append({"t": t, "ne": "cikti", "yer": "fav", "ad": eski["ad"]})
            if f:
                O.append({"t": k["t"], "ne": "vardi", "yer": "fav", "ad": f["ad"]})
            self.d["olaylar"] = [o for o in O if o["t"] > now - 30 * 86400][-300:]
        if f and f.get("bildir") and now - k["t"] <= TAZE:
            self.bildir("fav", "Araba vardı: " + f["ad"], "Saat {saat}'te orada göründü.", k["t"])

    def favori_ekle(self, ad, lat, lon):
        ad = " ".join(str(ad or "").split())[:30]
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            raise Hata("Yer seçilmedi") from None
        if not ad:
            raise Hata("Önce bir ad yaz")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise Hata("Yer seçilmedi")
        with self.kilit:
            F = self.d.setdefault("favori", [])
            if len(F) >= 40:
                raise Hata("En fazla 40 yer kaydedilir")
            F.append({"id": secrets.token_hex(4), "ad": ad, "lat": round(lat, 6), "lon": round(lon, 6), "bildir": False})
            if self.d.get("son") and not self.d.get("fav_yer"):      # araba zaten oradaysa "vardi" bildirimi gitmesin
                f = self._favori_bul(self.d["son"])
                self.d["fav_yer"] = f and f["id"]
            self._yaz()

    def favori_degis(self, fid, sil=False, on=None):
        with self.kilit:
            f = next((x for x in self.d.get("favori") or [] if x["id"] == fid), None)
            if not f:
                raise Hata("Yer bulunamadı")
            if sil:
                self.d["favori"].remove(f)
                if self.d.get("fav_yer") == fid:
                    self.d["fav_yer"] = None
            else:
                f["bildir"] = bool(on)
            self._yaz()

    def yer_koy(self, ad, now=None):
        """Araba simdi nerede goruluyorsa orasi 'ev' ya da 'koy' olur."""
        if ad not in YERLER or not self.d.get("son"):
            raise Hata("Önce arabanın konumu gelmeli")
        with self.kilit:
            s = self.d["son"]
            self.d.setdefault("yerler", {})[ad] = {"lat": s["lat"], "lon": s["lon"]}
            self.d["yer"] = ad
            self.d.pop("aday", None)
            self._yaz()

    def etiket_sec(self, eid):
        with self.kilit:
            if eid not in [x["id"] for x in self.d.get("etiketler") or []]:
                raise Hata("Etiket bulunamadı")
            self.d["etiket"] = eid
            for k in ("son", "yer", "aday", "fav_yer", "fav_aday", "park", "durak"):
                self.d.pop(k, None)
            self._yaz()

    def yer_adi(self, k):
        """Bir konumun kayitli adi (telefon ve saat icin): Evde / Köyde / favori yer."""
        with self.kilit:
            Y = [(uzaklik(k["lat"], k["lon"], y["lat"], y["lon"]) - ICERI, YERLER[ad]) for ad, y in (self.d.get("yerler") or {}).items()]
            Y += [(uzaklik(k["lat"], k["lon"], f["lat"], f["lon"]) - FAV_ICERI, f["ad"]) for f in self.d.get("favori") or []]
        Y = [y for y in Y if y[0] <= 0]
        return min(Y, key=lambda y: (y[1] in YERLER.values(), y[0]))[1] if Y else None

    def _favori_yakin(self, k):
        """Evde / koyde dururken de kaydettigi yerin (orn. garaj) adi yazsin."""
        F = [(uzaklik(k["lat"], k["lon"], f["lat"], f["lon"]), f["id"]) for f in self.d.get("favori") or []]
        F = [x for x in F if x[0] <= FAV_ICERI]
        return min(F)[1] if F else None

    def yakin(self):
        """Araba kayitli bir yerde degilse en yakin kayitli yer ve kusucusu metre."""
        s = self.d.get("son")
        Y = [({"ev": "eve", "koy": "köye"}[a], y) for a, y in (self.d.get("yerler") or {}).items()] + [(f["ad"], f) for f in self.d.get("favori") or []]
        return min(([a, round(uzaklik(s["lat"], s["lon"], y["lat"], y["lon"]))] for a, y in Y), key=lambda x: x[1]) if s and Y else None

    def durum(self):
        """Telefona giden: anahtar yok."""
        with self.kilit:
            d = self.d
            return {"bagli": self.bagli(), "kopuk": bool(d.get("kopuk")), "hata": d.get("hata"), "etiketler": d.get("etiketler") or [], "etiket": d.get("etiket"),
                    "son": d.get("son"), "yer": d.get("yer") if d.get("son") else None, "yerler": sorted(d.get("yerler") or {}), "olaylar": (d.get("olaylar") or [])[-60:], "bakis": d.get("bakis"),
                    "favori": d.get("favori") or [], "fav_yer": d.get("fav_yer") or (d.get("son") and self._favori_yakin(d["son"])), "yakin": self.yakin()}
