"""Konum (Mert 2027-01-01): Samsung hesabindaki telefon ve saatin yeri, SmartThings Find web sitesinin istekleriyle.

Samsung'un resmi yolu yok; adresler https://github.com/fapgomes/ha-smartthings-find (MIT) projesinden uyarlandi. Hesabin kalici izni
(userauth_token) SADECE sunucuda veri/samsung_bul.json icinde durur; hata yazilarina ve disari verilen duruma konmaz.
Sadece yer ve pil okunur: caldirma, kilitleme, silme istekleri bilerek yazilmadi."""
import hashlib
import json
import math
import os
import re
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from html import unescape

import requests

from smarttag import PIL, Hata, GirisGerek, _samsung_adresi

SITE = "https://smartthingsfind.samsung.com/"
KIM_WEB = "ntly6zvfpn"
TARAYICI = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Safari/537.36"
KONUM_IS = ("LOCATION", "LASTLOC", "OFFLINE_LOC")
SOR_ARA = 180            # sayfa acilinca cihaza en cok bu kadar sn'de bir sorulur (pil)
BEKLE = 45               # cevap bekleme


def _zaman(x):
    try:
        return datetime.strptime(str(x), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _pil(x):
    s = str(x).strip().upper()
    if s in PIL:
        return PIL[s]
    try:
        return int(float(s)) if 0 <= float(s) <= 100 else None
    except ValueError:
        return None


def _konum(o):
    ek = o.get("extra") if isinstance(o.get("extra"), dict) else {}
    t = _zaman(ek.get("gpsUtcDt") or o.get("gpsUtcDt"))
    try:
        lat, lon = float(o["latitude"]), float(o["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    if not t or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return None
    try:
        h = math.hypot(float(o.get("horizontalUncertainty")), float(o.get("verticalUncertainty")))
    except (TypeError, ValueError):
        h = 0
    return {"t": t, "lat": lat, "lon": lon, "hassas": round(h) if math.isfinite(h) else 0}


def oku(cevap):
    """Site cevabi -> {konum, pil, sifreli, bitti: {is: zaman}}"""
    out = {"konum": None, "pil": None, "sifreli": False, "bitti": {}}
    for o in (cevap.get("operation") if isinstance(cevap, dict) else None) or []:
        if not isinstance(o, dict):
            continue
        ne = str(o.get("oprnType") or "")
        if str(o.get("oprnStsCd") or "") == "2800" and _zaman(o.get("oprnCrtDate")):
            out["bitti"][ne] = max(out["bitti"].get(ne, 0), _zaman(o["oprnCrtDate"]))
        if out["pil"] is None and o.get("battery") is not None:
            out["pil"] = _pil(o["battery"])
        if ne not in KONUM_IS:
            continue
        k, e = _konum(o), o.get("encLocation")
        if not k and isinstance(e, dict):
            if e.get("encrypted") is True:
                out["sifreli"] = True
            else:
                k = _konum(e)
        if k and (not out["konum"] or k["t"] > out["konum"]["t"]):
            out["konum"] = k
    return out


class Bul:
    def __init__(self, yol, oturum=None):
        self.yol, self.yeni = yol, oturum or requests.Session
        self.kilit, self.ag = threading.RLock(), threading.Lock()
        self.s = self.csrf = None
        self.sorulan, self.liste_t = {}, 0      # cihaz -> soru zamani
        try:
            with open(yol, encoding="utf-8") as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}

    def _yaz(self):
        fd = os.open(self.yol + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False)
        os.replace(self.yol + ".tmp", self.yol)

    def izin_al(self, sunucu, ana, uid, login, cihaz):
        """Samsung girisi bitince (smarttag.giris_bitir) cagrilir."""
        with self.kilit:
            if self.d.get("uid") not in (None, uid):
                self.d.pop("cihazlar", None)
            self.d.update(sunucu=sunucu, ana=ana, uid=uid, login=login, cihaz=cihaz, kopuk=False, hata=None)
            self.s, self.liste_t = None, 0
            self._yaz()

    def cikis(self):
        with self.kilit:
            self.d, self.s, self.csrf = {}, None, None
            self._yaz()

    def bagli(self):
        return bool(self.d.get("ana"))

    # --- site oturumu (hepsi self.ag kilidiyle, tek tek) --------------------------------------------------------
    def _json(self, r, ne):
        if r.status_code in (400, 401, 403):
            raise GirisGerek()
        if r.status_code != 200:
            raise requests.RequestException("%s %s" % (ne, r.status_code))
        j = r.json()
        return j if isinstance(j, dict) else {}

    def _gir(self):
        d, s = self.d, self.yeni()
        s.headers["User-Agent"] = TARAYICI
        sunucu = _samsung_adresi(d["sunucu"])
        a = {"response_type": "code", "serviceType": "M", "client_id": KIM_WEB, "childAccountSupported": "Y", "userauth_token": d["ana"],
             "physical_address_text": d["cihaz"], "scope": "iot.client", "login_id": d["login"]}
        j = self._json(s.get(sunucu + "/auth/oauth2/v2/authorize", params=a, timeout=25, allow_redirects=False), "izin")
        if not j.get("code") and j.get("privacyAccepted") == "N":
            a.pop("login_id")
            j = self._json(s.get(sunucu + "/auth/oauth2/v2/authorize", params=a, timeout=25, allow_redirects=False), "izin")
        if not j.get("code"):
            raise GirisGerek()
        st = self._json(s.get(SITE + "getState.do", params={"payload": "hound"}, timeout=25, allow_redirects=False), "durum").get("state")
        ev = urllib.parse.urlparse(sunucu).hostname
        r = s.get(SITE + "login.do", params={"auth_server_url": ev, "api_server_url": ev, "code": str(j["code"]), "code_expires_in": str(j.get("code_expires_in", 300)), "state": str(st)},
                  timeout=25, allow_redirects=False)
        if r.status_code not in (200, 302):
            raise requests.RequestException("giris %s" % r.status_code)
        self.s = s
        if not self._csrf_al():
            self.s = None
            raise requests.RequestException("oturum acilmadi")

    def _csrf_al(self):
        r = self.s.get(SITE + "chkLogin.do", timeout=25)
        if r.status_code == 429 or r.status_code >= 500:
            raise requests.RequestException("oturum %s" % r.status_code)
        self.csrf = r.headers.get("_csrf") if r.status_code == 200 and r.text.strip() not in ("fail", "Logout") else None
        return bool(self.csrf)

    def _iste(self, yol, veri):
        if not self.s:
            self._gir()
        for i in range(3):
            r = self.s.post(SITE + yol, params={"_csrf": self.csrf}, json=veri, headers={"Accept": "application/json"}, timeout=25)
            ham = r.text.strip()
            if ham in ("fail", "Logout") or r.status_code in (401, 403):       # once csrf, olmazsa oturum yenilenir
                if i == 2:
                    break
                if i or not self._csrf_al():
                    self._gir()
                continue
            if r.status_code != 200:
                raise requests.RequestException("site %s" % r.status_code)
            return json.loads(ham) if ham else {}
        raise requests.RequestException("site oturumu")

    # --- cihazlar --------------------------------------------------------------------------------------------------
    @staticmethod
    def _tur(x):
        t = (str(x.get("deviceTypeCode") or "") + " " + str(x.get("deviceType") or "")).upper()
        return "etiket" if "TAG" in t else "saat" if re.search("WATCH|WEAR|GEAR|FIT|RING", t) else "kulaklik" if "BUD" in t else "tablet" if "TAB" in t else "bilgisayar" if re.search("PC|BOOK", t) else "telefon"

    def _listele(self):
        ham = self._iste("device/getDeviceList.do", {})
        L = ham.get("deviceList")
        self.ham = ham
        if not isinstance(L, list):
            raise requests.RequestException("liste")
        with self.kilit:
            eski, yeni = self.d.get("cihazlar") or {}, {}
            for x in L:
                sid = str(x.get("dvceID") or "").strip()
                if not sid or self._tur(x) == "etiket":
                    continue
                kid = hashlib.sha256(sid.encode()).hexdigest()[:10]
                yeni[kid] = dict(eski.get(kid) or {}, sid=sid, kisi=x.get("usrId"), tur=self._tur(x), ad=unescape(unescape(str(x.get("modelName") or ""))).strip()[:40] or "Cihaz")
            self.d["cihazlar"], self.liste_t = yeni, time.time()
            self._yaz()

    def _isle(self, kid, cevap):
        b = oku(cevap)
        with self.kilit:
            c = (self.d.get("cihazlar") or {}).get(kid)
            if not c:
                return b
            if b["konum"] and b["konum"]["t"] > (c.get("son") or {}).get("t", 0):
                c["son"] = b["konum"]
            c["isler"] = [[str(o.get("oprnType")), str(o.get("oprnStsCd")), str(o.get("oprnResultCode"))] for o in (cevap.get("operation") if isinstance(cevap, dict) else None) or [] if isinstance(o, dict)][:8]
            if b["pil"] is not None:
                c["pil"] = b["pil"]
            if b["konum"] or b["sifreli"]:
                c["sifreli"] = not b["konum"]
            self._yaz()
        return b

    def _dene(self, f):
        """Site islerini hataya cevirerek calistirir."""
        hata = None
        try:
            f()
            with self.kilit:
                self.d["kopuk"] = False
        except GirisGerek:
            with self.kilit:
                self.d["kopuk"], hata = True, "Samsung girişi düştü, yeniden gir"
        except Hata as e:
            hata = str(e)
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:      # adreslerde anahtar olabilir: yalniz kendi kisa yazilarim
            s = str(e)
            hata = "Samsung'a şu an ulaşılamıyor" + (" (%s)" % s if re.fullmatch(r"[a-z ]{4,16}( \d{3})?", s) else "")
        with self.kilit:
            self.d["hata"] = hata
            self._yaz()

    def tazele(self, zorla=None):
        """Son bilinen yerleri okur, sonra eskiyen cihazlara simdiki yerini sorar. zorla: yalniz bu cihaza sor."""
        if not self.bagli() or (self.d.get("kopuk") and not zorla) or not self.ag.acquire(blocking=False):
            return False
        try:
            self._dene(lambda: self._tazele(zorla))
        finally:
            self.sorulan.clear()
            self.ag.release()
        return True

    def _tazele(self, zorla):
        if time.time() - self.liste_t > 3600:
            self._listele()
        C = {k: c for k, c in (self.d.get("cihazlar") or {}).items() if not c.get("gizli") and zorla in (None, k)}
        sor = {}
        for k, c in C.items():
            if not zorla:
                self._isle(k, self._iste("device/setLastSelect.do", {"dvceId": c["sid"], "removeDevice": []}))
            if c["tur"] in ("telefon", "saat") and (zorla or time.time() - max((c.get("son") or {}).get("t", 0), c.get("soru", 0)) > SOR_ARA):
                sor[k] = c
        for k, c in sor.items():
            for ne in ("CHECK_CONNECTION", "LOCATION"):
                self._iste("dm/addOperation.do", {"dvceId": c["sid"], "operation": ne, "usrId": c["kisi"]})
            self.sorulan[k] = c["soru"] = time.time()
        bitis = time.time() + BEKLE
        while self.sorulan and time.time() < bitis:
            time.sleep(self.ara)
            for k, t in list(self.sorulan.items()):
                b = self._isle(k, self._iste("dm/getOperationResult.do", {"dvceId": C[k]["sid"], "operation": ["CHECK_CONNECTION", "LOCATION"], "userId": C[k]["kisi"]}))
                son = (C[k].get("son") or {}).get("t", 0)
                if son > t - 60 or b["bitti"].get("LOCATION", 0) > t - 60:
                    self.sorulan.pop(k, None)

    ara, ham, sonuc = 4, None, None

    def tani(self):
        """Hangi cihaz neden gorunmuyor: yalniz tur kodlari, sayilar ve yaslar. Ad, kimlik, konum yok."""
        def tur(x):
            return {k: str(x[k])[:24] for k in ("deviceTypeCode", "deviceType", "osType", "dvceTypeCode") if x.get(k)}
        with self.kilit:
            h = self.ham or {}
            return {"bagli": self.bagli(), "kopuk": bool(self.d.get("kopuk")), "hata": self.d.get("hata"), "mesgul": self.ag.locked(),
                    "listeler": {k: [dict(tur(x), alanlar=sorted(x)) for x in v if isinstance(x, dict)] for k, v in h.items() if isinstance(v, list)}, "diger": sorted(k for k, v in h.items() if not isinstance(v, list)),
                    "cihazlar": [{"tur": c["tur"], "gizli": bool(c.get("gizli")), "sifreli": c.get("sifreli"), "konum_yas_dk": c.get("son") and round((time.time() - c["son"]["t"]) / 60), "pil": c.get("pil") is not None, "soru_dk": c.get("soru") and round((time.time() - c["soru"]) / 60),
                                  "isler": c.get("isler")} for c in (self.d.get("cihazlar") or {}).values()]}

    def gizle(self, kid, on):
        with self.kilit:
            c = (self.d.get("cihazlar") or {}).get(kid)
            if not c:
                raise Hata("Cihaz bulunamadı")
            c["gizli"] = bool(on)
            self._yaz()

    def durum(self):
        """Telefona giden: anahtar ve Samsung kimligi yok."""
        with self.kilit:
            sira = {"telefon": 0, "saat": 1}
            return {"bagli": self.bagli(), "kopuk": bool(self.d.get("kopuk")), "hata": self.d.get("hata"), "mesgul": self.ag.locked(),
                    "cihazlar": sorted(({"id": k, "soruluyor": k in self.sorulan, **{a: c.get(a) for a in ("ad", "tur", "son", "pil", "sifreli")}, "gizli": bool(c.get("gizli"))}
                                        for k, c in (self.d.get("cihazlar") or {}).items()), key=lambda c: (sira.get(c["tur"], 2), -((c["son"] or {}).get("t") or 0)))}
